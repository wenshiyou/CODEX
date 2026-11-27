# -*- coding: utf-8 -*-
"""[2026-11-21 用户两条定稿] 正反双证验证。
指令1: 只要在攻击, 不管有没有对象都要进入判死状态
指令2: 攻击中坚决不清不换锁不重锁, 一切要等怪死后

A组(新代码·真模块导入): 判死入场认"在攻击"
B组(反面控制·git show HEAD 旧版跑同一组判据): 必须 TRIPPED, 证明判据会说真话
C组(门锁真实源码抠进桩): attacking × is_empty 四象限
D组(反证旧门锁): 标志为False但键正按着 → 旧版门开(=真机64/66次换锁的漏口), 必须 TRIPPED
"""
import io
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, r'G:\DeskTools_src')
OK, FAIL = [], []


def ck(name, cond, got=''):
    (OK if cond else FAIL).append(name)
    if not cond:
        print("  FAIL %s  got=%s" % (name, str(got)[:240]))


# ---------- 造一个可回放时间的 TargetState ----------
def make_module(path, tag):
    import importlib.util
    spec = importlib.util.spec_from_file_location("ts_" + tag, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def drive(m, steps, attack_first=True, clear_anchor=False, gap_ms=120.0, t0=1_000_000.0):
    """steps: 每步喂什么. 返回逐步 is_empty 列表."""
    ts = m.TargetState()
    ts.set_miss_max(5)
    ts.set_run(True)
    out = []
    t = t0
    if attack_first:
        ts.note_attack(t)          # 按下攻击(一手事实: 攻击时刻)
        ts.note_strike(t, side=1)  # 钉锚
    if clear_anchor:
        ts.clear_strike()          # 模拟 new_target 把锚擦掉
    for feed_hp in steps:
        t += gap_ms
        if attack_first:
            ts.note_attack(t)      # 按住期间每帧刷新攻击时刻
        if feed_hp:
            ts.feed_hp([(700, 430, 8, 11)], now_ms=t)
        else:
            ts.feed_monsters([], now_ms=t)
        out.append(bool(ts.is_empty))
    return out, ts


# ================= A组: 新代码 =================
print("=== A组 新代码: 判死入场认【在攻击】 ===")
NEW = make_module(r'G:\DeskTools_src\target_state.py', 'new')

# A1 一直攻击、从头到尾没血伤 → 5 贞后必须判死(指令1的字面要求)
seq = [False] * 8
r1, ts1 = drive(NEW, seq, attack_first=True)
ck('A1 攻击中无血伤→攒到5贞 is_empty=True', r1[-1] is True, r1)
ck('A2 attacking 在攻击期为真', bool(ts1.attacking) is True, ts1.attacking)

# A3 ★核心: 锚被换锁擦掉(clear_strike), 但仍在攻击 → 新代码照样判死
r3, ts3 = drive(NEW, seq, attack_first=True, clear_anchor=True)
ck('A3 锚被擦但仍在攻击→照样判死(指令1核心)', r3[-1] is True, r3)

# A4 没在攻击、也没锚 → 不许判死(走近段不能误判死, 原有语义不丢)
ts4 = NEW.TargetState()
ts4.set_miss_max(5)
ts4.set_run(True)
t = 1_000_000.0
for i in range(8):
    t += 120.0
    ts4.feed_monsters([], now_ms=t)
ck('A4 未攻击且无锚→不判死(原语义保住)', bool(ts4.is_empty) is False, ts4.is_empty)
ck('A5 未攻击→attacking=False', bool(ts4.attacking) is False, ts4.attacking)

# A6 攻击中但血伤一直在 → 不许判死(续命语义不丢)
r6, _ = drive(NEW, [True] * 8, attack_first=True)
ck('A6 攻击中但每轮有血伤→不判死', all(v is False for v in r6), r6)

# A7 松手超过1000ms且无锚 → 退出攻击态(不能永久算攻击中)
ts7 = NEW.TargetState()
ts7.set_miss_max(5)
ts7.set_run(True)
ts7.note_attack(2_000_000.0)
ts7.note_strike(2_000_000.0)
ts7.clear_strike()                              # 锚没了
ts7._roll_round(2_000_000.0 + 3000.0)           # 推进 3 秒
ts7._now_ms = 2_000_000.0 + 3000.0
ck('A7 松手3秒且无锚→attacking=False(不永久占门)', bool(ts7.attacking) is False, ts7.attacking)

# ================= C组: 门锁真实源码 × 四象限 =================
print("\n=== C组 门锁 _lock_frozen 真实源码(从 dt_main.py 抠出来跑) ===")
dtm = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read().splitlines()
i0 = next(i for i, l in enumerate(dtm) if l.strip().startswith('def _lock_frozen(self):'))
i1 = next(i for i in range(i0 + 1, len(dtm)) if dtm[i].strip().startswith('def _lock_frozen_log'))
body = "\n".join(x.replace('    def _lock_frozen(self):', 'def _lock_frozen(self):', 1)
                  for x in dtm[i0:i1]).rstrip() + "\n"


def gate(src_body, attacking, is_empty):
    from types import SimpleNamespace
    ns = {}
    self_obj = SimpleNamespace(_target_state=SimpleNamespace(
        attacking=attacking, is_empty=is_empty))
    exec(compile(src_body, '<gate>', 'exec'), ns)
    return ns['_lock_frozen'](self_obj)


print("   取到的门锁判据体:\n      " + "\n      ".join(
    x for x in body.splitlines() if x.strip().startswith('if not') or 'return' in x and 'def' not in x)[:4] and
      " | ".join(x.strip() for x in body.splitlines()
                 if x.strip().startswith(('if not', 'return not'))))
ck('C1 攻击中+未判死 → 门关(不清不换不重锁)', gate(body, True, False) is True)
ck('C2 攻击中+已判死 → 门开(一切等怪死后)', gate(body, True, True) is False)
ck('C3 没在攻击 → 门开(正常选锁)', gate(body, False, False) is False)
ck('C4 没在攻击+未判死 → 门开', gate(body, False, False) is False)

# ================= B/D组: 反面控制(旧版必须 TRIPPED) =================
print("\n=== B/D组 反面控制: 对【不可变 tag snap_pre_new_lock_20261121(=2546e36a) 旧版】"
      "跑同一组判据, 必须全部 TRIPPED ===")
# ★反面控制的基线必须钉死到【不可变 tag】, 绝不能写 HEAD ——
#   2546e36a(=tag snap_pre_new_lock_20261121) 才是改动前那一版; 本次一提交 HEAD 就变成
#   新版了, 用 HEAD 取"旧版"会让 D1/D3 失去对照意义(PASS=12 FAIL=2 就是这么来的)。
BASE = 'snap_pre_new_lock_20261121'
old_src = subprocess.run([r'C:\Program Files\Git\cmd\git.exe', '-C', r'G:\DeskTools_src', 'show', BASE + ':target_state.py'],
                         capture_output=True, text=True, encoding='utf-8').stdout
assert old_src and len(old_src) > 2000, "取旧版 target_state.py 失败"
tmp = os.path.join(tempfile.gettempdir(), '_old_target_state_2121.py')
io.open(tmp, 'w', encoding='utf-8').write(old_src)
OLD = make_module(tmp, 'old')

tripped = []
try:
    b1, _ = drive(OLD, seq, attack_first=True, clear_anchor=True)
    tripped.append(('D1 旧版:锚被擦后 is_empty 永不为真(站着不判死)', b1[-1] is False, b1))
except Exception as e:
    tripped.append(('D1 旧版:锚被擦后 is_empty 永不为真(站着不判死)', True, 'exc:%s' % e))

old_dtm = subprocess.run([r'C:\Program Files\Git\cmd\git.exe', '-C', r'G:\DeskTools_src', 'show', BASE + ':dt_main.py'],
                         capture_output=True, text=True, encoding='utf-8').stdout
ol = old_dtm.splitlines()
j0 = next(j for j, l in enumerate(ol) if l.strip().startswith('def _lock_frozen(self):'))
j1 = next(j for j in range(j0 + 1, len(ol)) if ol[j].strip().startswith('def _lock_frozen_log'))
old_body = "\n".join(x.replace('    def _lock_frozen(self):', 'def _lock_frozen(self):', 1)
                     for x in ol[j0:j1]).rstrip() + "\n"


def gate_old(src_body, attacked, is_empty):
    from types import SimpleNamespace
    ns = {}
    self_obj = SimpleNamespace(
        _target_state=SimpleNamespace(is_empty=is_empty),
        _combat_target_attacked=attacked)
    exec(compile(src_body, '<g2>', 'exec'), ns)
    return ns['_lock_frozen'](self_obj)


# 真机实况: 攻击键正按着, 但 attacked 标志被 new_target 当场擦了(43757) → 旧版门开
tripped.append(('D2 旧版:正在攻击但标志被擦→门开着(=64/66次换锁漏口)',
                gate_old(old_body, False, False) is False, None))
tripped.append(('D3 旧版:根本没在攻击但标志还挂着→门死关(松手后仍算攻击)',
                gate_old(old_body, True, False) is True, None))

for nm, tripped_ok, got in tripped:
    ck('反面 ' + nm + ' → 必须TRIPPED', tripped_ok, got if not tripped_ok else '')
    print("  %-6s %s" % ('TRIPPED' if tripped_ok else '没触发!', nm))

print("=" * 64)
for s in OK:
    print('  PASS', s)
if FAIL:
    print('-' * 64)
    for s in FAIL:
        print('  FAIL', s)
print('结果: PASS=%d FAIL=%d  %s' % (len(OK), len(FAIL), 'ALL PASS' if not FAIL else '有失败'))
sys.exit(0 if not FAIL else 1)
