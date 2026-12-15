@echo off
setlocal
set "PYKMS_MENU=%~dp0PYkms-menu.ps1"
if not exist "%PYKMS_MENU%" (
    >&2 echo PYkms-menu.ps1 was not found next to this launcher.
    pause
    exit /b 1
)

set "PYKMS_SHELL=pwsh.exe"
where.exe pwsh.exe >nul 2>&1
if errorlevel 1 set "PYKMS_SHELL=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
"%PYKMS_SHELL%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%PYKMS_MENU%"
exit /b %errorlevel%
