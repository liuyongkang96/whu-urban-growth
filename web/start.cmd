@echo off
cd /d "%~dp0"
if not exist "dist\index.html" (
    call npm ci
    if errorlevel 1 goto failed
    call npm run build
    if errorlevel 1 goto failed
)
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto failed
)
if not exist ".venv\installed.txt" (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
    echo ready > ".venv\installed.txt"
)
start "" http://127.0.0.1:5186/
".venv\Scripts\python.exe" server.py
:failed
pause

