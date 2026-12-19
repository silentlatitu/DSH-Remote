@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-DSH-Remote.ps1" %*
pause
