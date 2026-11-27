# -*- coding: utf-8 -*-
"""L2: 从盘上抽 dt_main.py 里的真码(_stall_verdict / _stall_flag_paths / _stall_take_flag)执行,
喂现场真值验卡死判据 + 手动哨兵。不 import dt_main(它会起线程/碰硬件), 只抽本块真码。"""
import ast
import os
import threading

SRC = r"G:\DeskTools_src\dt_main.py"
src = open(SRC, "r", encoding="utf-8").read()
tree = ast.parse(src)

want_fn = {"_stall_verdict", "_stall_flag_paths", "_stall_take_flag"}
pieces, consts = [], {}
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in want_fn:
        pieces.append(ast.get_source_segment(src, node))
        want_fn.discard(node.name)
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in (
            "STALL_DUMP_GAP_S", "STALL_DUMP_COOLDOWN_S", "STALL_DUMP_FLAG_NAME"):
        consts[node.targets[0].id] = node.targets[0].id

assert not want_fn, "盘上缺函数: %s" % want_fn
assert len(consts) == 3, consts

LOGGED = []
ns = {"threading": threading, "os": os, "_debug_log_path": lambda: r"G:\DeskTools_src\debug.log",
      "_debug_log": lambda m, force=False: LOGGED.append(m)}
for name in consts:
    _node = [n for n in tree.body if isinstance(n, ast.Assign)
             and getattr(n.targets[0], "id", None) == name][0]
    ns[name] = ast.literal_eval(_node.value)
exec("\n\n".join(pieces), ns)
verdict, take_flag = ns["_stall_verdict"], ns["_stall_take_flag"]
GAP = ns["STALL_DUMP_GAP_S"]
N = 1_000_000.0


def d(main, det, per, rel):
    return {"t_main": N - main, "t_detect": N - det, "t_person": N - per, "t_relock": N - rel}


bad = 0
cases = [
    ("全新鲜+运行=不介入",                     d(0.5, 0.3, 0.2, 0.1), True, False, None),
    ("主循环停转(昨天16:47那种)",              d(40.0, 0.3, 0.2, 0.1), True, False, "主循环停转"),
    ("停止态没人出新帧=不误报(今天14:46~14:58)", d(0.5, 300.0, 300.0, 300.0), False, False, None),
    ("运行态出新帧停摆(旧尺测不到的一型)",       d(0.5, 180.0, 181.0, 200.0), True, False, "出新帧停摆"),
    ("主循环从未跑起来(t_main=0)+没手动=不冒",   d(0.0, 0.0, 0.0, 0.0), True, False, None),
    ("两型同时=优先报主循环停转",               d(40.0, 200.0, 200.0, 200.0), True, False, "主循环停转"),
    ("边界: tick恰好30.0=触发",                d(GAP, 0.1, 0.1, 0.1), True, False, "主循环停转"),
    ("边界: 最新一根戳恰好30.0=触发",           d(1.0, 40.0, GAP, 40.0), True, False, "出新帧停摆"),
    ("任一根戳还新鲜(29.9s)=不介入",            d(1.0, 200.0, 200.0, 29.9), True, False, None),
    ("三戳全0(刚点运行)+tick新鲜=不许天文数字",   {"t_main": N - 1.0, "t_detect": 0.0, "t_person": 0.0, "t_relock": 0.0}, True, False, None),
    ("三戳全0+tick也停了=只报主循环停转",        {"t_main": N - 40.0, "t_detect": 0.0, "t_person": 0.0, "t_relock": 0.0}, True, False, "主循环停转"),
    # ★手动哨兵: 不等门限, 一切正常也拍; 哪怕主循环从没 tick 过(启动即卡)也拍
    ("手动触发: 一切正常也拍一份",              d(0.2, 0.1, 0.1, 0.1), True, True, "手动触发"),
    ("手动触发: 停止态也拍(用户就是要点一张)",    d(0.2, 0.1, 0.1, 0.1), False, True, "手动触发"),
    ("手动触发: 主循环从没tick过也拍",          {"t_main": 0.0, "t_detect": 0.0, "t_person": 0.0, "t_relock": 0.0}, False, True, "手动触发"),
]
for name, dd, run, force, want in cases:
    got = verdict(dd, run, N, force)
    kind = got[0] if got else None
    ok = kind == want
    bad += 0 if ok else 1
    print("%s %s%s" % ("PASS" if ok else "FAIL !!", name, "" if not got else "  | " + got[1]))

# 文案必须带现场实测数值, 且不许天文数字
k, m = verdict(d(1.0, 180.0, 181.0, 200.0), True, N)
for token in ("类型=出新帧停摆", "出新帧停滞=180.0s", "B抓=180.0s", "人物=181.0s", "找回=200.0s", "运行态=是"):
    ok = token in m
    bad += 0 if ok else 1
    print(("PASS 文案带实测值: " if ok else "FAIL 文案缺实测值: ") + token)
_, m2 = verdict({"t_main": 0.0, "t_detect": 0.0, "t_person": 0.0, "t_relock": 0.0}, False, N, True)
bad += 0 if "找回=-1.0s" in m2 and "tick停滞=-1.0s" in m2 else 1
print(("PASS 从没跑过的戳显示 -1 " if "找回=-1.0s" in m2 else "FAIL 戳0没显示-1 ") + m2)
for _dd in (d(1.0, 200.0, 300.0, 0.0), d(40.0, 200.0, 300.0, 100.0)):
    _g = verdict(_dd, True, N)
    _t = _g[1] if _g else ""
    ok = "100000" not in _t and "1e+" not in _t
    bad += 0 if ok else 1
    print(("PASS 无天文数字" if ok else "FAIL 天文数字: ") + _t)

# ===== 手动哨兵真文件系统验 =====
root_flag = os.path.join(r"G:\DeskTools_src", ns["STALL_DUMP_FLAG_NAME"])
dev_flag = os.path.join(r"G:\DeskTools_src\_dev", ns["STALL_DUMP_FLAG_NAME"])
for p in (root_flag, dev_flag):
    if os.path.exists(p):
        os.remove(p)

LOGGED.clear()
print("\n-- 哨兵: 一处都没建 → 不该拍")
r1 = take_flag()
bad += 0 if r1 == (False, False) else 1
print(("PASS " if r1 == (False, False) else "FAIL !! ") + "无哨兵=%r" % (r1,))

print("-- 哨兵: 建在 _dev → 应拍一份并自己吃掉")
open(dev_flag, "w").write("test")
r2 = take_flag()
r3 = take_flag()
bad += 0 if (r2 == (True, True) and r3 == (False, False) and not os.path.exists(dev_flag)) else 1
print("%s 建_dev→%r 再叫一次→%r 文件已消失=%s" % ("PASS" if r2 == (True, True) and r3 == (False, False) and not os.path.exists(dev_flag) else "FAIL !!", r2, r3, not os.path.exists(dev_flag)))

print("-- 哨兵: 建在工程根(打包件没 _dev 的那条路) → 也应认")
open(root_flag, "w").write("test")
r4 = take_flag()
bad += 0 if r4 == (True, True) and not os.path.exists(root_flag) else 1
print("%s 建根→%r 文件已消失=%s" % ("PASS" if r4[0] else "FAIL !!", r4, not os.path.exists(root_flag)))

print("-- 哨兵: 删不掉(只读) → 必须给(拍, 未消费)并落一条带原因的日志, 不许静默吞")
try:
    open(dev_flag, "w").write("x")
    os.chmod(dev_flag, 0o444)
    r5 = take_flag()
    ok5 = r5 == (True, False) and any("手动哨兵删不掉" in x for x in LOGGED)
    bad += 0 if ok5 else 1
    print("%s 只读哨兵→%r 日志一条=%r" % ("PASS" if ok5 else "FAIL !!", r5, LOGGED))
finally:
    os.chmod(dev_flag, 0o644) if os.path.exists(dev_flag) else None
    for p in (dev_flag, root_flag):
        if os.path.exists(p):
            os.remove(p)

print("\n结果: %s (%d 项失败)" % ("全部 PASS" if bad == 0 else "有失败", bad))

# ===== 静态红线: 看门狗里不许有"吞异常不吭声"的 except(章程第5条禁区) =====
# 这条就是今天被实测咬过的位置: dump 写盘/整拍异常一旦被 except: pass 吃掉,
# "下次卡了查不到证据"就重新成立, 而且日志里一点痕迹都没有。
wd = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_stall_watchdog_body"]
assert wd, "盘上没有 _stall_watchdog_body"
silent = []
exempt = []
for h in ast.walk(wd[0]):
    if isinstance(h, ast.ExceptHandler):
        body = [x for x in h.body if not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant)
                                         and isinstance(x.value.value, str))]
        txt = ast.dump(h)
        # 已知豁免: 11-19 那条"停滞≥5s 物理松键"腿——AGENTS 明文一字未动, 它自带 except: pass。
        # 已挂账待拍板(问题清单本轮条③), 这里只登记不当失败。
        parent_try = None
        for n in ast.walk(wd[0]):
            if isinstance(n, ast.Try) and any(x is h for x in n.handlers):
                parent_try = n
        is_key_leg = parent_try is not None and "_APP_KEY_RELEASE" in ast.dump(parent_try)
        if is_key_leg and (len(body) == 1 and isinstance(body[0], ast.Pass)):
            exempt.append("行%d(11-19松键腿)" % h.lineno)
        elif len(body) == 1 and isinstance(body[0], ast.Pass):
            silent.append("裸 pass @行%d" % h.lineno)
        elif "_debug_log" not in txt and "traceback" not in txt:
            silent.append("只 pass 不吭声 @行%d" % h.lineno)
if exempt:
    print("已知豁免(AGENTS 明文不许动的松键腿, 已挂账): " + "; ".join(exempt))
if silent:
    print("FAIL !! 看门狗静默吞异常: " + "; ".join(silent))
    bad += len(silent)
else:
    print("PASS 看门狗每个 except 都留痕(%d 处)" % sum(1 for _ in ast.walk(wd[0])
                                                    if isinstance(_, ast.ExceptHandler)))

raise SystemExit(1 if bad else 0)
