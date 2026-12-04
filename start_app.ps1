# Start PostgreSQL, the FastAPI backend and the dashboard. Press Ctrl+C to stop.
# On exit, the backend window is closed. The database container and Docker are
# also shut down, but only if this run started them: if they were already
# running beforehand, they are left running.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath "frontend\node_modules")) {
    throw "Dependencies are missing. Run first: .\install_dependencies.ps1"
}

foreach ($port in 8000, 5173) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use, probably by an earlier IndexMaxxer server. Close that window (or press Ctrl+C in it) and run this script again."
    }
}

# Docker counts as started by this run if it is not running yet, or if
# indexmaxxer.ps1 started it just before (it sets INDEXMAXXER_STOP_DOCKER=1).
$stopDocker = ($env:INDEXMAXXER_STOP_DOCKER -eq "1")
cmd /c "docker info >nul 2>&1"
if ($LASTEXITCODE -ne 0) {
    & (Join-Path $PSScriptRoot "install_docker.ps1")
    $stopDocker = $true
}
$dbState = cmd /c "docker inspect -f {{.State.Running}} indexmaxxer-db 2>nul"
$stopDb = ($dbState -ne "true")

$api = $null
try {
    & (Join-Path $PSScriptRoot "setup_database.ps1")

    Write-Host ""
    Write-Host "Starting the API on http://127.0.0.1:8000 in a separate window..."
    $api = Start-Process -FilePath $python -PassThru -WorkingDirectory $PSScriptRoot `
        -ArgumentList @('-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8000')

    for ($i = 0; $i -lt 30; $i++) {
        if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { break }
        if ($api.HasExited) { throw "The API failed to start; see its window for the error." }
        Start-Sleep -Seconds 1
    }

    Write-Host ""
    Write-Host "Dashboard: http://127.0.0.1:5173   (press Ctrl+C to stop)"
    Write-Host ""
    npm.cmd --prefix frontend run dev
} finally {
    # Shut down whatever this run started, however it ends (Ctrl+C, error).
    if ($api -and -not $api.HasExited) { Stop-Process -Id $api.Id -Force }
    if ($stopDb) {
        Write-Host ""
        Write-Host "Stopping the database container..."
        cmd /c "docker stop indexmaxxer-db >nul 2>&1"
    }
    if ($stopDocker) {
        Write-Host "Shutting down Docker..."
        cmd /c "docker desktop stop >nul 2>&1"
        if ($LASTEXITCODE -ne 0) {
            Stop-Process -Name "Docker Desktop" -Force -ErrorAction SilentlyContinue
        }
    }
}
