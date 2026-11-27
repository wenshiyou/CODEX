@echo off
title DeskTools
cd /d "%~dp0"
REM ============================================================
REM  DeskTools launcher  2026-10-23  [normal privilege, NO elevation]
REM  Why no RunAs here: B6 proved LL hooks (WH_KEYBOARD_LL/WH_MOUSE_LL, hMod=NULL, in-process
REM    callback) and keybd_event all work at Medium IL - see .trash/_b6_noadmin_result.json
REM    (handles 0x8c0e67 / 0x91e0ec1, 2 key events received). A resident elevated process is
REM    itself a strong signal (OpenProcessToken/GetTokenInformation), so we do NOT elevate.
REM  Naming is unified: exe/folder/window title/class prefix = DeskTools / DT, no QQ prefix,
REM    and this path contains no game identity at all.
REM  This script kills a stale instance first: the app has a single-instance lock, so an old
REM    process left running makes a freshly built one exit silently (looks like "double click
REM    does nothing" and, worse, you keep testing OLD code).
REM ============================================================

if not exist "%~dp0DeskTools\DeskTools.exe" goto :noexe

tasklist /FI "IMAGENAME eq DeskTools.exe" 2>nul | find /I "DeskTools.exe" >nul
if %errorlevel%==0 (
    echo stale instance found, closing it first...
    taskkill /IM DeskTools.exe /F >nul 2>&1
    ping -n 2 127.0.0.1 >nul 2>&1
)

echo starting DeskTools (normal privilege)...
start "" "%~dp0DeskTools\DeskTools.exe"
goto :eof

:noexe
echo NOT FOUND: DeskTools\DeskTools.exe - keep this .bat next to the DeskTools folder.
pause
