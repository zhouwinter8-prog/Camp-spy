@echo off
cd /d "%~dp0"
setlocal enabledelayedexpansion

where node >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js not found in PATH. Install Node.js first.
  pause
  exit /b 1
)

netstat -ano | findstr ":8790 " | findstr "LISTENING" >nul 2>nul
if errorlevel 1 (
  echo [1/3] starting companion backend on 8790 ...
  start "companion-backend-8790" /min cmd /c "node --env-file-if-exists=.env server.mjs"
  call :wait 8790
) else (
  echo [1/3] backend 8790 already running.
)

netstat -ano | findstr ":8765 " | findstr "LISTENING" >nul 2>nul
if errorlevel 1 (
  echo [2/3] starting roadshow pages on 8765 ...
  start "roadshow-pages-8765" /min cmd /c "node roadshow-serve.mjs"
  call :wait 8765
) else (
  echo [2/3] roadshow pages 8765 already running.
)

echo [3/3] opening deck: http://127.0.0.1:8765/roadshow-deck.html
start "" "http://127.0.0.1:8765/roadshow-deck.html"
exit /b 0

:wait
set /a tries=0
:waitloop
timeout /t 1 /nobreak >nul
netstat -ano | findstr ":%~1 " | findstr "LISTENING" >nul 2>nul
if not errorlevel 1 exit /b 0
set /a tries+=1
if !tries! lss 8 goto waitloop
echo [WARN] port %~1 not listening yet - check the child window for errors.
exit /b 0
