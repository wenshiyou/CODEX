import io,re
def L(p): return io.open(p,encoding='utf-8',errors='replace').read().splitlines()
for f in ('combat_core.py','dt_main.py','roam_mod.py'):
    ls=L(f)
    hits=[i+1 for i,t in enumerate(ls) if re.search(r'def _roam_phase_log',t)]
    if hits: print('def _roam_phase_log in',f,hits)
m=L('combat_core.py')
print('guard:',[i+1 for i,t in enumerate(m) if '_dj_cs != ' in t or "_dj_cs !=" in t])
print('start:',[i+1 for i,t in enumerate(m) if '_descend_mod().start' in t])
