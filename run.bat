@echo off
setlocal

REM Medbay quick launcher for Windows.
REM Delegates to start-medbay.ps1 so the project can run from any clone path.

set "SCRIPT_DIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%start-medbay.ps1"

if errorlevel 1 (
    echo.
    echo Medbay launcher exited with an error.
    pause
    exit /b 1
)

endlocal
