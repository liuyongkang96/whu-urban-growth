@echo off
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
    echo ERROR: uv is required for the full prediction environment.
    goto failed
)
if not exist "node_modules\vite\bin\vite.js" (
    call npm ci
    if errorlevel 1 goto failed
)
call npm run build
if errorlevel 1 goto failed
echo Installing Python 3.12 and the prediction dependencies if needed.
echo Starting full web service at http://127.0.0.1:5186/
uv run --no-project --isolated --python 3.12 --with-requirements requirements.txt server.py

:failed
pause
