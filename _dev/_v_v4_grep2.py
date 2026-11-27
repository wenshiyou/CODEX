# -*- coding: utf-8 -*-
import io
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
def show(f, kw, pre=1, post=1, limit=25):
    L = read(f); n=0
    print('===== %s :: %s =====' % (f, kw))
    for i,s in enumerate(L):
        if kw in s:
            n+=1
            if n>limit: print(' ...截断'); break
            print('%5d| %s' % (i+1, s.strip()[:150]))
for f in ['dt_main.py','combat_core.py']:
    show(f, 'strike_state.side', 0, 0, 30)
    show(f, '_vital_side_px', 0, 0, 20)
show('dt_main.py', 'assoc_win', 0, 0, 20)
show('combat_core.py', 'assoc_win', 0, 0, 20)
show('dt_main.py', 'ever_hp', 0, 0, 15)
show('combat_core.py', 'ever_hp', 0, 0, 15)
show('roam_mod.py', 'ever_hp', 0, 0, 15)
show('dt_main.py', '_combat_locked_target', 0, 0, 20)
show('combat_core.py', 'new_target', 0, 0, 25)
