# -*- coding: utf-8 -*-
"""L2 离线验证: 判死重大重定义(2026-11-21)
①假怪连打满贞→判死=1(PHANTOM)
②停手1秒(停窗)=本轮结束→自动清账(锚/贞/侧), 判死归0, 不再永久挂"死"
③换锁/锁点大跳(set_target 超窗)不再擦账, 累计照样计满   ← 20:43风暴根洞回归
④伤害续命+KILL分类不串
⑤点按连打(间隔<1秒)账不清零, 跨刀累计; ★11-22定稿: 只有出手轮计贞, 满贞当帧出1即结(先发布再清账)
⑥清账后再出手=新一刀重钉锚, 从头起算
★[2026-11-25 用户定稿·空打分档] ①③⑤都是【全程没掉过伤害=新怪】的路径, 满贞门限走 target_state.empty_gate()
  =面板5+1贞(实测第6贞才出1, 第5贞必不出1); ④掉过伤害→仍按面板5贞, 一贞不放宽。
真模块 target_state, 真常量(STRke_VITAL_WIN_MS=1000 断轮尺, ATTACK_SLOT_MS=300 出手尺, 检测100ms/贞, 面板失帧换怪=5)。
"""
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from target_state import TargetState, STRIKE_VITAL_WIN_MS  # noqa: E402

R = 100.0  # 一贞=检测100ms(真机口径)
FAILS = []


def chk(name, cond, extra=''):
    print(('PASS ' if cond else 'FAIL ') + name + (('  | ' + extra) if extra else ''))
    if not cond:
        FAILS.append(name)


def mk():
    ts = TargetState()
    assert isinstance(ts._lock, type(threading.RLock())), '内部锁必须是可重入锁(roll里调clear_strike)'
    ts.set_run(True)
    ts.set_miss_max(5)      # 面板「失帧换怪」默认5
    ts.set_win(120)         # 面板「怪物关联窗」量级(身份半径/续框)
    return ts


# ---- ① 假怪: 出手+按住续账, 每贞无血无伤 -> 满6贞判死=1(11-25新怪档=面板5+1), 分类PHANTOM ----
ts = mk()
t = 1000.0
ts.note_strike(t, side=1)
ts.note_attack(t)
ts.set_target((600, 400))
_d5a = None
for _i in range(6):
    t += R
    ts.note_attack(t)          # 按住期间每帧续
    ts.feed_monsters([], t)    # 假怪: 无血条无伤害(怪框都不算续命)
    if _i == 4:                # 第5贞=面板原值处: 新怪档不该在这出1(实测探针 _v_grace_probe.py)
        _d5a = ts.dead(t)
chk('①新怪档: 满面板5贞【不】出1(多给的那一贞真生效)', _d5a == 0, 'dead@第5贞=%s' % _d5a)
chk('①连打满6贞(面板5+新怪1)判死=1', ts.dead(t) == 1, 't=%s' % t)
chk('①分类=PHANTOM', ts.dead_kind == 'PHANTOM', str(ts.dead_kind))
chk('①门锁开(is_empty True)', ts.is_empty is True)

# ---- ② 停手(松键)后不再续账: 1秒停窗=本轮结束自动清账 ----
for _ in range(12):
    t += R                     # 检测照常喂, 但攻击侧松手了(无 note_attack)
    ts.feed_monsters([], t)
chk('②停窗后 attacking=False', ts.attacking is False)
chk('②清账后 is_empty=False(不再挂死)', ts.is_empty is False)
chk('②清账后 dead()=0', ts.dead(t) == 0)
chk('②清账后 侧尺归零', ts.strike_side() == 0, str(ts.strike_side()))
snap = ts.snapshot()
# snapshot 的 empty_frames=_effective_empty(已结算+当前轮实时1); 停账真值看已结算字段
chk('②清账后 已结算贞=0', int(ts._empty_frames) == 0,
    'settled=%s snapshot=%s' % (ts._empty_frames, snap.get('empty_frames')))

# ---- ③ 换锁/锁点大跳 不再擦账(风暴根洞回归) ----
ts3 = mk()
t = 1000.0
ts3.note_strike(t, side=1)
ts3.note_attack(t)
ts3.set_target((600, 400))
for _ in range(2):
    t += R
    ts3.note_attack(t)
    ts3.feed_monsters([], t)
ts3.set_target((950, 400))     # 跳 350px 远=换目标(旧规矩这里必清账)
_d5c = None
for _i in range(4):            # 前2贞+跳后4贞=累计6贞(新怪档: 面板5+1, 实测第6贞才出1)
    t += R
    ts3.note_attack(t)
    ts3.feed_monsters([], t)
    if _i == 2:                # 累计第5贞(面板原值)处仍不许出1
        _d5c = ts3.dead(t)
chk('③新怪档: 跨跳后累计满面板5贞仍不出1', _d5c == 0, 'dead@累计5贞=%s' % _d5c)
chk('③换锁不擦账: 跨跳累计满6贞(面板5+新怪1)判死', ts3.dead(t) == 1,
    'snap=%s' % ts3.snapshot().get('empty_frames'))
chk('③分类仍是本轮 PHANTOM', ts3.dead_kind == 'PHANTOM')

# ---- ④ 伤害续命 + KILL 分类 ----
ts4 = mk()
t = 1000.0
ts4.note_strike(t, side=-1)
ts4.note_attack(t)
ts4.set_target((500, 400))
for _ in range(3):
    t += R
    ts4.note_attack(t)
    ts4.feed_monsters([], t)
t += R
ts4.note_attack(t)
ts4.feed_dmg(t, hit=True)      # 掉伤害: 当轮续命
for _ in range(6):
    t += R
    ts4.note_attack(t)
    ts4.feed_monsters([], t)   # 然后一直无血伤(怪死了)
chk('④伤害后重新计满贞判死', ts4.dead(t) == 1)
chk('④分类=KILL(掉过伤害不串)', ts4.dead_kind == 'KILL', str(ts4.dead_kind))

# ---- ⑤ 点按连打(间隔<1秒): 断轮窗不关, 账不清零; ★11-22定稿: 只有出手轮计贞 ----
ts5 = mk()
t = 1000.0
ts5.note_strike(t, side=1)
ts5.note_attack(t)
t += R
ts5.feed_monsters([], t)       # 贞1(本轮开轮落在出手300ms内)
t += R
ts5.feed_monsters([], t)       # 贞2 起账, 轮2待结算
t += 300.0                     # 0.3秒后再点一下(间隔<1秒=同一轮账延续, 不清零)
ts5.note_attack(t)
ts5.note_strike(t, side=1)     # 已有锚: 不重钉不清账
chk('⑤点按间停0.3秒: 窗不关账不清零, 侧尺不重钉', ts5.strike_side() == 1
    and int(ts5._empty_frames) == 1, 'empty=%s' % ts5._empty_frames)
_d5e = None
for _i in range(5):
    t += R
    ts5.note_attack(t)         # ★11-22口径: 没出手的轮不计数, 跨刀连打要刀刀续上
    ts5.feed_monsters([], t)
    if _i == 2:                # 累计到第5贞(面板原值)处: 新怪档仍不出1(实测探针同贞 dead=0)
        _d5e = ts5.dead(t)
# 轮2(含1500那下点按)+轮1600/1700/1800/1900+轮2000结算 = 累计第6贞 → 出1即结(先发布再清账)
chk('⑤新怪档: 跨刀累计满面板5贞不出1', _d5e == 0, 'dead@累计5贞=%s' % _d5e)
chk('⑤点按连打跨刀计满6贞(面板5+新怪1)判死(出1即结, 贞数走发布值)', ts5.dead(t) == 1
    and int(ts5._empty_frames) == 0 and int(ts5._dead_pub_frames) >= 6,
    'settled=%s pub=%s' % (ts5._empty_frames, ts5._dead_pub_frames))

# ---- ⑥ 彻底停手>1秒(账已随⑤出1即结)后, 再出手=新刀重钉锚从头起算 ----
t6 = t + 1200.0                # 最后一刀(1900)起 1.2 秒: 满1秒=本轮断, 窗关兜底清账
ts5.feed_monsters([], t6)      # 停窗结算: 清账
t6 += 100.0
ts5.note_strike(t6, side=-1)   # 新一刀: 重新钉锚(侧也重钉)
ts5.note_attack(t6)
t6 += 100.0
ts5.feed_monsters([], t6)      # 才贞1, 不满5
chk('⑥清账后再出手: 锚重钉(侧=-1)', ts5.strike_side() == -1, str(ts5.strike_side()))
chk('⑥新一本账从头: 尚未判死', ts5.dead(t6) == 0)

print('----------------------------------------')
# ---- ⑦ 停机清零(2026-11-22 用户拍板): 攻击时刻也随停机清, 停机后立刻重开不判"正在攻击" ----
ts7 = mk()
t = 1000.0
ts7.note_strike(t, side=1)
ts7.note_attack(t)
t += R
ts7.feed_monsters([], t)       # 打了一贞(出手轮)
ts7.set_run(False)             # 面板停止
chk('⑦停机后 攻击时刻已清', float(ts7._last_attack_t) == 0.0,
    'atk_t=%s' % ts7._last_attack_t)
chk('⑦停机后 attacking=False', ts7.attacking is False)
ts7.set_run(True)              # 停机后立刻(300ms内)点开始
chk('⑦立刻重开: 不拿停机前那刀误算"在攻击"', ts7.attacking is False
    and ts7.is_empty is False and int(ts7._empty_frames) == 0,
    'atk=%s empty=%s frames=%s' % (ts7.attacking, ts7.is_empty, ts7._empty_frames))

print('----------------------------------------')
print('结果: %s / %d 失败' % ('全部通过' if not FAILS else 'FAIL', len(FAILS)))
if FAILS:
    print('失败项: %s' % FAILS)
    sys.exit(1)
print('STRKE_VITAL_WIN_MS=%s (停窗口径来自现成血伤时间门, 未新增尺子)' % STRIKE_VITAL_WIN_MS)
