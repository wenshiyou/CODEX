# -*- coding: utf-8 -*-
"""最后一轮取证: 半边扫描是否死支/群跳是否判死/决策包戳"""
import io, re
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
M = read('dt_main.py'); C = read('combat_core.py')
def grep(f, name, pat, a=0, b=None):
    b = b or len(f)
    out = [(i+1, f[i]) for i in range(a, min(b, len(f))) if re.search(pat, f[i])]
    print('### %s %s → %d 处' % (name, pat, len(out)))
    for n, s in out[:14]: print(' %5d %s' % (n, s[:150]))
grep(M, 'dt_main', r'_use_direct_tick|_direct_tick|直打模式已删除')
grep(M, 'dt_main', r'_scan_side')
grep(M, 'dt_main', r'_inplace_monster_src\(\)')
print('--- 群攻门: 44541-44546 之后有没有 dead 闸 ---')
for i in range(44478, 44502): print(' %5d %s' % (i+1, M[i][:140]))
print('--- 跳高打起手/落地: 44366-44386 ---')
for i in range(44366, 44387): print(' %5d %s' % (i+1, M[i][:140]))
print('--- 跳高打落地刀之后 44415-44424 ---')
for i in range(44415, 44425): print(' %5d %s' % (i+1, M[i][:140]))
print('--- _publish_combat_decision 签名与now_ms用途 ---')
idx = [i for i, s in enumerate(M) if 'def _publish_combat_decision' in s]
for i in idx:
    for j in range(i, min(i+16, len(M))): print(' %5d %s' % (j+1, M[j][:140]))
