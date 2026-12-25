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

REM --- 1. Docker + Neo4j ----------------------------------------------------
echo [1/5] Checking Docker...
docker info >nul 2>&1
if errorlevel 1 (
    echo.
    echo  [ERROR] Docker Desktop is not running.
    echo          Please start Docker Desktop, wait for it to finish loading,
    echo          then run this script again.
    echo.
    pause
    exit /b 1
)
echo        Docker OK.

echo        Starting Neo4j container...
docker compose -f src/docker-compose.yml up -d >nul 2>&1
if errorlevel 1 (
    echo.
    echo  [ERROR] Failed to start Neo4j. Check Docker Desktop for details.
    echo          Logs: docker compose -f src/docker-compose.yml logs neo4j
    echo.
    pause
    exit /b 1
)
echo        Neo4j started (browser: http://localhost:7474)

REM --- 2. LM Studio reminder ------------------------------------------------
echo.
echo [2/5] LM Studio check
echo        Make sure LM Studio is running with BOTH models loaded:
echo.
echo          Story  ^>  l3-8b-stheno-v3.2-iq-imatrix
echo          Logic  ^>  mistralai/ministral-3-3b
echo.
echo        Server URL should be: http://192.168.1.107:1234
echo        (Edit .env to change - see .env.example for all options)
echo.
echo        Press any key when LM Studio is ready, or Ctrl+C to cancel.
pause >nul

REM --- 3. Build frontend ----------------------------------------------------
echo.
echo [3/5] Building frontend (picks up any code changes)...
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

REM --- 4. Memory Graph Library ---------------------------------------------
echo [4/5] Starting Memory Graph Library (port 8080)...
start "Memory Graph Library" /min cmd /c "cd /d E:\ai\memory-graph-library && call .venv\Scripts\activate.bat && uvicorn src.api:app --host 0.0.0.0 --port 8080 & pause"
echo        Started - dashboard: http://localhost:8080/dashboard
echo        (First launch will bootstrap Neo4j schema automatically)

REM --- 5. Cloudflare Tunnel (optional) --------------------------------------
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
    echo [5/5] Starting named Cloudflare Tunnel...
    if not defined CLOUDFLARED (
        echo        cloudflared.exe not found - local only.
        echo        Put cloudflared.exe in this folder or install it on PATH.
    ) else if not defined CLOUDFLARE_TUNNEL_NAME (
        echo        CLOUDFLARE_TUNNEL_NAME is not set - local only.
        echo        Setup:
        echo          "%CLOUDFLARED%" tunnel login
        echo          "%CLOUDFLARED%" tunnel create dnd-sandbox
        echo          "%CLOUDFLARED%" tunnel route dns dnd-sandbox your-hostname.example.com
    ) else if not defined CLOUDFLARE_TUNNEL_HOSTNAME (
        echo        CLOUDFLARE_TUNNEL_HOSTNAME is not set - local only.
        echo        Add your stable hostname to .env after routing DNS.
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
        echo        Tunnel:  %CLOUDFLARE_TUNNEL_NAME%
        echo        Public:  !CF_URL!
        echo        Service: %CLOUDFLARE_TUNNEL_SERVICE%
        echo        Config:  %CLOUDFLARE_TUNNEL_CONFIG%
        echo        Check: %CF_LOG%
    )
) else (
    echo [5/5] Cloudflare Tunnel disabled - local only.
    echo        Set CLOUDFLARE_TUNNEL_ENABLED=true in .env for your stable share URL.
)

echo.
echo  -----------------------------------------------------
echo   Local:   %DND_LOCAL_URL%
if defined CF_URL (
echo   Public:  !CF_URL!
)
echo   Dev tip: Ctrl+Shift+D in the UI opens LLM Router
echo  -----------------------------------------------------
echo.
echo  Starting server... browser will open automatically in ~8 seconds.
echo  Press Ctrl+C to shut everything down.
echo.

REM Open browser after a delay so the server has time to start.
start /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep 8; Start-Process '%DND_LOCAL_URL%'"

cd src
call "%~dp0.venv\Scripts\activate.bat" 2>nul
python -m uvicorn api.routes:app --host %DND_APP_HOST% --port %DND_APP_PORT%

pause
