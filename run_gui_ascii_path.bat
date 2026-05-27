@echo off
setlocal

set "PROJECT_DIR=%~dp0"
set "PROJECT_DIR=%PROJECT_DIR:~0,-1%"
set "ALIAS_DRIVE=X:"

subst %ALIAS_DRIVE% /D >nul 2>nul
subst %ALIAS_DRIVE% "%PROJECT_DIR%"
if errorlevel 1 (
    echo Failed to create %ALIAS_DRIVE% alias for:
    echo %PROJECT_DIR%
    pause
    exit /b 1
)

%ALIAS_DRIVE%
cd /d %ALIAS_DRIVE%\
echo Launching GUI from ASCII path: %ALIAS_DRIVE%\
.\.venv\Scripts\python.exe gui_main.py

subst %ALIAS_DRIVE% /D >nul 2>nul
endlocal
