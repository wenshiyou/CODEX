Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinApiFg {
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
 [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
}
"@
$h = [IntPtr]1183778
[WinApiFg]::ShowWindow($h, 9) | Out-Null
[WinApiFg]::BringWindowToTop($h) | Out-Null
[WinApiFg]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 500
