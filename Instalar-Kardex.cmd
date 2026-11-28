@echo off
rem GANVEXA KARDEX V10 - instalacion en Windows. Si Kardex ya esta instalado aqui, no modifica sus datos.
rem Opcional: Instalar-Kardex.cmd --perfil DEMO   (datos ficticios, solo para demostraciones)
setlocal
chcp 65001 >nul
title GANVEXA KARDEX V10 - Instalacion
cd /d "%~dp0"
set "PYEXE="
if exist "backend\.venv\Scripts\python.exe" set "PYEXE=backend\.venv\Scripts\python.exe"
if not defined PYEXE (
  py -3.14 -c "import sys" >nul 2>&1 && set "PYEXE=py -3.14"
)
if not defined PYEXE (
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1 && set "PYEXE=py -3"
)
if not defined PYEXE (
  echo No se encontro Python 3.12 o superior.
  echo Instalelo con este comando y vuelva a ejecutar Instalar-Kardex.cmd:
  echo.
  echo     winget install Python.Python.3.14
  echo.
  pause
  exit /b 1
)
%PYEXE% "instalacion\windows\kardex_windows.py" instalar %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
