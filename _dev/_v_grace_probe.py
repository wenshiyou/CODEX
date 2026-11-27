# -*- coding: utf-8 -*-
"""探针: 照抄 _t_stopwindow_round.py 的 ③/⑤ 喂法, 逐贞打印真实账/出1时刻
   目的: 改期望值前先实测"第几贞出1", 不靠推理(章程·证据先于结论)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from target_state import TargetState  # noqa: E402

R = 100.0


def mk():
    ts = TargetState()
    ts.set_run(True)
    ts.set_miss_max(5)
    ts.set_win(120)
    return ts


print('===== ③ 换锁/锁点大跳: 前2贞 + 跳后逐贞(到第10贞) =====')
ts = mk()
t = 1000.0
ts.note_strike(t, side=1)
ts.note_attack(t)
ts.set_target((600, 400))
n = 0
for _ in range(2):
    t += R
    ts.note_attack(t)
    ts.feed_monsters([], t)
    n += 1
    print('  贞%d(跳前) 账=%s dead=%s kind=%s gate=%s'
          % (n, ts.snapshot().get('empty_frames'), ts.dead(t), ts.dead_kind, ts.empty_gate()))
ts.set_target((950, 400))
for _ in range(8):
    t += R
    ts.note_attack(t)
    ts.feed_monsters([], t)
    n += 1
    print('  贞%d(跳后) 账=%s dead=%s kind=%s gate=%s pub=%s'
          % (n, ts.snapshot().get('empty_frames'), ts.dead(t), ts.dead_kind,
             ts.empty_gate(), ts._dead_pub_frames))

print('\n===== ⑤ 点按连打跨刀: 贞1贞2 → 0.3秒再点 → 之后逐贞 =====')
ts = mk()
t = 1000.0
ts.note_strike(t, side=1)
ts.note_attack(t)
t += R
ts.feed_monsters([], t)
print('  贞1 账=%s dead=%s gate=%s' % (ts.snapshot().get('empty_frames'), ts.dead(t), ts.empty_gate()))
t += R
ts.feed_monsters([], t)
print('  贞2 账=%s dead=%s gate=%s settled=%s'
      % (ts.snapshot().get('empty_frames'), ts.dead(t), ts.empty_gate(), ts._empty_frames))
t += 300.0
ts.note_attack(t)
ts.note_strike(t, side=1)
print('  点按后 账=%s settled=%s' % (ts.snapshot().get('empty_frames'), ts._empty_frames))
for k in range(1, 8):
    t += R
    ts.note_attack(t)
    ts.feed_monsters([], t)
    print('  其后第%d贞(总%d) 账=%s dead=%s kind=%s gate=%s settled=%s pub=%s'
          % (k, 2 + k, ts.snapshot().get('empty_frames'), ts.dead(t), ts.dead_kind,
             ts.empty_gate(), ts._empty_frames, ts._dead_pub_frames))

print('\n===== ① 老规矩那条(卷里现在还是绿的, 复核它到底跑了几贞) =====')
ts = mk()
t = 1000.0
ts.note_strike(t, side=1)
ts.note_attack(t)
ts.set_target((500, 400))
for k in range(1, 9):
    t += R
    ts.note_attack(t)
    ts.feed_monsters([], t)
    print('  贞%d 账=%s dead=%s gate=%s' % (k, ts.snapshot().get('empty_frames'), ts.dead(t), ts.empty_gate()))
    if ts.dead(t):
        break
