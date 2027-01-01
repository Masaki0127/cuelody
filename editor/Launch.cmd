@echo off
setlocal
for /f "tokens=2 delims=:, " %%v in ('findstr /r /c:"^  .version.:" "%~dp0package.json"') do set "version=%%~v"
set "exe=%~dp0dist\Cuelody %version%\Cuelody.exe"
if not exist "%exe%" (
  echo Missing "%exe%". Build it with npm.cmd run pack in the editor folder.
  exit /b 1
)
if "%~1"=="" (
  start "" "%exe%"
) else (
  start "" "%exe%" "%~f1"
)
