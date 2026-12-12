param(
  [switch]$Eval,
  [switch]$Test
)

$Root = Split-Path -Parent $PSScriptRoot
$ErrorActionPreference = "Stop"

if ($Test) {
  Write-Host "Running Task 1 tests..." -ForegroundColor Cyan
  Push-Location "$Root\task1-knowledge-brain"
  python -m pytest -p no:cacheprovider tests/test_knowledge_brain.py -v
  Pop-Location

  Write-Host "Running Task 2 TypeScript tests..." -ForegroundColor Cyan
  Push-Location "$Root\task2-inbox-agent"
  npx tsc --noEmit
  npm test
  Pop-Location

  Write-Host "Running Task 3 tests..." -ForegroundColor Cyan
  Push-Location "$Root\task3-meeting-to-scope"
  python -m pytest -p no:cacheprovider tests/test_meeting_scope.py -v
  Pop-Location

  Write-Host "Running Frontend TypeScript & Vite build check..." -ForegroundColor Cyan
  Push-Location "$Root\frontend"
  npm run build
  Pop-Location
  exit 0
}

if ($Eval) {
  Write-Host "Running Evaluation Suites (with live Task 1 Knowledge Brain)..." -ForegroundColor Cyan
  $kbProc = Start-Process python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8001" -WorkingDirectory "$Root\task1-knowledge-brain" -PassThru
  try {
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
      try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8001/health" -TimeoutSec 2
        if ($resp.status -eq "ok") { $ready = $true; break }
      } catch {
        Start-Sleep -Milliseconds 500
      }
    }
    if (-not $ready) { throw "Task 1 failed to start for evaluation run." }

    Push-Location "$Root\task1-knowledge-brain"
    python evaluation/run_eval.py
    Pop-Location

    Push-Location "$Root\task2-inbox-agent"
    npm run eval
    Pop-Location

    Push-Location "$Root\task3-meeting-to-scope"
    python evaluation/run_eval.py
    Pop-Location
  } finally {
    if ($kbProc -and -not $kbProc.HasExited) {
      Stop-Process -Id $kbProc.Id -Force
    }
  }
  exit 0
}

Write-Host "Starting AI Tech Consultant Platform (4 services)..." -ForegroundColor Green
$p1 = Start-Process python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8001" -WorkingDirectory "$Root\task1-knowledge-brain" -PassThru

# Wait briefly for Task 1 Knowledge Brain before starting dependent services
for ($i = 0; $i -lt 25; $i++) {
  try {
    $r = Invoke-RestMethod -Uri "http://127.0.0.1:8001/health" -TimeoutSec 1
    if ($r.status -eq "ok") { break }
  } catch {
    Start-Sleep -Milliseconds 400
  }
}

$p2 = Start-Process npm.cmd -ArgumentList "run", "start" -WorkingDirectory "$Root\task2-inbox-agent" -PassThru
$p3 = Start-Process python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8003" -WorkingDirectory "$Root\task3-meeting-to-scope" -PassThru
$p4 = Start-Process npm.cmd -ArgumentList "run", "dev" -WorkingDirectory "$Root\frontend" -PassThru

Write-Host "Services started:" -ForegroundColor Cyan
Write-Host "  Task 1 (Knowledge Brain): http://127.0.0.1:8001/docs"
Write-Host "  Task 2 (Inbox Agent TS) : http://127.0.0.1:8002/health"
Write-Host "  Task 3 (Meeting Scope)  : http://127.0.0.1:8003/docs"
Write-Host "  Frontend SaaS UI        : http://127.0.0.1:3000"
Write-Host "Press Ctrl+C to stop..."

try {
  Wait-Process -Id $p1.Id, $p2.Id, $p3.Id, $p4.Id
} finally {
  $p1, $p2, $p3, $p4 | ForEach-Object {
    if ($_ -and -not $_.HasExited) {
      cmd.exe /c "taskkill /T /F /PID $($_.Id) >nul 2>&1"
    }
  }
}
