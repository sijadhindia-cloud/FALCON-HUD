@echo off
title FALCON-HUD Setup and Launcher
echo ========================================================
echo          FALCON-HUD AUTOMATIC VISOR INSTALLER
echo ========================================================
echo.
echo Installing backend Python dependencies from requirements.txt...
echo.
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [WARNING] Dependency installation returned an error code.
    echo Please make sure you have Python 3.8+ installed and added to PATH.
    echo.
    pause
)
echo.
echo ========================================================
echo          DEPENDENCY VERIFICATION METADATA COMPLETE
echo ========================================================
echo.
echo Launching server...
python run.py
pause
