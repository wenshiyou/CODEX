# -*- coding: utf-8 -*-
# 验收卷：转向期间独占朝向（巡怪让位 + 转完开回攻击/巡怪）
# 全部判据用 AST 从【实装文件】抠出来 eval，不手写模拟对象；含反向断言(第23条口径)。
import ast, io, os, sys
os.chdir(r'G:\DeskTools_src')
# ★[2026-11-28 封存] 本卷钉的是"朝向状态机"那一套(turning()/_turn_phase/ST_WAIT/_turn_key_vk/
#   _set_combat_move 转向闸)。该机制已于 2026-11-27 定稿停用(改为"方位当帧现算 + 四拍时序"),
#   判据本身已不存在, 不是本批代码坏了 —— 所以不许为了让它绿而去改新码。
#   保留本卷作历史对照: 默认跳过(exit 0), 需要考古时 $env:DT_RUN_ARCHIVED='1' 再跑。
#   现役转向腿的验收请走 _v_atk_turn_once_l2.py(114项) 与 _v_turn_lag_l2.py(64项)。
if os.environ.get('DT_RUN_ARCHIVED') != '1':
    print('[封存跳过] 朝向状态机已于2026-11-27停用, 本卷判据不再适用;'
          ' 设 DT_RUN_ARCHIVED=1 可强跑(预期红, 属历史卷)')
    raise SystemExit(0)
ok = 0; bad = []
def chk(name, cond):
    global ok
    if cond: ok += 1; print('  [OK]   %s' % name)
    else: bad.append(name); print('  [FAIL] %s' % name)

def parse(p):
    return ast.parse(io.open(p, encoding='utf-8', errors='replace').read()), p

def find_fn(tree, name):
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name:
            return n
    return None

t_rd, p_rd = parse('role_direction.py')
t_dm, p_dm = parse('dt_main.py')
fn_turn = find_fn(t_rd, 'turning')
print('\n=== 1) 谓词 turning() 实装 ===')
chk('turning() 存在于 role_direction', fn_turn is not None)
src_turn = ast.dump(fn_turn.body[-1]) if fn_turn else ''
chk('turning() 只读现成账 _turning(未新造状态)',
    fn_turn is not None and '_turning' in src_turn and 'return' in src_turn.lower())
chk('turning() 不含 _turn_phase(未留第二套口径)', fn_turn is not None and '_turn_phase' not in src_turn)

print('\n=== 2) _turning 成对性（防"永久挡住接近键"）===')
lines = io.open(p_rd, encoding='utf-8', errors='replace').read().splitlines()
w_off, w_on = [], []
# 单遍遍历(原来套了两层 walk 会把同一赋值重复计数)
for x in ast.walk(t_rd):
    if isinstance(x, ast.Assign):
        for tg in x.targets:
            if isinstance(tg, ast.Attribute) and tg.attr == '_turning':
                (w_on if 'True' in ast.dump(x.value) else w_off).append(x.lineno)
print('  实测 置真=%d %s / 置假=%d %s' % (len(w_on), w_on, len(w_off), w_off))
chk('置真点=2(起转 soft/force 两分支)', len(w_on) == 2)
chk('置假点=6(__init__初值 + 成功/一放/连败/翻向/abort 五出口)', len(w_off) == 6)
paired = 0
for n0 in w_off + w_on:
    seg = '\n'.join(lines[n0 - 1:min(len(lines), n0 + 4)])
    if '_turn_phase' in seg: paired += 1
chk('每个写点 5 行内都成对写 _turn_phase(闸不会挂死)', paired == len(w_off) + len(w_on))

print('\n=== 3) _set_combat_move 转向闸（巡怪让位）===')
fn_scm = find_fn(t_dm, '_set_combat_move')
chk('_set_combat_move 存在', fn_scm is not None)
# 闸是两层: 外层(allow_in_transit + direction is not None) 包 内层(turning())，两层合起来判
inner = outer = None
for x in ast.walk(fn_scm):
    if isinstance(x, ast.If) and 'turning' in ast.dump(x.test):
        inner = x
if inner is not None:
    for x in ast.walk(fn_scm):
        if isinstance(x, ast.If) and any(y is inner for y in x.body + x.orelse):
            outer = x
gate = outer if outer is not None else inner
chk('函数体内有转向闸(非注释/字符串)', gate is not None)
gdump = ast.dump(gate) if gate else ''
chk('闸只挡按下侧(外层含 direction is not None)', outer is not None and 'is not None' in ast.unparse(outer.test) and 'direction' in ast.unparse(outer.test))
chk('闸条件含 not allow_in_transit(走台腿不误伤)', 'allow_in_transit' in gdump)
#（上一条已按两层口径校验）
body_ret = [n for n in ast.walk(gate) if isinstance(n, ast.Return)]
chk('闸命中=return False(与既有爬梯门同形)',
    any('Constant' in ast.dump(n.value) and 'False' in ast.dump(n.value) for n in body_ret if n.value is not None))
chk('闸在爬梯门之后(不抢它的位置)',
    gate is not None and gate.lineno > [n.lineno for n in ast.walk(fn_scm)
                                        if isinstance(n, ast.If) and '_climb_state' in ast.dump(n)][0])

print('\n=== 4) 转完"完全打开成功"三处出口 ===')
fn_am = find_fn(t_dm, '_attack_micro_move')
d = ast.dump(fn_am)
chk('ok 出口: 清转身键+开攻击模块', "_turn_key_vk = 0" in ast.unparse(fn_am) and "'转向完成'" in ast.unparse(fn_am))
u = ast.unparse(fn_am)
i_wait = u.find("ST_WAIT") if 'ST_WAIT' in u else u.find("_st == 'wait'")
seg_wait = u[u.find("if _st == 'wait'"): u.find("elif") + 2500] if "if _st == 'wait'" in u else ''
chk('wait 出口补收尾: 松转身键', 'keyup=True' in seg_wait)
chk('wait 出口补收尾: 清唯一账', 'self._turn_key_vk = 0' in seg_wait)
chk('wait 出口补收尾: 开回攻击模块', '转向让位结束·等方向' in seg_wait)
chk('收尾只在"账非0"边沿做(不每帧刷、不顶别处的关)', seg_wait.count('if _vk0:') >= 1)
chk('两条边沿日志齐全(看得见开成功)', u.count('[朝向收尾]') == 2)

print('\n=== 5) 反向断言（范围没扩大）===')
fn_hck = find_fn(t_dm, '_hold_combat_key')
chk('撤销干净: _hold_combat_key 内无转向闸', fn_hck is not None and 'turning' not in ast.dump(fn_hck))
chk('_set_combat_move 内没有清锁/动锁(不撞11-20/11-27攻击中不动锁)',
    '_b_lock' not in ast.unparse(gate) if gate else False)
chk('should_turn 全项目仍只有 _attack_micro_move 一处调(谓词天然只限打怪中朝向)',
    len([1 for n in ast.walk(t_dm) if isinstance(n, ast.Call)
         and isinstance(n.func, ast.Attribute) and n.func.attr == 'should_turn']) == 1)
git = [x.strip().strip('"') for x in os.popen('git diff --name-only').read().splitlines() if x.strip()]
_main = [f for f in git if f.endswith('.py') and not f.startswith('_dev') and not f.startswith('_archive')]
chk('本轮主代码只动 dt_main.py + role_direction.py(巡游/巡路/跨层一字未碰)',
    sorted(_main) == sorted(['dt_main.py', 'role_direction.py']))
chk('combat_core / roam_mod / combat_logic 未改(不动巡游总纲)',
    not any(f in git for f in ['combat_core.py', 'roam_mod.py', 'combat_logic.py']))

print('\n结果: 通过 %d 项, 失败 %d 项' % (ok, len(bad)))
for b in bad: print('   未过:', b)
sys.exit(1 if bad else 0)