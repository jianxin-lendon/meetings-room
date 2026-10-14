# Start the development server (FastAPI + static frontend).
#   .\scripts\run_dev.ps1                 -> http://127.0.0.1:8000
#   .\scripts\run_dev.ps1 -Port 8080 -Reload
# Uses .venv when present (create it with: python scripts/setup_venv.py).
param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1",
    [switch]$Reload
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    $python = $venvPython
    Write-Host "using virtual environment: .venv" -ForegroundColor Green
} else {
    $python = "python"
    Write-Host "warning: .venv not found, falling back to the system Python." -ForegroundColor Yellow
    Write-Host "         create it with:  python scripts/setup_venv.py" -ForegroundColor Yellow
}

$env:PYTHONPATH = Join-Path $root "backend"
$url = "http://" + $BindHost + ":" + $Port

Write-Host "Meeting Room Management System" -ForegroundColor Cyan
Write-Host ("  Web UI   : " + $url + "/")
Write-Host ("  API docs : " + $url + "/docs")
Write-Host ""

$uvicornArgs = @("-m", "uvicorn", "app.main:app", "--host", $BindHost, "--port", "$Port")
if ($Reload) { $uvicornArgs += @("--reload") }
& $python @uvicornArgs
