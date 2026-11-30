@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/3] 检查后端 8790 ...
curl -s -o nul -w "backend 8790: %%{http_code}\n" --max-time 3 http://127.0.0.1:8790/api/capabilities 2>nul
echo [2/3] 检查通话桥接 3016 ...
netstat -ano | findstr ":3016 " | findstr "LISTENING" >nul 2>nul
if errorlevel 1 (
  pushd "%~dp0.."
  start "companion-call-bridge" /min cmd /c "node --env-file-if-exists=.env pipecat-ws-bridge.mjs"
  popd
  timeout /t 3 /nobreak >nul
  netstat -ano | findstr ":3016 " | findstr "LISTENING" >nul 2>nul
  if errorlevel 1 (echo    bridge 3016 未启动，将使用直连 8790 的备用通道) else (echo    bridge 3016 已启动)
) else (
  echo    bridge 3016 已在运行
)
echo [3/3] 启动 Expo Web (端口 3015) ...
set EXPO_OFFLINE=1
set BROWSER=none
node node_modules\expo\bin\cli start --web --port 3015
pause
