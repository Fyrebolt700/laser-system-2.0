@echo off
rem Laser Dashboard 3.0 - one-time install on the Windows treatment laptop.
rem Needs Python 3.13 (python.org installer, "Add python.exe to PATH" ticked).
rem Run from this folder (double-click). Creates .venv here and checks the install.

cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py -3
if "%PY%"=="" where python >nul 2>nul && set PY=python
if "%PY%"=="" (
    echo Python was not found. Install Python 3.13 from python.org and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

echo Creating the virtual environment with %PY% ...
rem --clear: a .venv copied from another computer does not work there, so it is always rebuilt
%PY% -m venv --clear .venv || goto :fail
.venv\Scripts\python.exe -m pip install --upgrade pip || goto :fail

echo Installing the tested package versions (requirements-lock.txt) ...
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if errorlevel 1 (
    echo The exact versions could not be installed on this Python; installing compatible versions instead.
    .venv\Scripts\python.exe -m pip install -e ".[dev]" || goto :fail
) else (
    .venv\Scripts\python.exe -m pip install -e . --no-deps || goto :fail
)

echo Checking the install ...
.venv\Scripts\python.exe -m pytest -q -m "not slow" || goto :fail
set QT_QPA_PLATFORM=offscreen
.venv\Scripts\python.exe -m laser_dashboard --sim --smoke-test || goto :fail
set QT_QPA_PLATFORM=

if not exist settings.json copy settings.example.json settings.json >nul

echo.
echo Installed.
echo Next: open settings.json in Notepad and set the COM ports and camera names. Then start
echo run_dashboard.bat and choose the stone image folders with "Stone folders..." on the Stone tab.
pause
exit /b 0

:fail
echo.
echo INSTALL FAILED. See the messages above.
pause
exit /b 1
