@echo off
rem Voice Operator setup: the only file you need. Downloads the latest release and installs everything, Python included.
set "VO_SELF=%~f0"
set "VO_ARGS=%*"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ((Get-Content -Raw -Encoding UTF8 -LiteralPath $env:VO_SELF) -split '#PS#\r?\n')[-1]"
if errorlevel 1 pause
exit /b %errorlevel%
#PS#
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$data = if ($env:VOICE_OPERATOR_HOME) { $env:VOICE_OPERATOR_HOME } else { Join-Path $env:LOCALAPPDATA 'VoiceOperator' }
$app = Join-Path $data 'app'
try {
    New-Item -ItemType Directory -Force $app | Out-Null
    $zip = $env:VO_ZIP                                   # a local zip instead of the download, for testing
    if ($zip) { $tag = 'local' }
    else {
        'Downloading Voice Operator...'
        $release = Invoke-RestMethod 'https://api.github.com/repos/DdosUnoIL/Cloude-voiceOp/releases/latest' -Headers @{ 'User-Agent' = 'voice-operator-setup' }
        $tag = $release.tag_name
        $zip = Join-Path $app "$tag.zip"
        Invoke-WebRequest $release.zipball_url -OutFile $zip -Headers @{ 'User-Agent' = 'voice-operator-setup' } -UseBasicParsing
    }
    $target = Join-Path $app $tag                        # one folder per version: the program runs from here, keep it
    Expand-Archive $zip $target -Force
    $install = Get-ChildItem $target -Recurse -Filter install.ps1 | Select-Object -First 1
    if (-not $install) { throw 'install.ps1 not found in the download' }
    $extra = @("$env:VO_ARGS" -split ' ' | Where-Object { $_ })
    & powershell -NoProfile -ExecutionPolicy Bypass -File $install.FullName @extra
    exit $LASTEXITCODE
} catch {
    "Setup failed: $_"
    exit 1
}
