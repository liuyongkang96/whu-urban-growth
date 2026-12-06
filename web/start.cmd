@echo off
cd /d "%~dp0"
if not exist "node_modules\vite\bin\vite.js" (
    call npm ci
    if errorlevel 1 goto failed
)
if not exist "dist\index.html" (
    call npm run build
    if errorlevel 1 goto failed
)
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto preview
)
if not exist ".venv\installed.txt" (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto preview
    echo ready > ".venv\installed.txt"
)
echo Full workbench starting. Open http://127.0.0.1:5186/ after the server is ready.
".venv\Scripts\python.exe" server.py
goto failed

:preview
where uv >nul 2>nul
if not errorlevel 1 (
    echo Starting lightweight Python server with Baidu place search.
    echo Open http://127.0.0.1:5186/ after the server is ready.
    uv run --no-project --isolated --no-cache --python 3.14 server.py
    goto failed
)
echo Python backend is unavailable. Starting map preview only.
echo Open http://127.0.0.1:5186/ after Vite reports Ready.
echo ZIP region forecasting requires the Python backend.
call npm run dev -- --host 127.0.0.1 --port 5186 --strictPort

:failed
pause
