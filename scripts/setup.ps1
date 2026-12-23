# Installa Voice Operator per l'utente corrente: ambiente Python, pacchetti, modelli vocali, configurazione, icona.
# Si puo' rilanciare: salta cio' che c'e' gia'. Uso: powershell -ExecutionPolicy Bypass -File setup.ps1 [-Cpu] [-NoShortcut]
param([switch]$Cpu, [switch]$NoShortcut)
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
$piper = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/it/it_IT'
$kokoro = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0'
$files = @(
    "$piper/paola/medium/it_IT-paola-medium.onnx", "$piper/paola/medium/it_IT-paola-medium.onnx.json",
    "$piper/riccardo/x_low/it_IT-riccardo-x_low.onnx", "$piper/riccardo/x_low/it_IT-riccardo-x_low.onnx.json",
    "$kokoro/kokoro-v1.0.onnx", "$kokoro/voices-v1.0.bin")
foreach ($url in $files) {
    $out = Join-Path $models ($url.Split('/')[-1])
    if (Test-Path $out) { continue }
    "Scarico $($url.Split('/')[-1])"
    curl.exe -fL --retry 3 -o "$out.part" $url
    Assert-Ok "Download di $url"
    Move-Item "$out.part" $out
}

# 4) configurazione (mai sovrascritta)
$cfg = Join-Path $data 'config.json'
if (-not (Test-Path $cfg)) {
    $c = if ($gpu) { '{}' } else { '{"whisper_device": "cpu", "whisper_compute": "int8", "whisper_model": "small"}' }
    [IO.File]::WriteAllText($cfg, $c)
}

# 5) modello Whisper, scaricato adesso e non al primo avvio
& $py -c "import sys; sys.path.insert(0, sys.argv[1]); import voice_common as vc; from faster_whisper import download_model; download_model(vc.cfg()['whisper_model'])" (Join-Path $repo 'src')
Assert-Ok 'Download di Whisper'

# 6) icona sul desktop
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

"Fatto. In Claude Code scrivi: attiva la voce"
