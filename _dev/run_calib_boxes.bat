@echo off
REM keep this file PURE ASCII (no Chinese). GBK cmd mis-parses non-ASCII lines.
title MapleBot Box Calibrator (offline, safe)
set "PY=G:\conda\envs\yolo26\python.exe"
set "ROOT=C:\Users\wenwen\Desktop\MXD\maple_bot_v2"

if not exist "%PY%" (
    echo ERROR: python not found at %PY%
    pause
    exit /b 1
)
cd /d "%ROOT%"
if not exist "calib_boxes.py" (
    echo ERROR: calib_boxes.py missing in %ROOT%
    pause
    exit /b 1
)

echo.
echo MapleBot offline box calibrator
echo  - Reads a static game screenshot (data/calib_bg.png, or a file you pass, or latest F4 snapshot)
echo  - Drag boxes to correct positions; press [s] to save, [q] to quit
echo  - Game does NOT need to be running. No window over the game = safe.
echo  - If no calib_bg.png, it auto-loads the latest data/debug_snapshot/snap_*.png
echo.

"%PY%" calib_boxes.py
pause
