@echo off
rem Start Laser Dashboard 3.0 with the real CNC, load cell and cameras.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Not installed yet: run install_windows.bat first.
    pause
    exit /b 1
)
.venv\Scripts\python.exe -m laser_dashboard %*
if errorlevel 1 pause
