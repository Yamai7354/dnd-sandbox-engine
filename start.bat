@echo off
title D&D Sandbox Engine
cd /d "%~dp0"

echo.
echo  ================================================
echo   D^&D Sandbox Engine — Starting up
echo  ================================================
echo.

REM --- Build frontend if dist is missing ---
if not exist "client\dist" (
    echo [1/3] Building frontend for the first time...
    cd client
    call npm install --silent
    call npm run build
    cd ..
    echo       Done.
) else (
    echo [1/3] Frontend already built. ^(Delete client\dist to rebuild^)
)

REM --- Find cloudflared: check local folder first, then PATH ---
set CLOUDFLARED=
if exist "%~dp0cloudflared.exe" (
    set CLOUDFLARED=%~dp0cloudflared.exe
) else (
    where cloudflared >nul 2>&1
    if %ERRORLEVEL% == 0 set CLOUDFLARED=cloudflared
)

if defined CLOUDFLARED (
    echo [2/3] Starting Cloudflare Tunnel...
    start "Cloudflare Tunnel" /min cmd /c "%CLOUDFLARED% tunnel --url http://127.0.0.1:8000 & pause"
    echo       Started — your public URL will appear in the minimized window.
    echo       Open it from the taskbar to get the link for your friend.
) else (
    echo [2/3] cloudflared.exe not found — skipping tunnel. Local only.
)

REM --- Start backend ---
echo [3/3] Starting backend...
echo.
echo  Local:  http://127.0.0.1:8000
echo.
echo  Press Ctrl+C to shut everything down.
echo.

cd src
call "%~dp0.venv\Scripts\activate.bat" 2>nul
python -m uvicorn api.routes:app --host 0.0.0.0 --port 8000

pause
