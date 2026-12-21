Write-Host "Starting IPL Historical Auction Simulator..." -ForegroundColor Yellow

Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$PSScriptRoot\backend'; python -m uvicorn app.main:app --reload --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$PSScriptRoot\frontend'; npm run dev"

Write-Host "Backend API:  http://127.0.0.1:8000/api/health" -ForegroundColor Cyan
Write-Host "Frontend App: http://localhost:5173" -ForegroundColor Green
