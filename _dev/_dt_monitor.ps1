$out = "C:\Users\wenwen\Desktop\MXD\maple_bot_v2\_dt_exit_trace.txt"
"监控启动 $(Get-Date -Format 'HH:mm:ss')" | Out-File -FilePath $out -Encoding utf8
$bound = @{}
while ($true) {
    foreach ($p in (Get-Process DeskTools -ErrorAction SilentlyContinue)) {
        if (-not $bound.ContainsKey($p.Id)) {
            $bound[$p.Id] = $true
            $p.EnableRaisingEvents = $true
            $pid_ = $p.Id
            $start = $p.StartTime
            Register-ObjectEvent -InputObject $p -EventName Exited -SourceIdentifier "DT_$pid_" -Action {
                $code = $Event.Sender.ExitCode
                $msg = "STOP PID=$($Event.MessageData) 退出码=$code (0x$('{0:X}' -f ([int]$code))) 时间=$(Get-Date -Format 'HH:mm:ss')"
                Add-Content -Path "C:\Users\wenwen\Desktop\MXD\maple_bot_v2\_dt_exit_trace.txt" -Value $msg -Encoding UTF8
            } -MessageData $pid_ | Out-Null
            Add-Content -Path $out -Value "START PID=$pid_ 启动=$($start.ToString('HH:mm:ss'))" -Encoding UTF8
        }
    }
    Start-Sleep -Milliseconds 800
}
