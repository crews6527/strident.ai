@echo off
if not exist "%~dp0Create-Desktop-Shortcut.ps1" (
  echo This is not a complete Strident folder: Create-Desktop-Shortcut.ps1 is missing.
  echo Extract the whole ZIP to a folder, then run Create-Desktop-Shortcut.cmd from there.
  pause
  exit /b 1
)
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0Create-Desktop-Shortcut.ps1"
if errorlevel 1 echo Shortcut creation stopped. Review the message above.
pause
