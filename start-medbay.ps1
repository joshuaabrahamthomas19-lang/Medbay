# Medbay one-click launcher for Windows.
# - Works from any local clone path
# - Creates .venv if missing
# - Installs backend/frontend dependencies when needed
# - Opens backend and frontend in separate PowerShell windows

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = (Resolve-Path $scriptDir).Path
$frontendRoot = Join-Path $projectRoot "frontend"
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"

if (!(Test-Path (Join-Path $projectRoot "app.py"))) {
    Write-Host "Error: app.py not found in $projectRoot" -ForegroundColor Red
    exit 1
}

if (!(Test-Path $frontendRoot)) {
    Write-Host "Error: frontend folder not found in $projectRoot" -ForegroundColor Red
    exit 1
}

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Error: python is not available on PATH." -ForegroundColor Red
    Write-Host "Install Python 3.11+ and try again."
    exit 1
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "Error: npm is not available on PATH." -ForegroundColor Red
    Write-Host "Install Node.js 18+ and try again."
    exit 1
}

Write-Host "Preparing Medbay in $projectRoot" -ForegroundColor Green

if (!(Test-Path $venvPython)) {
    Write-Host "Creating Python virtual environment (.venv)..." -ForegroundColor Cyan
    Push-Location $projectRoot
    python -m venv .venv
    Pop-Location

    if (!(Test-Path $venvPython)) {
        Write-Host "Error: failed to create virtual environment." -ForegroundColor Red
        exit 1
    }
}

Write-Host "Installing backend dependencies..." -ForegroundColor Cyan
& $venvPython -m pip install --upgrade pip | Out-Null
& $venvPython -m pip install -r (Join-Path $projectRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) {
    Write-Host "Error: backend dependency installation failed." -ForegroundColor Red
    exit 1
}

$nodeModules = Join-Path $frontendRoot "node_modules"
if (!(Test-Path $nodeModules)) {
    Write-Host "Installing frontend dependencies (npm install)..." -ForegroundColor Cyan
    Push-Location $frontendRoot
    npm install
    $npmExitCode = $LASTEXITCODE
    Pop-Location

    if ($npmExitCode -ne 0) {
        Write-Host "Error: frontend dependency installation failed." -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "Frontend dependencies already present." -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "Starting Backend (http://127.0.0.1:8000)..." -ForegroundColor Cyan
$backendScript = @"
Set-Location '$projectRoot'
& '$venvPython' app.py
"@
$backendJob = Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $backendScript -PassThru

Start-Sleep -Seconds 2

Write-Host "Starting Frontend (http://localhost:3000)..." -ForegroundColor Cyan
$frontendScript = @"
Set-Location '$frontendRoot'
`$env:REACT_APP_API_BASE_URL='http://127.0.0.1:8000'
npm start
"@
$frontendJob = Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $frontendScript -PassThru

Write-Host ""
Write-Host "=====================================================" -ForegroundColor Green
Write-Host "Medbay launch started" -ForegroundColor Green
Write-Host "Backend:  http://127.0.0.1:8000 (PID $($backendJob.Id))" -ForegroundColor Yellow
Write-Host "Frontend: http://localhost:3000 (PID $($frontendJob.Id))" -ForegroundColor Yellow
Write-Host "=====================================================" -ForegroundColor Green
Write-Host "You can close this window now." -ForegroundColor Gray
