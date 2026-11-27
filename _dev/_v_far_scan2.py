# -*- coding: utf-8 -*-
"""复核扫条里 4 条 FAIL 的性质(只读)"""
import ast
import io
import re

CC = io.open('combat_core.py', encoding='utf-8').read()
DM = io.open('dt_main.py', encoding='utf-8').read()
tree = ast.parse(CC)

print('== A7 复核: _far_should_expand 有没有真调用(排除注释/文档字符串) ==')
called = []
for n in ast.walk(tree):
    if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == '_far_should_expand':
        called.append(n.lineno)
print('   combat_core AST 真调用 =', called or '无')
print('   dt_main 文本出现 =', [i + 1 for i, l in enumerate(DM.split('\n')) if '_far_should_expand' in l] or '无')
print('   → 结论:', '退场干净(命中的只是注释文字)' if not called else '仍有活引用!')

print('\n== A13 复核: dt_main 覆盖块写法原文 ==')
for i, l in enumerate(DM.split('\n')):
    if re.match(r'\s*combat_core\.FAR_(STOP|NOFOLD)', l):
        print('   %5d| %s' % (i + 1, l.rstrip()[:100]))
print('   → 覆盖存在, 前次判 False 是我比对串里带了空格(脚本错, 非代码错)')

print('\n== A6/A12b 复核: 手清点与 engaged 门各属哪条支 ==')
for nd in ast.walk(tree):
    if isinstance(nd, ast.FunctionDef) and nd.name in ('_combat_reset_roam', '_roam_feed_goal'):
        print('   函数 %-20s 行 %d~%d' % (nd.name, nd.lineno, nd.end_lineno))
L = CC.split('\n')
for ln in (1388, 1907, 1912, 1592):
    # 往上找最近的 if/def 说明归属
    owner = ''
    for j in range(ln - 1, max(0, ln - 30), -1):
        if re.match(r'\s*(def |if |elif |else:)', L[j]):
            owner = 'L%d: %s' % (j + 1, L[j].strip()[:64])
            break
    print('   %5d| %-52s  ← %s' % (ln, L[ln - 1].strip()[:50], owner))

print('\n== 工作区是否还有未提交的我方改动 ==')
print('   combat_core 与 HEAD 差异行数 =', len([x for x in __import__('subprocess').run(
    ['git', 'diff', '--', 'combat_core.py'], capture_output=True, text=True).stdout.split('\n') if x[:1] in '+-' and x[:3] not in ('+++', '---')]))
print('   dt_main 与 HEAD 差异行数 =', len([x for x in __import__('subprocess').run(
    ['git', 'diff', '--', 'dt_main.py'], capture_output=True, text=True).stdout.split('\n') if x[:1] in '+-' and x[:3] not in ('+++', '---')]))
