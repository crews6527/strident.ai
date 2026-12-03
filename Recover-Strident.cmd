@echo off
setlocal
if not exist "%~dp0Recover-Strident.ps1" (
  echo Recover-Strident.ps1 is missing next to this file.
  echo If you opened this command from inside the downloaded ZIP, Windows extracted only it.
  echo Extract the whole ZIP to a folder, then run Install-Strident.cmd from there.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Recover-Strident.ps1"
set "STRIDENT_EXIT=%ERRORLEVEL%"
pause
exit /b %STRIDENT_EXIT%
