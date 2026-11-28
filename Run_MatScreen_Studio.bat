@echo off
setlocal
cd /d "%~dp0"

if exist "dist\MatScreen Studio\MatScreen Studio.exe" (
    start "" "dist\MatScreen Studio\MatScreen Studio.exe"
    exit /b 0
)

if exist "%USERPROFILE%\mlip-env\Scripts\pythonw.exe" (
    start "" "%USERPROFILE%\mlip-env\Scripts\pythonw.exe" -X utf8 -m matscreen.app
    exit /b 0
)

echo MatScreen Studio could not find dist\MatScreen Studio\MatScreen Studio.exe or %USERPROFILE%\mlip-env.
echo Run setup_engine.ps1 first, or rebuild with build_exe.py.
pause
exit /b 1
