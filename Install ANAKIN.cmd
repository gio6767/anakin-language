@echo off
if not exist "%~dp0install.py" (
  echo Right-click the zip, choose "Extract All", then run this again.
  pause
  exit /b 1
)
python "%~dp0install.py"
pause
