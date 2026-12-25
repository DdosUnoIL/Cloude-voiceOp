# Controllo di Voice Operator. Uso: powershell -File voice.ps1 <start|stop|restart|status|lang <codice>|claim|gui|devices|say "testo">
param([Parameter(Position = 0)][string]$Cmd = 'status', [Parameter(Position = 1, ValueFromRemainingArguments = $true)][string[]]$Rest)
$ErrorActionPreference = 'Stop'
$src = Join-Path (Split-Path $PSScriptRoot) 'src'
$data = if ($env:VOICE_OPERATOR_HOME) { $env:VOICE_OPERATOR_HOME } else { Join-Path $env:LOCALAPPDATA 'VoiceOperator' }
$py = Join-Path $data '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { "NOT INSTALLED: run first $(Join-Path $PSScriptRoot 'setup.ps1')"; exit 1 }
$run = Join-Path $data 'run'
New-Item -ItemType Directory -Force $run, (Join-Path $run 'speak') | Out-Null
Set-Content -Path (Join-Path $data 'code.txt') -Value $src -Encoding UTF8   # il collegamento sul desktop segue l'ultima versione usata

function Get-BridgePid {
    $f = Join-Path $run 'bridge.pid'
    if (-not (Test-Path $f)) { return $null }
    $p = [int](Get-Content $f)
    if (Get-Process -Id $p -ErrorAction SilentlyContinue) { return $p }
    return $null
}

function Wait-User {
    # Un riavvio butta via ciò che stai dicendo: aspetto che tu abbia finito (frasi con «Rifletto» comprese).
    $f = Join-Path $run 'live.json'
    for ($i = 0; $i -lt 240; $i++) {
        try { $d = Get-Content $f -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json } catch { return }
        $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $busy = ($d.in_speech -and ($d.valid -or -not $d.checked)) -or $d.held -gt 0 -or ($d.voice_ts -and $now - $d.voice_ts -lt 4)
        if (-not $busy -or $now - $d.ts -gt 5) { return }
        Start-Sleep -Milliseconds 500
    }
    throw 'Stai ancora parlando: non riavvio. Riprova dopo.'
}

switch ($Cmd) {
    'start' {
        if (Get-BridgePid) { "Già acceso (pid $(Get-BridgePid))"; break }
        $ib = Join-Path $run 'inbox.txt'
        if (-not (Test-Path $ib)) { New-Item -ItemType File $ib | Out-Null }   # mai -Force: il Monitor tiene il file aperto
        $p = Start-Process -FilePath $py -ArgumentList "`"$(Join-Path $src 'bridge.py')`"" -WorkingDirectory $data -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $run 'bridge.out') -RedirectStandardError (Join-Path $run 'bridge.err')
        "Avviato pid $($p.Id). Il modello Whisper si carica in alcuni secondi: controlla con 'status'."
    }
    'stop' {
        $p = Get-BridgePid
        if ($p) { taskkill /PID $p /T /F | Out-Null; Remove-Item (Join-Path $run 'bridge.pid') -ErrorAction SilentlyContinue; "Fermato (pid $p)" } else { 'Non era acceso' }
        $strata = Join-Path $env:LOCALAPPDATA 'Strata\terminal\current\bin\strata.cmd'     # il motore Strata resta acceso da solo: libero la scheda video
        if (Test-Path $strata) { cmd /c "`"$strata`" launch --stop >nul 2>&1" }
    }
    'restart' { if (Get-BridgePid) { Wait-User }; & $PSCommandPath stop; & $PSCommandPath start }
    'lang' {
        & $py -c "import sys; sys.path.insert(0, sys.argv[1]); import voice_common as vc; vc.set_language(sys.argv[2])" $src "$Rest"
        if ($LASTEXITCODE -ne 0) { throw 'Language not changed' }
        "Language: $Rest"
        if (Get-BridgePid) { & $PSCommandPath restart }
    }
    'status' {
        $p = Get-BridgePid
        $cf = Join-Path $data 'config.json'
        $l = if (Test-Path $cf) { (Get-Content $cf -Raw | ConvertFrom-Json).language }
        "Language: $(if ($l) { $l } else { 'it' })"
        if ($p) { "ACCESO pid $p"; Get-Content (Join-Path $run 'status.json') -ErrorAction SilentlyContinue } else { 'SPENTO' }
        if (Test-Path (Join-Path $run 'bridge.log')) { '--- ultime righe del log'; Get-Content (Join-Path $run 'bridge.log') -Tail 6 -Encoding UTF8 }
        if ((Test-Path (Join-Path $run 'bridge.err')) -and (Get-Item (Join-Path $run 'bridge.err')).Length -gt 0) { '--- stderr'; Get-Content (Join-Path $run 'bridge.err') -Tail 8 -Encoding UTF8 }
    }
    'gui' { Start-Process (Join-Path $data '.venv\Scripts\pythonw.exe') -ArgumentList "`"$(Join-Path $src 'monitor_gui.py')`"", '--autostart' -WorkingDirectory $data; 'Finestra Voice Operator aperta (accende anche il ponte se spento).' }
    'claim' {
        # L'aggancio avviene nell'hook PreToolUse (hook_pretool.py) quando vede QUESTO comando: legge l'id della sessione che lo lancia.
        Start-Sleep -Milliseconds 300
        $f = Join-Path $run 'sessions.json'
        if (Test-Path $f) { "Sessioni agganciate alla voce: " + (Get-Content $f -Raw) } else { throw "Aggancio non avvenuto: l'hook PreToolUse non e' attivo in questa sessione." }
    }
    'devices' { & $py -c "import sounddevice as sd; [print(i, ('IN ' if d['max_input_channels'] else '') + ('OUT' if d['max_output_channels'] else ''), d['name']) for i,d in enumerate(sd.query_devices())]" }
    'say' {
        if (-not (Get-BridgePid)) { throw "Il ponte e' spento: 'start' prima." }
        & $py (Join-Path $src 'speak_cli.py') ($Rest -join ' ')
    }
    default { throw "Comando sconosciuto: $Cmd" }
}
