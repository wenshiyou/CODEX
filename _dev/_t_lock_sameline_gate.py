# -*- coding: utf-8 -*-
"""[2026-11-27 用户定稿 L2] 跨层怪【也进锁】——11-26 刀6 那道 cross 硬闸已整段拆除。

框架依据(用户 11-27 原话, 逐条对码):
  「跨层要不要进锁, 这个要看锁的规则来, 当时的情况能锁, 就锁上, 进行跨层, 比如刚好当层没有怪了」
  「锁怪也分好同层的才是直接去打, 不是同层的, 锁了后把坐标转给坐标巡路的, 把人带过去后再接着打」
  「攻击只要管好自己的份内之事」→ 锁 cross 后攻击侧不出手, 交坐标巡路(实装 dt_main:46112/46147)。
旁证(不是新造, 是接通既有设计):
  combat_logic:637 `if lock_tier != 'cross':` 早已预备"锁可以是 cross"(跨层不许照旧位置水平顶着走);
  _roam_feed_goal 说明①(combat_core:1688)「怪目标只来自 B 决策包(锁怪), 且只在该怪 state=cross 时下发」。
顺序不靠本层特判, 由三条现成尺自己管住(见本文件拆闸处注释):
  同层优先=combat_logic:201-204 plane非空不看cross; 跨层候选存在=放大窗(4~6s计时到, :2368/:2287-2292);
  看得见别层=:140「只有放大框才看得见」。

断言(正反双角度):
  A 空锁新建腿: tier 全档(cross/in/out/slope/None) → 照锁           【新口径: cross 也进】
  B 失帧换锁腿: cross → 照换 且 drops=[] (不再有"拦新锁仍清旧锁"那一支)
  C 接管腿: tier='cross' 且同侧更近 → 走②跟上; tier='in' 首刀已落 → 走①接管
  D 判死放手腿: is_empty + cross → 照放照锁
  E 攻击中(_lock_frozen 门内): 任何档都不换、不drop、留拒换痕        【不动好功能】
  F 留痕收边: 不再有 'lockgate'; cross 场景 gate_logs=[] 且 drops=[]  【不静默也不刷屏】
  G1 盘上已无"拦 cross"判据行(反向断言), G1b 无孤儿标记 _sw_from_lost,
  G2 锁链仍 0 处二次算绿线(旧补丁形态不回流), G3 决策层 tier 值集 ⊆ {in,out,slope,cross,None}
  H 反向对照: 把旧闸行塞回去 → cross 立刻变不锁 = 证明"能锁 cross"确由本次拆闸带来, 非巧合。
"""
import io
import re
import sys
import textwrap

SRC = r'G:\DeskTools_src\combat_core.py'
L = io.open(SRC, encoding='utf-8').read().splitlines()

i0 = next(n for n, x in enumerate(L) if x.strip() == '_sw = False')
_j = next(n for n, x in enumerate(L) if n > i0 and x.strip() == 'if _sw:')
assert any('射程内接管: 当前锁在范围外' in x or '接管落锁' in x for x in L[i0:_j])
assert any('跨层也进锁' in x for x in L[i0:_j]), '没抽到 11-27 拆闸定稿段(盘上可能还是旧闸)'
CHUNK = textwrap.dedent('\n'.join(L[i0:_j]))
print('抽到盘上真码 %d 行(行%d~%d, 含拆闸定稿段)' % (_j - i0, i0 + 1, _j))

# ★[2026-11-27 ②a-2] "门外同一只续坐标"那条腿在 `if _sw:` 【之后】, CHUNK 截不到 → 再抽一段全链,
#   专供跟框两项用(其余各腿沿用原 CHUNK, 结果逐条不变)。切到下面那条 11-20 退役注释为止。
_k = next(n for n, x in enumerate(L) if n > i0 and '这里原来维护 _b_lock_last_seen_ms' in x)
CHUNK_FULL = textwrap.dedent('\n'.join(L[i0:_k]))
print('全链片段 %d 行(含 if _sw 的新锁腿与续坐标腿)' % (_k - i0))

# ---- G1: 反向断言——盘上不再有任何"拦 cross 进锁"的判据行 ----
_gate = [x.strip() for x in CHUNK.splitlines()
         if x.strip().startswith('if _sw') and "'cross'" in x and '_dl' in x]
assert not _gate, '盘上还留着拦 cross 的判据行: %r' % _gate
assert not any("'cross'" in x.strip() and not x.strip().startswith('#')
               for x in CHUNK.splitlines()), '锁链非注释处仍在点 cross 拦锁'
print('G1 反证: 锁链 0 处拦 cross OK')
_orph = [x.strip() for x in CHUNK.splitlines() if '_sw_from_lost' in x and not x.strip().startswith('#')]
assert not _orph, '闸拆了但孤儿标记还在: %r' % _orph
print('G1b 反证: _sw_from_lost 标记已随闸退役 OK')

# ---- G2: 反证——锁层不二次算绿线(好功能不许回流) ----
for _dead in ('_monster_same_greenline', '_roam_monster_same_line'):
    _hits = [x.strip() for x in CHUNK.splitlines() if _dead in x and not x.strip().startswith('#')]
    assert not _hits, '锁链里还有二次算绿线的代码: %r' % _hits
print('G2 反证: 整段锁链 0 处调绿线尺(只消费结论) OK')

# ---- G3: 决策层 tier 值集 ----
_t = io.open(r'G:\DeskTools_src\combat_logic.py', encoding='utf-8').read()
_vals = set(re.findall(r"tier='(\w+)'", _t))
assert _vals <= {'in', 'out', 'slope', 'cross'}, '决策层冒出未知层档: %s' % sorted(_vals)
assert 'cross' in _vals
print('G3 决策层 tier 值集=%s OK' % sorted(_vals))

FLAT_MISS = 6
TOL = (100, 100)
PX = 500          # 人在这; OLD=1000(右侧远) NEAR=600(右侧近) → 同侧更近, 该跟


class TS:
    def __init__(self, attacking=False, is_empty=False):
        self.attacking = attacking
        self.is_empty = is_empty


class CL:
    """★[2026-11-27 配对尺收口后] combat_logic 替身: 判"是不是同一只"的尺不再在卷里重抄,
    直接转发真模块(章程 L2: 用真实模块、真值判), 并把真模块的窗钉成本卷 TOL ——
    这样段里 `combat_logic.in_lock_window(...)` 与本卷常量同源同值, 不会出现两套答案。"""
    pass


sys.path.insert(0, r'G:\DeskTools_src')
import combat_logic as _real                      # noqa: E402

_real.set_lock_win(TOL[0])
CL.lock_tol = staticmethod(_real.lock_tol)
CL.in_lock_window = staticmethod(_real.in_lock_window)
CL.boxes_in_lock_window = staticmethod(_real.boxes_in_lock_window)
assert _real.lock_tol() == TOL, '真模块窗值没钉成 TOL: %s' % (_real.lock_tol(),)


class Self:
    def __init__(self, attacking, is_empty, first_strike, miss):
        self._target_state = TS(attacking, is_empty)
        self._combat_first_strike_time = first_strike
        self._flat_lock_miss_max = FLAT_MISS
        self._b_lock = None
        self._miss = miss
        self.drops = []
        self.frozen_logs = []
        self.gate_logs = []

    def _lock_frozen(self):
        return bool(self._target_state.attacking) and not bool(self._target_state.is_empty)

    def _lock_frozen_log(self, doing, reason=''):
        self.frozen_logs.append(doing)

    def _locked_entry_miss(self, _old):
        return self._miss

    def _b_lock_drop(self, why):
        self.drops.append(why)

    def _rlog_throttle(self, key, msg, interval_ms=700, color=None, log='combat'):
        self.gate_logs.append(key)

    def _combat_act(self, *a, **k):
        pass


def run(attacking, is_empty, first_strike, miss, tier, old, tgt, chunk=None, merged=None):
    self = Self(attacking, is_empty, first_strike, miss)
    ns = {'self': self, 'combat_logic': CL, '_old': old, '_tgt': tgt, 'px': PX,
          '_dl': {'tier': tier}, '_sw': False, '_new_target': False, 'now_ms': 1000,
          # ★[2026-11-27 ②a-2] 段里新增的"锁跟框"要读当贞怪表 → 默认空表=旧行为逐条不变(不改变上面各腿结果)
          'merged': list(merged or []),
          '_debug_log': lambda *a, **k: None}
    exec(chunk or CHUNK, ns)
    return ns['_sw'], self.drops, self.frozen_logs, self.gate_logs, self._b_lock


OLD = (1000, 500)
NEAR = (600, 510)
FAIL = []


def chk(name, got, want):
    ok = (got == want)
    print('  %s %s: 得到=%s 应为=%s' % ('PASS' if ok else 'FAIL', name, got, want))
    if not ok:
        FAIL.append(name)


# A 空锁新建腿: 全档照锁(cross 不再被拦)
for _tv in ('cross', 'in', 'out', 'slope', None):
    chk('A tier=%s → 锁上' % _tv, run(False, False, 0, 0, _tv, None, NEAR)[:2], (True, []))
# B 失帧换锁腿: cross 照换, 且不再有"清旧锁半边"(整支已退役)
chk('B cross → 照换且不drop', run(False, False, 0, FLAT_MISS, 'cross', OLD, NEAR)[:2], (True, []))
for _tv in ('in', 'slope'):
    chk('B tier=%s → 照换' % _tv, run(False, False, 0, FLAT_MISS, _tv, OLD, NEAR)[0], True)
# C 接管腿两条口: ①射程内已出首刀 ②同侧更近
chk('C cross 同侧更近 → 走②跟上', run(False, False, 0, 0, 'cross', OLD, NEAR)[0], True)
chk('C in 首刀已落 → 走①接管', run(False, False, 1763000000123, 0, 'in', OLD, NEAR)[0], True)
chk('C cross 同侧但更远 → 不跟(锁不漂)', run(False, False, 0, 0, 'cross', NEAR, OLD)[0], False)
# D 判死放手腿
chk('D is_empty+cross → 放旧锁上新', run(False, True, 0, 0, 'cross', OLD, NEAR)[0], True)
# E 攻击中门内: 一切不换
_sw, _dr, _fz, _gl = run(True, False, 1763000000123, 0, 'cross', OLD, NEAR)[:4]
chk('E 已出手门内: 不换+留拒换痕', (_sw, bool(_fz), _dr), (False, True, []))
# F cross 场景不再产生闸日志/清锁
chk('F cross 无 lockgate 痕', run(False, False, 0, FLAT_MISS, 'cross', OLD, NEAR)[3], [])
chk('F in 也无痕', run(False, False, 0, FLAT_MISS, 'in', OLD, NEAR)[3], [])

# I ②a-2 锁跟框(用户11-27定稿「禁止沿用出手时刻的旧点」): 决策这帧的点不在锁的框里,
#   但锁上那只自己的框还在当贞表里 → 坐标照框刷, 不换怪、不置 new_target、不清任何账。
_BXF = lambda cx, cy: (cx - 10, cy - 30, cx + 10, cy)     # 工程口径: X=水平中心, Y=框底边(脚)
_FBOX = _BXF(1040, 520)                                   # 中心(1040,520) 在 OLD(1000,500) 的 100 方框内
_CROSS = (200, 500)                                       # 人=500: 跨侧且超窗 → 接管两条口都不成立
chk('I 攻击中门内: 锁点照当贞框刷', run(True, False, 1763000000123, 0, 'cross', OLD, NEAR, merged=[_FBOX])[4], (1040, 520))
chk('I 门内跟框: 不换锁+不drop', run(True, False, 1763000000123, 0, 'cross', OLD, NEAR, merged=[_FBOX])[:2], (False, []))
chk('I 门外(跨侧超窗): 锁点照当贞框刷',
    run(False, False, 0, 0, 'out', OLD, _CROSS, merged=[_FBOX], chunk=CHUNK_FULL)[4], (1040, 520))
_r = run(False, False, 0, 0, 'out', OLD, _CROSS, merged=[_BXF(300, 500)], chunk=CHUNK_FULL)
chk('I 反向: 窗内没它的框 → 不刷且留"锁不漂"痕', (_r[4], 'lockdrift' in _r[3]), (None, True))
chk('I 反向: 当贞空表(没检出) → 绝不瞎刷',
    run(False, False, 0, 0, 'out', OLD, _CROSS, chunk=CHUNK_FULL)[4], None)

# H 反向对照: 把旧闸两行塞回原位置(CHUNK 段尾正好就是 `if _sw:` 之前) → cross 立刻不锁
_old_gate = "if _sw and _dl.get('tier') == 'cross':\n    _sw = False\n"
REGATE = CHUNK + "\n" + _old_gate
_sw2, _dr2 = run(False, False, 0, 0, 'cross', None, NEAR, chunk=REGATE)[:2]
chk('H 反向: 装回旧闸 → cross 不锁', (_sw2, _dr2), (False, []))
_sw3 = run(False, False, 0, 0, 'in', None, NEAR, chunk=REGATE)[0]
chk('H 对照: 装回旧闸 tier=in 仍照锁', _sw3, True)

print('\n结果: %s' % ('全部通过' if not FAIL else '失败项=%s' % FAIL))
sys.exit(1 if FAIL else 0)
