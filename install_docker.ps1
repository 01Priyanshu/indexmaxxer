# Install Docker Desktop if it is missing, start it, and wait until it is ready.
# Run in PowerShell: powershell -ExecutionPolicy Bypass -File .\install_docker.ps1
$ErrorActionPreference = "Stop"

function Test-DockerReady {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { return $false }
    cmd /c "docker info >nul 2>&1"
    return ($LASTEXITCODE -eq 0)
}

if (Test-DockerReady) {
    Write-Host "Docker is already installed and running ($(docker --version))."
    exit 0
}

$dockerDesktop = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"

if (-not (Test-Path -LiteralPath $dockerDesktop)) {
    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
        ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $isAdmin) {
        throw "Docker Desktop is not installed. Open PowerShell with 'Run as administrator' and run this script again."
    }
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget was not found. Install Docker Desktop from https://docs.docker.com/desktop/setup/install/windows-install/"
    }

    cmd /c "wsl --status >nul 2>&1"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Enabling WSL 2 (required by Docker Desktop)..."
        wsl --install --no-distribution
        if ($LASTEXITCODE -ne 0) { throw "WSL installation failed." }
    }

    Write-Host "Installing Docker Desktop with winget..."
    winget install -e --id Docker.DockerDesktop
    if ($LASTEXITCODE -ne 0) { throw "Docker Desktop installation failed." }

    Write-Host ""
    Write-Host "Docker Desktop is installed. Restart Windows, then run this script again to start Docker."
    exit 0
}

Write-Host "Starting Docker Desktop. On first start, accept its terms in the Docker window."
Start-Process -FilePath $dockerDesktop

Write-Host -NoNewline "Waiting for Docker to start"
for ($i = 0; $i -lt 90; $i++) {
    if (Test-DockerReady) {
        Write-Host ""
        Write-Host "Docker is ready ($(docker --version))."
        exit 0
    }
    Write-Host -NoNewline "."
    Start-Sleep -Seconds 2
}
Write-Host ""
throw "Docker did not become ready within 3 minutes. Open Docker Desktop, finish any prompts it shows (keep Linux containers), and run this script again."
