$cores = (Get-CimInstance Win32_ComputerSystem).NumberOfLogicalProcessors
"LogicalCores: $cores"
$cpu = (Get-Counter '\Processor(_Total)\% Processor Time').CounterSamples.CookedValue
"TOTAL CPU NOW: {0:N1}% of machine" -f $cpu
$a = Get-Process | Select-Object Id, ProcessName, CPU, Path
Start-Sleep -Seconds 3
$b = Get-Process | Select-Object Id, ProcessName, CPU, Path
$map = @{}
foreach ($p in $a) { $map[$p.Id] = $p }
$rows = @()
foreach ($p in $b) {
    if ($map.ContainsKey($p.Id)) {
        $dt = $p.CPU - $map[$p.Id].CPU
        if ($dt -gt 0.005) {
            $pct = [math]::Round($dt / 3.0 * 100.0 / $cores, 1)
            $rows += [pscustomobject]@{ PID=$p.Id; Proc=$p.ProcessName; CpuPct=$pct; CoreSec=[math]::Round($dt,2); Path=$p.Path }
        }
    }
}
"=== CPU > 0.5% (3s sample) ==="
$rows | Sort-Object CpuPct -Descending | Where-Object { $_.CpuPct -ge 0.5 } | Format-Table -AutoSize -Wrap | Out-String -Width 200
"=== count by name (python/DeskTools/node) ==="
Get-Process | Group-Object ProcessName | Where-Object { $_.Name -match 'python|DeskTools|node|pyinstaller' } | ForEach-Object { "$($_.Name) x$($_.Count)  PIDs: $($_.Group.Id -join ',')" }
"=== all python / pyinstaller command lines ==="
Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' } | ForEach-Object { "PID=$($_.ProcessId) PARENT=$($_.ParentProcessId) CMD=$($_.CommandLine)" }
