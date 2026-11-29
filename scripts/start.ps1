param([int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$gatewayPath = Join-Path $PSScriptRoot '..\gateway'
$pythonPath = Join-Path $gatewayPath '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $pythonPath)) {
    throw 'Run scripts/setup.ps1 first.'
}
Push-Location $gatewayPath
try {
    & $pythonPath -m uvicorn app.main:app --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) { throw 'Gateway failed to start.' }
} finally { Pop-Location }
