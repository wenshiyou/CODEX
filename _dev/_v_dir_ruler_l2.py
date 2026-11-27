# -*- coding: utf-8 -*-
"""回归卷: 水平发键方向尺唯一化(2026-11-27 用户定稿)。
手法: 全部从真实源码解析取行, 不重抄判据; 消费点用实装表达式 eval 仿真。"""
import io, re, sys

P = r'G:\DeskTools_src\dt_main.py'
CL = r'G:\DeskTools_src\combat_logic.py'
L = io.open(P, encoding='utf-8').read().split('\n')
ok = fail = 0

def chk(name, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  PASS %s' % name)
    else:
        fail += 1
        print('  FAIL %s  %s' % (name, extra))

def code_lines(field):
    """非注释且真含该字段名(排除同名长字段)的行"""
    out = []
    for i, x in enumerate(L):
        t = x.strip()
        if not t or t.startswith('#'):
            continue
        if field not in t:
            continue
        for longer in ('_lost_lock_side', '_inplace_lock_side', '_last_lock_side'):
            t = t.replace(longer, '@')
        if field in t:
            out.append((i + 1, t))
    return out

print('== 1. 四个退役字段必须归零 ==')
for f in ('_lock_side', '_combat_side', '_side_last_seen', '_flat_side_empty'):
    got = code_lines(f)
    chk('%s 非注释命中=0' % f, len(got) == 0, got[:3])

print('== 2. 不许误伤别的机制的活字段 ==')
def raw_hits(field):
    """非注释含该完整字段名的行数(这些名字本身是完整名, 不做长名屏蔽)"""
    return [(i + 1, x.strip()) for i, x in enumerate(L)
            if x.strip() and not x.strip().startswith('#') and field in x]
for f, need in (('_lost_lock_side', 4), ('_inplace_lock_side', 4)):
    got = raw_hits(f)
    chk('%s 仍有活读写方(>= %d 处)' % (f, need), len(got) >= need, len(got))
    print('     %s 命中 %d 处 @%s' % (f, len(got), [g[0] for g in got[:6]]))

print('== 3. 唯一尺: 定义恰好一处, 且口径是当贞锁侧 ==')
defs = code_lines('_move_right =')
chk('_move_right 定义处数=1', len(defs) == 1, defs)
if defs:
    ln, t = defs[0]
    chk('定义表达式=当贞锁X vs 人X', 't_cx >= px' in t, t)
    print('     定义 @dt_main:%d %s' % (ln, t))
    consumers = [(i + 1, x.strip()) for i, x in enumerate(L) if i + 1 > ln and '_move_right' in x.strip() and not x.strip().startswith('#')]
    # [2026-11-27 口径变更] 主线第二处自选段(含筛点 _cur_side)已整段删除
    #   (用户定稿「主线的选怪功能删除掉」「攻击对象完全由锁怪来定, 不要自己去选」)
    #   → 消费点由 3 处(日志/筛点/发键)降为 2 处(日志/发键)。
    #   筛点若再回来, 由第 5 节哨兵 FAIL, 本卷不许放宽回 3。
    chk('消费点=2 处(日志/发键), 主线筛点已退役', len(consumers) == 2, consumers)
    for c in consumers:
        print('     消费 @dt_main:%d %s' % c)
    chk('全部消费都在定义之后(无 NameError 路径)', all(c[0] > ln for c in consumers))

print('== 4. 发键行必须吃唯一尺, 不许再回锁值 ==')
mv = [t for _, t in code_lines('move_dir') if re.search(r'^move_dir\s*=', t)]
chk('move_dir 赋值取 _move_right', any('_move_right' in t for t in mv), mv)
chk('move_dir 不再取 _lock_side', not any('_lock_side' in t for t in mv), mv)

print('== 5. 用实装表达式仿真(不重抄判据) ==')
src = {ln: t for ln, t in defs}
dexpr = src[list(src)[0]] if src else ''
m = re.search(r'_move_right\s*=\s*(.+)$', dexpr)
kdef = [t for _, t in code_lines('move_dir') if t.startswith('move_dir =')]
kdef = kdef[0] if kdef else ''
m2 = re.search(r'"right"\s*if\s*_move_right\s*else\s*"left"', kdef)
chk('两处表达式都能从源码解析出', bool(m) and bool(m2), (dexpr, kdef))
if m and m2:
    def calc(t_cx, px):
        _move_right = eval(m.group(1).strip(), {'t_cx': t_cx, 'px': px})
        return 'right' if _move_right else 'left'
    # 口径依据: t_cx/px 都是小地图X, 数值大=靠屏幕右; 怪在人右(t_cx>=px)就该向右走。
    cases = [(700, 648, 'right'), (600, 648, 'left'), (648, 648, 'right'),
             (649, 648, 'right'), (647, 648, 'left')]
    bad = [(a, b, c, calc(a, b)) for a, b, c in cases if calc(a, b) != c]
    chk('真值表 5 组全对(含相等归右)', not bad, bad)
    # [2026-11-27 哨兵·改前此处断言"筛点 _cur_side 与发键同号"] 主线不得再有第二处自选:
    #   旧筛点/覆盖变量在代码行(非注释)命中数必须为 0, 出现即 FAIL(=有人把主线自己挑怪写回来了)。
    cs = (code_lines('_cur_side') + code_lines('_near_pt') + code_lines('_side_has')
          + code_lines('_cur_found') + code_lines('self._flat_miss'))
    chk('主线无第二处自选(旧筛点/覆盖变量代码行命中=0)', not cs, cs[:3])

print('== 6. 跨文件: 选侧锚仍是当贞锁(combat_logic 侧锚链不动) ==')
g = io.open(CL, encoding='utf-8').read()
chk('combat_logic:347 anchor=None 时不分侧(换边靠选怪的前提)',
    re.search(r'if side_anchor_x is None:\s*\n\s*return rows', g) is not None)
chk('侧锚取当贞锁X(与发键同源)', '_anchor_x = target_cx if target_cx is not None else side_anchor_x' in g)

print('\n===== 结果: %d 项, 失败 %d =====' % (ok + fail, fail))
sys.exit(0 if fail == 0 else 1)
