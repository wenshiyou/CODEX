# -*- coding: utf-8 -*-
"""[2026-11-27 用户方案要求第1条] 转向前静置 50ms(攻击后摇等待) —— L2 断言卷。

测法: 真模块真状态机(不起线程), 用 now_ms 造 50ms 帧轴驱动 should_turn, 逐帧记
      (state, need, why, turning()) —— 跑真码, 不是抄判据。
时序目标(用户原话「关攻击关巡怪松攻击松方向键后+50MS再转向」):
      f0 起转帧 need=±1(主线在这帧做"关+松+按") → f1 need=0(静置 50ms 站着不动)
      → f2.. 按满点按段 → 检测段 need=0(≤100ms) → 转对当帧 ST_OK。
常量命名: TURN_ATK_LAG_MS —— 特意避开 dt_main:2357 的 TURN_SETTLE_MS=300(那是【转身后】
      不采信旧脸的窗, 方向相反, 同名必混)。
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
RD_PATH = os.path.join(ROOT, 'role_direction.py')
DT_PATH = os.path.join(ROOT, 'dt_main.py')

with io.open(RD_PATH, 'r', encoding='utf-8') as f:
    RDSRC = f.read()
with io.open(DT_PATH, 'r', encoding='utf-8') as f:
    DTSRC = f.read()

PASS, FAIL = [], []


def ck(name, cond, detail=""):
    (PASS if cond else FAIL).append(name + ((" | " + detail) if detail else ""))


def code_of(text):
    return '\n'.join(l.split('#')[0] for l in text.split('\n'))


import role_direction as rd_mod
from role_direction import RoleDirection, ST_OK, ST_TURN, ST_WAIT

DEFAULT_LAG = rd_mod.TURN_ATK_LAG_MS

# ---------------- 源码钉 ----------------
ck('钉1: TURN_ATK_LAG_MS = 50.0 唯一定义',
   len(re.findall(r'^TURN_ATK_LAG_MS\s*=\s*50\.0\b', RDSRC, re.M)) == 1)
ck('钉2: 检测窗仍是 100ms 封顶(用户「检测是100MS封顶 不是300」)',
   re.search(r'^TURN_DETECT_MS\s*=\s*100\.0\b', RDSRC, re.M) is not None)
ck('钉3: 未新增第三相位值(仍两段制 tap/detect)',
   RDSRC.count("'settle'") == 0 and "_turn_phase = 'tap'" in RDSRC
   and "_turn_phase = 'detect'" in RDSRC)
ck('钉4: 静置借现成 need=0 指令(主线不加新协议)',
   re.search(r'if _lag and now - self\._turn_t0 <= TURN_ATK_LAG_MS:\s*\n\s*return \(ST_TURN, 0,',
             RDSRC) is not None)
ck('钉5: 静置只套第一发(_turn_try==0)',
   "_lag = TURN_ATK_LAG_MS if self._turn_try == 0 else 0.0" in RDSRC)
ck('钉6: 点按时长不被静置吃掉(门槛=静置+一帧+tap)',
   "now - self._turn_t0 >= _lag + (LOOP_MS if _lag else 0.0) + self._turn_tap_ms" in RDSRC)
ck('钉7: turning() 说明已含静置段(注释与判据同步)', '转向前静置' in RDSRC)
ck('钉8: 不与 dt_main 的 TURN_SETTLE_MS 撞名(本文件零出现)',
   'TURN_SETTLE_MS' not in code_of(RDSRC))
ck('钉8b(记账): dt_main:2357 TURN_SETTLE_MS=300 仍在(转身后窗, 未点名不动)',
   re.search(r'^TURN_SETTLE_MS\s*=\s*300\b', DTSRC, re.M) is not None)
ck('钉9: 连败上限仍 5、报警锁存仍写 _turn_alarm(本笔未动计数)',
   re.search(r'^TURN_WAIT_LIMIT\s*=\s*5\b', RDSRC, re.M) is not None
   and 'self._turn_alarm = True' in RDSRC)
ck('钉10: ST_OK 短路仍在报警 WAIT 之前(调序未做, 另挂账)',
   RDSRC.index('if need == 0 or v == need:') < RDSRC.index('if self._turn_alarm:'))
ck('钉11: 点按区间与检测上限未被顺手改数',
   re.search(r'^TURN_TAP_RANGE\s*=\s*\(70\.0,\s*90\.0\)', RDSRC, re.M) is not None
   and re.search(r'^LOOP_MS\s*=\s*50\.0', RDSRC, re.M) is not None)


# ---------------- 行为: 真状态机 + 50ms 帧轴 ----------------
def drive(lag=None, feed_ok_at=None, steps=26, t0=100000.0, tick=50.0):
    rd_mod.TURN_ATK_LAG_MS = float(DEFAULT_LAG if lag is None else lag)
    o = RoleDirection()
    o.set_attacking(True)                    # katk=True → 强制转+连败计数
    o.set_target(t0 + 800, t0 + 700)         # 目标在人右边 100px(>DEAD_PX) → need=+1
    tr = []
    for i in range(steps):
        t = t0 + tick * i
        o.feed_face(0.9, 'l', now_ms=t)      # 脸一直报"朝左"= 还没转过来
        if feed_ok_at is not None and i == feed_ok_at:
            o.feed_face(0.9, 'r', now_ms=t)  # 这帧起转对了
        st, need, why = o.should_turn(now_ms=t)
        tr.append((t, st, need, why or '', o.turning()))
    return tr


tr = drive()
ck('行1: 起转帧就报 turn+方向(主线在这帧做关攻击/松键)',
   tr[0][1] == ST_TURN and tr[0][2] == 1, str(tr[0])[:74])
ck('行2: 紧接一帧 need=0 = 静置段(先站50ms不按)',
   tr[1][1] == ST_TURN and tr[1][2] == 0 and '静置' in tr[1][3], str(tr[1])[:74])
ck('行3: 静置段 turning() 仍为真(第3条巡路让位同步生效)', tr[1][4] is True)

press = [r for r in tr[2:] if r[1] == ST_TURN and r[2] == 1]
det = [r for r in tr if r[3].startswith('检测段')][0]
dur = det[0] - press[0][0]
ck('行4: 静置后先按压(不是跳过点按直接检测)', bool(press) and press[0][2] == 1)
ck('行5: 真按压 ≥70ms(静置没从点按里扣时长) 实测=%dms' % dur, dur >= 70.0)
ck('行6: 顺序对: 起转→静置→按压→检测',
   tr[0][0] < tr[1][0] <= press[0][0] < det[0],
   'ok=%d lag=%d press=%d det=%d' % (tr[0][0], tr[1][0], press[0][0], det[0]))
ck('行7: 第一发总长 ≤ 静置50+一帧50+tap90+一帧50=240(帧边界对齐, 净增比改前多50~100ms)',
   det[0] - tr[0][0] <= 50.0 + 50.0 + 90.0 + 50.0, 'span=%d' % (det[0] - tr[0][0]))

retry = [r for r in tr if r[3] == 'retry']
ck('行8: 补发帧直接按(第一发之后不再有静置)', bool(retry) and retry[0][2] == 1,
   str(retry[:1])[:74])
if retry:
    i2 = tr.index(retry[0])
    ck('行9: 补发的下一帧仍是 need=±1(每串不白加 5×50ms)',
       i2 + 1 < len(tr) and tr[i2 + 1][2] == 1 and '静置' not in tr[i2 + 1][3],
       str(tr[i2 + 1])[:74])
    d2 = [r for r in tr if r[3].startswith('检测段') and r[0] > retry[0][0]]
    if d2:
        ck('行10: 补发那发的按压时长不因新支变长(仍是 tap+一帧内)',
           d2[0][0] - retry[0][0] <= 90.0 + 50.0 + 1.0, 'span=%d' % (d2[0][0] - retry[0][0]))

tr_ok = drive(feed_ok_at=14)
oks = [r for r in tr_ok if r[1] == ST_OK]
ck('行11: 转对当帧 ST_OK 且 turning() 转假(收尾交回主线出手)',
   bool(oks) and oks[0][4] is False, str(oks[:1])[:74])

tr0 = drive(lag=0.0)
ck('反向: TURN_ATK_LAG_MS=0 时第1帧即恢复按压(因果确在本笔新支)',
   tr0[1][1] == ST_TURN and tr0[1][2] == 1 and '静置' not in tr0[1][3], str(tr0[1])[:74])
d0 = [r for r in tr0 if r[3].startswith('检测段')]
d1 = [r for r in tr if r[3].startswith('检测段')]
if d0 and d1:
    ck('反向: 静置=50 比 =0 第一发净增 50~100ms(50ms 帧粒度对齐所致, 如实记账)',
       0 <= d1[0][0] - d0[0][0] <= 100.0, 'delta=%d' % (d1[0][0] - d0[0][0]))

rd_mod.TURN_ATK_LAG_MS = float(DEFAULT_LAG)
ck('收口: 复位默认后第1帧仍静置', '静置' in drive()[1][3])

# wait 语义未破: 模块无值(没脸没键没记忆)仍报 wait, 不该被静置段抢走
o = RoleDirection()
o.set_target(1800.0, 1700.0)
st, need, why = o.should_turn(now_ms=100000.0)
ck('行12: 无证据时仍 ST_WAIT(模块无值), 静置段不掺和', st == ST_WAIT, str((st, need, why))[:70])

print('=' * 66)
for p in PASS:
    print('  PASS  ' + p)
for f in FAIL:
    print('  FAIL  ' + f)
print('=' * 66)
print('PASS=%d FAIL=%d' % (len(PASS), len(FAIL)))
sys.exit(1 if FAIL else 0)
