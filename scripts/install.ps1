# One-click installer: installs what it can, shows in a window what is missing, writes a log.
#   -Check  only checks, installs nothing      -Quiet  no window and do not start the program
# Anything else (-Cpu, -Lang it, -NoShortcut) is passed to setup.ps1.
param([switch]$Check, [switch]$Quiet, [Parameter(ValueFromRemainingArguments)]$SetupArgs)
$ErrorActionPreference = 'Continue'
$data = if ($env:VOICE_OPERATOR_HOME) { $env:VOICE_OPERATOR_HOME } else { Join-Path $env:LOCALAPPDATA 'VoiceOperator' }
New-Item -ItemType Directory -Force $data | Out-Null
$log = Join-Path $data 'install.log'
$py = Join-Path $data '.venv\Scripts\python.exe'
$it = (Get-UICulture).TwoLetterISOLanguageName -eq 'it'
function T($italian, $english) { if ($it) { $italian } else { $english } }
function Write-Log($text) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $text" | Add-Content $log -Encoding UTF8; $text }
$problems = New-Object System.Collections.ArrayList   # stops Voice Operator from working
$notes = New-Object System.Collections.ArrayList      # something optional is missing
function Add-Problem($text) { [void]$problems.Add($text); Write-Log "PROBLEM: $text" }
function Add-Note($text) { [void]$notes.Add($text); Write-Log "NOTE: $text" }
function Test-Tool($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }

function Install-Tool($id, $command) {
    if (Test-Tool $command) { return $true }
    if ($Check -or -not (Test-Tool winget)) { return $false }
    Write-Log "Installing $id (winget)" | Out-Host
    winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements 2>&1 | Add-Content $log
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    Test-Tool $command
}

Write-Log "---- Voice Operator install: $([Environment]::OSVersion.VersionString), PowerShell $($PSVersionTable.PSVersion) ----"

# uv fetches Python by itself. Without winget, take uv from its own release: fixed version, checked by SHA-256.
function Install-Uv {
    if (Install-Tool 'astral-sh.uv' 'uv') { return $true }
    if ($Check) { return $false }
    try {
        $bin = Join-Path $data 'bin'
        $zip = Join-Path $data 'uv.zip'
        Write-Log 'Downloading uv 0.14.0' | Out-Host
        curl.exe -fsSL --retry 3 -o $zip 'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip'
        if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f') { throw 'uv: checksum mismatch' }
        Expand-Archive $zip $bin -Force
        $env:Path = "$bin;$env:Path"
    } catch { Write-Log "uv download failed: $_" | Out-Host }
    Test-Tool 'uv'
}

# before installing
if ([Environment]::OSVersion.Version.Major -lt 10) { Add-Problem (T 'Serve Windows 10 o 11.' 'Windows 10 or 11 is required.') }
$free = [math]::Round((Get-PSDrive (Split-Path $data -Qualifier).TrimEnd(':')).Free / 1GB, 1)
Write-Log "Free space: $free GB"
if ($free -lt 7 -and -not (Test-Path $py)) { Add-Problem (T "Spazio libero: $free GB. Ne servono almeno 7." "Free space: $free GB. At least 7 are needed.") }
if (-not (Test-Path $py)) {
    $python311 = (Test-Tool py) -and ((py -3.11 -c 'print(1)' 2>$null) -eq '1')
    if (-not $python311 -and -not (Install-Uv)) {
        Add-Problem (T 'Manca Python 3.11 e non riesco a installarlo da solo. Scaricalo da https://www.python.org/downloads/ e rilancia Install.cmd.' `
                       'Python 3.11 is missing and could not be installed. Get it from https://www.python.org/downloads/ and run Install.cmd again.')
    }
}
# Git is only needed by the Claude Code hooks
if ((Test-Tool code) -or (Test-Tool claude)) {
    if (-not (Install-Tool 'Git.Git' 'git')) { Add-Note (T 'Per usarlo con Claude Code serve Git: https://git-scm.com/download/win' 'Claude Code needs Git: https://git-scm.com/download/win') }
} else {
    Add-Note (T 'Claude Code non trovato: funzionano solo le chat sul web. Per VS Code: https://code.claude.com' 'Claude Code not found: only web chats will work. For VS Code: https://code.claude.com')
}
$browsers = 'firefox.exe', 'chrome.exe', 'msedge.exe' | Where-Object { Test-Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\$_" }
if (-not $browsers) { Add-Note (T 'Per le chat sul web serve Firefox, Chrome o Edge.' 'Web chats need Firefox, Chrome or Edge.') }

# install
if (-not $Check -and -not $problems.Count) {
    Write-Log 'Installing packages and models (several minutes the first time)...'
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'setup.ps1') @SetupArgs 2>&1 |
        ForEach-Object { "$_" | Add-Content $log -Encoding UTF8; "$_" }
    if ($LASTEXITCODE -ne 0) {
        $last = (Get-Content $log -Tail 4) -join ' '
        Add-Problem (T "Installazione non riuscita: $last" "Installation failed: $last")
    }
}

# check the result
if (Test-Path $py) {
    & $py -c 'import faster_whisper, piper, kokoro_onnx, sounddevice, pysilero_vad, sherpa_onnx' 2>&1 | ForEach-Object { "$_" } | Add-Content $log
    if ($LASTEXITCODE -ne 0) { Add-Problem (T 'Pacchetti incompleti: rilancia Install.cmd con la rete attiva.' 'Incomplete packages: run Install.cmd again while online.') }
    else {
        foreach ($d in @(@('input', (T 'Nessun microfono: collegane uno e controlla in Impostazioni > Privacy > Microfono.' 'No microphone: plug one in and check Settings > Privacy > Microphone.')),
                         @('output', (T 'Nessuna uscita audio: collega casse o cuffie.' 'No audio output: connect speakers or headphones.')))) {
            & $py -c "import sounddevice as s; s.query_devices(kind='$($d[0])')" 2>$null | Out-Null
            if ($LASTEXITCODE -ne 0) { Add-Problem $d[1] }
        }
    }
} elseif (-not $problems.Count) { Add-Problem (T 'Voice Operator non risulta installato.' 'Voice Operator is not installed.') }

$title = if ($problems.Count) { T 'Manca qualcosa' 'Something is missing' } else { T 'Voice Operator è pronto' 'Voice Operator is ready' }
$lines = @($problems | ForEach-Object { "✖ $_" }) + @($notes | ForEach-Object { "• $_" })
if (-not $lines) { $lines = @(T 'Tutto a posto.' 'All set.') }
Write-Log "RESULT: $title ($($problems.Count) problems, $($notes.Count) notes)"

if (-not $Quiet) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $form = New-Object System.Windows.Forms.Form -Property @{ Text = "Voice Operator - $title"; Width = 640; Height = 380; StartPosition = 'CenterScreen'; TopMost = $true }
    $box = New-Object System.Windows.Forms.TextBox -Property @{ Multiline = $true; ReadOnly = $true; ScrollBars = 'Vertical'; Dock = 'Fill'; Font = 'Segoe UI, 11'
                                                               Text = "$title`r`n`r`n$($lines -join "`r`n`r`n")`r`n`r`nLog: $log" }
    $open = New-Object System.Windows.Forms.Button -Property @{ Text = (T 'Apri il log' 'Open the log'); Dock = 'Bottom'; Height = 40 }
    $open.Add_Click({ Start-Process notepad.exe $log })
    $form.Controls.AddRange(@($box, $open))
    $form.Add_Shown({ $box.Select(0, 0) })
    if (-not $problems.Count -and -not $Check) { Start-Process (Join-Path $data '.venv\Scripts\pythonw.exe') ('"' + (Join-Path $data 'gui.pyw') + '"') }
    [void]$form.ShowDialog()
}
exit [int][bool]$problems.Count
