@echo off
title DeskTools
REM ============================================================
REM  Source-code test launcher 2026-10-24  [F4 snapshot test]
REM  keep this file PURE ASCII (B20 lesson: cmd parses bat as GBK,
REM  UTF-8 Chinese comments shift parse offset and break the script)
REM  - runs source with yolo26 (Python 3.9.25), no elevation needed
REM  - kills stale python instance first (single-instance lock)
REM  - ONLY for local F4-snapshot / locate-chain testing.
REM    anti-ban field tests must use the packaged build instead!
REM ============================================================
tasklist /FI "IMAGENAME eq python.exe" 2>/dev/null | find /I "python.exe" >nul
if %errorlevel%==0 (
    echo [+] old instance found, closing first ...
    taskkill /IM python.exe /F >/dev/null 2>&1
    ping -n 2 127.0.0.1 >/dev/null 2>&1
)
echo [+] starting DeskTools source build (yolo26) ...
start "" "G:\conda\envs\yolo26\python.exe" -X utf8 dt_main.py
echo.
echo [OK] started. open the game, wait for gate to open,
echo      then press F4 to take a debug snapshot.
echo      snapshot saved to data\debug_snapshot\  (window: DT_Snap)
pause
