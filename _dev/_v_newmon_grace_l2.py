# -*- coding: utf-8 -*-
"""L2 自检卷(2026-11-25 重写): 空打分档「新怪多宽限一贞」落在【判死计贞尺】上

沿革: 11-24 那版验的是 dt_main._vital_boxes 的 +1(血条缓存框多留一贞)。经全工程扫下游证实
      那根尺只剩显示(透传参数/证据标签/停因诊断), 判死从不认血条 → 该支线从未生效, 已撤。
      现在门限走 target_state.empty_gate(): 本轮没掉过伤害=新怪→面板N+1贞; 掉过=打过的怪→N贞。

做法(章程·证据先于结论): 不抄代码、不用等价实现——盘上抽出 _vital_boxes 真码 exec 验"回到面板值";
判死侧一律喂【真 target_state.TargetState】, 每步对照预期贞数; 另加三条反向对照。
跑法: & 'G:\\conda\\envs\\yolo26\\python.exe' -X utf8 _dev\\_v_newmon_grace_l2.py
"""
import io
import json
import os
import re
import sys
import textwrap
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import target_state as _ts_mod  # noqa: E402  真模块, 判死链现役实现

DT = os.path.join(ROOT, 'dt_main.py')
CC = os.path.join(ROOT, 'combat_core.py')
TS = os.path.join(ROOT, 'target_state.py')
CFG = os.path.join(ROOT, 'data', 'fight_potion_config.json')

ok, bad = [], []


def chk(name, cond, detail=''):
    (ok if cond else bad).append('%s %s%s' % ('PASS' if cond else 'FAIL', name,
                                              ('' if not detail else ' | ' + detail)))


def lines_of(p):
    with io.open(p, 'r', encoding='utf-8') as f:
        return f.read().split('\n')


def grab_func(path, fname):
    """从盘上真文件整段抽出 def fname(self): 的函数体原文(跑的就是现役码)."""
    L = lines_of(path)
    st = None
    for i, ln in enumerate(L):
        if ln.strip().startswith('def %s(' % fname):
            st = i
            break
    if st is None:
        raise RuntimeError('没抽到 %s' % fname)
    ind = len(L[st]) - len(L[st].lstrip())
    en = st + 1
    while en < len(L):
        s = L[en]
        if s.strip() and (len(s) - len(s.lstrip())) <= ind and not s.strip().startswith('@'):
            break
        en += 1
    return textwrap.dedent('\n'.join(L[st:en])), st + 1, en


def is_code(l):
    t = l.strip()
    return bool(t) and not t.startswith('#')


# ============ 面板真值(不造数) ============
try:
    with io.open(CFG, 'r', encoding='utf-8') as f:
        N = max(1, int(json.load(f).get('vital_miss_max') or 5))
except Exception as e:
    chk('S0 读面板真值 vital_miss_max', False, repr(e))
    N = 5
GATE_NEW = N + 1          # 新怪档
chk('S0 面板真值=%d → 新怪档应=%d / 打过的怪应=%d' % (N, GATE_NEW, N), True)


def fresh():
    """真 TargetState, 开机+给目标, 面板值按真值注入(唯一注入口 set_miss_max)."""
    t = _ts_mod.TargetState()
    t.set_miss_max(N)
    t.set_run(True)
    t.set_target((100, 200))
    return t


def swing(t, base, rnd, dmg=False):
    """过一贞: 按住攻击 + 怪表正常 + 伤害按 dmg."""
    _t = base + rnd * 100.0          # 轮容差 ROUND_TOL_MS=50 → 100ms/贞
    t.note_strike(now_ms=_t)
    t.note_attack(now_ms=_t)
    t.feed_monsters([(95, 195, 115, 215, 0.9)], now_ms=_t)
    t.feed_dmg(hit=dmg, now_ms=_t)
    return _t


# ---------- ① 正面: 新怪(全程无伤害) → 第 N+1 贞才出1 ----------
ts = fresh()
_t0 = time.time() * 1000.0
ts.note_strike(now_ms=_t0)
ts.note_attack(now_ms=_t0)
hit_r = None
for r in range(1, N + 5):
    _t = swing(ts, _t0, r)
    if ts.dead(now_ms=_t):
        hit_r = r
        break
chk('A1 新怪(没掉过伤害)满贞=%d(面板%d+1) 才出1' % (GATE_NEW, N), hit_r == GATE_NEW,
    '实际第%s贞出1 账=%s' % (hit_r, ts.snapshot().get('empty_frames')))
chk('A2 分类仍走同一把尺=PHANTOM', ts.dead_kind == 'PHANTOM', str(ts.dead_kind))
chk('A3 结论只从 dead() 一个出口(没开第二个信号)', ts.is_empty is True)

# ---------- ② 正面: 打过的怪(掉过伤害) → 面板 N 贞原样 ----------
ts = fresh()
_t0 = time.time() * 1000.0
ts.note_strike(now_ms=_t0)
ts.note_attack(now_ms=_t0)
swing(ts, _t0, 1)
swing(ts, _t0, 2, dmg=True)                 # 掉一次伤害 → _ever_dmg=True
chk('A4 掉伤害后 empty_gate() 收回面板值%d' % N, ts.empty_gate() == N, str(ts.empty_gate()))
chk('A5 掉伤害同帧账已清零(门限收紧不可能误判死)',
    int(ts.snapshot().get('empty_frames')) == 0, str(ts.snapshot().get('empty_frames')))
hit_r = None
for r in range(3, N + 6):
    _t = swing(ts, _t0, r)
    if ts.dead(now_ms=_t):
        hit_r = r
        break
chk('A6 打过的怪满贞=%d(无伤害从第3贞起计%d贞后出1)' % (N, N), hit_r == 2 + N,
    '实际第%s贞出1 账=%s' % (hit_r, ts.snapshot().get('empty_frames')))
chk('A7 分类=KILL(掉过伤害)', ts.dead_kind == 'KILL', str(ts.dead_kind))

# ---------- ③ 正面: 停手满1秒再打 = 又算新怪 ----------
ts = fresh()
_t0 = time.time() * 1000.0
ts.note_strike(now_ms=_t0)
ts.note_attack(now_ms=_t0)
swing(ts, _t0, 1)
swing(ts, _t0, 2, dmg=True)                 # 先打成"打过的怪"
_t = _t0 + 200.0 + 1200.0                   # 距最后一次出手满 1.2 秒(=真停手, 超 STRIKE_VITAL_WIN_MS)
# ★入口②要靠检测帧推着才结算: _roll_round 只在 feed_* 里跑, 停手期间一帧不喂=时间不倒流, 清不了账。
ts.feed_monsters([(95, 195, 115, 215, 0.9)], now_ms=_t)
ts.feed_dmg(hit=False, now_ms=_t)
ts.dead(now_ms=_t)
chk('A8 停手满1秒 clear_strike 把 _ever_dmg 清回假 → 自动又算新怪', ts.empty_gate() == GATE_NEW,
    'gate=%s kind=%s' % (ts.empty_gate(), ts.dead_kind))
_t1 = _t + 500.0                            # 越过结论保持期(一刀间隔300ms)再打第一刀, 否则保持期内恒见1
ts.note_strike(now_ms=_t1)
ts.note_attack(now_ms=_t1)
hit_r = None
_snap_fire = None
for k in range(1, N + 6):
    _t = _t1 + k * 100.0
    ts.note_attack(now_ms=_t)
    ts.feed_monsters([(95, 195, 115, 215, 0.9)], now_ms=_t)
    ts.feed_dmg(hit=False, now_ms=_t)
    if ts.dead(now_ms=_t):
        hit_r, _snap_fire = k, ts.snapshot()
        break
# ★断言按【账】不按【循环轮次】: 再开第一刀落在进行中的一贞里, 那一贞也会被记一笔空账,
#   所以"第几轮"会比 A1 少一; 用户要的是"新怪认打空多给一贞"= 出1那贞的账必须是 面板+1。
chk('A9 隔一秒再打又算新怪: 出1那贞的账=%d(面板%d+1) 而不是 %d' % (GATE_NEW, N, N),
    _snap_fire is not None and int(_snap_fire.get('empty_frames')) == GATE_NEW,
    '第%s轮循环出1 账=%s 门限=%s kind=%s' % (hit_r, _snap_fire and _snap_fire.get('empty_frames'),
                                          _snap_fire and _snap_fire.get('miss_max'), ts.dead_kind))

# ---------- ④ 正面: 回显与文案跟着判据 ----------
ts = fresh()
chk('A10 snapshot 回显的 miss_max=有效门限(新怪时%d)' % GATE_NEW,
    int(ts.snapshot().get('miss_max') or -1) == GATE_NEW, str(ts.snapshot().get('miss_max')))
ts.note_strike(now_ms=time.time() * 1000.0)
ts.note_attack(now_ms=time.time() * 1000.0)
ts.feed_dmg(hit=True, now_ms=time.time() * 1000.0)
chk('A11 掉伤害后回显立刻回面板值%d(面板不会出现 满%d/%d 判死=否 的误读)' % (N, N, N),
    int(ts.snapshot().get('miss_max') or -1) == N, str(ts.snapshot().get('miss_max')))

# ---------- ⑤ 撤段核验: _vital_boxes 回到只看面板 N 贞 ----------
SRC, A, B = grab_func(DT, '_vital_boxes')
chk('A12 抽到盘上现役 _vital_boxes(%d~%d行)' % (A, B), 'def _vital_boxes(self):' in SRC)
BOX = [(10, 20, 30, 8)]
LOGS = []


def mk(miss, n_max):
    ns = {}
    exec(compile(SRC, '<盘上_vital_boxes>', 'exec'),
         {'_debug_log': lambda m, *a, **k: LOGS.append(str(m))}, ns)

    class S(object):
        pass
    s = S()
    s._vital_miss_max = n_max
    s._vital_miss_count = miss
    s._vital_last_boxes = list(BOX)
    s._b_lock = (100, 200)
    s._target_state = fresh()
    return ns['_vital_boxes'], s


f, s = mk(N - 1, N)
chk('A13 血条失帧%d(<面板%d) → 框还在(主尺未动)' % (N - 1, N), f(s) == BOX, str(s._vital_last_boxes))
del LOGS[:]
f, s = mk(N, N)
chk('A14 血条失帧满面板%d → 当场清空(11-24的+1已撤, 不再多撑一贞)' % N,
    f(s) == [] and s._vital_last_boxes == [], str(s._vital_last_boxes))
chk('A15 宽限日志已撤 → _vital_boxes 一条不打', LOGS == [], str(LOGS))
_dt = lines_of(DT)
_resid = [i + 1 for i, l in enumerate(_dt)
          if is_code(l) and '_debug_log' in l and '新怪宽限' in l]
_ever = [i + 1 for i, l in enumerate(_dt) if is_code(l) and 'ever_hp' in l]
chk('A16 全工程扫残留: 代码里 [新怪宽限] 日志与 ever_hp 读点均为0(仅存撤除说明文字)',
    _resid == [] and _ever == [], '宽限日志行=%s ever_hp行=%s' % (_resid, _ever))

# ---------- ⑥ 合并核验: combat_core 不再自己数面板值 ----------
_cc = lines_of(CC)
_own = [i + 1 for i, l in enumerate(_cc) if is_code(l) and '_vital_miss_max' in l]
chk('A17 combat_core 起手资格已改读唯一出口(代码里自读面板=%d处)' % len(_own), _own == [], str(_own))
_mg = [l.strip() for l in _cc if is_code(l) and '_atk_watch_frames >=' in l]
chk('A18 该处调的就是 target_state.empty_gate()',
    len(_mg) == 1 and 'empty_gate()' in _mg[0], _mg[0] if _mg else '没找到')

# ---------- ⑦ 保留核验: f727db02 的另一半(新锁复位)不能被删错 ----------
_seg = ''
_ln = 0
for i, l in enumerate(_cc):
    if 'self._combat_act("锁怪", "lock")' in l:
        _seg, _ln = '\n'.join(_cc[i:i + 12]), i + 1
        break
chk('A19 新锁复位 _vital_miss_count=0 仍在(该账有活消费: 累加/读/出手清)',
    '_vital_miss_count = 0' in _seg and '_lock_miss_run = 0' in _seg,
    'combat_core 第%d行起' % _ln)

# ---------- ⑧ 机制唯一: 门限只在一个地方算 ----------
_ts = lines_of(TS)
_gate_def = [i + 1 for i, l in enumerate(_ts) if l.strip().startswith('def empty_gate')]
_cmp = [i + 1 for i, l in enumerate(_ts)
        if is_code(l) and re.search(r'>=\s*(?:int\(self\._miss_max|self\.empty_gate\(\))', l)]
_raw = [i + 1 for i, l in enumerate(_ts) if is_code(l) and 'int(self._miss_max or 1)' in l]
chk('A20 门限算点全模块唯一(只一个 def empty_gate)', len(_gate_def) == 1, str(_gate_def))
chk('A21 两处比较口(结算/实时)都调 empty_gate(), 没有第三处自己比面板值',
    len(_gate_def) == 1 and len(_cmp) == 2 and
    all('empty_gate()' in _ts[i - 1] for i in _cmp),
    '定义=%s 比较口=%s' % (_gate_def, _cmp))
chk('A22 裸面板算式 int(self._miss_max or 1) 只剩算点内部一处',
    len(_raw) == 1 and bool(_gate_def) and _raw[0] > _gate_def[0], str(_raw))

# ---------- ⑨ 反向对照: 若把分档退回旧口径(面板原样), 新怪应第N贞就出1 ----------
ts = fresh()
_t0 = time.time() * 1000.0
ts.note_strike(now_ms=_t0)
ts.note_attack(now_ms=_t0)
_old_hit = None
for r in range(1, N + 4):
    _t = swing(ts, _t0, r)
    # 对照的是【改前的判死出口算式】: _effective_empty() >= 面板值(快照里就是它, 含当贞实时一笔);
    # 原写法拿 _empty_frames 裸值比, 那本账要下一贞才结算, 会人为慢一贞、把对照证歪。
    if int(ts.snapshot().get('empty_frames')) >= N:
        _old_hit = r
        break
chk('A23 反向对照: 不带分档时新怪第%d贞就够(=改前行为, 证明这一贞确实是新加的)' % N,
    _old_hit == N, '旧判据第%s贞' % _old_hit)

print('=' * 78)
print('面板真值=%d | 新怪档=%d贞 | 打过的怪=%d贞 | 门限算点 target_state.empty_gate()' % (N, GATE_NEW, N))
for r in ok:
    print('  ' + r)
for r in bad:
    print('  ' + r)
print('-' * 78)
print('结论: %d/%d 通过' % (len(ok), len(ok) + len(bad)))
sys.exit(1 if bad else 0)
