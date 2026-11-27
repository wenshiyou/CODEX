# -*- coding: utf-8 -*-
"""[2026-11-20] L1 验证: 锁怪侧两条口径确实改到点上(纯 AST, 不复制判据到本地重写)。

口径A: 「优先在一边找, 找完那一边没怪就去另一边, 不许站着干等」
        → 冻结那侧以外的怪一只不剩时: 必须【解除冻结+继续全表选怪】, 那条 return 干等必须没掉。
口径B: 「攻击范围内不限左右锁怪」
        → 丢锁重锁的方向优先只能收窄【射程外那批】; 射程内怪一律留在候选; 且射程值取自面板唯一尺。
"""
import ast
import io
import os
import sys

ROOT = r'G:\DeskTools_src'
FAIL, OK = [], []


def ck(name, got, want):
    (OK if got == want else FAIL).append('%s  得到=%r 期望=%r' % (name, got, want))


src = io.open(os.path.join(ROOT, 'combat_core.py'), encoding='utf-8').read()
tree = ast.parse(src)
_fn = next(n for n in ast.walk(tree)
           if isinstance(n, ast.FunctionDef) and n.name == '_publish_combat_decision')

# ---- 建父子表, 好判断"某节点在哪个 if 里面"
_par = {}
for node in ast.walk(_fn):
    for ch in ast.iter_child_nodes(node):
        _par[ch] = node


def _inside_branch(node, pred):
    p = _par.get(node)
    while p is not None:
        if isinstance(p, ast.If) and pred(p):
            return p
        p = _par.get(p)
    return None


def _dump(x):
    return ast.dump(x)


# ============ 口径A: 不许干等 ============
def _is_attr(t, name):
    # ★ self._walk_side_freeze = None 的目标是 Attribute(不是 Name) —— 上一版只查 Name.id 恒为 0, 假 FAIL
    return (isinstance(t, ast.Attribute) and t.attr == name) or (isinstance(t, ast.Name) and t.id == name)


_unfreeze = [n for n in ast.walk(_fn) if isinstance(n, ast.Assign)
             and any(_is_attr(t, '_walk_side_freeze') for t in n.targets)
             and isinstance(n.value, ast.Constant) and n.value.value is None]
ck('A1 有"解除本次方向冻结"这个动作(置 None)', len(_unfreeze), 1)

if _unfreeze:
    _blk = _inside_branch(_unfreeze[0], lambda p: '_kept_fz' in _dump(p.test))
    ck('A2 它确实在"优先那侧一只没怪"那个分支里(不是别处)', _blk is not None, True)
    if _blk is not None:
        _rets = [n for n in ast.walk(_blk) if isinstance(n, ast.Return)]
        ck('A3 ★该分支里一条 return 都没有(原来就是这条 return 让人干等到冻结到期)', len(_rets), 0)
        ck('A4 该分支里 merged 不被赋空表(不许把候选清成零)',
           any(isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'merged'
               and isinstance(n.value, ast.Constant) and n.value.value == []
               for n in ast.walk(_blk)), False)
else:
    ck('A3 该分支里无 return', '找不到 A1 赋值', 0)

_home = [n for n in ast.walk(_fn) if isinstance(n, ast.Call)
         and getattr(n.func, 'attr', '') == '_home_has_any']
# 实测本函数里 _home_has_any 有 3 处(130/186 原有两处 + 我改后剩的一处): 断言只要求
# "我动的那条 _kept_fz 分支里不再用它决定干不等", 不吹"全函数只剩一处"。
ck('A5 _home_has_any 调用点总数', len(_home), 2)
for _h in _home:
    ck('A6 这处 _home_has_any 不在"优先那侧没怪"分支里(没被挪去当第二把尺)',
       _inside_branch(_h, lambda p: '_kept_fz' in _dump(p.test)) is None, True)

ck('A7 留了痕: 解除冻结要上一行日志(不许静默改规则)',
   '解除本次方向冻结' in src, True)

# ============ 口径B: 射程内不限左右 ============
_rk = [n for n in ast.walk(_fn) if isinstance(n, ast.Assign)
       and getattr(n.targets[0], 'id', '') == '_skr_fz']
ck('B1 射程值取自面板 atk1_distance(唯一那把尺, 不新写数字)',
   bool(_rk) and "atk1_distance" in _dump(_rk[0]), True)

_comp = [n for n in ast.walk(_fn) if isinstance(n, ast.ListComp)
         and '_skr_fz' in _dump(n) and 'BoolOp' in _dump(n.elt if isinstance(n.elt, ast.BoolOp) else n.generators[0].ifs[0] if n.generators[0].ifs else n.elt)]
ck('B2 候选收窄表达式里"射程内"与"同侧"是【或】的关系(射程内直接留在候选)',
   len(_comp) >= 1, True)

_assign = [n for n in ast.walk(_fn) if isinstance(n, ast.Assign)
           and getattr(n.targets[0], 'id', '') == 'merged'
           and isinstance(n.value, ast.Name) and n.value.id == '_same_m']
ck('B3 收窄只有一处(没有第二套按侧过滤)', len(_assign), 1)
if _assign:
    # ★上一版用文本 'len(' 去匹配 ast.dump 输出 → 恒 False 假 FAIL(dump 里是 Call(func=Name(id='len')))。
    #   改回真判 AST: 祖先 If 的 test 里确有 NotEq 比较, 且比较对象是 len(...) 调用。
    def _noteq_len(node):
        for c in ast.walk(node):
            if isinstance(c, ast.Compare) and any(isinstance(o, ast.NotEq) for o in c.ops):
                _side = [c.left] + list(c.comparators)
                if any(isinstance(s, ast.Call) and getattr(s.func, 'id', '') == 'len' for s in _side):
                    return True
        return False

    _g = _inside_branch(_assign[0], _noteq_len)
    ck('B4 ★收窄前带"两边长度不等"守卫(同侧真空→不收窄→自然去另一边找)', _g is not None, True)
    if _g is not None:
        ck('B5 守卫比的就是 _same_m 与 merged 两个长度',
           '_same_m' in _dump(_g.test) and 'merged' in _dump(_g.test), True)

_old = [n for n in ast.walk(_fn) if isinstance(n, ast.ListComp)
        and '_skr_fz' not in _dump(n) and 'lost' not in _dump(n)
        and '_lsx' in _dump(n) and len(n.generators[0].ifs or []) == 1]
ck('B6 旧的"整表按侧一刀切"表达式已不存在', len(_old), 0)

# ============ 没把别的责任扯进来 ============
ck('C1 没在这两处引入新的时间阈值(只有日志限频用 1000ms)',
   src.count('_fz_release_log_ms'), 2)
# 上一版断言 "'发呆' in src == False" 是**会说谎的断言**: 我自己写的注释里就有"发呆"两个字
# (讲旧行为为什么不好), 结果它恒 FAIL —— 断言要盯"机制有没有被新造", 不能盯中文词。
# 正解: 我们并没有新增以 [发呆] 为标签的上报项(那套被用户否掉了: 发呆是现象不是原因)。
ck('C2 没新造"发呆检测"上报项(看标签, 不看中文注释里的字)', '[发呆]' in src, False)

# C3 上一版仍然会说谎: 它扫【整个函数】有没有写判死字段 → 查到 7 处, 但那 7 处是
# 11-17 定稿里原来就有的(丢锁时清存活记忆), 不是我这次加的 → 假 FAIL。
# 正解: 只看**本次 diff 的新增行**里有没有写判死字段(责任归位要查的是"我有没有越界")。
_DEAD_FIELDS = ('_strike_ms', '_attacked', '_dead_kind', '_empty_streak',
                '_hp_last_seen_ms', '_dmg_last_hit_ms', '_hp_confirmed')
# 基准 = 改动【前】那个提交(000872f2): 本脚本验的是 75807b09 那两条改动, 改动已入库后
# 再拿工作区 git diff 会是空的 → C3b"不许拿空表骗过 C3"会正确报警(实测就这样报过一次)。
_DIFF_BASE = '000872f2'
import subprocess
_diff = subprocess.run([r'C:\Program Files\Git\cmd\git.exe', 'diff', '-U0', _DIFF_BASE, '--', 'combat_core.py'], cwd=ROOT,
                       capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
_added = [ln for ln in _diff.splitlines()
          if ln.startswith('+') and not ln.startswith('+++')]


def _writes_dead_field(line):
    """新增行是否【写】了判死侧状态: self.<判死字段> 出现在 '=' 左边(排除比较 '=='、排除注释)。"""
    body = line[1:].strip()
    if body.startswith('#'):
        return False
    if '=' not in body or '==' in body:
        return False
    lhs = body.split('=', 1)[0]
    return any('self.' + f in lhs for f in _DEAD_FIELDS)


_cross = [ln for ln in _added if _writes_dead_field(ln)]
if _cross:
    for _c in _cross[:3]:
        print('   越界行→', _c.strip()[:96])
ck('C3 本次 diff 新增行里没有越界写判死侧状态(判死归判死模块)', len(_cross), 0)
ck('C3b 取证成立: 确实取到了本次 diff 的新增行(非空, 不是拿空表骗过 C3)', len(_added) > 0, True)

print('=' * 60)
for s in OK:
    print('  PASS', s)
if FAIL:
    print('-' * 60)
    for s in FAIL:
        print('  FAIL', s)
print('=' * 60)
print('结果: PASS=%d FAIL=%d %s' % (len(OK), len(FAIL), 'ALL PASS' if not FAIL else '有失败'))
sys.exit(0 if not FAIL else 1)
