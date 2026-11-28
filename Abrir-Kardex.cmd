@echo off
rem GANVEXA KARDEX V10 - abre Kardex (inicia solo lo que falta) y el navegador. Ver INSTALACION_WINDOWS.md
setlocal
chcp 65001 >nul
title GANVEXA KARDEX V10
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
  echo Kardex no esta instalado en esta carpeta. Ejecute primero Instalar-Kardex.cmd
  pause
  exit /b 1
)
"backend\.venv\Scripts\python.exe" "instalacion\windows\kardex_windows.py" abrir %*
if errorlevel 1 (
  echo.
  echo No se pudo abrir Kardex. Lea el mensaje de arriba.
  pause
  exit /b 1
)
echo.
echo Puede cerrar esta ventana: Kardex sigue funcionando hasta que use Detener-Kardex.cmd
timeout /t 8 >nul
exit /b 0
