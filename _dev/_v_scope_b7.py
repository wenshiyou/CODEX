# -*- coding: utf-8 -*-
"""批7 前置作用域核查: home.py 里 prev(478) 与 _tick(1352) 是否同一作用域,
   以及 lab_atk 要读的 rec / 后端属性在 _tick 里是否可见。用 ast 说话, 不猜。"""
import ast
import io
import sys

P = r'G:\DeskTools_src\ui_pages\home.py'
with io.open(P, encoding='utf-8') as f:
    src = f.read()
tree = ast.parse(src)

# 记录每个 FunctionDef 的 (名字, 起止行, 父链)
funcs = []


def walk(node, chain):
    for ch in ast.iter_child_nodes(node):
        if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs.append((ch.name, ch.lineno, ch.end_lineno, list(chain)))
            walk(ch, chain + [ch.name])
        else:
            walk(ch, chain)


walk(tree, ['<module>'])


def who(lineno):
    got = [n for n in funcs if n[1] <= lineno <= n[2]]
    # 取最内层
    got.sort(key=lambda x: x[1])
    return ' > '.join(['<module>'] + [g[0] for g in got]) if got else '<module>'


for ln, tag in ((362, 'card("小地图")'), (478, 'prev.setFixedSize'), (479, 'body.addWidget(prev)'),
                (1352, 'def _tick'), (1354, 'tick_minimap(mm, rec)'), (1355, 'QTimer(page)')):
    line = src.splitlines()[ln - 1].strip()
    print('L%-5s [%-22s] %s' % (ln, tag, who(ln)))
    print('        原文: %s' % line[:70])

# prev 与 _tick 的最近公共外层
print('\n结论判定:')
w_prev = who(479)
w_tick = who(1352)
sp, st = w_prev.split(' > '), w_tick.split(' > ')
common = 0
for a, b in zip(sp, st):
    if a == b:
        common += 1
print('  prev 作用域链 : %s' % w_prev)
print('  _tick 作用域链: %s' % w_tick)
print('  共同前缀层数 = %d / prev %d 层, _tick %d 层' % (common, len(sp), len(st)))
print('  同一函数内? %s' % (w_prev == w_tick))
# rec 从哪来
for ln in range(1, 400):
    L = src.splitlines()[ln - 1]
    if 'rec' in L and ('def build' in L or L.strip().startswith('def ')):
        print('\n  含 rec 的函数定义 L%d: %s' % (ln, L.strip()[:80]))
        break
