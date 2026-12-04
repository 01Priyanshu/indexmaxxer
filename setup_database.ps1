# Create or start the PostgreSQL container, wait until it is ready, and seed it
# once. Safe to run repeatedly: an existing database is never re-seeded.
#   .\setup_database.ps1           # database only
#   .\setup_database.ps1 -HypoPG   # also install the HypoPG extension
param([switch]$HypoPG)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$container = "indexmaxxer-db"
$dbUser = "indexmaxxer"
$dbName = "indexmaxxer"

function Invoke-Psql {
    param([string[]]$Arguments)
    $output = docker exec -i $container psql -X -v ON_ERROR_STOP=1 -U $dbUser -d $dbName @Arguments
    if ($LASTEXITCODE -ne 0) { throw "psql failed: $($Arguments -join ' ')" }
    return $output
}

cmd /c "docker info >nul 2>&1"
if ($LASTEXITCODE -ne 0) {
    throw "Docker is not running. Start Docker Desktop (or run .\install_docker.ps1) and try again."
}

cmd /c "docker container inspect $container >nul 2>&1"
if ($LASTEXITCODE -eq 0) {
    Write-Host "Starting existing container $container..."
    docker start $container | Out-Null
} else {
    Write-Host "Creating container $container (PostgreSQL 17, host port 5433)..."
    docker run -d --name $container --shm-size=256m `
        -e POSTGRES_USER=$dbUser -e POSTGRES_PASSWORD=indexmaxxer_dev -e POSTGRES_DB=$dbName `
        -p 127.0.0.1:5433:5432 -v indexmaxxer_pgdata:/var/lib/postgresql/data postgres:17 | Out-Null
}
if ($LASTEXITCODE -ne 0) { throw "Could not start the $container container." }

# Check over TCP: during first-time initialization PostgreSQL listens only on a
# local socket, so this reports ready only once the real server is up.
Write-Host -NoNewline "Waiting for PostgreSQL"
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
    cmd /c "docker exec $container pg_isready -h 127.0.0.1 -U $dbUser -d $dbName >nul 2>&1"
    if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    Write-Host -NoNewline "."
    Start-Sleep -Seconds 1
}
Write-Host ""
if (-not $ready) { throw "PostgreSQL did not become ready. Inspect: docker logs $container" }

$seeded = (Invoke-Psql @('-tA', '-c', "SELECT to_regclass('benchmark.orders') IS NOT NULL")) -join ''
if ($seeded.Trim() -eq 't') {
    Write-Host "Database is already seeded; leaving existing data unchanged."
} else {
    Write-Host "Seeding 10,000 customers and 100,000 orders..."
    Get-Content -Raw experiments\seed_data.sql | docker exec -i $container psql -X -q -v ON_ERROR_STOP=1 -U $dbUser -d $dbName
    if ($LASTEXITCODE -ne 0) { throw "Seeding failed." }
    Write-Host "Seeding complete."
}

if ($HypoPG) {
    $available = (Invoke-Psql @('-tA', '-c', "SELECT count(*) FROM pg_available_extensions WHERE name = 'hypopg'")) -join ''
    if ($available.Trim() -eq '0') {
        Write-Host "Installing HypoPG inside the container..."
        docker exec -u 0 -e DEBIAN_FRONTEND=noninteractive $container apt-get update
        if ($LASTEXITCODE -ne 0) { throw "apt-get update failed." }
        docker exec -u 0 -e DEBIAN_FRONTEND=noninteractive $container apt-get install -y postgresql-17-hypopg
        if ($LASTEXITCODE -ne 0) { throw "HypoPG installation failed." }
    }
    Invoke-Psql @('-q', '-c', 'SET client_min_messages = warning; CREATE EXTENSION IF NOT EXISTS hypopg;') | Out-Null
    $version = (Invoke-Psql @('-tA', '-c', "SELECT extversion FROM pg_extension WHERE extname = 'hypopg'")) -join ''
    Write-Host "HypoPG version: $($version.Trim())"
}

Write-Host "PostgreSQL is ready at 127.0.0.1:5433."
