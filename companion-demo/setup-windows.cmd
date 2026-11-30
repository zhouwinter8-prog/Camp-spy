@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto usepython
py -3.12 scripts\setup-windows.py %*
goto done
:usepython
python scripts\setup-windows.py %*
:done
if errorlevel 1 echo Setup failed. Read the error above, fix it, then run setup again.
pause
