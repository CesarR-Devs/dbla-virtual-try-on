@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo No se encontro el entorno de la aplicacion ^(.venv^).
  echo Ejecuta primero Install-DBLA.cmd o contacta a soporte.
  pause
  exit /b 1
)
start "" "%~dp0.venv\Scripts\pythonw.exe" -m app.launcher
