# 一键抓卡死现场。程序卡住时【不要关程序】，双击 grab_stacks.bat（或跑本 ps1）即可。
# 产物: G:\DeskTools_src\_dev\活栈_<时间>.txt —— 整份发给助手就是完整现场。
#
# 两路并行取证:
#  路1(主力, 不需要任何权限): 在 _dev\ 建 dump_now.flag 哨兵 → 程序自己的看门狗 10 秒内
#    把【全线程栈】写进 crash.log，本件再把它抄回产物文件。为什么主力是它: DeskTools 常以
#    管理员身份跑, 外部工具普通权限 attach 不上(11-24 实测 拒绝访问 os error 5)。
#  路2(补充, 进程还活着时更直观): py-spy 从外面读一遍活栈, 连抓两次对比, 看栈有没有在动。
#
# 前提(路1): 跑的是 11-24 判据改造之后的代码。源码直跑=重启即生效; 打包件=要重新打包。
#           等不到路1结果时, 产物里会写明是哪一种情况。
param([int]$WaitSec = 45, [int]$SpyTimes = 2, [int]$TargetPid = 0,
       # 下面两个默认就是真工程路径; 只有自检脚本会改指到临时目录(不污染真 crash.log)
       [string]$CrashPath = 'G:\DeskTools_src\crash.log',
       [string]$FlagPath  = 'G:\DeskTools_src\_dev\dump_now.flag')

$ErrorActionPreference = 'Continue'
$root = 'G:\DeskTools_src'
$spy  = 'G:\conda\envs\yolo26\Scripts\py-spy.exe'
$flag = $FlagPath
$crash = $CrashPath
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$out   = Join-Path $root "_dev\活栈_$stamp.txt"
$sb = New-Object System.Text.StringBuilder
function P($s) { [void]$sb.AppendLine($s) }

P("=== 卡死现场 $stamp ===")
P("机器时间: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')")
P("本件只做只读取证: 不点按钮、不发消息、不杀进程、不动任何配置。")

# ---------- 0) 认准进程 ----------
$cands = $null
if ($TargetPid -gt 0) {
    $cands = @(Get-CimInstance Win32_Process -Filter "ProcessId=$TargetPid")
} else {
    $cands = @(Get-CimInstance Win32_Process | Where-Object {
        ($_.Name -match '^python' -and $_.CommandLine -match 'dt_ui_pyqt|dt_main') -or
        ($_.Name -match '^DeskTools')
    })
    # 读不到命令行(目标进程是管理员跑的)→ 退化成把所有 python*/DeskTools* 都列出来问一句
    if (-not $cands) {
        Write-Host "没按命令行认出 DeskTools(多半因为它是【以管理员身份】跑的, 命令行读不到)。" -ForegroundColor Yellow
        $cands = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^python.*\.exe$|^DeskTools.*\.exe$' })
        if ($cands) { $cands | ForEach-Object { Write-Host ("   候选 PID {0} | {1}" -f $_.ProcessId, $_.Name) } }
    }
}
if (-not $cands) {
    P("FAIL: 台面上没有任何 python/DeskTools 进程 → 程序已经关了, 这次取不到现场。")
    P("正确用法: 程序卡住【别关】, 直接双击 grab_stacks.bat。")
    Set-Content -LiteralPath $out -Value $sb.ToString() -Encoding UTF8
    Write-Host $sb.ToString() -ForegroundColor Red
    Write-Host "已写到: $out"
    Start-Process -FilePath notepad.exe -ArgumentList "`"$out`"" -EA SilentlyContinue
    exit 2
}
$cands | ForEach-Object { P("进程 PID $($_.ProcessId) | $($_.Name) | 起于 $($_.CreationDate) | $($_.CommandLine)") }
P("")

# ---------- 1) 主力: 让程序自己把全线程栈写进 crash.log ----------
# 只认"建哨兵之后新增的字节": 尾部检索会把你上一次那份真现场当新现场抄回来(11-24 自查发现)。
$beforeLen = 0
if (Test-Path -LiteralPath $crash) { $beforeLen = (Get-Item -LiteralPath $crash).Length }
Set-Content -LiteralPath $flag -Value "manual dump request $stamp" -Encoding UTF8
P("--- 路1 进程内部拍片: 已建哨兵 $flag, 等看门狗下一拍(最多10秒) + 落盘 ---")
P("基线: crash.log 现有 $beforeLen 字节, 只看这之后的新增。")
$hit = $null
$newText = ''
$deadline = (Get-Date).AddSeconds($WaitSec)
$fs = $null
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 1500
    if (Test-Path -LiteralPath $crash) {
        $len = (Get-Item -LiteralPath $crash).Length
        $off = [Math]::Min($beforeLen, $len)     # 日志被裁剪过(变短)→ 从头看新增, 不死等
        try {
            $fs = [System.IO.File]::Open($crash, 'Open', 'Read', 'ReadWrite')
            [void]$fs.Seek($off, 'Begin')
            $sr = New-Object System.IO.StreamReader($fs, [System.Text.Encoding]::UTF8)
            $newText += $sr.ReadToEnd()
            $sr.Dispose()
        } catch {
            P("读 crash.log 增量失败: $($_.Exception.Message)")
        }
        $hit = ($newText -split "`r?`n") | Where-Object { $_ -match '卡死自诊断\] 类型=' } | Select-Object -Last 1
        if ($hit) { break }
    }
}
if ($hit) {
    P("HIT(新增段里的): $($hit.Trim())")
    P("")
    P("----- 这一拍新增的全部内容(判据行 + 全线程栈, 从 crash.log 原样抄回)-----")
    foreach ($l in ($newText -split "`r?`n")) { P($l) }
} else {
    P("没等到【类型=手动触发】这一条。可能原因(逐条自查, 别猜):")
    P("  a) 跑的还是 11-24 判据改造之前的代码 → 源码直跑请先重启; 打包件要重新打包后再验;")
    P("  b) 连看门狗线程自己也被冻住/进程已死 → 这时候只有路2或系统转储能说话;")
    $still = Test-Path -LiteralPath $flag
    P("  哨兵文件现在还在不在: $still (在=程序根本没来吃, 指向 a/b; 不在=吃了但没写出, 指向 b)")
    if ($still) {
        # 不能把哨兵留在地上: 它是"下一次启动第一拍就无条件 dump"的引线, 会造出一条看不出差的假现场
        try {
            Remove-Item -LiteralPath $flag -Force
            P("  → 已把没人吃的哨兵删掉(防下次启动误拍一份)。")
        } catch {
            P("  → 哨兵删不掉($_.Exception.Message), 请手工删 $flag")
        }
    }
}
P("")

# ---------- 2) 补充: py-spy 从外面读活栈 ----------
if (Test-Path -LiteralPath $spy) {
    foreach ($proc in $cands) {
        P("--- 路2 py-spy 外部活栈 PID $($proc.ProcessId) (连抓 $SpyTimes 次, 隔 4 秒, 看栈有没有动) ---")
        for ($i = 1; $i -le $SpyTimes; $i++) {
            $r = & $spy dump --pid $proc.ProcessId --locals 2>&1
            $txt = ($r -join "`n")
            if ($LASTEXITCODE -ne 0 -or $txt -match '拒绝访问|Access is denied|os error 5') {
                $txt += "`n>>> 普通权限抓不到它: 这个进程是以管理员身份跑的。要用这条路就把 grab_stacks.bat 右键【以管理员身份运行】再点一次。"
            }
            P("[第 $i 次] $txt")
            if ($i -lt $SpyTimes) { Start-Sleep -Seconds 4 }
        }
        P("")
    }
} else {
    P("路2 跳过: 没找到 $spy")
}

Set-Content -LiteralPath $out -Value $sb.ToString() -Encoding UTF8
Write-Host ""
Write-Host "完成。现场已存到: $out" -ForegroundColor Green
Write-Host "程序不用关, 把这个文件整份发给助手即可。"
# 必须 Start-Process: 直接写 notepad.exe $out 在 stdout 被重定向(助手代跑)时会占住句柄把本件挂死
Start-Process -FilePath notepad.exe -ArgumentList "`"$out`"" -EA SilentlyContinue
