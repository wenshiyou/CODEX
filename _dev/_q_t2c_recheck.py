# -*- coding: utf-8 -*-
"""复算 L2 卷 T2c 的两个输入: hunks(来自 git diff) 与 span(原地系函数行区间)。"""
import ast, os, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DT = os.path.join(ROOT, "dt_main.py")
src = open(DT, encoding="utf-8").read()
tree = ast.parse(src)

imp = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and "inplace" in n.name]
span = set()
for f in imp:
    span.update(range(f.lineno, f.end_lineno + 1))
print("原地系函数 %d 个, span 覆盖行数 %d" % (len(imp), len(span)))
print("span 最大行号 = %d" % max(span))

out = subprocess.run(["git", "-C", ROOT, "diff", "-U0", "dt_main.py"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
hunks = []
for ln in out.splitlines():
    if ln.startswith("@@"):
        seg = ln.split()[1]
        hunks.append(int(seg.lstrip("-").split(",")[0]))
print("\ngit diff hunk 数 = %d" % len(hunks))
for h in hunks:
    print("  起点 %-7s 在原地span内=%s" % (h, h in span))
print("\nT2c 结果 = %s" % all(h in span for h in hunks))
print("注意: 若为 True 但存在非原地 hunk, 说明该判据被 span 扩大蒙混 -> 假绿")
