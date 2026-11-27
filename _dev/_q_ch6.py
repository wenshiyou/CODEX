# -*- coding: utf-8 -*-
"""收口核验: 1) 走门/绕过 的精确计数(全 py 文件) 2) 收势块入口与重复次数 3) 日志实测重复度"""
import io
import os
import re

FILES = ['dt_main.py', 'combat_core.py', 'combat_logic.py', 'monster_pipeline.py',
         'target_state.py', 'roam_mod.py', 'unstick_mod.py']
print('===== 1 全工程 _b_lock 写点分类 =====')
for f in FILES:
    if not os.path.exists(f):
        continue
    L = io.open(f, encoding='utf-8').read().split('\n')
    drop = [(i + 1, l.strip()) for i, l in enumerate(L)
            if re.search(r'_b_lock_drop\s*\(', l) and 'def ' not in l and not l.strip().startswith('#')]
    hard = [(i + 1, l.strip()) for i, l in enumerate(L)
            if re.search(r'self\._b_lock\s*=\s*None', l) and not l.strip().startswith('#')]
    setl = [(i + 1, l.strip()) for i, l in enumerate(L)
            if re.search(r'self\._b_lock\s*=\s*(?!None)', l) and not l.strip().startswith('#')]
    print('  %-20s 走门调用 %2d | 直接清 %2d | 直接置 %2d' % (f, len(drop), len(hard), len(setl)))
    for a, b in drop:
        print('      门  %-6d %s' % (a, b[:82]))
    for a, b in hard:
        print('      绕  %-6d %s' % (a, b[:82]))

print('\n===== 2 收势块入口(往上找 if) =====')
DM = io.open('dt_main.py', encoding='utf-8').read().split('\n')
for i in range(45060, 45112):
    t = DM[i].rstrip()
    if re.match(r'\s*(if|elif|for|while|def) ', t) and not t.strip().startswith('#'):
        print('  %6d| %s' % (i + 1, t[:124]))

print('\n===== 3 _note_phantom_drop / _phantom_streak =====')
for i, l in enumerate(DM):
    if re.search(r'_phantom_streak|def _note_phantom_drop', l) and not l.strip().startswith('#'):
        print('  %6d| %s' % (i + 1, l.strip()[:120]))

print('\n===== 4 日志重复度实测 =====')
LG = io.open('debug.log', encoding='utf-8', errors='ignore').read().split('\n')
for tag in ('[判死收势]', '[新怪宽限]', '[锁冻结]', '[清台]', '[切换保持]', '[行为]', '[血伤检测',
            '[直打·心跳]', '[目标状态]', '[判死喂怪]', '[采信门诊断]', '[伤害原始检出]', '[红框诊断]'):
    n = sum(1 for l in LG if tag in l)
    print('  %-14s %5d 条' % (tag, n))
print('\n  --- 同一秒多条 [判死收势] ? ---')
c = {}
for l in LG:
    if '[判死收势]' in l:
        c[l[1:9]] = c.get(l[1:9], 0) + 1
print('  时刻分布: %s' % ', '.join('%s x%d' % (k, v) for k, v in sorted(c.items())))
print('\n  --- 同一秒多条 [新怪宽限] ? ---')
c2 = {}
for l in LG:
    if '[新怪宽限]' in l:
        c2[l[1:9]] = c2.get(l[1:9], 0) + 1
print('  时刻分布: %s' % ', '.join('%s x%d' % (k, v) for k, v in sorted(c2.items())))
