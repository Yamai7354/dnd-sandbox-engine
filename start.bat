@echo off
title D^&D Sandbox Engine v2
cd /d "%~dp0"
setlocal enabledelayedexpansion

REM Load simple KEY=VALUE settings from .env, if present.
if exist "%~dp0.env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%~dp0.env") do (
        if not "%%A"=="" set "%%A=%%B"
    )
)

if not defined DND_APP_HOST set "DND_APP_HOST=0.0.0.0"
if not defined DND_APP_PORT set "DND_APP_PORT=8001"
if not defined DND_LOCAL_URL set "DND_LOCAL_URL=http://127.0.0.1:%DND_APP_PORT%"
if not defined DECISION_URL set "DECISION_URL=http://127.0.0.1:8090"
if not defined EMBED_URL set "EMBED_URL=http://127.0.0.1:8801/v1"
if not defined RERANK_URL set "RERANK_URL=http://127.0.0.1:8804/v1"
if not defined QDRANT_URL set "QDRANT_URL=http://127.0.0.1:6335"
if not defined DND_QDRANT_COLLECTION set "DND_QDRANT_COLLECTION=dnd_kgk_768"

echo.
echo  ================================================
echo   D^&D Sandbox Engine v2 - Starting up
echo  ================================================
echo.

REM --- 1. Build frontend ----------------------------------------------------
echo [1/4] Building frontend...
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
echo        Frontend OK.

REM --- 2. Check shared services (read-only; never starts/stops shared servers)
echo.
echo [2/4] Checking shared local services...
powershell -NoProfile -Command ^
  "$checks = @(" ^
    "@{Name='Decision (:8090)'; Url='%DECISION_URL%/health'}," ^
    "@{Name='Embed    (:8801)'; Url='%EMBED_URL%/models'}," ^
    "@{Name='Rerank   (:8804)'; Url='%RERANK_URL%/models'}," ^
    "@{Name='Qdrant   (:6335)'; Url='%QDRANT_URL%/collections'}" ^
  ");" ^
  "foreach ($c in $checks) {" ^
    "try { $r = Invoke-WebRequest -Uri $c.Url -TimeoutSec 2 -UseBasicParsing -ErrorAction Stop; Write-Host ('       [OK]      ' + $c.Name) }" ^
    "catch { Write-Host ('       [OFFLINE] ' + $c.Name + ' (will degrade gracefully)') }" ^
  "}"

REM --- 3. Cloudflare Tunnel (optional) --------------------------------------
echo.
set "CF_LOG=%TEMP%\dnd_cloudflared.log"
set "CF_URL="
if not defined CLOUDFLARE_TUNNEL_ENABLED set "CLOUDFLARE_TUNNEL_ENABLED=false"
if not defined CLOUDFLARE_TUNNEL_SERVICE set "CLOUDFLARE_TUNNEL_SERVICE=http://127.0.0.1:%DND_APP_PORT%"
if not defined CLOUDFLARE_TUNNEL_CONFIG set "CLOUDFLARE_TUNNEL_CONFIG=%~dp0.cloudflared\dnd-tunnel.yml"
if not defined TAILSCALE_SERVE_ENABLED set "TAILSCALE_SERVE_ENABLED=false"
if not defined TAILSCALE_SERVE_PORT set "TAILSCALE_SERVE_PORT=8444"
set "TS_URL="
set "CLOUDFLARED="
if exist "%~dp0cloudflared.exe" (
    set "CLOUDFLARED=%~dp0cloudflared.exe"
) else (
    where cloudflared >nul 2>&1
    if !ERRORLEVEL! == 0 set "CLOUDFLARED=cloudflared"
)

if /i "%CLOUDFLARE_TUNNEL_ENABLED%"=="true" (
    echo [3/4] Starting named Cloudflare Tunnel...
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
    echo [3/4] Cloudflare Tunnel disabled - local only.
)

if /i "%TAILSCALE_SERVE_ENABLED%"=="true" (
    set "TS_EXE="
    where tailscale >nul 2>&1
    if !ERRORLEVEL! == 0 (
        set "TS_EXE=tailscale"
    ) else if exist "C:\Program Files\Tailscale\tailscale.exe" (
        set "TS_EXE=C:\Program Files\Tailscale\tailscale.exe"
    )
    if not defined TS_EXE (
        echo [3b/4] Tailscale CLI not found - skipping tailnet HTTPS proxy.
    ) else (
        echo [3b/4] Enabling Tailscale Serve on HTTPS :%TAILSCALE_SERVE_PORT%...
        set "TS_DNS="
        for /f "usebackq delims=" %%H in (`powershell -NoProfile -Command "try { $s = (& '!TS_EXE!' status --json | ConvertFrom-Json).Self; if ($s.DNSName) { $s.DNSName.TrimEnd('.') } } catch {}"`) do set "TS_DNS=%%H"
        if not defined TS_DNS (
            echo        Tailscale not connected - skipping tailnet HTTPS proxy.
        ) else (
            "!TS_EXE!" serve --bg --yes --https=%TAILSCALE_SERVE_PORT% http://127.0.0.1:%DND_APP_PORT% >nul
            if errorlevel 1 (
                echo        [WARN] tailscale serve failed for port %TAILSCALE_SERVE_PORT%.
            ) else (
                if "%TAILSCALE_SERVE_PORT%"=="443" (
                    set "TS_URL=https://!TS_DNS!"
                ) else (
                    set "TS_URL=https://!TS_DNS!:%TAILSCALE_SERVE_PORT%"
                )
                echo        Tailnet: !TS_URL!
            )
        )
    )
)

REM --- 4. Launch FastAPI v2 server via uv -----------------------------------
echo.
echo [4/4] Starting D^&D v2 server...
echo  -----------------------------------------------------
echo   Local:       %DND_LOCAL_URL%
echo   Health:      %DND_LOCAL_URL%/api/health
if defined TS_URL (
echo   Tailscale:   !TS_URL!
)
if defined CF_URL (
echo   Public:      !CF_URL!
)
echo   LLM Profile: %LLM_PROFILE% (Voice: %VOICE_MODEL%)
echo   Stores:      SQLite + KGK/NetworkX + Qdrant (%DND_QDRANT_COLLECTION%)
echo   Shared:      Decision %DECISION_URL%
echo                Embed    %EMBED_URL%
echo                Rerank   %RERANK_URL%
echo  -----------------------------------------------------
echo.

set "UV_EXE=uv"
where uv >nul 2>&1
if errorlevel 1 (
    if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV_EXE=%USERPROFILE%\.local\bin\uv.exe"
)

REM --- Pre-flight port check: prevent silent exit on stale server -----------
set "PORT_PID="
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "$c = Get-NetTCPConnection -LocalPort %DND_APP_PORT% -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1; if ($c) { $c.OwningProcess }"`) do set "PORT_PID=%%P"
if defined PORT_PID (
    echo.
    echo  [WARN] Port %DND_APP_PORT% is already in use by PID !PORT_PID!.
    powershell -NoProfile -Command "Get-Process -Id !PORT_PID! -ErrorAction SilentlyContinue | Select-Object Id, ProcessName, StartTime | Format-Table -AutoSize"
    choice /C KRQ /N /M "  [K] Kill PID !PORT_PID! and restart, [R] Keep running and exit, [Q] Quit: "
    if !ERRORLEVEL! geq 2 (
        echo  Leaving PID !PORT_PID! running.
        exit /b 0
    )
    if !ERRORLEVEL! equ 1 (
        echo  Stopping PID !PORT_PID!...
        powershell -NoProfile -Command "Stop-Process -Id !PORT_PID! -Force -ErrorAction Stop"
        timeout /t 1 /nobreak >nul
    )
)

REM Launch browser from its own detached process (never use /b with -WindowStyle Hidden,
REM which hides start.bat's own shared console window and orphans uvicorn!)
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep 4; Start-Process '%DND_LOCAL_URL%'"

cd src
"%UV_EXE%" run --no-sync python -m uvicorn api.app:app --host %DND_APP_HOST% --port %DND_APP_PORT%
if errorlevel 1 (
    echo.
    echo  [ERROR] Server exited with an error code (!ERRORLEVEL!).
    echo.
)

pause
