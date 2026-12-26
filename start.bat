@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 goto fail

if not exist "venv\Scripts\python.exe" (
    echo ERROR: Virtual environment not found. Run installer.bat first.
    exit /b 1
)
if not exist "frontend\node_modules\react-scripts\bin\react-scripts.js" (
    echo ERROR: Frontend packages not found. Run installer.bat first.
    exit /b 1
)
where npm >nul 2>&1
if errorlevel 1 (
    echo ERROR: npm was not found. Run installer.bat and check the Node.js installation.
    exit /b 1
)

echo ============================================================
echo LocalForge - Starting application
echo ============================================================
echo Starting backend and frontend in separate console windows...

REM Use the project venv and a separate console so the server survives this batch.
start "LocalForge Backend" "%~dp0venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

REM Run npm from frontend; keep its console open to show startup/runtime errors.
pushd "%~dp0frontend"
start "LocalForge Frontend" cmd.exe /k "npm.cmd start -- --port 3000"
popd

echo Backend : http://127.0.0.1:8000
echo Frontend: http://localhost:3000
echo Close each server console window to stop that service.
exit /b 0

:fail
echo ERROR: Could not change to the LocalForge project folder.
exit /b 1
