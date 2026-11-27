@echo off
rem ============================================================
rem  One-click flash for HID firmware (Pro Micro / ATmega32U4)   2026-11-21
rem  What it does: find board port -> compile -> upload -> ask board to report its version.
rem  All logic lives in flash_firmware.py (same folder). This file only finds Python and calls it.
rem  After any edit to hid_firmware.ino, re-flash = double-click this. No commands to remember.
rem  RULE: keep this file PURE ASCII. cmd parses .bat with the console codepage, so Chinese bytes
rem         here break command lines (verified the hard way on 2026-11-21). Chinese text is printed
rem         by flash_firmware.py instead, with UTF-8 forced below.
rem ============================================================
setlocal EnableExtensions
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

set "SCRIPT=%~dp0flash_firmware.py"
if not exist "%SCRIPT%" (
  echo [ERROR] flash_firmware.py not found:
  echo         "%SCRIPT%"
  echo         The repo may have moved to another drive or been renamed.
  goto :fail
)

set "PY="
for %%P in ("G:\conda\envs\yolo26\python.exe" "G:\conda\envs\yolo26\python.exe" "C:\conda\envs\yolo26\python.exe") do if not defined PY if exist %%P set "PY=%%~P"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [ERROR] No usable Python found. Check that the yolo26 env still exists.
  goto :fail
)

echo [env] python = %PY%
"%PY%" "%SCRIPT%"
set "RC=%ERRORLEVEL%"
echo -------------------------------------------------------------
if "%RC%"=="0" (
  echo [done] OK only if the lines above said the watchdog firmware is live on the board.
  goto :end
)
echo [failed] exit code %RC%  -- two usual causes:
echo    1^) the running bot still holds the COM port: close it, then double-click again;
echo    2^) board not in download mode: tap the RST button twice, then double-click again.

:fail
echo.
pause
exit /b 1
:end
echo.
pause
exit /b 0