# -*- coding: utf-8 -*-
"""23:49闪退场(进程23:35:52起~23:49:04崩)崩前最后25行日志长啥样。"""
import io, re
L = io.open(r'G:\DeskTools_src\debug.log', encoding='utf-8', errors='replace').read().splitlines()
# 属于该场的行: 时间戳在 23:35:5x ~ 23:49:1x 区间(当日)
def sec(s):
    m = re.match(r'^\[(\d\d):(\d\d):(\d\d)', s)
    return int(m.group(1))*3600+int(m.group(2))*60+int(m.group(3)) if m else None
seg = [s for s in L if sec(s) is not None and 23*3600+35*60 <= sec(s) <= 23*3600+50*60]
print('该场日志行数:', len(seg))
print('--- 崩前最后25行 ---')
for s in seg[-25:]:
    print(s[:180])
