@echo off
chcp 65001 >nul
rem ================= 一键抓卡死现场(程序卡住时双击本件, 不用关程序) =================
rem 产物: G:\DeskTools_src\_dev\活栈_<时间>.txt —— 整份发给助手就是完整现场。
rem 主力取证: 建 _dev\dump_now.flag 哨兵 → 程序自己的看门狗 10 秒内把全线程栈写进 crash.log,
rem           本件再把它抄回产物文件。这条路不需要管理员权限(外部工具抓管理员进程会被拒)。
rem 补充取证: py-spy 从外面读活栈, 连抓两次对比(抓不到会写明原因)。
rem 用法:   grab_stacks.bat              自动找正在跑的 DeskTools
rem         grab_stacks.bat 12345        指定 PID
rem         grab_stacks.bat 12345 60     指定 PID + 等多少秒
rem ================================================================================
setlocal
set "SCRIPT=%~dp0grab_stacks.ps1"

rem pwsh 7 优先(项目口径统一在 pwsh), 没装就退回系统自带 powershell 5.1
where pwsh >nul 2>nul
if %ERRORLEVEL%==0 (
  set "Shell=pwsh"
) else (
  set "Shell=powershell.exe"
)

if "%1"=="" (
  call %Shell% -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%"
) else if "%2"=="" (
  call %Shell% -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" -TargetPid %1
) else (
  call %Shell% -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" -TargetPid %1 -WaitSec %2
)
endlocal
