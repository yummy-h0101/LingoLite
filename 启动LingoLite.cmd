@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Please follow README.md to create .venv and install requirements first.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m lingolite

