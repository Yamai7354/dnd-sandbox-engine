@echo off
title D&D Sandbox Engine
cd /d "%~dp0"

echo.
echo  ================================================
echo   D^&D Sandbox Engine — Starting up
echo  ================================================
echo.

REM --- Build frontend if dist is missing or explicitly requested ---
if not exist "client\dist" (
    echo [1/3] Building frontend for the first time...
    cd client
    call npm install --silent
    call npm run build
    cd ..
    echo       Done.
) else (
    echo [1/3] Frontend already built. Run "npm run build" in client\ to rebuild.
)

REM --- Start Cloudflare Tunnel in background (if cloudflared is installed) ---
where cloudflared >nul 2>&1
if %ERRORLEVEL% == 0 (
    echo [2/3] Starting Cloudflare Tunnel...
    start "Cloudflare Tunnel" /min cloudflared tunnel --url http://127.0.0.1:8000
    echo       Tunnel starting — check the minimized window for your public URL.
) else (
    echo [2/3] cloudflared not found — skipping tunnel.
    echo       Install from: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
)

REM --- Start FastAPI backend ---
echo [3/3] Starting backend server...
echo.
echo  Backend:  http://127.0.0.1:8000
echo  Local UI: http://127.0.0.1:8000
echo.
echo  Press Ctrl+C to stop.
echo.

cd src
call ..\\.venv\Scripts\activate.bat 2>nul || call ..\.venv\Scripts\activate 2>nul
python -m uvicorn api.routes:app --host 0.0.0.0 --port 8000 --reload

pause
