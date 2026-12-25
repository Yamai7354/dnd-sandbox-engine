@echo off
title D^&D Sandbox Engine
cd /d "%~dp0"
setlocal enabledelayedexpansion

REM Load simple KEY=VALUE settings from .env, if present.
if exist "%~dp0.env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%~dp0.env") do (
        if not "%%A"=="" set "%%A=%%B"
    )
)

if not defined DND_APP_HOST set "DND_APP_HOST=0.0.0.0"
if not defined DND_APP_PORT set "DND_APP_PORT=8000"
if not defined DND_LOCAL_URL set "DND_LOCAL_URL=http://127.0.0.1:%DND_APP_PORT%"

echo.
echo  ================================================
echo   D^&D Sandbox Engine - Starting up
echo  ================================================
echo.

REM --- 1. Build frontend ----------------------------------------------------
echo [1/3] Building frontend (picks up any code changes)...
cd client
if not exist "node_modules" (
    echo        Installing packages first...
    call npm install --silent
)
call npm run build
if errorlevel 1 (
    echo.
    echo  [ERROR] Frontend build failed! Check client/ for syntax errors.
    echo.
    pause
    exit /b 1
)
cd ..
echo        Done.

REM --- 2. Cloudflare Tunnel (optional) --------------------------------------
set "CF_LOG=%TEMP%\dnd_cloudflared.log"
set "CF_URL="
if not defined CLOUDFLARE_TUNNEL_ENABLED set "CLOUDFLARE_TUNNEL_ENABLED=false"
if not defined CLOUDFLARE_TUNNEL_SERVICE set "CLOUDFLARE_TUNNEL_SERVICE=http://127.0.0.1:%DND_APP_PORT%"
if not defined CLOUDFLARE_TUNNEL_CONFIG set "CLOUDFLARE_TUNNEL_CONFIG=%~dp0.cloudflared\dnd-tunnel.yml"
set "CLOUDFLARED="
if exist "%~dp0cloudflared.exe" (
    set "CLOUDFLARED=%~dp0cloudflared.exe"
) else (
    where cloudflared >nul 2>&1
    if !ERRORLEVEL! == 0 set "CLOUDFLARED=cloudflared"
)

if /i "%CLOUDFLARE_TUNNEL_ENABLED%"=="true" (
    echo [2/3] Starting named Cloudflare Tunnel...
    if not defined CLOUDFLARED (
        echo        cloudflared.exe not found - local only.
    ) else if not defined CLOUDFLARE_TUNNEL_NAME (
        echo        CLOUDFLARE_TUNNEL_NAME is not set - local only.
    ) else if not defined CLOUDFLARE_TUNNEL_HOSTNAME (
        echo        CLOUDFLARE_TUNNEL_HOSTNAME is not set - local only.
    ) else (
        set "CF_URL=https://%CLOUDFLARE_TUNNEL_HOSTNAME%"
        set "CF_TUNNEL_CONFIG_TUNNEL=%CLOUDFLARE_TUNNEL_NAME%"
        if defined CLOUDFLARE_TUNNEL_ID set "CF_TUNNEL_CONFIG_TUNNEL=%CLOUDFLARE_TUNNEL_ID%"
        for %%I in ("%CLOUDFLARE_TUNNEL_CONFIG%") do if not exist "%%~dpI" mkdir "%%~dpI" >nul 2>&1
        > "%CLOUDFLARE_TUNNEL_CONFIG%" echo tunnel: !CF_TUNNEL_CONFIG_TUNNEL!
        if defined CLOUDFLARE_TUNNEL_CREDENTIALS >> "%CLOUDFLARE_TUNNEL_CONFIG%" echo credentials-file: "%CLOUDFLARE_TUNNEL_CREDENTIALS%"
        >> "%CLOUDFLARE_TUNNEL_CONFIG%" echo ingress:
        >> "%CLOUDFLARE_TUNNEL_CONFIG%" echo   - hostname: %CLOUDFLARE_TUNNEL_HOSTNAME%
        >> "%CLOUDFLARE_TUNNEL_CONFIG%" echo     service: %CLOUDFLARE_TUNNEL_SERVICE%
        >> "%CLOUDFLARE_TUNNEL_CONFIG%" echo   - service: http_status:404
        if exist "%CF_LOG%" del "%CF_LOG%"
        start "Cloudflare Tunnel" /min cmd /c ""%CLOUDFLARED%" tunnel --config "%CLOUDFLARE_TUNNEL_CONFIG%" run "%CLOUDFLARE_TUNNEL_NAME%" > "%CF_LOG%" 2>&1"
        echo        Public:  !CF_URL!
    )
) else (
    echo [2/3] Cloudflare Tunnel disabled - local only.
)

REM --- 3. Launch FastAPI server ---------------------------------------------
echo.
echo [3/3] Starting server...
echo  -----------------------------------------------------
echo   Local:    %DND_LOCAL_URL%
if defined CF_URL (
echo   Public:   !CF_URL!
)
echo   Stack:    OpenRouter/Cloud + KGK/NetworkX + SQLite
echo   Shared:   Decision :8090 ^| Embed :8801 ^| Rerank :8804
echo   Dev tip:  Ctrl+Shift+D in the UI opens Dev Panel
echo  -----------------------------------------------------
echo.

start /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep 5; Start-Process '%DND_LOCAL_URL%'"

cd src
call "%~dp0.venv\Scripts\activate.bat" 2>nul
python -m uvicorn api.routes:app --host %DND_APP_HOST% --port %DND_APP_PORT%

pause
