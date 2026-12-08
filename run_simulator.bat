@echo off
rem Start Laser Dashboard 3.0 with a simulated CNC, load cell and microscope (no hardware needed).
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Not installed yet: run install_windows.bat first.
    pause
    exit /b 1
)
.venv\Scripts\python.exe -m laser_dashboard --sim %*
if errorlevel 1 pause
