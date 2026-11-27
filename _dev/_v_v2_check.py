# -*- coding: utf-8 -*-
"""v2方案新增引用核验: 43551无目标分支?/stance_ok位置/note_strike保持期孔/_settle_dead顺序。"""
import io
M = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()
T = io.open('target_state.py', encoding='utf-8', errors='replace').read().splitlines()
def around(f, ln, tag, n=3):
    print('--- %s (现盘%d附近) ---' % (tag, ln))
    for i in range(ln-1-n, ln+n): print(' %5d %s' % (i+1, f[i][:135]))
around(M, 43551, '方案称"无目标分支43551起"')
around(M, 43650, '实际无目标分支(43650)', 2)
import re
print('--- stance_ok 找位置 ---')
for i, s in enumerate(M):
    if 'stance_ok' in s: print(' %5d %s' % (i+1, s[:130]))
print('--- _settle_dead 在 target_state 的位置 ---')
for i, s in enumerate(T):
    if '_settle_dead' in s or '_dead_pub_t = 0.0' in s and i < 230: print(' %5d %s' % (i+1, s[:130]))
