# -*- coding: utf-8 -*-
"""L2: 抽 combat_core.py 盘上真码的换锁三路, 喂现场值跑, 验"给攻击留时间"只拦接管这一路。

口径(用户2026-11-24原话):
  「锁完一次后…只要攻击了就不会换了, 现在换来换去, 都是在攻击前」+「只限在攻击范围内」
  +「判死和自动消框的不在内」
尺: _combat_first_strike_time —— 主线 dt_main:45043 每次 new_target 归零, 真按下攻击键才钉上。

断言(正反都验):
  A 射程内出更近的 + 未出手 + 【没砍过第一刀】→ 不许接管(不换锁)            【新机制:拦】
  B 同上但【砍过第一刀】               → 照样立刻接管                        【反向:放行】
  C 框自动消失满「失帧清怪」 + 没砍过第一刀 → 照样放手换最近                  【豁免1】
  D 判死(is_empty) + 没砍过第一刀           → 照样放手                        【豁免2】
  E 同一只(窗内) + 没砍过第一刀             → 只续坐标, 不算换锁不置new_target 【不误伤】
  F 门内(已出手未判死) 旧行为不变                                                【不碰判死链】
  G 盘上源码确实带了首刀这条判据(不许只改测试不改码)                            【落实核验】
"""
import io
import textwrap
import sys

SRC = r'G:\DeskTools_src\combat_core.py'
T = io.open(SRC, encoding='utf-8').read()
L = T.splitlines()

# ---- 取盘上真码: 从 `_sw = False` 到射程内接管那条腿的 `_sw = True` 结束 ----
i0 = next(n for n, x in enumerate(L) if x.strip() == '_sw = False')
# [2026-11-26 刀6适配] 抽取终点从"接管腿 True 为止"延到 `if _sw:` 之前——
#   盘上新加的同层门段必须一起进 exec: 绿线桩默认 True(同台)时, 下面 A~G 七组结论
#   应一条条不变 = 正向证明刀6闸不伤 11-24 接管闸分毫。
_j = next(n for n, x in enumerate(L) if n > i0 and x.strip() == 'if _sw:')
assert any('射程内接管: 当前锁在范围外' in x for x in L[i0:_j])
assert any('刀6·重梳版' in x for x in L[i0:_j]), '抽取段没包含刀6闸段'
CHUNK = textwrap.dedent('\n'.join(L[i0:_j]))
print('抽到盘上真码 %d 行(行%d~%d, 含刀6闸)' % (_j - i0, i0 + 1, _j))

# ---- G: 判据必须真在码里(不是只写了注释) ----
_g_lines = [x for x in CHUNK.splitlines() if "_combat_first_strike_time" in x and not x.strip().startswith('#')]
assert len(_g_lines) == 1, '盘上首刀判据不是正好一行: %r' % _g_lines
print('G 盘上真码带首刀判据(单独一行, 非注释): %s' % _g_lines[0].strip())

# ---- 桩: 只造这条链用到的东西, 数值全用面板实测现值 ----
FLAT_MISS = 6      # 面板「失帧清怪」现值(实测 config)
TOL = (100, 100)   # lock_tol() = 面板「怪物关联窗」100 换算(按现口径直接给两轴)


class TS:
    def __init__(self, attacking=False, is_empty=False):
        self.attacking = attacking
        self.is_empty = is_empty


class CL:
    @staticmethod
    def lock_tol():
        return TOL


class Self:
    def __init__(self, attacking, is_empty, first_strike, miss, tier):
        self._target_state = TS(attacking, is_empty)
        self._combat_first_strike_time = first_strike
        self._flat_lock_miss_max = FLAT_MISS
        self._b_lock = None
        self._dl_tier = tier
        self._miss = miss
        self.drops = []
        self.frozen_logs = []

    def _lock_frozen(self):
        return bool(self._target_state.attacking) and not bool(self._target_state.is_empty)

    def _lock_frozen_log(self, doing, reason=''):
        self.frozen_logs.append(doing)

    def _locked_entry_miss(self, _old):
        return self._miss

    def _b_lock_drop(self, why):
        self.drops.append(why)

    def _note_phantom_drop(self, *a, **k):
        pass

    def _combat_act(self, *a, **k):
        pass


def run(attacking, is_empty, first_strike, miss, tier, old, tgt):
    """在受控命名空间里 exec 盘上真码, 返回 (换没换, 清锁记录, 拦下记录)。"""
    self = Self(attacking, is_empty, first_strike, miss, tier)
    _old = old
    _tgt = tgt
    _dl = {'tier': tier}
    _new_target = False
    ns = {'self': self, 'combat_logic': CL, '_old': _old, '_tgt': _tgt,
          '_dl': _dl, '_sw': False, '_new_target': _new_target,
          'now_ms': 1000, '_debug_log': lambda *a, **k: None}
    exec(CHUNK, ns)
    return ns['_sw'], self.drops, self.frozen_logs


OLD = (1000, 500)
NEAR = (600, 510)     # 比旧锁近且超出关联窗(差400) = 另一只
FAIL = []


def chk(name, got, want):
    ok = (got == want)
    print('  %s %s: 得到=%s 应为=%s' % ('PASS' if ok else 'FAIL', name, got, want))
    if not ok:
        FAIL.append(name)


# A 未出手+没砍过第一刀 → 不接管
chk('A 射程内接管被挡(首刀未落)', run(False, False, 0, 0, 'in', OLD, NEAR)[0], False)
# B 砍过第一刀 → 放行
chk('B 砍过第一刀后照样立刻接管', run(False, False, 1763000000123, 0, 'in', OLD, NEAR)[0], True)
# C 框消失(满6贞) 没砍过第一刀 → 仍放手(走的是 697 那条腿, _sw=True)
chk('C 框自动消失豁免(不受首刀限制)', run(False, False, 0, FLAT_MISS, 'near', OLD, NEAR)[0], True)
# D 判死 → 清锁出口照走(该腿在本片段之前, 这里验 is_empty 仍判 True 走 694 分支)
chk('D 判死豁免(is_empty 当帧即放手)', run(False, True, 0, 0, 'in', OLD, NEAR)[0], True)
# E 同一只(窗内) 没砍过第一刀 → 不换锁也不该报接管被拦
chk('E 同一只不误伤(续坐标不算换锁)', run(False, False, 0, 0, 'in', OLD, (1020, 505))[0], False)
# F 门内(已出手未判死) 旧行为: 不换、留痕
_sw, _dr, _fz = run(True, False, 1763000000123, 0, 'in', OLD, NEAR)
chk('F 已出手门内仍不换(旧口径没动)', (_sw, bool(_fz)), (False, True))
# 反向对照: 去掉首刀判据时 A 应当变成 True(证明 A 的 False 是这条判据造成的)
NOFS = CHUNK.replace('\n                  and bool(getattr(self, \'_combat_first_strike_time\', 0))', '')
assert _g_lines[0] in CHUNK.splitlines(), '反向对照锚丢失'
NOFS = '\n'.join([x for x in CHUNK.splitlines() if x != _g_lines[0]]) + '\n'
assert not [x for x in NOFS.splitlines() if x.strip().startswith('and bool(getattr')], '反向对照没删掉判据行'
self = Self(False, False, 0, 0, 'in')
ns = {'self': self, 'combat_logic': CL, '_old': OLD, '_tgt': NEAR, '_dl': {'tier': 'in'},
      '_sw': False, '_new_target': False, 'now_ms': 1000, '_debug_log': lambda *a, **k: None}
exec(NOFS, ns)
ns = {'self': self, 'combat_logic': CL, '_old': OLD, '_tgt': NEAR, '_dl': {'tier': 'in'},
      '_sw': False, '_new_target': False, 'now_ms': 1000, '_debug_log': lambda *a, **k: None}
exec(NOFS, ns)
_ok = (ns['_sw'] is True)
print('  %s 反向对照(同场景把首刀判据删掉): 接管=%s 期望True(证明A的False正是这条判据造成的)'
      % ('PASS' if _ok else 'FAIL', ns['_sw']))
if not _ok:
    FAIL.append('反向对照')

print('\n结果: %s' % ('全部通过' if not FAIL else '失败项=%s' % FAIL))
sys.exit(1 if FAIL else 0)
