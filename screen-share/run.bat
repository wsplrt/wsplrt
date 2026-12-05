@echo off
REM Быстрый старт: run.bat [--no-tunnel] [--port 8787] ...
cd /d "%~dp0"
where node >nul 2>nul || (echo ❌ Нужен Node.js ^>= 18: https://nodejs.org & pause & exit /b 1)
node server.js %*
pause
