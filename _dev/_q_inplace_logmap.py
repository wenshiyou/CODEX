# -*- coding: utf-8 -*-
"""只查原地打怪这一块: 抽出原地全段会打的日志文案 -> 对现场 debug.log 计数, 并算每次原地跑了多久。"""
import io
import os
import re
import sys
import json
import datetime

_R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DM = os.path.join(_R, "dt_main.py")
LOG = os.path.join(_R, "debug.log")

src = io.open(DM, encoding="utf-8", errors="replace").read().splitlines()

# 1) 原地真身区段: 从 _start_inplace 前的原地注释起, 到 _inplace_start_pickup 之后
lo = hi = None
for i, ln in enumerate(src):
    if ln.startswith("    def _load_inplace_settings"):
        lo = i
    if ln.startswith("    def _stop_all"):
        hi = i
        break
if hi is None:
    hi = len(src)
seg = src[lo:hi]
print("原地区段: %d ~ %d  共 %d 行" % (lo + 1, hi, len(seg)))

# 2) 抽这一段里所有日志文案(静态前缀)
pat = re.compile(r'(?:_debug_log|_add_log)\s*\(\s*[fru]*["\'](.+?)["\']')
cands = []
for j, ln in enumerate(seg):
    m = pat.search(ln)
    if m:
        cands.append((lo + 1 + j, m.group(1)))
print("原地日志文案条数(定义点): %d" % len(cands))

# 3) 现场日志原文
raw = io.open(LOG, encoding="utf-8", errors="replace").read().splitlines()
print("debug.log 总行: %d" % len(raw))

# 4) 每条文案在现场出现几次(取文案里【%s之前的静态段】做匹配)
hit = []
zero = []
for no, txt in cands:
    key = re.split(r"%[sdrf]", txt)[0].strip()
    key = key.split("(")[0].strip()
    if len(key) < 4:
        continue
    n = sum(1 for r in raw if key in r)
    if n:
        hit.append((n, no, key))
    else:
        zero.append((no, key))
hit.sort(reverse=True)
print("\n=== 现场【打过】的原地日志 (次数 行号 文案) ===")
for n, no, key in hit[:30]:
    print("  %5d  %d  %s" % (n, no, key[:52]))
print("\n=== 现场【从没打过】的原地日志 (定义行号 文案) ===")
for no, key in zero[:40]:
    print("  %d  %s" % (no, key[:52]))

# 5) 每次原地跑了多久(启动->停止 配对)
ts = re.compile(r"^\[(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})\]")


def parse(r):
    m = ts.match(r)
    if not m:
        return None
    return datetime.datetime(2026, int(m.group(1)), int(m.group(2)),
                             int(m.group(3)), int(m.group(4)), int(m.group(5)))


ev = []
for r in raw:
    t = parse(r)
    if t is None:
        continue
    if "原地打怪：启动" in r:
        ev.append((t, "START"))
    elif "原地打怪：停止" in r:
        ev.append((t, "STOP"))
ev.sort()
print("\n=== 每次原地运行时长 ===")
cur = None
for t, k in ev:
    if k == "START":
        cur = t
    elif k == "STOP" and cur is not None:
        d = int((t - cur).total_seconds())
        print("  %s -> %s  = %d 秒" % (cur.strftime("%m-%d %H:%M:%S"), t.strftime("%H:%M:%S"), d))
        cur = None
for t, k in ev:
    if k == "START":
        pass
print("启动次数=%d 停止次数=%d" % (sum(1 for _, k in ev if k == "START"),
                                   sum(1 for _, k in ev if k == "STOP")))
