@echo off
chcp 65001 >nul
title GEMA - Asistente Curricular RAG (SENA)
cd /d "%~dp0"

if exist "%~dp0python\python.exe" (
    set "PYTHON_EXE=%~dp0python\python.exe"
) else if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
) else (
    echo [ERROR] No se encontro Python embebido ^(python\python.exe^) ni entorno virtual ^(.venv^).
    echo Descargue el paquete GEMA-Portable-Windows.zip desde GitHub Releases o ejecute:
    echo   python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

echo Iniciando GEMA en su computador local...
"%PYTHON_EXE%" -m app.launcher
if errorlevel 1 (
    echo.
    echo [ERROR] GEMA se detuvo con un error. Revise el mensaje superior.
    pause
)
