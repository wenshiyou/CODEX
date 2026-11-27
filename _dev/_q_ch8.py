# -*- coding: utf-8 -*-
"""核"用意"第二轮: 1) [判死结果] 是否真落地(决定 log_tick 那条我是否报错了)
2) _abort_unreachable_target 的全部调用方(跨文件) 3) 新怪宽限的两个消费者还活着吗
4) 抓梯/下跳清锁时 B锁/攻击是否已先停(决定绕门是否有害)"""
import io
import os
import re

DM = io.open('dt_main.py', encoding='utf-8').read().split('\n')
LG = io.open('debug.log', encoding='utf-8', errors='ignore').read().split('\n')

print('===== 1 [判死结果] 实装与实测 =====')
for i, l in enumerate(DM):
    if '判死结果' in l:
        print('  %6d| %s' % (i + 1, l.strip()[:134]))
for pat in ('判死结果', '怪活', '怪死'):
    n = [l for l in LG if pat in l]
    print('  日志 [%s] %d 条  末条: %s' % (pat, len(n), (n[-1][:120] if n else '0 条')))
seg_start = 54000


def seg(lines, name, a, b):
    print('\n----- %s L%d~%d -----' % (name, a, b))
    for i in range(a - 1, min(b, len(lines))):
        if lines[i].strip():
            print('  %6d| %s' % (i + 1, lines[i].rstrip()[:138]))


seg(DM, '54007 停用注释上下文', 53995, 54040)
seg(DM, '45280~45295 诊断指向', 45280, 45295)

print('\n===== 2 _abort_unreachable_target 跨文件调用方 =====')
for f in ('dt_main.py', 'combat_core.py', 'roam_mod.py', 'unstick_mod.py', 'combat_logic.py'):
    if not os.path.exists(f):
        continue
    L = io.open(f, encoding='utf-8').read().split('\n')
    for i, l in enumerate(L):
        if re.search(r'_abort_unreachable_target\(', l) and 'def ' not in l:
            print('  %s:%-6d| %s' % (f, i + 1, l.strip()[:116]))

print('\n===== 3 宽限消费者之一: 42018 怪池帧间维持 还活着吗 =====')
seg(DM, '42010~42026 是否在活分支内', 42006, 42026)
print('  --- _monster_pool 活调用 ---')
for i, l in enumerate(DM):
    if re.search(r'self\._monster_pool\.\w+\(', l) and not l.strip().startswith('#'):
        print('    %6d| %s' % (i + 1, l.strip()[:112]))

print('\n===== 4 抓梯/下跳: 清锁前是否已停攻击/关B锁 =====')
for i, l in enumerate(DM):
    if re.search(r'_set_b_lock_enabled\(False', l) and not l.strip().startswith('#'):
        print('  %6d| %s' % (i + 1, l.strip()[:118]))
seg(DM, '_grab_to_climbing 开头', 12930, 12972)
seg(DM, '_enter_descend 开头', 13712, 13745)
