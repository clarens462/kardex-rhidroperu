@echo off
rem GANVEXA KARDEX V10 - detiene SOLO los procesos de esta instalacion (web, API y su PostgreSQL). Los datos se conservan.
setlocal
chcp 65001 >nul
title GANVEXA KARDEX V10 - Detener
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
  echo Kardex no esta instalado en esta carpeta.
  pause
  exit /b 1
)
"backend\.venv\Scripts\python.exe" "instalacion\windows\kardex_windows.py" detener
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
