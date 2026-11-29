$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed" }
}

& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

if ($LASTEXITCODE -ne 0) {
    throw "Python dependency installation failed"
}

npm.cmd --prefix frontend ci

if ($LASTEXITCODE -ne 0) {
    throw "Frontend dependency installation failed"
}

if (-not (Test-Path ".env")) {
    Copy-Item .env.example .env
}

Write-Host "Dependencies installed successfully."
Write-Host "Follow README.md for PostgreSQL and HypoPG setup."
