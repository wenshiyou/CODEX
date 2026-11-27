# -*- coding: utf-8 -*-
"""[2026-11-20] L2 验证本批三处改动。

A 真函数 combat_logic.pick_from_buckets: 射程内不分方向(用户口径), 射程外照旧同侧优先(不许改过头)
B AST 接线: 起手门 else 确实挂在这个 if 上(缩进错就挂到别处, 编译发现不了) / 松手腿 _release=True 没丢 /
  三条静默 return 各就了 _rule_blocked / 包龄门死腿整段清干净(含它引用的 _wins_hit)
C 真函数 _rule_blocked: 拼出的句子可读 + 同 key 1 秒限频(补日志不许刷屏, 也不许静默)
"""
import ast
import io
import os
import sys
import time

ROOT = r'G:\DeskTools_src'
sys.path.insert(0, ROOT)
FAIL, OK = [], []
LOGS = []


def ck(name, cond, detail=''):
    (OK if cond else FAIL).append(name + ('' if cond else '  << ' + str(detail)))


import combat_logic as CL                                    # noqa: E402
import dt_main as DM                                         # noqa: E402

DM._debug_log = lambda msg, *a, **k: LOGS.append(str(msg))
CLS = DM.MinimapRouteRecorder

# ============================================================ A 选怪: 射程内不分方向
PX, PY, RNG = 640, 448, 300
A_IN_L = (100, 540, 448)      # 射程内·左侧·更近
B_IN_R = (150, 790, 448)      # 射程内·右侧(锚侧)·更远
C_OUT_L = (400, 240, 448)     # 射程外·左侧
D_OUT_R = (450, 1090, 448)    # 射程外·右侧(锚侧)·更远


def pick(rows, anchor_x, cast_range=RNG):
    return CL.pick_from_buckets(PX, PY, list(rows), [], cast_range,
                                group_priority=False, group_radius=0, aoe_dual=False,
                                slope_rows=None, skill_range=None, side_anchor_x=anchor_x,
                                nearest_first=False)


_r = pick([A_IN_L, B_IN_R], 790)
ck('A1 射程内两只:锚在右也选【更近的左侧那只】(用户:射程内的怪不分方向)',
   _r['state'] == 'cast' and _r['target'] == (540, 448) and _r['tier'] == 'in', _r)
_r = pick([C_OUT_L, D_OUT_R], 1090)
ck('A2 射程外两只:仍同侧优先选锚侧那只(不许改过头, 不许窜对面)',
   _r['state'] == 'pursue' and _r['target'] == (1090, 448) and _r['tier'] == 'out', _r)
_r = pick([A_IN_L], 790)
ck('A3 射程内只有对侧一只:照锁照打(不许退成 idle)',
   _r['state'] == 'cast' and _r['target'] == (540, 448), _r)
_r = pick([A_IN_L, D_OUT_R], 1090)
ck('A4 射程内对侧怪 vs 射程外锚侧怪:先打射程内这只(近怪优先于"同方向")',
   _r['state'] == 'cast' and _r['target'] == (540, 448), _r)
_r = pick([B_IN_R], 540)
ck('A5 锚在左、射程内怪在右:照样选它',
   _r['state'] == 'cast' and _r['target'] == (790, 448), _r)

# ============================================================ B AST/源码接线
# ★断言手法教训(本批踩到): 上一版用"全文子串匹配"判死腿有没有清干净, 结果被【我自己写的说明注释】
#   打中 4 次 FAIL(注释里引用了原代码行与"包龄门"字样)。代码残留要用 AST 查, 注释不参与。
src_cl = io.open(os.path.join(ROOT, 'combat_logic.py'), encoding='utf-8').read()
src = io.open(os.path.join(ROOT, 'dt_main.py'), encoding='utf-8').read()
_tree = ast.parse(src)
_cl_tree = ast.parse(src_cl)


def _attrs(tree):
    return set(n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute))


def _strs(tree):
    return set(n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str))


_fn_pick = next(n for n in ast.walk(_cl_tree)
                if isinstance(n, ast.FunctionDef) and n.name == 'pick_from_buckets')
_bad = [n for n in ast.walk(_fn_pick) if isinstance(n, ast.Assign)
        and any(getattr(t, 'id', '') == 'in_attack_rows' for t in n.targets)
        and isinstance(n.value, ast.Call) and getattr(n.value.func, 'id', '') == '_side']
ck('B1 射程内档不再被 _side 过滤(AST 查赋值, 免疫注释字面)', not _bad, len(_bad))
ck('B2 射程外两档的 _side 照旧保留(走近档+跨层档)',
   '_po = _side(plane)' in src_cl and '_co = _side(cross)' in src_cl)

ck('B3a 代码里不再读 _wins_hit(死门条件属性 Attribute 零命中)', '_wins_hit' not in _attrs(_tree),
   sorted(x for x in _attrs(_tree) if 'wins' in x))
for _s_dead in ('包龄门', '直打·旧包'):
    ck('B3b 代码里不再出现字符串常量 %r' % _s_dead, _s_dead not in _strs(_tree))
for _dead in ('_pkt_age_ms', '_age_gate', '_pkt_stale_log_t'):
    ck('B3c 包龄门配套变量清零: %s' % _dead, _dead not in _attrs(_tree) and _dead not in _strs(_tree))
_gate = [n for n in ast.walk(_tree)
         if isinstance(n, ast.If) and '_mon_in_rng' in ast.dump(n.test) and n.orelse]
ck('B4 起手门 if 真的挂了 else(缩进对, 不是挂到别的 if 上)', len(_gate) == 1, len(_gate))
if _gate:
    _body = ast.dump(_gate[0].orelse[0])
    ck('B5 else 里报的是起手门 + 现成原因词 _mon_why',
       '_rule_blocked' in _body and '_mon_why' in _body and '起手门' in _body, _body[:200])
    ck('B6 else 只记日志不动作(不许偷偷 return/松手)',
       all('_release' not in ast.dump(n) and 'ast.Return' not in ast.dump(n)
           for n in _gate[0].orelse), ast.dump(_gate[0].orelse[0])[:200])
_hold = [n for n in ast.walk(_tree) if isinstance(n, ast.If)
         and isinstance(n.test, ast.UnaryOp) and 'hold_eligible' in ast.dump(n.test)]
ck('B7 按住腿 `if not _hold_eligible:` 找得到', len(_hold) >= 1, len(_hold))
for _n in _hold:
    if 'hold_eligible' in ast.dump(_n.test) and any(
            '_release' in ast.dump(m) for m in _n.body):
        ck('B8 ★没丢 _release=True(我中途漏过一次: 丢了就变成不松手=行为回归)',
           any(isinstance(m, ast.Assign) and any(getattr(t, 'id', '') == '_release' for t in m.targets)
               for m in _n.body), ast.dump(_n)[:200])
        break
else:
    ck('B8 ★没丢 _release=True', False, '没找到给 _release 赋值的分支')

for _tag in ('按住中·', '主副换键', '朝向未放行(按住)', '朝向未放行(起手)'):
    ck('B9 补上的日志在位: %s' % _tag, ("'%s" % _tag) in src or ('"%s' % _tag) in src)
ck('B10 死变量 _mon_why 从此有读者(不再白算)', src.count('_mon_why') >= 2, src.count('_mon_why'))

# ============================================================ C 上报出口可读+限频
def _rbfake():
    f = object.__new__(CLS)
    f._rlog_last = {}
    f._rule_blocked_dbg_t = {}
    f._rlog = lambda m, log='exception', color=None: LOGS.append('EXC:' + str(m))
    f._mon_dir = lambda cx, cy, px=None, py=None: ('左' if cx < 640 else '右')
    return f


LOGS.clear()
_f = _rbfake()
CLS._rule_blocked(_f, '出手', '起手门', '两条都不成立(当贞既无攻击范围内怪框、也无血伤)',
                  按住条件=False, 站定=True, 射程内=True, 当贞三源=False, 判死=0, 怪屏=(540, 448))
_s = next((x for x in LOGS if '[拦截]' in x), '')
ck('C1 句子拼得出来: 要出手→被谁拦+原因+关键值+方位',
   '要出手' in _s and '被起手门拦住' in _s and '两条都不成立' in _s and '当贞三源=False' in _s
   and '方位=左' in _s, _s)
ck('C2 同时进了异常栏(面板能看见, 不只是 debug)', any(x.startswith('EXC:[拦截]') for x in LOGS), LOGS)
_n0 = len(LOGS)
for _ in range(80):
    CLS._rule_blocked(_f, '出手', '起手门', '两条都不成立', 当贞三源=False, 怪屏=(540, 448))
ck('C3 同 key 1 秒限频(80 次不刷屏)', len(LOGS) == _n0, len(LOGS) - _n0)
_f._rlog_last.clear()
_f._rule_blocked_dbg_t.clear()
LOGS.clear()
CLS._rule_blocked(_f, '出手', '转向中(起手)', '起手这一贞先转身', 怪屏=(790, 448))
ck('C4 换个 by 就是新 key, 不互相顶掉(否则只看得到一条)', any('转向中(起手)' in x for x in LOGS), LOGS)
_f2 = _rbfake()
_f2._mon_dir = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('方位出口炸了'))
LOGS.clear()
try:
    CLS._rule_blocked(_f2, '出手', '起手门', 'x', 怪屏=(790, 448))
    _ok = True
except Exception as _e:
    _ok = False
ck('C5 方位取不到也不许把出手链炸掉(整段自兜异常)', _ok)

print('=' * 62)
for s in OK:
    print('  PASS', s)
if FAIL:
    print('-' * 62)
    for s in FAIL:
        print('  FAIL', s)
print('=' * 62)
print('结果: PASS=%d FAIL=%d  %s' % (len(OK), len(FAIL), 'ALL PASS' if not FAIL else '有失败'))
sys.exit(0 if not FAIL else 1)
