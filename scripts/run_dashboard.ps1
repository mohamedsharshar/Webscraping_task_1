<#
Simple helper to create venv, install requirements, run Redis (Docker), start uvicorn and start Celery.
This script opens new PowerShell windows for the server and worker.
#>

param()

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Definition
Push-Location $projectRoot

if (-not (Test-Path .venv)) {
    Write-Host "Creating virtualenv .venv..."
    python -m venv .venv
}

Write-Host "Activating virtualenv and installing requirements (may ask for permission)..."
. .\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt

# Start Redis using Docker (if docker exists)
try {
    docker --version | Out-Null
    Write-Host "Starting Redis container (if not running)..."
    $exists = docker ps -a --filter "name=redis" --format "{{.Names}}" | Select-String -Pattern "redis"
    if (-not $exists) {
        docker run -d --name redis -p 6379:6379 redis:7 | Out-Null
    } else {
        docker start redis | Out-Null
    }
} catch {
    Write-Host "Docker not available or failed to start Redis. Ensure Redis is running on 127.0.0.1:6379"
}

# Start Uvicorn in a new PowerShell window
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$projectRoot'; . .\.venv\Scripts\Activate.ps1; uvicorn dashboard.main:app --reload --host 127.0.0.1 --port 8000" -WindowStyle Normal

# Start Celery worker in a new PowerShell window
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$projectRoot'; . .\.venv\Scripts\Activate.ps1; celery -A tasks.celery_app.celery worker --loglevel=info" -WindowStyle Normal

Write-Host "Started Uvicorn and Celery (in new windows). Open http://127.0.0.1:8000 in your browser."

Pop-Location
