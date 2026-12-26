@echo off
cd /d "%~dp0"
taskkill /F /IM python.exe 2>nul
timeout /t 2 /nobreak >nul
python -m uvicorn main:app --host 127.0.0.1 --port 8000
