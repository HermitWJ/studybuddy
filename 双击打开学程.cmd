@echo off
setlocal
cd /d "%~dp0"
title StudyPath
set "preview_python=backend\.preview\venv\Scripts\python.exe"
if not exist "%preview_python%" (
    echo Preparing StudyPath...
    python -m venv backend\.preview\venv
    if errorlevel 1 goto failed
)
"%preview_python%" -c "import django, rest_framework, rest_framework_simplejwt, corsheaders, dotenv, bcrypt, jwt" 2>nul
if errorlevel 1 (
    "%preview_python%" -m pip install -r backend\requirements.txt
    if errorlevel 1 goto failed
)
if not exist "frontend\node_modules\vite\bin\vite.js" (
    call npm.cmd --prefix frontend ci --no-audit --no-fund
    if errorlevel 1 goto failed
)
"%preview_python%" backend\preview.py %*
if errorlevel 1 goto failed
exit /b 0

:failed
echo StudyPath could not start. Please check the message above.
pause
exit /b 1
