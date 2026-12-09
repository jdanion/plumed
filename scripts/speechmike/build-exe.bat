@echo off
rem Builds plumed-speechmike.exe from bridge.py into the Windows Startup folder
rem (so it starts with the session) and launches it. Run bridge.py --setup first.
setlocal
rem pushd, not cd: it also works when the repository is on a network share.
pushd "%~dp0"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "BUILD=%TEMP%\plumed-speechmike-build"
python -m pip install --upgrade pyinstaller hidapi || exit /b 1
rem Stop the running copy, else its exe cannot be replaced.
taskkill /im plumed-speechmike.exe /f >nul 2>&1
python -m PyInstaller --onefile --noconsole --name plumed-speechmike --distpath "%STARTUP%" --workpath "%BUILD%" --specpath "%BUILD%" bridge.py || exit /b 1
start "" "%STARTUP%\plumed-speechmike.exe"
echo.
echo Installed: %STARTUP%\plumed-speechmike.exe (running now, and at each login)
popd
