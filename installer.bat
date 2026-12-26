@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 goto fail

echo ==============================================
echo LocalForge Windows Installer
echo ==============================================

set "PY_LAUNCHER=py -3"
%PY_LAUNCHER% --version >nul 2>&1
if not errorlevel 1 goto python_ready
set "PY_LAUNCHER=python"
%PY_LAUNCHER% --version >nul 2>&1
if not errorlevel 1 goto python_ready

echo ERROR: Python 3 was not found. Install Python 3 and add it to PATH.
goto fail

:python_ready
if exist "venv\Scripts\python.exe" goto install_python_packages

echo Creating the project virtual environment...
%PY_LAUNCHER% -m venv venv
if errorlevel 1 goto fail

:install_python_packages
echo Installing backend and development dependencies...
"venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto fail
"venv\Scripts\python.exe" -m pip install -r requirements.txt -r requirements-dev.txt
if errorlevel 1 goto fail

"venv\Scripts\python.exe" -c "import fastapi, multipart, pydantic, uvicorn; print('Python runtime dependencies: OK')"
if errorlevel 1 goto fail

where node >nul 2>&1
if errorlevel 1 goto node_missing
where npm >nul 2>&1
if errorlevel 1 goto npm_missing

echo Installing frontend dependencies...
pushd frontend
if errorlevel 1 goto fail
if exist package-lock.json goto npm_ci
call npm.cmd install
if errorlevel 1 goto npm_failed
goto npm_done

:npm_ci
call npm.cmd ci
if errorlevel 1 goto npm_failed

:npm_done
popd

echo Checking sandbox toolchains...
"venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, 'backend'); from sandbox.policies import detect_toolchains; t=detect_toolchains(); print('Python:', t['python']['binaries']['python']); print('Node.js:', t['javascript']['binaries']['node'])"
if errorlevel 1 goto fail

echo ==============================================
echo Installation completed successfully.
echo Start LocalForge with start.bat
 echo ==============================================
exit /b 0

:npm_failed
popd
goto fail

:node_missing
echo ERROR: Node.js was not found. Install Node.js 20 or newer and add it to PATH.
goto fail

:npm_missing
echo ERROR: npm was not found. Reinstall Node.js with npm enabled.
goto fail

:fail
echo ==============================================
echo Installation failed. Review the error above.
echo ==============================================
exit /b 1
