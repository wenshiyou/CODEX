# -*- coding: utf-8 -*-
"""列出验收链 5 个函数内全部 except:pass 的精确上下文, 供逐处改写核对。"""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L = open(os.path.join(ROOT, "dt_main.py"), encoding="utf-8").read().splitlines()

TARGET = ["_inplace_falljump_start", "_inplace_falljump_tick",
          "_inplace_mv_start", "_inplace_mv_step", "_inplace_cast"]

funcs = []
for i, l in enumerate(L):
    m = re.match(r"\s*def (\w+)", l)
    if m:
        funcs.append((i + 1, m.group(1)))

def owner(n):
    cur = "?"
    for ln, nm in funcs:
        if ln <= n:
            cur = nm
        else:
            break
    return cur

cnt = 0
for i in range(10200, 12700):
    if re.match(r"^\s*except Exception:\s*$", L[i - 1]) and re.match(r"^\s*pass\s*$", L[i]):
        o = owner(i)
        if o not in TARGET:
            continue
        cnt += 1
        ind = len(L[i - 1]) - len(L[i - 1].lstrip())
        print("### [%02d] L%d  宿主=%s  (except@%d pass@%d 缩进%d)" % (cnt, i, o, i, i + 1, ind))
        for j in range(max(1, i - 3), i + 3):
            mark = ">>" if j in (i, i + 1) else "  "
            print("   %s L%d| %s" % (mark, j, L[j - 1]))
        print()
print("总计 %d 处(预期 3+5+4+8+2=22)" % cnt)
