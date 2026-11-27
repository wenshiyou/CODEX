# -*- coding: utf-8 -*-
"""
[2026-11-24 3+5收尾 的 L2] 抽盘上真码, 不凭记忆重抄。
验两件事, 都带反向对照:
  甲) 攻击态检测窗: 真挂显卡→收紧到0.04; 只有CPU/会话没了→必须保持0.15(不许误伤低配机)
  乙) run 块: 无会话且 cv2 兜底槽也为 None → 必须返回[] 不许抛; 有 net → 仍走原 cv2 路
  丙) 收紧后实测代价: 按真实 90ms 一轮预算, 每轮一扫占多少
"""
import io
import os
import statistics
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "dt_main.py")
MODEL = os.path.join(ROOT, "YOLO", "射手村训练场1.onnx")
LINES = io.open(SRC, encoding="utf-8", errors="ignore").read().split("\n")


def grab(sig, stop_sig, name):
    try:
        a = next(i for i, ln in enumerate(LINES) if ln.startswith(sig))
    except StopIteration:
        raise SystemExit("抽不到: " + sig)
    body = [LINES[a]]
    for ln in LINES[a + 1:]:
        body.append(ln)
        if stop_sig in ln:
            break
    print("[抽码] %s 抽到 %d 行" % (name, len(body)))
    return "\n".join(body)


def grab_block(start_must, end_must, name):
    try:
        a = next(i for i, ln in enumerate(LINES) if start_must in ln)
        b = next(i for i, ln in enumerate(LINES) if end_must in ln and i >= a)
    except StopIteration:
        raise SystemExit("抽不到块: " + name)
    body = LINES[a:b + 1]
    print("[抽码] %s 抽到 %d 行" % (name, len(body)))
    return "\n".join(body)


import numpy as np

LOGS = []


def _debug_log(m, *a, **k):
    LOGS.append(m % a if a and "%" in m else str(m))


# ---- 甲: 抽真码 _d_stream_schedule ----
F_SCHED = grab("    def _d_stream_schedule(self, atk, now, last_s, slow):",
               "        return s_due, s_gap", "甲_窗调度")
assert "_gpu_live" in F_SCHED and "0.15" in F_SCHED, "抽到的窗调度里没有新判据"
assert "return s_due, s_gap" in F_SCHED, "抽到的窗调度不完整(没到 return)"
ns1 = {"any": any}
exec("class H1:\n" + F_SCHED + "\n", ns1)
H1 = ns1["H1"]

# ---- 乙: 抽真码 run 块 ----
F_RUN = grab_block("_run_sess = self._yolo_sess if threading.current_thread().name",
                   "out = self._yolo_net.forward()[0]", "乙_run块")
assert "elif self._yolo_net is None" in F_RUN and "return []" in F_RUN, "抽到的run块里没有新兜底"
ns2 = {"np": np, "threading": threading, "_debug_log": _debug_log,
       "YOLO_GPU_THREADS": ("detect_monster", "yolo_preload")}
# 原块本身就是 8 空格缩进(类内方法体), 直接挂到 run_it 下面, 不再另加缩进
exec("class H2:\n    def run_it(self, blob):\n" + F_RUN + "\n        return out\n", ns2)
H2 = ns2["H2"]

FAIL = []
import onnxruntime as ort

so = ort.SessionOptions()
so.intra_op_num_threads = 2
so.inter_op_num_threads = 1
sess_gpu = ort.InferenceSession(MODEL, sess_options=so,
                                providers=["DmlExecutionProvider", "CPUExecutionProvider"])
sess_cpu = ort.InferenceSession(MODEL, sess_options=so, providers=["CPUExecutionProvider"])
print("[现场] 显卡会话=%s  CPU会话=%s" % (sess_gpu.get_providers(), sess_cpu.get_providers()))

print("\n===== 甲 攻击态窗口(真码) =====")
cases = [
    ("atk=True  显卡会话在 _yolo_sess", H1(), sess_gpu, None, True, 0.04),
    ("atk=True  只有CPU会话挂错槽(模拟无显卡机)", H1(), sess_cpu, None, True, 0.15),
    ("atk=True  会话=None(换模型那一瞬)", H1(), None, None, True, 0.15),
    ("atk=False 移动态", H1(), sess_gpu, None, False, 0.04),
]
for tag, h, gs, net, atk, want in cases:
    h._yolo_sess = gs
    h._yolo_net = net
    due, gap = h._d_stream_schedule(atk, time.time(), 0.0, False)
    ok = abs(gap - want) < 1e-9
    print("   [%s] %-44s → s_gap=%.2f (期望%.2f)" % ("过" if ok else "败", tag, gap, want))
    if not ok:
        FAIL.append("甲 %s: 实际%.2f 期望%.2f" % (tag, gap, want))
h = cases[0][1]
h._yolo_sess = sess_gpu
due_slow, _ = h._d_stream_schedule(True, time.time(), 0.0, True)
print("   [%s] slow=True 必须不跑 → due=%s" % ("过" if not due_slow else "败", due_slow))
if due_slow:
    FAIL.append("甲 slow 没挡住")

print("\n===== 乙 run 块四种组合(真码) =====")
blob = np.zeros((1, 3, 640, 640), dtype=np.float32)


class FakeNet:
    def __init__(self):
        self.called = False

    def setInput(self, b):
        self.called = True

    def forward(self):
        return np.zeros((1, 300, 6), dtype=np.float32)


def mk(backend, sess, net, thname="detect_monster"):
    o = H2()
    o._yolo_backend = backend
    o._yolo_sess = sess
    o._yolo_sess_cpu = sess if thname != "detect_monster" else None
    o._yolo_net = net
    o._yolo_iname = sess.get_inputs()[0].name if sess is not None else "images"
    if net is not None and not hasattr(net, "iname"):
        pass
    return o


old_name = threading.current_thread().name
threading.current_thread = lambda: type("T", (), {"name": "detect_monster"})()
try:
    o = mk('ort', sess_gpu, None)
    out = o.run_it(blob)
    ok = hasattr(out, "shape")
    print("   [%s] 有显卡会话 → 真跑出来 shape=%s" % ("过" if ok else "败", getattr(out, "shape", None)))
    if not ok:
        FAIL.append("乙 正常路没跑通")

    o = mk('ort', None, None)
    try:
        r = o.run_it(blob)
        ok = (r == [])
        print("   [%s] 无会话+无兜底net → 返回 %r(必须[], 不许抛)" % ("过" if ok else "败", r))
        if not ok:
            FAIL.append("乙 兜底返回不是[]")
    except Exception as e:
        print("   [败] 无会话+无兜底net → 仍抛异常: %r" % (e,))
        FAIL.append("乙 兜底没挡住异常: %r" % (e,))

    fn = FakeNet()
    o = mk('ort', None, fn)
    try:
        out = o.run_it(blob)
        ok = fn.called
        print("   [%s] 无ort会话但有 cv2兜底net → 仍走原 cv2 路(被调用=%s)" % ("过" if ok else "败", fn.called))
        if not ok:
            FAIL.append("乙 cv2 兜底路被改坏")
    except Exception as e:
        print("   [败] cv2 兜底路抛了: %r" % (e,))
        FAIL.append("乙 cv2 路异常 %r" % (e,))

    o = mk(None, None, None)
    r = o.run_it(blob)
    print("   [%s] backend=None+net=None → %r" % ("过" if r == [] else "败", r))
    if r != []:
        FAIL.append("乙 backend=None 情形没兜住")
finally:
    threading.current_thread = old_name

print("\n===== 丙 收紧后实测代价(按真实一轮预算90ms节奏) =====")
iname = sess_gpu.get_inputs()[0].name
ms = []
n_rounds = 0
t_end = time.time() + 4.0
while time.time() < t_end:
    t0 = time.perf_counter()
    sess_gpu.run(None, {iname: blob})
    ms.append((time.perf_counter() - t0) * 1000)
    n_rounds += 1
    time.sleep(max(0.0, 0.09 - (time.perf_counter() - t0)))
med = statistics.median(ms)
print("   每轮都扫: %d 贞, 单次中位 %.1fms 最慢 %.1fms → 占 90ms 预算 %.0f%%" % (
    n_rounds, med, max(ms), med / 90 * 100))
if med / 90 > 0.5:
    FAIL.append("丙 YOLO 占预算超一半")
print("   留痕检查: 兜底日志条数=%d 内容=%s" % (
    len([x for x in LOGS if "无可用会话" in x]),
    ([x for x in LOGS if "无可用会话" in x] or ["无"])[0][:60]))

print("\n================ 结论 ================")
if FAIL:
    for x in FAIL:
        print("   败因: %s" % x)
    sys.exit(2)
print("   全过(甲4+slow1 / 乙4 / 丙1)")
