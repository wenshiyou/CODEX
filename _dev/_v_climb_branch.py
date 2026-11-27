import io, re
L=io.open('dt_main.py',encoding='utf-8',errors='replace').read().splitlines()
n=len(L)
i=[k for k in range(n) if u'持续按↑中' in L[k]]
print('持续按↑中 在行:', [x+1 for x in i])
if i:
    s=max(0,i[0]-52); e=min(n,i[0]+30)
    for k in range(s,e):
        print('%6d| %s' % (k+1, L[k][:146]))
print('=== climbing 分支里与"掉/退/落/Y 变大"有关的判定 ===')
for k in range(n):
    if re.search(r"_climb_state\s*==\s*'climbing'|_climb_state\s*==\s*\x22climbing\x22", L[k]):
        print('  行', k+1, L[k].strip()[:120])
