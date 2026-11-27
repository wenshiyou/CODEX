# -*- coding: utf-8 -*-
import io, glob, os
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
def show(f, kw, pre=1, post=2, limit=40):
    L = read(f); n=0
    print('===== %s :: %s =====' % (f, kw))
    for i,s in enumerate(L):
        if kw in s:
            n+=1
            if n>limit: print(' ...(截断)'); break
            for j in range(max(0,i-pre), min(len(L), i+post+1)):
                print('%5d| %s' % (j+1, L[j][:140]))
            print('  ---')
show('target_state.py', '_vital_side_px')
show('target_state.py', 'def note_attack')
show('dt_main.py', 'def _strike_target_in_frame', 0, 30, 3)
show('combat_core.py', "_combat_decision_packet = {", 2, 20, 6)
show('dt_main.py', '_dt_force_tgt', 1, 1, 12)
show('combat_logic.py', 'def lock_ttl', 0, 6, 3)
show('combat_core.py', 'lock_ttl', 1, 1, 12)
show('dt_main.py', 'LOCK_TTL', 0, 0, 12)
for p in glob.glob('roam*.py') + glob.glob('*/roam*.py'): print('ROAM文件:', p)
