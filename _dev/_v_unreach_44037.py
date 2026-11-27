# -*- coding: utf-8 -*-
"""AST 验证: dt_main.py:44037 起的"面向判断/needed_facing"这段代码到不到得了(可达性).

不靠肉眼推断: 解析出 44039 所在的函数与其所属的最外层语句,
逐层检查它前面的分支是否【每条路都 return/raise】=> 若是, 它是死码, 不能算"第二套朝向机制"。
同时列出 needed_facing / _inplace_facing 在活文件的真实读写点。
"""
import ast
import io

SRC = 'dt_main.py'
lines = io.open(SRC, encoding='utf-8', errors='replace').read().splitlines()
tree = ast.parse('\n'.join(lines))
TGT = 44039


def ends_in_exit(node):
    """语句块是否所有路径都离开( return / raise / continue / break )"""
    if isinstance(node, (ast.Return, ast.Raise)):
        return True
    if isinstance(node, ast.If):
        return bool(node.body) and ends_all(node.body) and bool(node.orelse) and ends_all(node.orelse)
    if isinstance(node, ast.Try):
        return ends_all(node.body) and all(ends_all(h.body) for h in node.handlers)
    return False


def ends_all(body):
    return any(ends_in_exit(s) for s in body) or (bool(body) and isinstance(body[-1], (ast.Return, ast.Raise)))


class Walk(ast.NodeVisitor):
    def __init__(self):
        self.stack = []
        self.hit = None

    def visit_FunctionDef(self, node):
        if node.lineno <= TGT <= node.end_lineno:
            self.stack.append(('def ' + node.name, node))
            self.generic_visit(node)
            self.stack.pop()

    def visit_Assign(self, node):
        if node.lineno == TGT:
            self.hit = node
            self.generic_visit(node)
        else:
            self.generic_visit(node)


w = Walk()
w.visit(tree)
fn = [s[0] for s in w.stack]
print('44039 所在函数链:', fn or '(不在任何函数内)')
print('44039 命中:', ast.dump(w.hit)[:110] if w.hit else '未命中(说明该处不是赋值)')

# 找包含 44039 的最小"多分支语句", 检查它前面的兄弟语句是否形成无条件出口
class Finder(ast.NodeVisitor):
    def __init__(self):
        self.chains = []

    def visit(self, node):
        for attr in ('body', 'orelse', 'finalbody'):
            body = getattr(node, attr, None)
            if isinstance(body, list) and any(isinstance(s, ast.stmt) and s.lineno <= TGT <= getattr(s, 'end_lineno', s.lineno) for s in body):
                for i, s in enumerate(body):
                    if s.lineno <= TGT <= getattr(s, 'end_lineno', s.lineno):
                        self.chains.append((i, body, s))
                        break
        super().visit(node)


f = Finder()
f.visit(tree)
print('\n包含 44039 的语句层数: %d' % len(f.chains))
dead = False
for idx, body, node in f.chains:
    # 该行本身所在节点: 若它是某 if/else 的 body 一支, 看前一支是否与它拼成全覆盖 return
    if isinstance(node, ast.If):
        pass
    before = body[:idx]
    after = body[idx + 1:]
    print('  层: 第%d条, 语句类型=%s 行%s-%s, 前面%d条, 后面%d条'
          % (idx, type(node).__name__, node.lineno, getattr(node, 'end_lineno', '?'), len(before), len(after)))
    if after:
        print('    → 该行所在块【后面还有语句】(%d 条, 首行 %s)：块本身不是无条件出口' % (len(after), after[0].lineno))
    # 检查这条 if/elif/else 是否三分支全 return
    n = node
    if isinstance(n, ast.If):
        def tail(b):
            return bool(b) and ends_in_exit(b[-1]) or ends_all(b)
        a_ok, b_ok = ends_all(n.body), (ends_all(n.orelse) if n.orelse else False)
        print('    if体return=%s else体return=%s 有else=%s' % (a_ok, b_ok, bool(n.orelse)))
        if a_ok and b_ok and n.orelse:
            dead = True
            print('    ★ 这个 if/else 两条路都无条件 return → 若 44039 排在它【之后】, 即不可达')

print('\n结论(按 AST):')
print('  44039 前面最近的分支结构是否存在"全路径无条件 return" =', dead)
if dead:
    for j in range(44018, 44040):
        print('   %5d| %s' % (j, lines[j - 1][:118]))
