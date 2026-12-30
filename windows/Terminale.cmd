@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "runtime\python.exe" (
  echo Estrai lo ZIP completo prima di aprire questo file.
  pause
  exit /b 1
)
"runtime\python.exe" -I -B -X utf8 app\windows_start.py --text
set "result=%errorlevel%"
pause
exit /b %result%
