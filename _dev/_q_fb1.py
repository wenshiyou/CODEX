# -*- coding: utf-8 -*-
"""核实基点挽回现装 vs 用户 11-24 口径(5秒/轨迹对不上/强制全屏人名对比/白框黄框照样升级)。
只取证, 不改码。"""
import io
import re

dt = io.open('dt_main.py', encoding='utf-8', errors='ignore').read()
lines = dt.split('\n')


def show_const(pat, label):
    print('=' * 12, label)
    for m in re.finditer(r'^%s.*$' % pat, dt, re.M):
        print('  ', m.group(0).strip()[:130])


show_const(r'RECALL_SEP_MS\s*=', 'RECALL_SEP_MS 真值')
show_const(r'RECALL_LEDGER_MS\s*=', 'RECALL_LEDGER_MS')
show_const(r'RECALL_TICK_MS\s*=', 'RECALL_TICK_MS')
show_const(r'RECALL_DOT_MOVE_MIN\s*=', 'RECALL_DOT_MOVE_MIN')
show_const(r'RECALL_C_MOVE_MIN\s*=', 'RECALL_C_MOVE_MIN')

print('=' * 12, '挽回哨兵主循环(判据+动作 原文)')
i = None
for n, l in enumerate(lines, 1):
    if re.search(r'def _recall_(watch|tick|sentinel|monitor)\b', l):
        i = n
        print('   命中函数:', l.strip()[:90])
if i:
    for k in range(i - 1, min(i + 120, len(lines))):
        t = lines[k]
        if re.search(r"SEPARATOR|分离|_char_recall\s*=|贴回|SEP_MS|轨迹|_traj|kind", t):
            print('%5d| %s' % (k + 1, t.strip()[:125]))

print('=' * 12, '是否已有"全屏人名对比"入口')
for kw in ('全窗口', '全屏', '黄框', '白框', '升框', 'scope', 'AUX_'):
    hits = [n for n, l in enumerate(lines, 1) if kw in l and not l.strip().startswith('#')]
    print('  %-6s 活代码行数=%d  首3处: %s' % (kw, len(hits), hits[:3]))

print('=' * 12, '介入全停是否会挡住白框/黄框升级链')
m = re.search(r'\n    def _combat_tick\(self.*', dt)
seg = dt[m.start():m.start() + 4000]
j = seg.index('if self._recall_takeover(now):')
print('--- _combat_tick 头 接管期 return 之前/之后 ---')
print(seg[max(0, j - 300):j + 1500])
