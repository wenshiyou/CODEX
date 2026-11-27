# -*- coding: utf-8 -*-
import io, glob, re
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
L = read('dt_main.py')
print('== dt_main 同侧尺读点 ==')
for i,s in enumerate(L):
    if ('同侧' in s and not s.strip().startswith('#')) or 'strike_side' in s or '_side' in s and 'inside' not in s:
        print('%5d| %s' % (i+1, s.strip()[:150]))
print('== 全工程 assoc 键 ==')
for f in glob.glob('*.py'):
    M = read(f)
    for i,s in enumerate(M):
        if re.search(r'assoc|关联窗', s) and 'config' not in f:
            print('%s:%5d| %s' % (f, i+1, s.strip()[:140]))
