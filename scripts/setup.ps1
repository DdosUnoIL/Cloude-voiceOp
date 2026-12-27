# Installa Voice Operator per l'utente corrente: ambiente Python, pacchetti, modelli vocali, configurazione, icona.
# Si puo' rilanciare: salta cio' che c'e' gia'. Uso: powershell -ExecutionPolicy Bypass -File setup.ps1 [-Lang it|en|es|fr|de|pt|ru|zh|ar|he] [-Cpu] [-NoShortcut]
param([ValidateSet('', 'it', 'en', 'es', 'fr', 'de', 'pt', 'ru', 'zh', 'ar', 'he')][string]$Lang = '', [switch]$Cpu, [switch]$NoShortcut, [switch]$NoRouter)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot
$data = if ($env:VOICE_OPERATOR_HOME) { $env:VOICE_OPERATOR_HOME } else { Join-Path $env:LOCALAPPDATA 'VoiceOperator' }
$venv = Join-Path $data '.venv'
$py = Join-Path $venv 'Scripts\python.exe'
$models = Join-Path $data 'models'
New-Item -ItemType Directory -Force $data, $models, (Join-Path $data 'run\speak') | Out-Null

function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what fallito (codice $LASTEXITCODE)" } }

$gpu = (-not $Cpu) -and [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
"Dati: $data"
"Riconoscimento: $(if ($gpu) { 'GPU NVIDIA' } else { 'CPU' })"

# 1) ambiente Python 3.11
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not (Test-Path $py)) {
    if ($uv) { uv venv --python 3.11 $venv }
    elseif (Get-Command py -ErrorAction SilentlyContinue) { py -3.11 -m venv $venv }
    else { throw "Serve Python 3.11 (https://www.python.org) oppure uv (https://docs.astral.sh/uv/)." }
    Assert-Ok 'Creazione ambiente Python'
}

# 2) pacchetti
$req = @('-r', (Join-Path $repo 'requirements.txt'))
if ($gpu) { $req += '-r', (Join-Path $repo 'requirements-gpu.txt') }
if ($uv) { uv pip install --python $py @req } else { & $py -m pip install @req }
Assert-Ok 'Installazione pacchetti'

# 3) modelli vocali
$kokoro = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0'
$files = @("$kokoro/kokoro-v1.0.onnx", "$kokoro/voices-v1.0.bin")   # voci naturali italiane e inglesi; le voci Piper arrivano con la lingua
foreach ($url in $files) {
    $out = Join-Path $models ($url.Split('/')[-1])
    if (Test-Path $out) { continue }
    "Scarico $($url.Split('/')[-1])"
    curl.exe -fL --retry 3 -o "$out.part" $url
    Assert-Ok "Download di $url"
    Move-Item "$out.part" $out
}
# impronta delle voci (28 MB): nei video distingue chi parla; il file si controlla prima di usarlo
$voiceId = Join-Path $models 'speaker.onnx'
if (-not (Test-Path $voiceId)) {
    "Scarico il modello che distingue le voci"
    curl.exe -fL --retry 3 -o "$voiceId.part" 'https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx'
    Assert-Ok 'Download del modello delle voci'
    if ((Get-FileHash "$voiceId.part" -Algorithm SHA256).Hash -ne '53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b') { throw 'speaker.onnx: checksum mismatch' }
    Move-Item "$voiceId.part" $voiceId
}

# 4) configurazione (mai sovrascritta)
$cfg = Join-Path $data 'config.json'
$hadCfg = Test-Path $cfg
if (-not $hadCfg) {
    $c = if ($gpu) { '{}' } else { '{"whisper_device": "cpu", "whisper_compute": "int8", "whisper_model": "small"}' }
    [IO.File]::WriteAllText($cfg, $c)
}

# lingua: quella chiesta; alla prima installazione, quella di Windows
if (-not $Lang -and -not $hadCfg) {
    $ui = (Get-UICulture).TwoLetterISOLanguageName
    $Lang = if ($ui -in 'it', 'en', 'es', 'fr', 'de', 'pt', 'ru', 'zh', 'ar', 'he') { $ui } else { 'en' }
}
if (-not $Lang) { $Lang = (Get-Content $cfg -Raw | ConvertFrom-Json).language; if (-not $Lang) { $Lang = 'it' } }
& $py -c "import sys; sys.path.insert(0, sys.argv[1]); import voice_common as vc; vc.set_language(sys.argv[2])" (Join-Path $repo 'src') $Lang
Assert-Ok 'Scelta della lingua'


# 5) modello Whisper, scaricato adesso e non al primo avvio
& $py -c "import sys; sys.path.insert(0, sys.argv[1]); import voice_common as vc; from faster_whisper import download_model; download_model(vc.cfg()['whisper_model'])" (Join-Path $repo 'src')
Assert-Ok 'Download di Whisper'

# 6) smistamento: modello locale e motore (circa 1,6 GB), solo con GPU; se non riesce, il resto funziona lo stesso
if ($gpu -and -not $NoRouter) {
    try {
        & (Join-Path $PSScriptRoot 'router-setup.ps1')
        if (-not $hadCfg) { & $py -c "import sys; sys.path.insert(0, sys.argv[1]); import voice_common as vc; vc.set_option('router', True)" (Join-Path $repo 'src') }
    } catch { "Smistamento non installato (si riprova dal menu «Comandi al computer»): $_" }
}

# 7) icona sul desktop
Set-Content -Path (Join-Path $data 'code.txt') -Value (Join-Path $repo 'src') -Encoding UTF8
$launcher = @'
import pathlib, runpy, sys
src = (pathlib.Path(__file__).parent / "code.txt").read_text(encoding="utf-8-sig").strip()
sys.path.insert(0, src)
sys.argv.append("--autostart")
runpy.run_path(src + "/monitor_gui.py", run_name="__main__")
'@
[IO.File]::WriteAllText((Join-Path $data 'gui.pyw'), $launcher)
if (-not $NoShortcut) {
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Voice Operator.lnk'))
    $lnk.TargetPath = Join-Path $venv 'Scripts\pythonw.exe'
    $lnk.Arguments = '"' + (Join-Path $data 'gui.pyw') + '"'
    $lnk.WorkingDirectory = $data
    $lnk.Save()
}

"Done. Open the Voice Operator icon, or in Claude Code type: attiva la voce / turn voice on. Change language: voice.ps1 lang <it|en|es|fr|de|pt|ru|zh|ar|he>"
