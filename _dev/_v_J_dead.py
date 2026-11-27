# -*- coding: utf-8 -*-
"""刀J L2: 直接 import 盘上真实 target_state 模块喂场景(规矩第七条 L2=真模块)。
教训落卷: 时间戳必须用真实量级(0=从未出手/从未开轮, 用0起步=全军覆没的假场景)。
核心: 判死只看伤害(假血条恒挂也满贞出1); 松手侧 hit_this_round 双源尺不动; 出1即结等回归。"""
import sys
sys.path.insert(0, r'G:\DeskTools_src')
import target_state as T

BASE = 1_700_000_000_000.0   # 真实量级现钟毫秒
PASS, FAIL = [], []
def ck(name, cond, got=None):
    (PASS if cond else FAIL).append(name + ('' if cond else '  << got=%r' % (got,)))

def mk(miss=5):
    ts = T.TargetState(); ts.set_run(True); ts.set_miss_max(miss); return ts

HP = [(100, 100, 40, 8)]

def round_seq(ts, n, t0, dmg=False, hp=False, atk=True, strike_first=False, extra_roll=True):
    for i in range(n):
        t = t0 + i * 100.0
        if atk:
            ts.note_attack(t)
            if strike_first and i == 0:
                ts.note_strike(t, side=1)
        if hp:
            ts.feed_hp(HP, t)
        if dmg:
            ts.feed_dmg(t, hit=True, dmg_boxes=HP)
        ts.feed_monsters([], t)          # 检测轮驱动(空表也喂), 结算在开盘时
    te = t0 + n * 100.0
    if extra_roll:
        if atk: ts.note_attack(te)
        ts.feed_monsters([], te)
    return te

# A. 核心新尺: 血条恒挂+零伤害+持续出手 → 满5出手贞必判死(旧尺=永不死)
ts = mk(); te = round_seq(ts, 5, BASE, hp=True, strike_first=True)
ck('A 假血条恒挂+无伤害→满贞判死出1', ts.dead(te) == 1, (ts.dead(te), ts._dead_pub_kind))
ck('A2 分类=PHANTOM(血条不染分类)', ts.dead_kind == 'PHANTOM', ts.dead_kind)

# B. 伤害每轮在 → 永不判死(真怪不误杀)
ts = mk(); te = round_seq(ts, 12, BASE, dmg=True, hp=True, strike_first=True)
ck('B 伤害在→不判死', ts.dead(te) == 0, ts.dead(te))

# C. 血条打空3贞后伤害来 → 清零不判死(迟到伤害=本轮证据)
ts = mk(); t = round_seq(ts, 3, BASE, hp=True, strike_first=True, extra_roll=False)
ts.note_attack(t); ts.feed_dmg(t, hit=True, dmg_boxes=HP); ts.feed_monsters([], t)
t2 = t + 100.0; ts.note_attack(t2); ts.feed_monsters([], t2)
ck('C 伤害来→清零不判死', ts.dead(t2) == 0 and ts._empty_frames <= 1, (ts._empty_frames, ts._effective_empty()))

# D. 松手满1秒 → 断轮自动结算; 重开从0(此段不能再note_attack, 否则等于又出手)
ts = mk(); te = round_seq(ts, 3, BASE, strike_first=True, extra_roll=False)
ts.feed_monsters([], te + 1100.0)        # 1.1秒没出手的轮头: 只喂数据不开手
ck('D 断轮自动清账(满1秒必结算)', ts._empty_frames == 0 and ts._strike_ms == 0.0, (ts._empty_frames, ts._strike_ms))

# E. 出1即结: 满贞当帧清账; 结论保持300ms; 到期收回
ts = mk(); te = round_seq(ts, 5, BASE, strike_first=True)      # 尾账在te开盘结算=出1当帧
ck('E 出1当帧即结(账已清)', ts.dead(te) == 1 and ts._empty_frames == 0, (ts.dead(te), ts._empty_frames))
ts.note_attack(te + 150.0)
ck('E2 保持期内(150ms)仍=1', ts.dead(te + 150.0) == 1, ts.dead(te + 150.0))
ts.note_attack(te + 350.0); ts.feed_monsters([], te + 350.0)
ck('E3 过期(350ms)收回=0', ts.dead(te + 350.0) == 0, ts.dead(te + 350.0))

# F. 曾掉伤害→之后只假血条: 满贞出1且=KILL(扩大搜怪方向保住)
ts = mk(); t = round_seq(ts, 2, BASE, dmg=True, strike_first=True, extra_roll=False)
te = round_seq(ts, 5, t, hp=True)
ck('F 假血条不救真死+KILL分类', ts.dead(te) == 1 and ts.dead_kind == 'KILL', (ts.dead(te), ts.dead_kind))

# G. 松手/首攻侧尺回归: 只喂血条 → hit_this_round/has_hp/round_hit 照旧真(双源未动)
ts = mk(); ts.note_attack(BASE); ts.note_strike(BASE, side=1); ts.feed_hp(HP, BASE); ts.feed_monsters([], BASE)
ck('G hit_this_round仍认血条', bool(ts.hit_this_round) and bool(ts.has_hp) and bool(ts.round_hit), (bool(ts.hit_this_round), bool(ts.has_hp), bool(ts.round_hit)))

# H. 走近段(没打第一刀): 出手8轮无伤害也不判死
ts = mk(); te = round_seq(ts, 8, BASE, strike_first=False)
ck('H 未开账不判死', ts.dead(te) == 0, ts.dead(te))

# I. 松手>300ms后=静默轮一个字不碰; 且静默段挂血条【不】清贞(旧尺会清零)
ts = mk(); t = round_seq(ts, 3, BASE, strike_first=True, extra_roll=False)   # 最后按键=+200
f3 = t + 350.0
ts.feed_hp(HP, f3); ts.feed_monsters([], f3)          # 距按键350ms: 出手尺=静默
ts.feed_hp(HP, f3 + 100.0); ts.feed_monsters([], f3 + 100.0)
ck('I 静默轮不计数且血条不清贞(3出手贞+静默≠0/≠满5)', ts._empty_frames == 3 and ts.dead(f3 + 200.0) == 0, (ts._empty_frames, ts.dead(f3 + 200.0)))

# J. 停机清零回归
ts = mk(); te = round_seq(ts, 4, BASE, strike_first=True, extra_roll=False)
ts.set_run(False); ts.set_run(True)
ts.note_attack(te); ts.feed_monsters([], te)
ck('J 停机重开账归零不判死', ts.dead(te) == 0 and ts._empty_frames == 0, ts._empty_frames)

print('== 刀J L2 ==  PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
for p in PASS: print('  [PASS]', p)
for f in FAIL: print('  [FAIL]', f)
sys.exit(1 if FAIL else 0)
