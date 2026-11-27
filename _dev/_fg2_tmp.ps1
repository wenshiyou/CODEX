param([int]$TargetPid)
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Fg2 {
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr pid);
 [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool f);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
 [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
 [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
}
"@
$p = Get-Process -Id $TargetPid -ErrorAction Stop
$h = $p.MainWindowHandle
[Fg2]::ShowWindow($h, 9) | Out-Null
$fg = [Fg2]::GetForegroundWindow()
$fgTid = [Fg2]::GetWindowThreadProcessId($fg, [IntPtr]::Zero)
$myTid = [Fg2]::GetCurrentThreadId()
[Fg2]::AttachThreadInput($myTid, $fgTid, $true) | Out-Null
[Fg2]::BringWindowToTop($h) | Out-Null
[Fg2]::SetForegroundWindow($h) | Out-Null
[Fg2]::AttachThreadInput($myTid, $fgTid, $false) | Out-Null
Start-Sleep -Milliseconds 600
$now = [Fg2]::GetForegroundWindow()
"target=$h foreground_now=$now" | Out-File C:\Users\wenwen\Desktop\MXD\maple_bot_v2\_fg_result.txt -Encoding utf8
