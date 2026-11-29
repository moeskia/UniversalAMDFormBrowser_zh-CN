@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0Start-UMAF-Preview.ps1" -OemForms %*
if errorlevel 1 pause
