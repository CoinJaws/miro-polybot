@echo off
title MiroFish Trading Agent
cd /d "%~dp0"

echo ============================================
echo   MiroFish x Claude x Polymarket Agent
echo   Dashboard: http://localhost:8080
echo   Press Ctrl+C to stop
echo ============================================
echo.

:loop
echo [%date% %time%] Starting agent...
set PYTHONUNBUFFERED=1
set PYTHONIOENCODING=utf-8
python main.py 2>> data\error.log
echo.
echo [%date% %time%] Agent stopped (exit code: %errorlevel%). Restarting in 10 seconds...
timeout /t 10 /nobreak >nul
goto loop
