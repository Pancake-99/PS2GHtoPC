@echo off
echo ========================================
echo   Building PS2GHtoPC
echo ========================================
echo.

REM Check for virtual environment
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

REM Install dependencies
echo Installing dependencies...
pip install -r requirements.txt
pip install pyinstaller

echo.
echo Building executable...
pyinstaller --onefile --noconsole --name PS2GHtoPC ^
    --icon=assets\icon.ico ^
    --add-data "assets;assets" ^
    --hidden-import=pynput.keyboard._win32 ^
    --hidden-import=pynput.mouse._win32 ^
    main.py

echo.
echo ========================================
echo   Build complete!
echo   Output: dist\PS2GHtoPC.exe
echo ========================================
pause
