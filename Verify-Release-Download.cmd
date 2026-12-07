@echo off
pushd "%~dp0"
set "strident_python=py -3"
where py >nul 2>nul || set "strident_python=python"
%strident_python% verify_release_download.py %*
set "strident_result=%ERRORLEVEL%"
popd
echo.
pause
exit /b %strident_result%
