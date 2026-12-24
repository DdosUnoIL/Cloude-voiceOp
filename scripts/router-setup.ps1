# Downloads the small model that sorts spoken commands, and the engine that runs it, inside Voice Operator's own folder.
# Fixed versions, checked by SHA-256. Run again: what is already there is skipped. About 1.6 GB.
$ErrorActionPreference = 'Stop'
$data = if ($env:VOICE_OPERATOR_HOME) { $env:VOICE_OPERATOR_HOME } else { Join-Path $env:LOCALAPPDATA 'VoiceOperator' }
$llm = Join-Path $data 'llm'
New-Item -ItemType Directory -Force $llm | Out-Null

function Get-File($url, $out, $sha) {
    if ((Test-Path $out) -and (Get-FileHash $out -Algorithm SHA256).Hash -eq $sha) { return }
    "Downloading $(Split-Path $out -Leaf)"
    curl.exe -fL --retry 3 -o "$out.part" $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $url" }
    if ((Get-FileHash "$out.part" -Algorithm SHA256).Hash -ne $sha) { throw "Checksum mismatch: $url" }
    Move-Item "$out.part" $out -Force
}

$zip = Join-Path $llm 'llama.zip'
Get-File 'https://github.com/ggml-org/llama.cpp/releases/download/b13683/llama-b13683-bin-win-vulkan-x64.zip' $zip '1ead5466700663b7229ec90b5634e68352a88eb206726462352778610ce95f3a'
if (-not (Test-Path (Join-Path $llm 'engine\llama-server.exe'))) { Expand-Archive $zip (Join-Path $llm 'engine') -Force }
Get-File 'https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF/resolve/main/mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf' (Join-Path $llm 'mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf') 'f9a68fabba69c3b81e153367b2c7521030b0fa8bb0de400c9599c8e6725f9c82'
Get-File 'https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF/resolve/main/Qwen3VL-2B-Instruct-Q4_K_M.gguf' (Join-Path $llm 'Qwen3VL-2B-Instruct-Q4_K_M.gguf') '089d75c52f4b7ffc56ba998ffc50aae89fcafc755f9e7208aacca281dca6c2ae'
'Router ready'
