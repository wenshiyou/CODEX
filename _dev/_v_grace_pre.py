# -*- coding: utf-8 -*-
"""改【前】正反认证: 正面=口径闭合; 反面=若新怪确实"出血伤慢", 日志该有现场
"""
import io
import re

TS = io.open('target_state.py', encoding='utf-8').read().split('\n')
DM = io.open('dt_main.py', encoding='utf-8').read().split('\n')
CC = io.open('combat_core.py', encoding='utf-8').read().split('\n')
LG = io.open('debug.log', encoding='utf-8', errors='ignore').read().split('\n')

print('===== 正面1 target_state 内 self._miss_max 全部出现(必须只有一注入两比较一回显) =====')
for i, l in enumerate(TS):
    if re.search(r'self\._miss_max', l):
        print('  %4d| %s' % (i + 1, l.strip()[:120]))

print('\n===== 正面2 _ever_dmg 全部读写点(口径是否闭合) =====')
for i, l in enumerate(TS):
    if '_ever_dmg' in l:
        print('  %4d| %s' % (i + 1, l.strip()[:120]))

print('\n===== 正面3 _empty_frames 全部读写点(掉伤害是否真清零) =====')
for i, l in enumerate(TS):
    if '_empty_frames' in l:
        print('  %4d| %s' % (i + 1, l.strip()[:120]))

print('\n===== 正面4 外部有没有绕过本模块自己拿 miss_max 判死 =====')
for nm, lines in (('dt_main', DM), ('combat_core', CC)):
    for i, l in enumerate(lines):
        if re.search(r"miss_max", l) and not l.strip().startswith('#'):
            print('  %s %6d| %s' % (nm, i + 1, l.strip()[:118]))

print('\n===== 正面5 snapshot() 的 miss_max/empty_frames 消费方(文案要不要跟) =====')
for nm, lines in (('dt_main', DM), ('combat_core', CC)):
    for i, l in enumerate(lines):
        if re.search(r"snapshot\(\)", l) and not l.strip().startswith('#'):
            print('  %s %6d| %s' % (nm, i + 1, l.strip()[:116]))

print('\n===== 反面1 新怪"出血伤慢"现场: 血条见过但伤害0 → 判死=1(PHANTOM) =====')
hit = []
for l in LG:
    if '判死=1(PHANTOM)' in l:
        m = re.search(r'血条(\d+) 伤害(\d+)', l)
        if m:
            hit.append((l[1:9], m.group(1), m.group(2)))
n_hp = sum(1 for _, h, d in hit if int(h) > 0 and int(d) == 0)
print('  判死=1(PHANTOM) 带血条/伤害计数的行 %d 条; 其中【血条>0 且 伤害0】= %d 条' % (len(hit), n_hp))
for a, b, c in hit[:10]:
    print('    %s 血条%s 伤害%s' % (a, b, c))

print('\n===== 反面2 若"新怪首刀掉伤害慢"成立, 该看到: 出手行伤害0 随后判死 同目标 =====')
n = sum(1 for l in LG if re.search(r'伤害0', l) and '攻击键按住' in l)
print('  「攻击键按住 + 伤害0」的行 %d 条(=按着却一条伤害数字没吃到)' % n)
n2 = sum(1 for l in LG if re.search(r'血条[1-9]', l) and '伤害0' in l)
print('  「血条>0 + 伤害0」的行 %d 条(=见血不见数字, 正是出血伤慢形态)' % n2)

print('\n===== 反面3 不该出现的: 判死=1(KILL) 也走 +1 (掉过伤害必须按面板原值) =====')
nk = sum(1 for l in LG if '判死=1(KILL)' in l)
print('  本场 KILL %d 条 —— 改动后这类时刻计数必须仍是面板值, L2 会反向对照' % nk)
