<#
  MatScreen Studio - one-time engine setup for a NEW computer.

  Creates a private Python environment with PyTorch, MACE, scikit-learn,
  pymatgen and ASE, and downloads the ML models.

  Needs: Python 3.10 - 3.13 installed from python.org (tick "Add to PATH"),
         internet for the first run (~1.5 GB of packages and models).

  Run in PowerShell:
      powershell -ExecutionPolicy Bypass -File setup_engine.ps1            # CPU (works everywhere)
      powershell -ExecutionPolicy Bypass -File setup_engine.ps1 -Cuda      # NVIDIA GPU
#>
param(
    [string]$EnvDir = "$env:USERPROFILE\mlip-env",
    [switch]$Cuda,
    [switch]$SkipModels
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "`n  * MatScreen Studio engine setup`n" -ForegroundColor DarkYellow
$py = (Get-Command py -ErrorAction SilentlyContinue)
if ($py) { $base = "py" } else { $base = "python" }

if (-not (Test-Path "$EnvDir\Scripts\python.exe")) {
    Write-Host "Creating environment in $EnvDir ..."
    & $base -m venv "$EnvDir"
}
$pyexe = "$EnvDir\Scripts\python.exe"
& $pyexe -m pip install --upgrade pip

if ($Cuda) {
    Write-Host "Installing PyTorch (CUDA) ..."
    & $pyexe -m pip install torch --index-url https://download.pytorch.org/whl/cu124
} else {
    Write-Host "Installing PyTorch (CPU) ..."
    & $pyexe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
}
Write-Host "Installing ML / materials packages ..."
& $pyexe -m pip install -r "$here\requirements-engine.txt"

if (-not $SkipModels) {
    Write-Host "Downloading MACE models (one time, ~250 MB) ..."
    & $pyexe -c "from mace.calculators import mace_mp; [mace_mp(model=m, device='cpu') for m in ('small','medium','medium-mpa-0','medium-omat-0','large')]; print('models ready')"
}
Write-Host "Training the Lite band-gap model (one time, ~2-3 min) ..."
$env:PYTHONPATH = $here
& $pyexe -c "from matscreen import lite_model; lite_model.load()"

Write-Host "`n  Done. Engine: $pyexe" -ForegroundColor Green
Write-Host "  Start MatScreen Studio; it finds this engine automatically (Settings > Engine).`n"
