# -*- coding: utf-8 -*-
"""原地段 except:pass 按宿主函数归类, 并标出是否落在五条验收链上。"""
import os, re, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L = open(os.path.join(ROOT, "dt_main.py"), encoding="utf-8").read().splitlines()

# 函数区间表(原地段)
funcs = [(i + 1, re.match(r"\s*def (\w+)", l).group(1))
         for i, l in enumerate(L) if re.match(r"\s*def \w+", l) and 10200 <= i + 1 <= 12700]

def owner(n):
    cur = "?"
    for ln, nm in funcs:
        if ln <= n:
            cur = nm
        else:
            break
    return cur

rows = collections.Counter()
det = []
for i in range(10225, min(12700, len(L))):
    if re.match(r"^\s*except Exception:\s*$", L[i - 1]) and re.match(r"^\s*pass\s*$", L[i]):
        rows[owner(i)] += 1
        det.append((i, owner(i)))

print("原地段 except:pass 总数 = %d, 分布在 %d 个函数\n" % (sum(rows.values()), len(rows)))
# 五条验收链相关函数白名单(实测链上)
CHAIN = {"_inplace_cast", "_inplace_attack_tick", "_inplace_hold_tick", "_inplace_tick",
         "_inplace_falljump_start", "_inplace_falljump_tick", "_inplace_mv_start",
         "_inplace_mv_step", "_inplace_turn_check", "_inplace_edge_check_once",
         "_inplace_cands", "_inplace_gate_compare", "_start_inplace", "_stop_inplace",
         "_inplace_goto_arrived", "_inplace_start_pickup", "_inplace_retreat_tick",
         "_inplace_enter_wait_new", "_inplace_rearm_after_move", "_inplace_edge_face_restore"}
for nm, c in rows.most_common():
    tag = "★验收链上" if nm in CHAIN else "  旁路/工具"
    print("  %s  %-34s %d 处" % (tag, nm, c))
print("\n验收链上的吞口合计 = %d 处" % sum(c for nm, c in rows.items() if nm in CHAIN))
