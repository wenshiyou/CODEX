# -*- coding: utf-8 -*-
import io, glob
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
L = read('dt_main.py')
print('== feed_hp/feed_dmg 调用点 ==')
for i,s in enumerate(L):
    if '.feed_hp(' in s or '.feed_dmg(' in s: print('%5d| %s' % (i+1, s.strip()[:140]))
print('== strike_side / side 尺读点(主攻) ==')
for i,s in enumerate(L):
    if 'strike_side' in s or '_target_state._side' in s: print('%5d| %s' % (i+1, s.strip()[:140]))
print('== _in_skill 定义段 ==')
for i,s in enumerate(L):
    if 'def _in_skill' in s:
        for j in range(i, min(i+35, len(L))): print('%5d| %s' % (j+1, L[j][:140]))
        break
print('== 关联窗键 ==')
for f in glob.glob('*.py'):
    M = read(f)
    for i,s in enumerate(M):
        if 'assoc_win' in s: print('%s:%5d| %s' % (f, i+1, s.strip()[:130]))
