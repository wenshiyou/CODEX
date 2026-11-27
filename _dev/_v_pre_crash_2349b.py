# -*- coding: utf-8 -*-
"""兼容两种时间戳格式重扫23:35-23:50"""
import io, re
L = io.open(r'G:\DeskTools_src\debug.log', encoding='utf-8', errors='replace').read().splitlines()
print('总行数', len(L))
def sec(s):
    m = re.match(r'^\[(\d\d):(\d\d):(\d\d)', s)
    if m: return int(m.group(1))*3600+int(m.group(2))*60+int(m.group(3))
    m = re.match(r'^2026-\d\d-\d\d (\d\d):(\d\d):(\d\d)', s)
    if m: return int(m.group(1))*3600+int(m.group(2))*60+int(m.group(3))
seg = [s for s in L if sec(s) is not None and 23*3600+35*60 <= sec(s) <= 23*3600+50*60+5]
print('23:35-23:50行数', len(seg))
for s in seg[-30:]:
    print(s[:170])
