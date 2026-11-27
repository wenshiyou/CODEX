# -*- coding: utf-8 -*-
"""两项补查: ①原地段 % len( 全量除零面(不限变量名) ②10519 松键吞口现状 ③剩余51处分布"""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L = open(os.path.join(ROOT, "dt_main.py"), encoding="utf-8").read().splitlines()

funcs = [(i + 1, re.match(r"\s*def (\w+)", l).group(1))
         for i, l in enumerate(L) if re.match(r"\s*def \w+", l)]


def owner(n):
    cur = "?"
    for ln, nm in funcs:
        if ln <= n:
            cur = nm
        else:
            break
    return cur


print("=== ① 原地段所有 `% len(X)` 取模点(不限变量名) ===")
for i in range(10225, 12760):
    if i > len(L):
        break
    m = re.search(r"%\s*len\(([^)]*)\)", L[i - 1])
    if m and ("gi" in L[i - 1] or "index" in L[i - 1] or "%" in L[i - 1]):
        var = m.group(1)
        guarded = False
        for j in range(max(1, i - 6), i):
            s = L[j - 1]
            if re.match(r"^\s*(if|elif)\s+(not\s+)?%s\b" % re.escape(var.strip()), s) \
                    or re.match(r"^\s*if\s+%s\s*:" % re.escape(var.strip()), s) \
                    or ("%s else" % var.strip()) in s:
                guarded = True
        print("   L%-6d var=%-10s 宿主=%-26s 六行内守卫=%s" % (i, var, owner(i), guarded))
        if not guarded:
            print("          上下文: %s" % L[i - 1].strip()[:86])

print("\n=== ② 10519 现状(falljump_start 里的松键吞口) ===")
for i in range(10514, 10534):
    print("   L%-6d| %s" % (i, L[i - 1]))

print("\n=== ③ 剩余 except:pass 按宿主(验收链 vs 旁路) ===")
CHAIN = {"_inplace_cast", "_inplace_attack_tick", "_inplace_hold_tick", "_inplace_tick",
         "_inplace_falljump_start", "_inplace_falljump_tick", "_inplace_mv_start",
         "_inplace_mv_step", "_inplace_turn_check", "_inplace_edge_check_once",
         "_inplace_cands", "_inplace_gate_compare", "_start_inplace", "_stop_inplace",
         "_inplace_goto_arrived", "_inplace_start_pickup", "_inplace_retreat_tick",
         "_inplace_enter_wait_new", "_inplace_rearm_after_move", "_inplace_edge_face_restore"}
import collections
c1 = collections.Counter()
tot = 0
for i in range(10225, 12760):
    if i + 1 > len(L):
        break
    if re.match(r"^\s*except Exception:\s*$", L[i - 1]) and re.match(r"^\s*pass\s*$", L[i]):
        tot += 1
        c1[owner(i)] += 1
print("   剩余合计 = %d" % tot)
inchain = sum(v for k, v in c1.items() if k in CHAIN)
print("   其中验收链上 = %d / 旁路 = %d" % (inchain, tot - inchain))
for k, v in c1.most_common():
    print("      %-30s %d %s" % (k, v, "★链上" if k in CHAIN else ""))
