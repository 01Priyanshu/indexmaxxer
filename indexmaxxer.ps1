# One command to go from a fresh copy of the project to a running dashboard.
# Runs the other scripts in order, checking each step before moving on:
#   1. Python 3.12 and Node.js 22.12+ are installed
#   2. Docker is installed and running        (install_docker.ps1)
#   3. Python and frontend packages are ready (install_dependencies.ps1, only when needed)
#   4. Ports 8000 and 5173 are free
#   5. Optionally, the experiments are run    (run_experiments.ps1)
#   6. Database, API and dashboard are started (start_app.ps1 -> setup_database.ps1)
#
# Usage (PowerShell):
#   powershell -ExecutionPolicy Bypass -File .\indexmaxxer.ps1
#   powershell -ExecutionPolicy Bypass -File .\indexmaxxer.ps1 -Experiments
#   powershell -ExecutionPolicy Bypass -File .\indexmaxxer.ps1 -AllExperiments
param([switch]$Experiments, [switch]$AllExperiments)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$total = if ($Experiments -or $AllExperiments) { 6 } else { 5 }
$script:current = 0
function Step([string]$Title) {
    $script:current++
    Write-Host ""
    Write-Host "=== [$script:current/$total] $Title ==="
}
function Fail([string]$Message) {
    Write-Host ""
    Write-Host "STOPPED: $Message" -ForegroundColor Red
    exit 1
}
$installHint = "winget install -e --id Python.Python.3.12; winget install -e --id OpenJS.NodeJS.LTS"

Step "Checking Python and Node.js"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Fail "Python was not found. Install Python 3.12 ($installHint), then open a new PowerShell window."
}
python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)"
if ($LASTEXITCODE -ne 0) {
    Fail "'python' is $(python --version), but this project needs Python 3.12 ($installHint)."
}
if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    Fail "Node.js and npm were not found. Install Node.js 22 ($installHint), then open a new PowerShell window."
}
$nodeVersion = [version](node -p "process.versions.node")
if ($nodeVersion -lt [version]"22.12.0") { Fail "Node.js $(node -v) is too old. Install Node.js 22.12 or newer ($installHint)." }
Write-Host "Found $(python --version) and Node.js $(node -v)."

Step "Checking Docker"
# If Docker is not running yet, start_app.ps1 shuts it down again when the app stops.
cmd /c "docker info >nul 2>&1"
if ($LASTEXITCODE -ne 0) { $env:INDEXMAXXER_STOP_DOCKER = "1" }
& (Join-Path $PSScriptRoot "install_docker.ps1")
cmd /c "docker info >nul 2>&1"
if ($LASTEXITCODE -ne 0) {
    Fail "Docker is installed but not usable yet. Follow the message above (for example, restart Windows), then run this script again."
}

Step "Checking Python and frontend packages"
$stamp = ".venv\.indexmaxxer-deps"
$wanted = (Get-FileHash requirements.txt).Hash + (Get-FileHash frontend\package-lock.json).Hash
$installed = if (Test-Path -LiteralPath $stamp) { (Get-Content -Raw -LiteralPath $stamp).Trim() } else { "" }
if ((Test-Path ".venv\Scripts\python.exe") -and (Test-Path "frontend\node_modules") -and ($installed -eq $wanted)) {
    Write-Host "Packages are up to date."
} else {
    & (Join-Path $PSScriptRoot "install_dependencies.ps1")
    Set-Content -LiteralPath $stamp -Value $wanted -Encoding ascii
}

Step "Checking ports 8000 and 5173"
foreach ($port in 8000, 5173) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        Fail "Port $port is in use, probably by an earlier IndexMaxxer server. Close that window (or press Ctrl+C in it) and run this script again."
    }
}
Write-Host "Both ports are free."

if ($AllExperiments) {
    Step "Running all experiments (this takes a long time)"
    & (Join-Path $PSScriptRoot "run_experiments.ps1") -All
} elseif ($Experiments) {
    Step "Running the core experiments (this takes a while)"
    & (Join-Path $PSScriptRoot "run_experiments.ps1")
}

Step "Starting the database, API and dashboard"
& (Join-Path $PSScriptRoot "start_app.ps1")
