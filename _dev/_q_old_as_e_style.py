# -*- coding: utf-8 -*-
"""正确判据: 取整个 except 块体(同缩进连续行), 看是否引用 _e。上一版只看紧邻一行 -> 误判。"""
import os, re, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L = open(os.path.join(ROOT, "dt_main.py"), encoding="utf-8").read().splitlines()


def block_body(start):
    """start = `except ... :` 行号(1基), 返回该 except 的语句体(含其后的更深缩进行)。"""
    ind = len(L[start - 1]) - len(L[start - 1].lstrip())
    body, j = [], start + 1
    while j <= len(L):
        s = L[j - 1]
        if not s.strip():
            body.append(s); j += 1; continue
        k = len(s) - len(s.lstrip())
        if k <= ind:
            break
        body.append(s); j += 1
    return "\n".join(body)


silent, logged = [], []
for i in range(10200, min(12800, len(L))):
    if re.match(r"^\s*except Exception as _e:\s*$", L[i - 1]):
        b = block_body(i)
        if "_e" in re.sub(r"^\s*except.*$", "", b, flags=re.M):
            kind = "_ulog" if "_ulog('异常'" in b else ("_debug_log" if "_debug_log(" in b else "其它")
            logged.append((i, kind))
        else:
            silent.append(i)

print("本轮之前既有 + 本轮新增的 as _e 共 %d 处" % (len(logged) + len(silent)))
print("  有引用 _e(算留痕) = %d" % len(logged))
for k, v in collections.Counter(x[1] for x in logged).most_common():
    print("     %-12s %d 处" % (k, v))
print("  抓了 _e 却整块不用(真静默) = %d -> %s" % (len(silent), silent))

print("\n走 _debug_log 的既有留痕(不限频/不进面板异常栏)清单:")
for i, k in logged:
    if k == "_debug_log":
        print("   L%-6d %s" % (i, L[i].strip()[:70]))
