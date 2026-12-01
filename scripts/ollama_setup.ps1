# SSM Studio — Ollama 8k Modelfile & KV-cache setup (Windows PowerShell)
# Run with: powershell -ExecutionPolicy Bypass -File scripts\ollama_setup.ps1

$ErrorActionPreference = "Stop"

$OllamaExe = Get-Command ollama -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $OllamaExe) {
    $Candidate = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
    if (Test-Path $Candidate) {
        $OllamaExe = $Candidate
    } else {
        Write-Error "Ollama not found on PATH or at $Candidate. Install via: winget install --id Ollama.Ollama -e"
    }
}

Write-Host "Using Ollama: $OllamaExe"

# Recommended KV-cache env vars for 6 GB VRAM (AMD RX 5600M / RDNA1)
[Environment]::SetEnvironmentVariable("OLLAMA_FLASH_ATTENTION", "1", "User")
[Environment]::SetEnvironmentVariable("OLLAMA_KV_CACHE_TYPE", "q8_0", "User")
[Environment]::SetEnvironmentVariable("OLLAMA_NUM_PARALLEL", "1", "User")
[Environment]::SetEnvironmentVariable("OLLAMA_KEEP_ALIVE", "30m", "User")
Write-Host "Configured User env vars: OLLAMA_FLASH_ATTENTION=1, OLLAMA_KV_CACHE_TYPE=q8_0, OLLAMA_NUM_PARALLEL=1"

$BaseModels = @(
    "qwen2.5:1.5b-instruct-q4_K_M",
    "qwen2.5-coder:3b-instruct-q4_K_M",
    "nomic-embed-text"
)

foreach ($Model in $BaseModels) {
    Write-Host "Pulling $Model..."
    & $OllamaExe pull $Model
}

$TempDir = Join-Path $env:TEMP "ssm-studio-modelfiles"
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

$FastModelfile = @"
FROM qwen2.5:1.5b-instruct-q4_K_M
PARAMETER num_ctx 8192
PARAMETER temperature 0.0
"@
$FastPath = Join-Path $TempDir "Modelfile.fast"
Set-Content -Path $FastPath -Value $FastModelfile -Encoding UTF8
Write-Host "Creating qwen2.5:1.5b-instruct-q4_K_M-8k..."
& $OllamaExe create "qwen2.5:1.5b-instruct-q4_K_M-8k" -f $FastPath

$CoderModelfile = @"
FROM qwen2.5-coder:3b-instruct-q4_K_M
PARAMETER num_ctx 8192
PARAMETER temperature 0.0
"@
$CoderPath = Join-Path $TempDir "Modelfile.coder"
Set-Content -Path $CoderPath -Value $CoderModelfile -Encoding UTF8
Write-Host "Creating qwen2.5-coder:3b-instruct-q4_K_M-8k..."
& $OllamaExe create "qwen2.5-coder:3b-instruct-q4_K_M-8k" -f $CoderPath

Write-Host "Done. Restart Ollama desktop/service so User KV-cache environment variables take effect."
