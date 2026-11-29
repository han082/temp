param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$gatewayPath = Join-Path $PSScriptRoot '..\gateway'
Push-Location $gatewayPath
try {
    if (!(Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        & $Python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create venv. Supply -Python with a CPython Windows executable.' }
    }
    & '.\.venv\Scripts\python.exe' -m pip install -r requirements.lock.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    if (!(Test-Path -LiteralPath '.env')) {
        $newToken = & '.\.venv\Scripts\python.exe' -c 'import secrets; print(secrets.token_urlsafe(32))'
        if ($LASTEXITCODE -ne 0) { throw 'Token generation failed.' }
        (Get-Content .env.example -Raw).Replace('replace-with-a-long-random-token', $newToken.Trim()) |
            Set-Content -LiteralPath .env -Encoding utf8
    }
    Write-Host 'Ready. Token is in gateway/.env. Run scripts/start.ps1 from the project root.'
} finally { Pop-Location }
