# -*- coding: utf-8 -*-
"""把现场 debug.log 里原地跑过的两段原文摊开(不按关键词过滤, 免得又漏)。"""
import io
import os

_R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
raw = io.open(os.path.join(_R, "debug.log"), encoding="utf-8", errors="replace").read().splitlines()

print("总行=%d" % len(raw))
print("\n=== 所有含[面向]的行 ===")
for i, r in enumerate(raw):
    if "面向" in r:
        print("%5d %s" % (i + 1, r[:150]))

print("\n=== 含 原地/启动/停止 的行(时间轴) ===")
for i, r in enumerate(raw):
    if ("原地" in r) or ("启动" in r and "[" in r) or ("停止" in r):
        print("%5d %s" % (i + 1, r[:150]))
