# Run the experiments one at a time, in the order the README describes.
#   .\run_experiments.ps1        # core experiments and their exports
#   .\run_experiments.ps1 -All   # also additional and final experiments
# Experiments take a long time and write new reports to results\.
param([switch]$All)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "Dependencies are missing. Run first: .\install_dependencies.ps1"
}

& (Join-Path $PSScriptRoot "setup_database.ps1") -HypoPG:$All

function Invoke-Experiment {
    param([string[]]$Arguments)
    Write-Host ""
    Write-Host "==> python -m $($Arguments -join ' ')"
    & $python -m @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Stopped because this experiment failed: $($Arguments -join ' ')" }
}

# Core experiments; matching write, strategy and scale runs follow the new source report.
Invoke-Experiment @('experiments.compare_indexes')
Invoke-Experiment @('experiments.recommend_indexes')
if ($All) {
    Invoke-Experiment @('experiments.compare_controls')
}
Invoke-Experiment @('experiments.write_overhead')
Invoke-Experiment @('experiments.compare_strategies')
Invoke-Experiment @('experiments.compare_scales')
Invoke-Experiment @('experiments.compare_selectivity')
Invoke-Experiment @('experiments.export_results')

if ($All) {
    # Additional experiments
    Invoke-Experiment @('experiments.compare_frequency')
    Invoke-Experiment @('experiments.compare_skew')
    Invoke-Experiment @('experiments.compare_tpch', '--scale', '0.1')
    Invoke-Experiment @('experiments.export_remaining')

    # Final experiments
    Invoke-Experiment @('experiments.compare_joins')
    Invoke-Experiment @('experiments.compare_hypopg')
    if (-not (Test-Path -LiteralPath "data\generated\online-retail.zip")) {
        & (Join-Path $PSScriptRoot "download_retail.ps1")
    }
    Invoke-Experiment @('experiments.compare_retail', '--file', 'data\generated\online-retail.zip', '--actual-limit', '3')
    Invoke-Experiment @('experiments.export_final_results')
}

Write-Host ""
Write-Host "All experiments finished. Reports and figures are in results\."
