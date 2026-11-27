@echo off
REM ============================================================
REM  Packager for DeskTools  2026-10-25
REM  keep this file PURE ASCII + CRLF (B20 lesson: cmd parses bat as GBK;
REM  UTF-8 Chinese breaks parsing and executes REM fragments)
REM
REM  Why 5 steps (2026-10-25, user: "why should anyone remember it"):
REM    [0] make_build_info.py  = stamp the identity of THIS source snapshot
REM        (git hash + dirty flag + sha256 of dt_main.py + time). No hand-written
REM        version string any more - change the code, the id changes by itself.
REM    [4] check_package_fresh.py = read dt_main back out of the DELIVERED exe and
REM        compare it with the source on disk right now. Two lines share one
REM        dt_main.py / one build cache / one C:\DeskTools output, so "I checked the
REM        source" and "the shipped exe contains that source" are different claims.
REM        This step proves the second one, or fails loudly.
REM ============================================================

set "PYI=G:\conda\envs\yolo26\Scripts\pyinstaller.exe"
set "PY=G:\conda\envs\yolo26\python.exe"
set "OUT=E:\DeskTools"

REM --- 2026-10-26: optional output dir (for building another branch/line) ---
REM   build.bat                        -> default E:\DeskTools
REM   build.bat E:\DeskTools_line_main -> build another line WITHOUT overwriting
REM   the main delivery package. One BAT only: a second "build_line2.bat" would
REM   drift out of sync (old lesson: change one, forget the other).
if not "%~1"=="" set "OUT=%~1"
echo output dir = %OUT%

echo [0/7] saving delivery debug.log before COLLECT wipes it ...
REM PyInstaller COLLECT runs "Removing dir E:\DeskTools\DeskTools" and that permanently
REM deletes the live debug.log (happened 4 times today: 19:36 / 20:19 / 21:06 ...).
REM Auto-copy it out first so forensic evidence of the last run is never lost again.
if exist "C:\DeskTools\DeskTools\debug.log" copy /Y "C:\DeskTools\DeskTools\debug.log" "C:\DeskTools\debug_auto_backup.log" >nul
if exist "C:\DeskTools\DeskTools\debug.log" echo   saved to C:\DeskTools\debug_auto_backup.log
if not exist "C:\DeskTools\DeskTools\debug.log" echo   no debug.log to save

echo [1/7] stamping build identity from current source ...
call "%PY%" make_build_info.py
if %errorlevel% neq 0 (
    echo BUILD INFO FAILED - refusing to pack with an unknown identity
    pause
    exit /b 1
)

echo [2/7] closing running DeskTools instance if any ...
taskkill /IM DeskTools.exe /F >nul 2>&1

REM --- 2026-10-26: pull runtime config back into source BEFORE packing ---
REM   The running app writes its settings into the DELIVERY package
REM   (C:\DeskTools\DeskTools//_internal//data//*.json). PyInstaller COLLECT then
REM   overwrites that whole dir from SOURCE data\ - so anything the user set
REM   (minimap region, F4 calibration, bar geometry) was silently reverted.
REM   Fix: copy those runtime config files from the delivery package back into
REM   source data\ first, so source is always the latest truth and packing
REM   never reverts the users settings.
echo [2b/7] pulling runtime config from delivery package back into source ...
call "%PY%" _dev\_sync_runtime_config.py
if %errorlevel% neq 0 echo   WARN runtime config pull-back failed - check output

echo [3/7] packing with DeskTools.spec (onedir, distpath %OUT%) ...
call "%PYI%" --noconfirm --clean DeskTools.spec --distpath %OUT%
if %errorlevel% neq 0 (
    echo PACK FAILED errorlevel=%errorlevel%
    pause
    exit /b 1
)

echo [4/7] verifying delivered exe == current source (read back from the exe) ...
call "%PY%" -X utf8 check_package_fresh.py
set "FRESH=%errorlevel%"

echo [5/7] verifying package data ...
if not exist "%OUT%\DeskTools\_internal\data\screen_region.json" echo WARN screen_region.json missing
if not exist "%OUT%\DeskTools\_internal\data\minimap_region.json" echo WARN minimap_region.json missing
if not exist "%OUT%\DeskTools\_internal\data\best.onnx" echo WARN best.onnx missing
if not exist "%OUT%\DeskTools\_internal\build_info.py" echo note build_info is compiled into the exe, not a loose file
echo.
if "%FRESH%"=="0" (
    echo DONE %OUT%\DeskTools\DeskTools.exe  FRESH: exe content matches current source
) else (
    echo DONE %OUT%\DeskTools\DeskTools.exe  WARNING: FRESHNESS CHECK FAILED - source changed during packing, run build again
)
REM --- [6/6] deploy to C drive (run location) ---
REM   Why: 打包输出留在 E 盘(空间大:包4.6G + 33个prev备份;C盘只剩58G放不下几个)。
REM   但运行必须在 C 盘(10-28 实锤:E盘是USB3.0外接,脚本日志高频写E盘→磁盘队列堵死→整机卡)。
REM   所以: E:\DeskTools = 打包输出(归档) → C:\DeskTools = 运行盘(你双击的那个)。
REM   robocopy /MIR = 镜像C盘运行目录=与打包产物完全一致(顺带清掉C盘旧残留)。
REM   ⚠DeskTools_userdata\ 在包外面(聊天AI key),不在 DeskTools\ 目录内 → 不受影响。
echo [6/7] deploying packed build from %OUT% to C:\DeskTools (run location) ...
if not exist "C:\DeskTools" mkdir "C:\DeskTools"
robocopy "%OUT%\DeskTools" "C:\DeskTools\DeskTools" /MIR /NFL /NDL /NJH /NJS /NP /R:2 /W:1
if errorlevel 8 (
    echo DEPLOY FAILED robocopy errorlevel=%errorlevel%
    pause
    exit /b 1
)
echo   deployed: C:\DeskTools\DeskTools\DeskTools.exe

REM --- [7/7] verify deployed exe == packed exe (user 10:31 "不要改了后打开不是最新的") ---
REM   部署完必须逐字节确认 C 盘运行 exe == E 盘打包产物 exe,否则用户双击到的还是旧版。
REM   ★不用 certutil|findstr:这台中文机器上 findstr /R /V 参数解析异常(实测报"无法 V:/")。
REM     改用 _dev/_verify_deploy.py(纯 python 算 SHA256,跨机器稳)。
echo [7/7] verifying deployed exe == packed exe (sha256) ...
call "%PY%" _dev\_verify_deploy.py "%OUT%\DeskTools\DeskTools.exe" "C:\DeskTools\DeskTools\DeskTools.exe"
if errorlevel 1 (
    echo   *** DEPLOY MISMATCH: C drive exe differs from packed exe ***
    echo   请重跑 build.bat; 在此之前请不要用 C 盘那份.
    pause
    exit /b 1
)

echo launch it with C:\DeskTools\DeskTools*.bat  - the banner prints the auto build id
pause
