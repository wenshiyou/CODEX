@echo off
cd /d C:\DeskTools_src
REM --- 2026-10-26 UIPI FIX: run elevated, same integrity level as the game ---
REM  The game runs at High IL; a Medium-IL process cannot receive its keyboard
REM  input (UIPI), so F4/F5 hotkeys stop working when the game is foreground.
REM --- 2026-10-28 22:50: start python hidden (-WindowStyle Hidden), no black console box ---
powershell -NoProfile -Command "if(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){exit 0}else{exit 1}"
if %errorlevel%==0 goto :elev
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'E:\conda\envs\yolo26\python.exe' -ArgumentList 'dt_ui_pyqt.py' -WorkingDirectory 'C:\DeskTools_src' -Verb RunAs -WindowStyle Hidden"
goto :eof
:elev
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'E:\conda\envs\yolo26\python.exe' -ArgumentList 'dt_ui_pyqt.py' -WorkingDirectory 'C:\DeskTools_src' -WindowStyle Hidden"
goto :eof
