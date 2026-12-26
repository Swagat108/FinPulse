# FinPulse — One-Command Local Windows Launcher
# Binds backend (127.0.0.1:8000) and frontend (127.0.0.1:5173) strictly locally.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/start_windows.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== FinPulse (Team FinSyntax | TechFiesta'27 FT-05) ===" -ForegroundColor Cyan
Write-Host "100% Local / Offline Mode — bound strictly to 127.0.0.1" -ForegroundColor Green

$VenvPython = Join-Path $ProjectRoot "backend\.venv\Scripts\python.exe"
$Uvicorn = Join-Path $ProjectRoot "backend\.venv\Scripts\uvicorn.exe"

if (-not (Test-Path $Uvicorn)) {
    Write-Host "ERROR: backend\.venv is missing." -ForegroundColor Red
    Write-Host "Run: python -m venv backend\.venv && backend\.venv\Scripts\pip install -r backend\requirements.txt"
    exit 1
}

if (-not (Test-Path (Join-Path $ProjectRoot "frontend\node_modules"))) {
    Write-Host "ERROR: frontend\node_modules is missing." -ForegroundColor Red
    Write-Host "Run: cd frontend; npm install"
    exit 1
}

# Ensure synthetic datasets exist for one-click demo loading
if (-not (Test-Path (Join-Path $ProjectRoot "data\synthetic\bank_format_a.csv"))) {
    Write-Host "Generating seeded synthetic datasets (seed=42)..." -ForegroundColor Yellow
    & $VenvPython "scripts\generate_synthetic.py" --seed 42
}

Write-Host "Starting FastAPI backend at http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process -FilePath $Uvicorn -ArgumentList "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $ProjectRoot

Write-Host "Starting Vite frontend at http://127.0.0.1:5173 ..." -ForegroundColor Cyan
Start-Process -FilePath "npm.cmd" -ArgumentList "--prefix", "frontend", "run", "dev" -WorkingDirectory $ProjectRoot

Write-Host ""
Write-Host "FinPulse is starting locally!" -ForegroundColor Green
Write-Host "  Dashboard : http://127.0.0.1:5173"
Write-Host "  API Docs  : http://127.0.0.1:8000/docs"
Write-Host "  Note      : Forecasts are estimates; informational tool, not financial advice."
