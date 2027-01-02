$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\backend"

if (-not (Test-Path ".venv")) {
    Write-Host "Creating Python virtual environment..."
    python -m venv .venv
}

& ".\.venv\Scripts\Activate.ps1"

if (-not (Test-Path ".env")) {
    Write-Host "Creating backend\.env from .env.example..."
    Copy-Item "$PSScriptRoot\.env.example" ".env"
    Write-Host "WARNING: Edit backend\.env to configure SECRET_KEY, DATA_ENCRYPTION_KEY, and seed passwords."
}

Write-Host "Installing backend dependencies..."
pip install -r requirements.txt --quiet

Write-Host "Initializing database..."
python init_db.py

Write-Host "Starting TRACE-DF backend on http://127.0.0.1:5000 ..."
python run.py
