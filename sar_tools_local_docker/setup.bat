@echo off
setlocal

echo === SAR Tools + CalTopo Setup ===
echo.

net session >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Run this script as Administrator.
    pause
    exit /b 1
)

:: ── Create SAR Tools data folders ──────────────────────────────
echo Creating SAR Tools data folders...
mkdir "%USERPROFILE%\sar-tools\data\incidents" 2>nul
mkdir "%USERPROFILE%\sar-tools\html_backups" 2>nul

:: ── Copy config template if first install ──────────────────────
if not exist "%USERPROFILE%\sar-tools\config.json" (
    copy "%~dp0config_template.json" "%USERPROFILE%\sar-tools\config.json" >nul
    echo Created config.json from template.
)

:: ── Chrome: allow HTTP downloads from SAR Tools ────────────────
echo Setting Chrome download policy...
reg add "HKLM\SOFTWARE\Policies\Google\Chrome\InsecureContentAllowedForUrls" /v "1" /t REG_SZ /d "http://*:5000" /f >nul

:: ── Edge: allow HTTP downloads from SAR Tools ──────────────────
echo Setting Edge download policy...
reg add "HKLM\SOFTWARE\Policies\Microsoft\Edge\InsecureContentAllowedForUrls" /v "1" /t REG_SZ /d "http://*:5000" /f >nul

:: ── Task Scheduler: USB backup ─────────────────────────────────
:: Runs "whether user is logged on or not" (S4U, no stored password) so no console
:: window ever appears on the desktop. No 72h time limit: usb-backup.ps1 loops forever.
:: Stops any old instance first, re-registers, and starts it now (no sign-out needed).
echo Creating USB backup task...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t='SAR Tools USB Backup'; $u='%USERDOMAIN%\%USERNAME%'; $ps1='%~dp0usb-backup.ps1'; Stop-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue; $a=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"' + $ps1 + '\"'); $tr=New-ScheduledTaskTrigger -AtLogOn -User $u; $p=New-ScheduledTaskPrincipal -UserId $u -LogonType S4U -RunLevel Limited; $s=New-ScheduledTaskSettingsSet -ExecutionTimeLimit 0 -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew; Register-ScheduledTask -TaskName $t -Action $a -Trigger $tr -Principal $p -Settings $s -Force | Out-Null; Start-ScheduledTask -TaskName $t"
if %errorlevel% neq 0 echo WARNING: could not create the USB backup task.

echo.
echo === Setup Complete ===
echo.
echo Next steps:
echo   1. Edit %USERPROFILE%\sar-tools\config.json with your credentials
echo   2. Run update_sar_tools.bat to build and start SAR Tools
echo   3. Make sure CalTopo Desktop is running on this PC (localhost:8080)
echo.
pause
