@echo off
REM Do NOT load user-level site-packages: outside installs (e.g. easyocr pulling
REM opencv-python-headless 5.x / numpy 2.x into %APPDATA%\Python\Python39) would
REM shadow the conda env's opencv-python 4.13 (GUI) and break cv2.namedWindow.
REM NOTE: keep this file PURE ASCII. cmd parses .bat in the ANSI codepage (GBK on
REM Chinese Windows); UTF-8 Chinese in comments desyncs the parser and makes it
REM execute fragments of REM lines as commands (broken console seen 2026-10-24).
set PYTHONNOUSERSITE=1
title DT Launcher
cd /d "C:\Users\wenwen\Desktop\MXD\maple_bot_v2"
echo.
echo [1/3] Killing stale bot instance - only python with dt_main.py in command line, NOT all python...
REM 2026-10-23: old taskkill /F /IM python.exe killed every python on the machine
REM (including other worklines' tests). Now filtered by command line, same pattern as start_admin.bat.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$m='dt_main.py'; $p=Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like ('*'+$m+'*') }; if($p){ $p | ForEach-Object { Write-Host ('  kill stale PID=' + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } } else { Write-Host '  no stale instance' }"
echo [2/3] Checking python...
if not exist "G:\conda\envs\yolo26\python.exe" (
  echo ERROR: python.exe not found:
  echo   G:\conda\envs\yolo26\python.exe
  echo Please fix the path inside run_learn_test.bat
  pause
  exit /b 1
)
echo [3/3] Starting DT (conda yolo26)...
REM 2026-10-23: B6 removed the in-app self-elevation. This BAT does NOT elevate and will NOT show UAC.
REM Correction of an earlier wrong note: 'without elevation the low-level hook cannot install =
REM recording unusable' is FALSE, disproven by .trash/_b6_noadmin_result.json: under normal
REM integrity (Medium, IsUserAnAdmin=False) WH_KEYBOARD_LL / WH_MOUSE_LL both installed and
REM received events (handles 0x8c0e67/0x91e0ec1), keybd_event ok=True. Low-level hooks with
REM hMod=NULL only callback inside their own process, no injection, admin NOT required.
REM Recording does NOT need elevation - do not use the admin BAT for it. If a hook really
REM fails to install, see the B15 comment in af_record.py for the real causes.
echo.
"G:\conda\envs\yolo26\python.exe" dt_main.py
echo.
echo DT closed. If it exited at once, see debug.log / crash.log
pause
