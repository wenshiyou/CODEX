# -*- coding: utf-8 -*-
"""L2 静态取证: _raw_hit_now / _first_ok / _first_ok2 在 dt_main.py 里到底有几次赋值、被谁读。
用 AST, 不受注释与字符串干扰。只读源码, 不改任何文件。"""
import ast
import io
import os
import sys

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dt_main.py")
with io.open(SRC, "r", encoding="utf-8") as f:
    tree = ast.parse(f.read(), filename=SRC)

TARGETS = ("_raw_hit_now", "_first_ok", "_first_ok2", "_can_strike", "_hold_eligible", "_has_vital")
stores = {k: [] for k in TARGETS}
loads = {k: [] for k in TARGETS}

for node in ast.walk(tree):
    if isinstance(node, ast.Name):
        nm = node.id
        if nm in TARGETS:
            if isinstance(node.ctx, ast.Store):
                stores[nm].append(node.lineno)
            else:
                loads[nm].append(node.lineno)
    # 也抓 AugAssign 与 if 测试里的位置
for nm in TARGETS:
    print("%-16s 赋值(Store)行=%s" % (nm, sorted(set(stores[nm])) or "无"))
    print("%-16s 读取(Load)行 =%s" % ("", sorted(set(loads[nm])) or "无"))

# 关键断言: _raw_hit_now 是否存在置 True 的赋值
rt = sorted(set(stores["_raw_hit_now"]))
print("\n--- 判定 ---")
print("dt_main.py 行数 = %d" % tree.body[-1].lineno)
if not rt:
    print("_raw_hit_now 无任何赋值 → 恒未定义")
else:
    src_lines = io.open(SRC, encoding="utf-8").read().splitlines()
    for ln in rt:
        print("赋值原文 %d: %s" % (ln, src_lines[ln - 1].strip()))
    print("_raw_hit_now 全部赋值都是 False = %s"
          % all("True" not in src_lines[ln - 1] for ln in rt))
