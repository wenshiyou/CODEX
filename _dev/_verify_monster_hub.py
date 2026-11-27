# -*- coding: utf-8 -*-
"""L2 端到端: MonsterHub 把【真池 + 真判死 + 真能不能打】串成一条链离线跑。

★[2026-11-18 A5] 编号/旧怪冷却(note_strike/cool_left/tid_at/old)整套删除 → 本用例相应去掉
  编号/冷却断言; 保留: 当贞怪表、出手门(框/血伤任一)、判死三源(走 state 唯一主口)、clear。

Run:  H:/conda/envs/yolo26/python.exe _dev/_verify_monster_hub.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import strike_gate                     # noqa: E402
from monster_hub import MonsterHub      # noqa: E402
from monster_pipeline import MonsterPool  # noqa: E402
from target_state import TargetState       # noqa: E402

FAILS = []
N = [0]


def ck(tag, got, want):
    N[0] += 1
    ok = got == want
    if not ok:
        FAILS.append(tag)
    print("[%s] %-58s got=%r want=%r" % ("PASS" if ok else "FAIL", tag, got, want))


def det(cx, cy, hw=20, hh=40, sc=0.8):
    return (cx - hw, cy - hh, cx + hw, cy, sc)


CHAR = (470, 508)
ATK = (250, 60, 30)
VIT = (350, 150, 30)
T = (500, 490)
FR = 100


def mk_hub():
    pool = MonsterPool()
    pool.set_miss_max(2)
    pool.set_pool_win(100)
    st = TargetState()
    st.set_run(True)
    st.set_miss_max(5)
    st.set_win(mon_win=100, vital_win=0, self_win=60, y_up=150, y_dn=30)
    return MonsterHub(pool, st)


# ---- 1) 有怪 → 当贞表1条 + 能打(原因=怪物框) ----
hub = mk_hub()
tab = hub.feed([det(*T)], 0, px=CHAR[0], py=CHAR[1])
hub.feed_monsters(now_ms=0)
hub.feed_hp([], now_ms=0)
hub.feed_dmg(now_ms=0, dmg_boxes=[])
hub.state.set_target(T)
ck("1a 当贞怪表出1条", len(tab), 1)
ck("1b 能打, 原因是怪物框", hub.can_strike(CHAR, T, 0, atk_box=ATK, vital_box=VIT),
   (True, strike_gate.WHY_MONSTER))

# ---- 2) 怪彻底消失(三源皆空) → 判死输出1 ----
hub.state.note_strike(100)
for i in range(1, 8):
    t = i * FR
    hub.feed([], t, px=CHAR[0], py=CHAR[1])
    hub.feed_monsters(now_ms=t)
    hub.feed_hp([], now_ms=t)
    hub.feed_dmg(now_ms=t, dmg_boxes=[])
    hub.state.set_attacked(True)
    hub.state.note_attack(t)
ck("2a 判死输出1(读唯一主口 state)", hub.state.dead(700), 1)
ck("2b 分类 PHANTOM(从未见血伤)", hub.state.dead_kind, "PHANTOM")
ck("2c 当贞怪表已空(targets)", len(hub.targets()), 0)

# ---- 3) 只有血条(无怪框)在血伤范围 → 仍能打(两条判据任一) ----
hub2 = mk_hub()
hub2.feed([], 0, px=CHAR[0], py=CHAR[1])
_hp = [(T[0] - 20, 400, 40, 8)]
ck("3a 无怪框但有血条 → 能打", hub2.can_strike(CHAR, T, 0, atk_box=ATK, vital_box=VIT,
                                               vitals_hp=_hp), (True, strike_gate.WHY_HP))
ck("3b 血条也出血伤范围 → 不打", hub2.can_strike(CHAR, T, 0, atk_box=ATK, vital_box=VIT,
                                                vitals_hp=[(1000, 400, 40, 8)]),
   (False, strike_gate.WHY_NONE))

# ---- 4) use_table 交回过滤后的权威表, targets 读的就是它 ----
hub3 = mk_hub()
hub3.feed([det(*T)], 0, px=CHAR[0], py=CHAR[1])
hub3.use_table([det(*T), det(560, 480)], now_ms=10)
ck("4a use_table 交回2条, targets读到2条", len(hub3.targets()), 2)
ck("4b can_strike 用门面缓存表(560那只对齐则能打)",
   hub3.can_strike(CHAR, (560, 480), 10, atk_box=ATK, vital_box=VIT)[0], True)

# ---- 5) clear 清空当贞表 ----
hub3.clear()
ck("5a clear 后当贞表空", len(hub3.targets()), 0)

print("")
print("checks = %d, failures = %d" % (N[0], len(FAILS)))
for f in FAILS:
    print("  FAILED: " + f)
sys.exit(1 if FAILS else 0)
