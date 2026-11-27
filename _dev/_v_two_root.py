import io, re
D=io.open('dt_main.py',encoding='utf-8',errors='replace').read().splitlines()
LOG=io.open('debug.log',encoding='utf-8',errors='replace').read().splitlines()
print('=== A) 日志里有无 保命超时/总超时/到顶 (证明兜底有没有跑) ===')
for pat in [u'保命超时', u'总超时', u'到顶', u'挂身>15秒']:
    h=[t[:120] for t in LOG if pat in t]
    print('  %-12s %2d 条' % (pat, len(h)))
    for t in h[-2:]: print('       ', t)
print('=== B) _climb_ladder_duration 写点(有没有值决定保命超时是否生效) ===')
for i,t in enumerate(D):
    if u'_climb_ladder_duration' in t:
        print('  %6d| %s' % (i+1, t.strip()[:130]))
print('=== C) 没脸没键 判定现场 ===')
for i,t in enumerate(D):
    if u'没脸没键' in t:
        s=max(0,i-22); e=min(len(D),i+16)
        print('  --- 行 %d ---' % (i+1))
        for k in range(s,e): print('  %6d| %s' % (k+1, D[k][:142]))
        break
