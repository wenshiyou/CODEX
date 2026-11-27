# -*- coding: utf-8 -*-
"""数锁事件: debug.log 里"锁怪/新锁/换锁"字样按秒聚合, 看"一秒20次"的出处。"""
import io, re
from collections import Counter
L = io.open('debug.log', encoding='utf-8', errors='replace').read().splitlines()
print('总行数', len(L), ' 尾行时间', (L[-1][:20] if L else '-'))
pat = re.compile(r'锁怪|新锁|换锁|清锁|重锁|锁点')
sec_cnt = Counter(); last_sec = None
for s in L:
    m = re.match(r'^\[(\d\d:\d\d:\d\d)', s)
    if not m: continue
    t = m.group(1)
    if pat.search(s):
        sec_cnt[t] += 1
burst = [(t, c) for t, c in sec_cnt.items() if c >= 5]
print('含锁字样的秒数:', len(sec_cnt), ' 其中单秒>=5次的:', len(burst))
for t, c in burst[-25:]:
    print('  %s  %d 次' % (t, c))
print('--- 峰值秒的原始行样例(取最高一秒前8条) ---')
if sec_cnt:
    top = max(sec_cnt, key=lambda t: sec_cnt[t])
    print('峰值', top, sec_cnt[top], '次')
    n = 0
    for s in L:
        if s.startswith('[' + top) and pat.search(s):
            print('  ', s[:150]); n += 1
            if n >= 8: break
