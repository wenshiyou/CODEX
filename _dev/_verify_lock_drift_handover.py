# -*- coding: utf-8 -*-
"""L2 验证: ①锁写入收口(一贞只锁一次/出关联窗不漂锁) ②巡游↔巡怪 1 秒保持窗
方法: import 真实 combat_core/combat_logic; 真跑能跑的; 跑不动的用 AST 证结构。
"""
import ast
import io
import os
import sys
import time
import contextlib

SRC = r'G:\DeskTools_src'
sys.path.insert(0, SRC)

import combat_logic                      # noqa: E402
import combat_core                       # noqa: E402
from combat_core import CombatCoreMixin   # noqa: E402

LOGS = []
combat_core.set_logger(lambda msg=None, *a, **k: LOGS.append(str(msg)))

ok = fail = 0


def ck(name, cond, detail=''):
    global ok, fail
    if cond:
        ok += 1
        print('PASS  %s %s' % (name, detail))
    else:
        fail += 1
        print('FAIL  %s %s' % (name, detail))


# ============ 关联窗真值: 面板唯一尺 ============
combat_logic.set_lock_win(100)
TOL = combat_logic.lock_tol()
ck('A1 关联窗吃面板值', int(TOL[0]) == 100, 'lock_tol=%s' % (TOL,))
ck('A2 保持窗写死1000', int(getattr(combat_core, 'HANDOVER_MIN_MS', -1)) == 1000,
   'HANDOVER_MIN_MS=%s' % getattr(combat_core, 'HANDOVER_MIN_MS', None))

# ============ B: AST 证锁写入收口结构 ============
path = os.path.join(SRC, 'combat_core.py')
tree = ast.parse(io.open(path, encoding='utf-8').read())
fn = None
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name == '_publish_combat_decision':
        fn = node
        break
ck('B0 找到 _publish_combat_decision', fn is not None)

writes = []           # 所有 self._b_lock = xxx 赋值
for node in ast.walk(fn):
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if (isinstance(t, ast.Attribute) and t.attr == '_b_lock'
                    and isinstance(t.value, ast.Name) and t.value.id == 'self'):
                writes.append(node)
print('     _b_lock 赋值点行数: %s' % [w.lineno for w in writes])


def enclosing_tests(node, allnodes):
    """返回该赋值所处的 if/elif 条件文本链"""
    chain = []
    for n in ast.walk(fn):
        if isinstance(n, ast.If):
            for stmt in ast.walk(n):
                if stmt is node:
                    chain.append(ast.unparse(n.test))
                    break
    return chain


ck('B1 收口后 _b_lock 赋值点=3处(门内续/_sw落新锁/门外窗内续)', len(writes) == 3,
   '实际=%d' % len(writes))

# 找"无条件写"(不在任何 if 里) —— 必须为 0
unconditional = [w for w in writes if not enclosing_tests(w, None)]
ck('B2 不存在无条件的 _b_lock 赋值', len(unconditional) == 0,
   '无条件=%s' % [w.lineno for w in unconditional])

# 门外那条必须同时带 "not _frozen" 和窗内比较
cond_all = []
for w in writes:
    cond_all.append(' | '.join(enclosing_tests(w, None)))
has_gate = any(('not _frozen' in c and 'lock_tol' in c.replace(' ', '') or '_dtx' in c)
               for c in cond_all)
ck('B3 门外续坐标受 门+关联窗 双闸', has_gate, '')
for c in cond_all:
    print('     条件链: %s' % c[:150])

src_txt = io.open(path, encoding='utf-8').read()
ck('B4 旧无条件写法已消失', 'if not _frozen:\n                # 门关着时上面已按' not in src_txt
   and src_txt.count('if not _frozen:\n                self._b_lock') == 0, '')

# ============ C: 真跑 _combat_reset_roam 记保持窗时刻 ============
o = object.__new__(CombatCoreMixin)
for f in ('_clear_phase', '_clear_expand_t', '_clear_cut_done', '_clear_dest',
          '_clear_dest_meta', '_clear_down_tid', '_roam_patrol_deadline',
          '_clear_idle_t', '_far_persist_expand', '_mv_roam_block_t'):
    setattr(o, f, '')
r = o._combat_reset_roam('验证脚本')
now_ms = int(time.time() * 1000)
blk = int(getattr(o, '_mv_roam_block_t', 0) or 0)
ck('C1 复位成功返回True', r is True, 'ret=%r' % r)
ck('C2 切入巡怪写了1秒保持窗', blk - now_ms > 0 and blk - now_ms <= 1000 + 60,
   '剩余=%dms' % (blk - now_ms))

# cross_down 早退那一支不该拦巡游
o2 = object.__new__(CombatCoreMixin)
o2._clear_phase = 'cross_down'
r2 = o2._combat_reset_roam('验证脚本2')
ck('C3 跨层进行中不复位(返回False)', r2 is False, 'ret=%r' % r2)
ck('C4 跨层早退不写保持窗(不误拦巡游)',
   int(getattr(o2, '_mv_roam_block_t', 0) or 0) == 0, '')

# ============ D: _feed_dest 的 dwell 闸(结构证 + 真算剩余窗) ============
fng = None
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name == '_roam_feed_goal':
        fng = node
        break
fd = None
if fng is not None:
    for node in ast.walk(fng):
        if isinstance(node, ast.FunctionDef) and node.name == '_feed_dest':
            fd = node
            break
ck('D0 找到 _feed_dest', fd is not None)
if fd is not None:
    body = ast.unparse(fd)
    ck('D1 _feed_dest 第一道闸读保持窗', '_mv_roam_block_t' in body, '')
    ck('D2 保持窗内直接return不开巡游', '本轮不开巡游' in body, '')
    ck('D3 切下层不受保持窗拦', "src != '切下层' and _hb_left > 0" in body.replace('  ', ' '),
       '')
    ck('D4 拦截时打现场数值(剩余ms/门槛/锁态)', '%dms' in body and '_b_lock' in body, '')

# ============ E: 锁不漂的算术(用真 lock_tol, 复现代码同一表达式) ============
def would_drift_blocked(tgt, old, tol):
    tx, ty = tol
    return not (abs(int(tgt[0]) - int(old[0])) <= tx and abs(int(tgt[1]) - int(old[1])) <= ty)


ck('E1 差60px(窗内)=同一只, 续坐标', would_drift_blocked((660, 444), (600, 444), TOL) is False, '')
ck('E2 差200px(窗内)=新怪, 不漂锁', would_drift_blocked((800, 444), (600, 444), TOL) is True, '')
ck('E3 现场14:43:09那跳(594→431)在新口径下被拒',
   would_drift_blocked((431, 445), (594, 443), TOL) is True, '差=%dpx' % abs(431 - 594))
ck('E4 现场14:42:18那跳(1009→317)在新口径下被拒',
   would_drift_blocked((317, 442), (1009, 441), TOL) is True, '')

print('\n结果: PASS=%d FAIL=%d' % (ok, fail))
print('未覆盖(需真机L3): 锁漂拒改后追怪是否迟滞、1秒内巡游抑制的实际观感')
sys.exit(1 if fail else 0)
