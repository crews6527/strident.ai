@echo off
if not exist "%~dp0Install-Strident.ps1" (
  echo Install-Strident.ps1 is missing next to this file.
  echo If you opened this command from inside the downloaded ZIP, Windows extracted only it.
  echo Extract the whole ZIP to a folder, then run Install-Strident.cmd from there.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-Strident.ps1"
if errorlevel 1 echo Installation stopped. Review the error above.
pause
