@echo off
title DeskTools
REM ============================================================
REM  Launch the D:\DeskTools package directly (onedir build)
REM  kills stale instance first, then starts exe.
REM  Pure ASCII on purpose (cmd parses bat as GBK).
REM ============================================================
set EXE=D:\DeskTools\DeskTools\DeskTools.exe
if not exist "%EXE%" goto :noexe

tasklist /FI "IMAGENAME eq DeskTools.exe" 2>nul | find /I "DeskTools.exe" >nul
if %errorlevel%==0 (
    echo closing old instance ...
    taskkill /IM DeskTools.exe /F >nul 2>&1
    ping -n 2 127.0.0.1 >nul 2>&1
)

echo starting DeskTools ...
start "" "%EXE%"
goto :eof

:noexe
echo NOT FOUND: %EXE%
echo run build.bat first to produce the package.
pause
