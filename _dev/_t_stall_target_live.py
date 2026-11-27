# -*- coding: utf-8 -*-
"""取证链自检靶子(验"下次卡了能真查到证据"整条路)。

跑法: G:\\conda\\envs\\yolo26\\python.exe _dev\\_t_stall_target_live.py
每次在 _dev\\_selftest\\<时间>\\ 里生成 crash.log / debug.log / trace.txt, 不碰工程真日志。

它干什么:
  1) 从 dt_main.py 盘上抽【真码】(_stall_verdict/_stall_flag_paths/_stall_take_flag/
     _stall_watchdog_body) 在本进程里跑起来;
  2) 主线程照常 tick(所以"主循环停转"这一型不该报), 但三根抓屏戳故意停在 3 分钟前
     → 模拟今天 14:45 那种"进程没卡、画面定格"的 出新帧停摆;
  3) 跑到第 20 秒自己建 dump_now.flag → 验手动哨兵那一拍是否真把全线程栈写进 crash.log;
  4) 另起一根永远卡在持锁调用里的线程 → 栈里必须看得见它, 否则这份证据没用。
"""
import ast
import builtins
import os
import threading
import time
import traceback

SRC = r"G:\DeskTools_src\dt_main.py"
RUNDIR = os.path.join(r"G:\DeskTools_src\_dev\_selftest", time.strftime("%Y%m%d_%H%M%S"))
DEVDIR = os.path.join(RUNDIR, "_dev")
os.makedirs(DEVDIR, exist_ok=True)
CRASH = os.path.join(RUNDIR, "crash.log")
DEBUG = os.path.join(RUNDIR, "debug.log")
FLAG = os.path.join(DEVDIR, "dump_now.flag")
TRACE = os.path.join(RUNDIR, "trace.txt")


def say(*a):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), " ".join(str(x) for x in a))
    print(line, flush=True)
    with open(TRACE, "a", encoding="utf-8") as f:
        f.write(line + chr(10))


src = open(SRC, "r", encoding="utf-8").read()
tree = ast.parse(src)
NAMES = ("_stall_verdict", "_stall_flag_paths", "_stall_take_flag", "_stall_watchdog_body")
fn_nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
assert len(fn_nodes) == 4, "盘上缺函数: %s" % [n.name for n in fn_nodes]
pieces = [ast.get_source_segment(src, n) for n in fn_nodes]

# 真码要哪些全局名: 函数内赋值/参数/except名/【import as 别名】/内建 都剔掉,
# 剩下的必须靶子喂得到, 少一个当场报(上一轮就是漏喂 _STALL_DUMPED_AT 被静默吞, 白跑三回)
_local, _used = set(), set()
for f in fn_nodes:
    for a in ast.walk(f):
        if isinstance(a, ast.Name) and isinstance(a.ctx, ast.Store):
            _local.add(a.id)
        elif isinstance(a, ast.arg):
            _local.add(a.arg)
        elif isinstance(a, ast.ExceptHandler) and a.name:
            _local.add(a.name)
        elif isinstance(a, ast.alias):                      # import faulthandler as _fh
            _local.add(a.asname or a.name.split(".")[0])
        elif isinstance(a, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            _local.add(a.name)                              # 函数里嵌套定义的 def _age
        elif isinstance(a, ast.Lambda):
            _local.add("<lambda>")
_local.update(NAMES)   # 这四个是 exec 自己定义出来的兄弟函数, 不用靶子喂
for f in fn_nodes:
    for a in ast.walk(f):
        if isinstance(a, ast.Name) and isinstance(a.ctx, ast.Load):
            _used.add(a.id)
_need = sorted(n for n in _used if n not in _local and not hasattr(builtins, n))
say("真码要的全局名:", _need)

_cf = open(CRASH, "a", encoding="utf-8", buffering=1)


def _debug_log(msg, force=False):
    try:
        with open(DEBUG, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), msg))
        say("debug.log <-", msg[:130])
    except Exception as e:
        say("debug.log 写失败:", repr(e))


G = {"os": os, "time": time, "threading": threading, "traceback": traceback,
     "_cf": _cf, "NL2": chr(10), "_debug_log": _debug_log,
     "_debug_log_path": lambda: DEBUG, "_APP_KEY_RELEASE": None,
     "_STALL_DUMPED_AT": [0.0], "_STALL_ERR_LAST": [0.0], "_LOG_RUN": {"on": True},
     "_GRAB_STATS": {"t_main": time.time(), "t_detect": time.time() - 180.0,
                     "t_person": time.time() - 181.0, "t_relock": time.time() - 200.0,
                     "relock": 0, "grab": 0, "detect": 0, "person": 0, "forced": 0, "_last": None}}
for nm in ("STALL_DUMP_GAP_S", "STALL_DUMP_COOLDOWN_S", "STALL_DUMP_FLAG_NAME"):
    node = [n for n in tree.body if isinstance(n, ast.Assign)
            and getattr(n.targets[0], "id", None) == nm][0]
    G[nm] = ast.literal_eval(node.value)
_missing = sorted(n for n in _need if n not in G)
say("没喂到的(应为空):", _missing)
assert not _missing, "靶子没喂到位: %s" % _missing
exec("\n\n".join(pieces), G)
say("哨兵允许位置 =", G["_stall_flag_paths"]())
assert FLAG in G["_stall_flag_paths"](), "哨兵路径对不上, 白跑"


def _stuck_worker():
    lk = threading.Lock()
    lk.acquire()
    lk.acquire()   # 永久阻塞: 全线程栈里应能看见这根"卡在持锁调用里"的线


threading.Thread(target=G["_stall_watchdog_body"], daemon=True, name="stall-watchdog").start()
threading.Thread(target=_stuck_worker, daemon=True, name="detect_capture").start()
say("靶进程 PID=%d 目录=%s" % (os.getpid(), RUNDIR))
n = 0
while n < 50:
    G["_GRAB_STATS"]["t_main"] = time.time()
    if n == 20:
        open(FLAG, "w").write("manual")
        say("★t+20s 建手动哨兵(模拟用户双击 grab_stacks)")
    time.sleep(1.0)
    n += 1
    if n % 5 == 0:
        say("tick %d: crash.log=%d 字节 哨兵在=%s debug.log=%s"
            % (n, os.path.getsize(CRASH), os.path.exists(FLAG),
               os.path.getsize(DEBUG) if os.path.exists(DEBUG) else "无"))
say("收工: crash.log=%d 字节 目录=%s" % (os.path.getsize(CRASH), RUNDIR))
print("RUNDIR=" + RUNDIR)
