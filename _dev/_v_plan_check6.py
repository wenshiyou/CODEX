# -*- coding: utf-8 -*-
import io
C = io.open('combat_core.py', encoding='utf-8', errors='replace').read().splitlines()
for i in range(110, 140): print(' %5d %s' % (i+1, C[i][:150]))
print('--- now_ms 在 publish 内的用场 ---')
for i, s in enumerate(C):
    if 'def _publish_combat_decision' in s:
        a = i
        seg = C[a:a+80]
        import re
        for j, t in enumerate(seg):
            if re.search(r'now_ms', t): print(' %5d %s' % (a+j+1, t[:150]))
        break
print('--- _atk_mod_on 定义 ---')
M = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()
for i, s in enumerate(M):
    if 'def _atk_mod_on' in s:
        for j in range(i, i+10): print(' %5d %s' % (j+1, M[j][:150]))
        break
