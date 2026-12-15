@echo off
cd /d "%~dp0"
echo ============================================
echo  DSH Remote bridge
echo  LAN:  http://%COMPUTERNAME%:8770
for /f %%i in ('powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 ^| Where-Object {$_.InterfaceAlias -notlike '*Loopback*'} ^| Select-Object -First 1).IPAddress"') do echo  IP :  http://%%i:8770
echo  Token file: bridge-token.txt
echo ============================================
python bridge.py
pause
