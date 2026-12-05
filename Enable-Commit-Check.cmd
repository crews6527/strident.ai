@echo off
rem Point this clone at .githooks\pre-commit, so a commit that changes a hashed file
rem without regenerating and re-signing SHA256SUMS.txt is refused here instead of
rem failing CI after the push. Undo with: git config --local --unset core.hooksPath
pushd "%~dp0"
git config --local core.hooksPath .githooks
if errorlevel 1 (
  echo Could not set core.hooksPath in this checkout.
  pause
  popd
  exit /b 1
)
echo Installed: git now runs .githooks\pre-commit before each commit in this clone.
echo A commit whose staged files do not match SHA256SUMS.txt or its signature is refused.
echo Fix it with Verify-Manifest.cmd --write, Sign-Release.ps1, then Sign-Release.ps1 -Verify.
echo Undo with: git config --local --unset core.hooksPath
pause
popd
exit /b 0
