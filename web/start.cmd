@echo off
cd /d "%~dp0"
if not exist "node_modules\vite\bin\vite.js" (
    call npm ci
    if errorlevel 1 goto failed
)
call npm run build
if errorlevel 1 goto failed
if exist ".venv\Scripts\python.exe" (
    echo Starting Python web service at http://127.0.0.1:5186/
    ".venv\Scripts\python.exe" server.py
    goto failed
)
where uv >nul 2>nul
if not errorlevel 1 (
    echo Starting Python web service at http://127.0.0.1:5186/
    uv run --no-project --isolated --no-cache --python 3.14 server.py
    goto failed
)
echo ERROR: Python backend is required. Install Python or uv, then run this script again.
echo The website will not start in static preview mode because its API features need the backend.

:failed
pause
