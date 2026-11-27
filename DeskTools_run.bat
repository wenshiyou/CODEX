@echo off
title DeskTools launcher
REM ============================================================
REM  DeskTools launcher  2026-10-24 19:40  [ELEVATED - auto UAC prompt, same IL as game]
REM    Elevation added 2026-10-25 23:42 for the UIPI hotkey fix (see the block at :launch).
REM    NOTE: an earlier banner wrongly stated that this launcher does not elevate.
REM    That was STALE and misled a 2026-10-26 review -- the code below always elevates.
REM  Keep this file PURE ASCII + CRLF: cmd parses .bat as GBK, UTF-8 Chinese
REM  breaks parsing and executes REM fragments (B20 lesson).
REM
REM  Step 0  warn if a source-mode python.exe process exists.
REM          Reason = ban record 011: python.exe whose command line / working
REM          directory carry the project name, alive next to the running game
REM          client, is the top ban suspect. Field tests use the packaged exe only.
REM  Step 1  DO NOT silently kill a running instance (changed 2026-10-24).
REM          The old behaviour was taskkill on every launcher run, so a second
REM          double-click killed a live session and looked like a crash.
REM          Now: report the running PID + the exe timestamp and ASK first.
REM  Step 2  always print the exe timestamp, so you can tell which build you start.
REM  Step 3  after launching, print the RUNNING PID + exe timestamp.
REM          That printed line is the only trustworthy build identity.
REM ============================================================

set "APP=E:\DeskTools\DeskTools\DeskTools.exe"

if not exist "%APP%" goto :noapp

REM use findstr (Windows-only), NOT find: from a Git-Bash-influenced PATH "find" resolves to
REM GNU find and the whole guard silently fails (seen 11:22:14: "find: '/I': No such file")
tasklist /FI "IMAGENAME eq python.exe" 2>nul | findstr /I /L /C:"python.exe" >nul
if %errorlevel%==0 (
    echo.
    echo  [WARN] a source-mode python.exe process is running right now.
    echo         Never test with source mode while the game client is open.
    echo         Close that python process first, then run this launcher again.
    echo.
    choice /C AB /M "Abort (A) or launch packaged exe anyway (B)"
    if errorlevel 2 goto :check_old
    goto :end
)

:check_old
set "OLDPID="
for /f "tokens=2 delims=," %%P in ('tasklist /FI "IMAGENAME eq DeskTools.exe" /FO CSV /NH 2^>nul ^| findstr /I /L /C:"DeskTools.exe"') do set "OLDPID=%%~P"
if not defined OLDPID goto :launch
for %%A in ("%APP%") do echo  exe on disk: %%~tA
echo  an instance is already running, PID=%OLDPID%
echo  nothing is closed automatically - answer the question below.
choice /C YN /M "Close it and start this build (Y), or keep it and do nothing (N)"
if errorlevel 2 goto :end
echo  closing PID=%OLDPID% ...
taskkill /PID %OLDPID% /F >nul 2>&1
timeout /t 2 /nobreak >nul

:launch
echo.
for %%A in ("%APP%") do echo  launching PACKAGED build dated: %%~tA
REM --- 2026-10-25 23:42 UIPI FIX: run elevated, same level as the game ---
REM Measured: the game client runs at High integrity level (IL 0x3000).
REM A Medium-IL process cannot receive its key input through WH_KEYBOARD_LL
REM (UIPI) - that is why hotkeys worked on the desktop but died in game.
REM So DeskTools must run elevated too. Harmless when the game is not
REM elevated, because a High-IL process can still hook lower-IL processes.
powershell -NoProfile -Command "if(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){exit 0}else{exit 1}"
if %errorlevel%==0 goto :launch_plain
echo  not elevated - asking for admin, please click Yes at the UAC prompt
powershell -NoProfile -Command "Start-Process -FilePath '%APP%' -Verb RunAs"
goto :wait3

:launch_plain
start "" "%APP%"

:wait3
timeout /t 3 /nobreak >nul

REM --- print the authoritative identity line (running PID + build timestamp) ---
set "NEWPID="
for /f "tokens=2 delims=," %%P in ('tasklist /FI "IMAGENAME eq DeskTools.exe" /FO CSV /NH 2^>nul ^| findstr /I /L /C:"DeskTools.exe"') do set "NEWPID=%%~P"
for %%A in ("%APP%") do echo  running PID=%NEWPID%  exe timestamp=%%~tA
echo  (this line = which build you are actually running)
echo.
echo  To CLOSE the program: use the X on the panel window (top-right).
echo  Do NOT close the black console window - that kills the process.
echo.
goto :end

:noapp
echo  NOT FOUND: %APP%
echo  Repack the build first, then run this launcher again.
pause
exit /b 1

:end
exit /b 0
