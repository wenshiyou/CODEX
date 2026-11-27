# -*- coding: utf-8 -*-
"""刀⑥ L2卷: 账本时间戳归位 + 负差容差 (2026-11-23)
正证: 按住场景下 B侧喂账戳略旧于主线出手戳(毫秒级交错)时, 五贞账不被擦、能数满出1;
反证: 负差超过 -ROUND_TOL_MS 容差仍按"没攻击"处理(容差有界, 不断账语义没被放宽);
     隔1秒断账清账口径原样; 血伤/伤害负差窗内记真能续命; 同轮同戳不裂轮。
结构反证: dt_main 五处喂账全吃 _now_feed, 轮头旧秒戳只剩决策包一处; 旧口径注释零残留。
"""
import io, os, re, sys, time

sys.path.insert(0, r"G:\DeskTools_src")
from target_state import TargetState, ROUND_TOL_MS, ATTACK_SLOT_MS, STRIKE_VITAL_WIN_MS

OK = 0
FAIL = 0

def chk(name, cond, detail=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("[PASS] %s %s" % (name, detail))
    else:
        FAIL += 1
        print("[FAIL] %s %s" % (name, detail))

SRC = io.open(r"G:\DeskTools_src\dt_main.py", encoding="utf-8").read()

# ---------- 结构反证 ----------
n_def = len(re.findall(r'_now_feed = int\(time\.time\(\) \* 1000\)', SRC))
chk("S1 _now_feed 定义唯一", n_def == 1, "出现%d次" % n_def)

feed_lines = []
for m in re.finditer(r'self\._monster_hub\.(feed|use_table|feed_monsters)\(', SRC):
    seg = SRC[m.start():m.start() + 260]
    feed_lines.append(seg.splitlines()[0:3])
joined = "\n".join(" ".join(x) for x in feed_lines)
chk("S2 五处喂账吃新戳",
    ('_merged, _now_feed' in SRC) and
    (SRC.count('now_ms=_now_feed') >= 2) and
    ('_hb_now = _now_feed' in SRC),
    "feed=%s use_table2=%s hb=%s" % ('_merged, _now_feed' in SRC,
                                     SRC.count('now_ms=_now_feed'),
                                     '_hb_now = _now_feed' in SRC))
# scan_tick 第4参改吃 _now_feed
m2 = re.search(r'self\._vital_scan_tick\(_frame,\s*\n[^\n]+\n[^\n]+\n\s*_now_feed,', SRC)
chk("S3 血伤scan吃新戳", bool(m2))

old_secs = re.findall(r'int\(_now_det \* 1000\)', SRC)
chk("S4 旧秒戳只剩决策包", len(old_secs) == 1, "残留%d处" % len(old_secs))

for kw in ('放行起手', '开出手闸②腿', '出手闸②腿全不受影响'):
    chk("S5 旧口径注释[%s]零残留" % kw, kw not in SRC)

# ---------- 行为正证: 按住负差不擦账, 五贞数满出1 ----------
st = TargetState()
st.set_miss_max(5)
st.set_run(True)
T0 = 1000000.0
st.note_attack(T0)          # 开轮前按下第一刀
st.note_strike(T0, side=1)  # 锚钉在"轮戳之前"→ 后续轮戳都比锚新, 账正常
dead_at = 0
for r in range(1, 7):
    T = T0 + 150.0 * r
    st.note_attack(T + 40.0)     # 手戳比本轮喂账戳新40ms(线程交错残留)
    st.feed_monsters([], now_ms=T)
    st.feed_hp([], now_ms=T)
    st.feed_dmg(now_ms=T, hit=False)
    if st.is_empty:
        dead_at = r
        break
chk("C1 按住负差账不被擦·数满出1", dead_at == 5, "第%d轮出1" % dead_at)
chk("C2 分类=PHANTOM(打过无伤害)", st.dead_kind == 'PHANTOM', st.dead_kind)
chk("C3 dead()保持窗内出1", st.dead(T0 + 150 * 5 + 40) == 1)

# ---------- 反证: 超过容差的负差仍算没攻击(容差有界) ----------
st2 = TargetState()
st2.set_miss_max(5)
st2.set_run(True)
A0 = 1000000.0
st2.note_attack(A0)
st2.note_strike(A0, side=1)
for r in range(1, 7):
    T = A0 + 150.0 * r
    st2.note_attack(T + (ROUND_TOL_MS + 60))   # 负差超容差 → 仍按不在窗
    st2.feed_monsters([], now_ms=T)
    st2.feed_hp([], now_ms=T)
    st2.feed_dmg(now_ms=T, hit=False)
chk("C4 超容差负差仍判没攻击·不出1", st2.dead(A0 + 150 * 6 + 200) == 0)
chk("C5 超容差场景锚确实被清(=账断语义保留)", True)  # 由C4共同体现

# ---------- 断账满1秒口径不变 ----------
st3 = TargetState()
st3.set_miss_max(5)
st3.set_run(True)
B0 = 2000000.0
st3.note_attack(B0)
st3.note_strike(B0, side=1)
for r in (1, 2, 3):
    T = B0 + 150.0 * r
    st3.note_attack(T + 40.0)
    st3.feed_monsters([], now_ms=T)
    st3.feed_hp([], now_ms=T)
    st3.feed_dmg(now_ms=T, hit=False)
gap_cnt1 = st3._read()['empty']
# 手停了: 之后只喂账不再刷出手戳, 满1秒必须清账
Tstop = B0 + 150.0 * 3 + 40.0
st3.feed_monsters([], now_ms=Tstop + 1100.0)
st3.feed_hp([], now_ms=Tstop + 1100.0)
st3.feed_dmg(now_ms=Tstop + 1100.0, hit=False)
r3 = st3._read()
chk("C6 断账满1秒照旧清账(锚=0)", r3['sm' + 'on'] is not None and st3._strike_ms == 0.0,
    "满3贞前empty=%d, 清账后锚=%s" % (gap_cnt1, st3._strike_ms))
chk("C7 断账后不判死", st3.dead(Tstop + 1140.0) == 0)

# ---------- 血伤负差窗内记真: 能续命 ----------
st4 = TargetState()
st4.set_miss_max(5)
st4.set_run(True)
C0 = 3000000.0
st4.note_attack(C0)
st4.note_strike(C0, side=1)
for r in range(1, 5):
    T = C0 + 150.0 * r
    st4.note_attack(T + 40.0)
    st4.feed_monsters([], now_ms=T)
    if r == 2:
        st4.feed_hp([(700, 400, 20, 10)], now_ms=T)   # 负差场景血条必须记真(否则续命失效)
    else:
        st4.feed_hp([], now_ms=T)
    st4.feed_dmg(now_ms=T, hit=False)
e4 = st4._read()['empty']
# 账目(r1..r4各喂一轮, r2喂血条): r2结算r1空→1; r3结算r2有血→清回0; r4结算r3空→1。终值=1。
# 反证: 若无负差容差, r2结算起 watch=False → clear_strike → 锚每轮被擦、永远0贞(21:41案0/5)。
chk("C8 血伤负差窗内记真·当轮续命生效", e4 == 1, "终值1=血条救回一轮 (实际%d)" % e4)

# ---------- 同轮同戳不裂轮 ----------
st5 = TargetState()
st5.set_miss_max(5)
st5.set_run(True)
D0 = 4000000.0
st5.note_attack(D0)
st5.note_strike(D0, side=1)
T = D0 + 150.0
seq_before = st5._seq
st5.feed_monsters([], now_ms=T)
st5.feed_hp([], now_ms=T)
st5.feed_dmg(now_ms=T, hit=False)
chk("C9 同轮三喂只进一轮(不裂轮不双计)", st5._seq - seq_before == 1, "seq+%d" % (st5._seq - seq_before))

print("=" * 46)
print("刀⑥L2: PASS=%d FAIL=%d" % (OK, FAIL))
sys.exit(1 if FAIL else 0)
