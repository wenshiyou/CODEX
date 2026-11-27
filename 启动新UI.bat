@echo off
cd /d "%~dp0"
REM --- 2026-11-18 path fix: source dir via %~dp0 (drive-proof); python moved E:->H: (old E volume remapped) ---
set "PY=G:\conda\envs\yolo26\python.exe"
set "SRC=%~dp0"
if "%SRC:~-1%"=="\" set "SRC=%SRC:~0,-1%"
REM --- 2026-10-26 UIPI FIX: run elevated, same integrity level as the game ---
REM  The game runs at High IL; a Medium-IL process cannot receive its keyboard
REM  input (UIPI), so F4/F5 hotkeys stop working when the game is foreground.
REM --- 2026-10-28 22:50: start python hidden (-WindowStyle Hidden), no black console box ---
powershell -NoProfile -Command "if(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){exit 0}else{exit 1}"
if %errorlevel%==0 goto :elev
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%PY%' -ArgumentList 'dt_ui_pyqt.py' -WorkingDirectory '%SRC%' -Verb RunAs -WindowStyle Hidden"
goto :eof
:elev
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%PY%' -ArgumentList 'dt_ui_pyqt.py' -WorkingDirectory '%SRC%' -WindowStyle Hidden"
goto :eof
