@echo off
if not exist "%~dp0Install-Strident.ps1" (
  echo This is not a complete Strident folder: Install-Strident.ps1 is missing.
  echo Extract the whole ZIP to a folder, then run Install-Strident.cmd from there.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-Strident.ps1"
if errorlevel 1 echo Installation stopped. Review the error above.
pause
