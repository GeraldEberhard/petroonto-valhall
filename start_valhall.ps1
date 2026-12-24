$ErrorActionPreference = "Stop"

$ValhallRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== PetroOnto Valhall — Local Startup ===" -ForegroundColor Cyan

Write-Host "[1/4] Memastikan Docker Fuseki & Qdrant menyala..." -ForegroundColor Yellow
Push-Location $ValhallRoot
docker compose up -d
Pop-Location

Write-Host "[2/4] Memeriksa & melakukan auto-seed Fuseki/Qdrant jika masih kosong..." -ForegroundColor Yellow
Push-Location $ValhallRoot
python pipeline\seed_local.py
Pop-Location

Write-Host "[3/4] Menjalankan Backend FastAPI (http://127.0.0.1:8001)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$ValhallRoot\backend'; python -m uvicorn app.main:app --host 127.0.0.1 --port 8001"

Write-Host "[4/4] Menjalankan Frontend Vite (http://localhost:5173)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$ValhallRoot\frontend'; npm run dev"

Write-Host ""
Write-Host "Aplikasi siap dibuka di browser: http://localhost:5173" -ForegroundColor Green
Write-Host "UI Apache Jena Fuseki:           http://127.0.0.1:3030" -ForegroundColor DarkGray
Write-Host "UI Qdrant Dashboard:             http://127.0.0.1:6333/dashboard" -ForegroundColor DarkGray
