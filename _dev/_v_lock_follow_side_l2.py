# -*- coding: utf-8 -*-
"""[2026-11-27] L2 验收: 锁跟着框动(同侧超窗跟上 / 跨侧仍维持旧锁)。

为什么不学老卷手写一个 would_drift_blocked(): 那样算的是"我以为的判据",
代码改了它也不会红(_verify_lock_drift_handover 的 E2/E3/E4 就是这种空过)。
本卷把 combat_core._publish_combat_decision 里【那条接管腿的判据原文】用 AST
抠出来, 直接 eval 真表达式 —— 代码一改, 断言立刻跟着变。

尺子全部吃真值: 关联窗 = combat_logic.lock_tol()(面板 怪物关联窗=100)。
"""
import ast
import io
import os
import sys

SRC = r'G:\DeskTools_src'
sys.path.insert(0, SRC)

import combat_logic            # noqa: E402
import combat_core             # noqa: E402
from combat_core import CombatCoreMixin   # noqa: E402

ok = fail = 0
bad = []


def ck(name, cond, detail=''):
    global ok, fail
    if cond:
        ok += 1
        print('PASS  %s %s' % (name, detail))
    else:
        fail += 1
        bad.append(name)
        print('FAIL  %s %s' % (name, detail))


# ---------- 面板真值 ----------
combat_logic.set_lock_win(100)
TOL = combat_logic.lock_tol()
ck('A0 关联窗吃面板唯一尺', int(TOL[0]) == 100 and int(TOL[1]) == 100, 'lock_tol=%s' % (TOL,))

# ---------- 从 AST 抠真判据 ----------
path = os.path.join(SRC, 'combat_core.py')
tree = ast.parse(io.open(path, encoding='utf-8').read())
fn = next((n for n in ast.walk(tree)
           if isinstance(n, ast.FunctionDef) and n.name == '_publish_combat_decision'), None)
ck('B0 找到 _publish_combat_decision', fn is not None)


def sets_sw(node):
    for st in node.body:
        if isinstance(st, ast.Assign):
            for t in st.targets:
                if ast.unparse(t) == '_sw' and ast.unparse(st.value) == 'True':
                    return True
    return False


legs = [n for n in ast.walk(fn)
        if isinstance(n, ast.If) and sets_sw(n)
        and 'lock_tol' in ast.unparse(n.test) and '_tgt' in ast.unparse(n.test)]
ck('B1 接管腿唯一(全函数只有一处用关联窗判超窗来换锁)', len(legs) == 1, '命中=%d' % len(legs))
leg = legs[0]
TEST = ast.unparse(leg.test)
print('    实装判据原文: %s' % ' '.join(TEST.split()))

# 同侧尺写法必须是现成的 `>= px` 口径(与主线唯一方向尺同式), 不许另造
ck('B2 侧尺用现成 `>= px` 写法, 未新造侧常量', '>= px' in TEST and 'SIDE' not in TEST.upper())
# 不许在这条腿里重算"谁更近/选哪只"(选怪权归决策层单点)
ck('B3 锁层未越权重算距离(无 dist/min/sorted)',
   all(w not in TEST for w in ('dist', 'min(', 'sorted', 'argsort')))


class _TS(object):
    attacking = False
    is_empty = False


class _Fake(object):
    def __init__(self, first_strike, frozen):
        self._target_state = _TS()
        self._combat_first_strike_time = first_strike
        self._frozen = frozen

    def _lock_frozen(self):
        return self._frozen


def run(tgt, old, px, tier='out', attacking=False, first_strike=0, frozen=False):
    """eval 实装判据原文, 返回这条腿本轮是否放行换锁。"""
    o = _Fake(first_strike, frozen)
    o._target_state = type('S', (), {'attacking': attacking, 'is_empty': False})()
    ns = {'_tgt': tgt, '_old': old, 'px': px, '_frozen': frozen,
          '_dl': {'tier': tier}, 'self': o, 'combat_logic': combat_logic}
    return bool(eval(TEST, ns))


# ---------- C: 现场病案必须放行(用户 11-27 新口径) ----------
# 实测 _dev\_log_live_20261126.log:788 人物(539,432) 旧锁(160,428) 当帧最近(425,432)
c1 = run((425, 432), (160, 428), 539, tier='out')
ck('C1 13:29:06 同侧更近(425距114 vs 旧锁160距379)→跟上换锁', c1 is True)
# 第二条 13:29:44: 当帧(463,451) 旧锁(181,451) 差282 Y差0
c2 = run((463, 451), (181, 451), 520, tier='out')
ck('C2 13:29:44 同侧换到当帧最近(463距57) →跟上', c2 is True)

# ---------- C3: 同侧但更远 → 必须不跟(用户 11-27 二次定稿「同方向锁更近」) ----------
c3 = run((160, 428), (425, 432), 539, tier='out')
ck('C3 同侧但更远(160距379 vs 旧锁425距114) → 不跟, 维持旧锁', c3 is False)
# C4: 同侧 + 更近 + 但在关联窗【内】 → 不许当新锁(该走续坐标, 防「锁怪」动作刷屏/账反复从头)
c4 = run((500, 432), (425, 432), 539, tier='out')
ck('C4 窗内(差75)即使更近(39<114) → 不置新锁, 交续坐标腿', c4 is False)

# ---------- D: 11-24 病案必须仍然拦住(不许把掉头病放回来) ----------
# 真机 14:42:18 向右锁 1009, 同贞翻左新锁(317,442) → 人物在中间=跨侧
d1 = run((317, 442), (1009, 441), 600, tier='out')
ck('D1 14:42:18 跨侧翻边(1009→317) 仍拦, 维持旧锁', d1 is False)
# 真机 14:43:09 决策 594→431, 人物≈500 → 跨侧
d2 = run((431, 445), (594, 443), 500, tier='out')
ck('D2 14:43:09 跨侧掉头(594→431) 仍拦', d2 is False)

# ---------- E: 两条定稿闸不许破 ----------
e1 = run((425, 432), (160, 428), 539, tier='out', attacking=True)
ck('E1 正在攻击(出手中) → 一律不换锁(11-20定稿)', e1 is False)
e2 = run((425, 432), (160, 428), 539, tier='out', frozen=True)
ck('E2 门冻住(已出手未判死) → 一律不换锁(11-20定稿)', e2 is False)
# 射程内接管这条老路: 首刀未落仍须等(11-24「给攻击留时间」原口径)
e3 = run((425, 432), (160, 428), 100, tier='in', first_strike=0, frozen=True)
ck('E3 射程内接管+门冻+首刀未落 → 照旧不换(11-24原路未动)', e3 is False)
e4 = run((425, 432), (160, 428), 100, tier='in', first_strike=12345)
ck('E4 射程内接管+首刀已落 → 照旧换(老行为未回退)', e4 is True)

# ---------- F: 同一只(窗内) 不该被当成换锁, 只该续坐标 ----------
f1 = run((660, 444), (600, 444), 700, tier='out')
ck('F1 差60px(窗内) 接管腿不放行(交续坐标腿, 不置new_target)', f1 is False)
# 续坐标那条(else 支)判据不变: 窗内 → 只更新坐标
else_leg = next((n for n in ast.walk(fn) if isinstance(n, ast.If)
                 and '_dtx' in ast.unparse(n.test) and '_b_lock' in ast.unparse(n.body[0])), None)
ck('F2 续坐标支仍是唯一"窗内只更新坐标"出口', else_leg is not None)
f3 = bool(eval(ast.unparse(else_leg.test),
               {'_tgt': (660, 444), '_old': (600, 444), '_dtx': TOL[0], '_dty': TOL[1]}))
ck('F3 窗内差60px → 走续坐标(同一只)', f3 is True)
f4 = bool(eval(ast.unparse(else_leg.test),
               {'_tgt': (425, 432), '_old': (160, 428), '_dtx': TOL[0], '_dty': TOL[1]}))
ck('F4 超窗差265px → 不进续坐标支(该由接管腿或跨侧维持处理)', f4 is False)

# ---------- G: 锁写入点收口(一贞只锁一次, 无第二套) ----------
writes = []
for n in ast.walk(fn):
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if ast.unparse(t) == 'self._b_lock':
                writes.append(n.lineno)
ck('G1 _b_lock 写入点仍是 3 处(本次未新增第四套; 行号会漂只数不写死)',
   len(writes) == 3, '行号=%s' % sorted(writes))
uncond = [w for w in writes if 'if' not in ''.join(
    ast.unparse(a) for a in ast.walk(fn) if isinstance(a, ast.If))]
ck('G2 不存在无条件写锁(11-24 静默漂的旧写法未复活)', not uncond, '无条件=%s' % uncond)

print('\n结果: PASS=%d FAIL=%d' % (ok, fail))
if bad:
    print('失败项: %s' % ', '.join(bad))
print('未覆盖(需真机L3): 跟上更近那只后追怪路线是否变顺、换锁频控是否触发、跨侧是否仍不掉头')
sys.exit(1 if fail else 0)
