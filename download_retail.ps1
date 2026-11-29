$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

New-Item -ItemType Directory -Force data\generated | Out-Null

$url = "https://archive.ics.uci.edu/static/public/352/online%2Bretail.zip"

$output = "data\generated\online-retail.zip"

Invoke-WebRequest -Uri $url -OutFile $output -UseBasicParsing

Write-Host "Dataset downloaded to $output"
