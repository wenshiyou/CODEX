# -*- coding: utf-8 -*-
"""核"用意": 1) 绕门清锁各点的原始注释与引入笔次 2) 关联窗两把量法是不是故意的
3) 新怪宽限在无锁时段到底有没有消费者(决定它是不是真问题) 4) log_tick 是不是故意不接
"""
import io
import os
import re

DM = io.open('dt_main.py', encoding='utf-8').read().split('\n')
MP = io.open('monster_pipeline.py', encoding='utf-8').read().split('\n')
US = io.open('unstick_mod.py', encoding='utf-8').read().split('\n')


def seg(lines, name, a, b):
    print('\n===== %s  L%d~%d =====' % (name, a, b))
    for i in range(a - 1, min(b, len(lines))):
        t = lines[i].rstrip()
        if t.strip():
            print('  %6d| %s' % (i + 1, t[:140]))


# 1) unstick 那处清锁的来历注释
seg(US, 'unstick_mod 清锁点上下文', 408, 436)

# 2) 关联窗: 原句注释(聚类/准入各自的说法)
seg(MP, 'monster_pipeline 头部"一把窗"原句', 8, 30)
seg(MP, '①聚类段原句', 100, 132)
seg(MP, '②b准入段原句', 133, 155)
seg(MP, 'set_pool_win 原句', 62, 72)

# 3) _vital_boxes 的消费点: 无锁时谁在读
print('\n===== _vital_boxes() 全部读点 + 函数归属 =====')


def owner(lines, i):
    for j in range(i, -1, -1):
        m = re.match(r'    def (\w+)', lines[j])
        if m:
            return m.group(1)
    return '?'


for i, l in enumerate(DM):
    if re.search(r'_vital_boxes\(\)', l) and 'def ' not in l:
        print('  %6d 函数=%-26s %s' % (i + 1, owner(DM, i), l.strip()[:116]))
seg(DM, '读点1 上下文', 42018, 42036)
seg(DM, '读点2 上下文', 42795, 42812)

# 4) 防卡死那处: 触发前提(是不是"正在攻击"时根本进不来)
seg(DM, '_abort_unreachable_target 入口与调用方', 40246, 40276)
print('\n--- 谁调用 _abort_unreachable_target ---')
for i, l in enumerate(DM):
    if re.search(r'_abort_unreachable_target\(', l) and 'def ' not in l:
        print('  %6d 函数=%-24s %s' % (i + 1, owner(DM, i), l.strip()[:108]))
print('--- 谁调用 _enter_descend / _grab_to_climbing / _reset_lock_after_arrival ---')
for fn in ('_enter_descend', '_grab_to_climbing', '_reset_lock_after_arrival'):
    print('  [%s]' % fn)
    for i, l in enumerate(DM):
        if re.search(re.escape(fn) + r'\(', l) and 'def ' not in l:
            print('    %6d 函数=%-24s %s' % (i + 1, owner(DM, i), l.strip()[:96]))

# 5) 1Hz 状态行是否被"故意关掉": 找面板开关/节流痕迹
print('\n===== 5 目标状态日志开关痕迹 =====')
for i, l in enumerate(DM):
    if re.search(r'目标状态|_ts_log|ts_debug|状态行', l) and not l.strip().startswith('"""'):
        print('  %6d| %s' % (i + 1, l.strip()[:120]))
