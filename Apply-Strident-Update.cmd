@echo off
pushd "%~dp0"
if not exist "%~dp0apply_update.py" (
  echo apply_update.py is missing next to this file.
  echo If you opened this command from inside the downloaded ZIP, Windows extracted only it.
  echo Extract the whole ZIP to a folder, then run Apply-Strident-Update.cmd from there.
  pause
  popd
  exit /b 1
)
py -3.12 apply_update.py
pause
popd
