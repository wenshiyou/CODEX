# -*- coding: utf-8 -*-
"""抖动量化 v2(L2): 模拟真实循环 —— 锁怪在帧间延续(lock/lock_tier/hp_confirmed 回传),
量「锁定的怪在射程线上 ±1px 抖动」时 state 翻转次数。这才是在机器上跑的那条路径。
"""
import sys

sys.path.insert(0, r"C:\DeskTools_src")
import combat_logic as cl

SRC = 100
PX, PY = 1000, 500


def mk(cx, cy):
    return [(cx - 10, cy - 40, cx + 10, cy, 0.9)]


def run(label, xs, frames=20, hyst_probe=False):
    lock = None
    tier = None
    states = []
    now = 0
    for i in range(frames):
        now += 80
        cx, cy = xs(i), PY
        d = cl.combat_step(
            now, PX, PY, mk(cx, cy), [1], SRC, SRC, 600,
            lock, [], False, True, True,
            now - 200, False,
            combat_mode='single',
            platform_lock_x_fn=lambda a, b, c: True,
            same_greenline_fn=lambda a, b: True,
            allow_cross_up=False, allow_cross_down=False,
            lock_tier=tier,
            attacked=False, can_strike=True,
        )
        st = d.get('state')
        states.append(st)
        # 模拟主线:锁=选中目标;tier 回传
        if d.get('target'):
            lock = tuple(d['target'])
            tier = d.get('tier')
        else:
            lock, tier = None, None
    flips = sum(1 for a, b in zip(states, states[1:]) if a != b)
    print("%-26s 翻转=%2d/%d %s" % (label, flips, frames - 1,
                                    ",".join(s or "-" for s in states)))
    return flips


a = run("锁定X射程线±1抖动", lambda i: PX + SRC + (1 if i % 2 else -1))
b = run("锁定X射程外+2稳定", lambda i: PX + SRC + 2)
c = run("锁定X射程内-2稳定", lambda i: PX + SRC - 2)
e = run("锁定X持续走远(每帧+3)", lambda i: PX + 90 + i * 3)
# 对照: 把滞回关掉(=改前口径), 同一场景必须翻转 —— 证明是滞回压住的, 不是别的因素
_keep, cl.CAST_HYST_PX = cl.CAST_HYST_PX, 0
d0 = run("[对照·滞回=0] X射程线±1", lambda i: PX + SRC + (1 if i % 2 else -1))
cl.CAST_HYST_PX = _keep
print("\nA(滞回4)=%d B=%d C=%d 对照(滞回0)=%d" % (a, b, c, d0))
ok = (a == 0 and b == 0 and c == 0 and d0 >= 4)
print("判据: A/B/C 必须全 0, 对照必须>=4 →", "ALL PASS" if ok else "FAIL")

