# -*- coding: utf-8 -*-
"""
[2026-11-24 方案3+5 的 L2 验证卷]
路子: 从盘上 dt_main.py 抽出【真实】的 _init_yolo / _ort_make_session / 取槽那几行,
      exec 进一个最小宿主类, 喂真模型(射手村训练场1.onnx)+真 onnxruntime-directml,
      再真起两条线程跑。不许凭记忆重抄逻辑, 抽不到指定特征文本就直接判失败。
要验的三件事:
  ① 白名单线程(detect_monster)拿到的是显卡会话; 非白名单线程拿到的一定是纯CPU会话; 两槽不同对象。
  ② 反面: 非白名单线程无论怎么跑, 都拿不到 Dml/Cuda 会话(显卡槽不可能被它建出来)。
  ③ 并发长跑不死: 挂机线程持续用显卡会话跑, 界面侧线程反复"作废两槽→重建→用CPU会话跑",
     这正是实测必崩的形状(一条线程run + 另一条线程建DML), 分槽后应当 0 异常。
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

S = io.open(SRC, encoding="utf-8", errors="ignore").read()
LINES = S.split("\n")


def grab_func(header_sig):
    """按顶格 4 空格缩进的 def 抽整个方法体(碰到下一个同级 def 或顶格行结束)。"""
    idx = None
    for i, ln in enumerate(LINES):
        if ln.startswith(header_sig):
            idx = i
            break
    if idx is None:
        raise SystemExit("抽不到函数: %s" % header_sig)
    body = [LINES[idx]]
    for ln in LINES[idx + 1:]:
        if ln.startswith("    def ") or ln.startswith("class ") or ln.startswith("@"):
            break
        body.append(ln)
    return "\n".join(body)


def grab_line(must):
    for ln in LINES:
        if must in ln:
            return ln
    raise SystemExit("抽不到行: %s" % must)


# ---------- 抽真码(带特征断言, 抽错就停) ----------
F_INIT = grab_func("    def _init_yolo(self):")
F_MK = grab_func("    def _ort_make_session(self, _ort, model_path, sess_options, want_gpu=True):")
L_GPU = grab_line("YOLO_GPU_THREADS = (")
L_RUN = grab_line("_run_sess = self._yolo_sess if threading.current_thread().name in YOLO_GPU_THREADS")
assert "_gpu = threading.current_thread().name in YOLO_GPU_THREADS" in F_INIT, "抽到的 _init_yolo 里没有按线程选槽那行"
assert "self._yolo_sess_cpu = _ns" in F_INIT, "抽到的 _init_yolo 里没有写CPU槽那行"
assert "if want_gpu:" in F_MK, "抽到的挑道口里没有 want_gpu 分流"
print("[抽码] _init_yolo %d行 / _ort_make_session %d行 / 白名单常量 / 取槽行 全部命中" % (
    len(F_INIT.split("\n")), len(F_MK.split("\n"))))

import numpy as np
import cv2

LOGS = []
LOG_LOCK = threading.Lock()


def _debug_log(msg, *a, **k):
    with LOG_LOCK:
        LOGS.append(msg % a if a and "%" in msg else str(msg))


ns = {
    "os": os, "np": np, "cv2": cv2, "threading": threading, "time": time,
    "_debug_log": _debug_log, "DATA_DIR": os.path.join(ROOT, "data"),
}
exec(L_GPU, ns)
exec("class _Host:\n" + F_INIT.replace("\n", "\n") + "\n" + F_MK + "\n", ns)
# 取槽那行单独 exec 成函数, 用于③里模拟 _detect_monsters 的推理入口
exec("def pick_sess(self):\n    %s\n    return _run_sess\n" % L_RUN.strip(), ns)
Host = ns["_Host"]
YOLO_GPU_THREADS = ns["YOLO_GPU_THREADS"]
print("[常量] 盘上显卡白名单 = %s" % (YOLO_GPU_THREADS,))


# 宿主桩: 补齐 _init_yolo 依赖的三个方法(只为跑通, 不改判定口径)
def _perf_onnx_threads(self):
    return 2


def _perf_val(self, k):
    return 0.15


def _read_onnx_input_size(self, p, d=640):
    import onnxruntime as _o
    try:
        sh = _o.InferenceSession(p, providers=["CPUExecutionProvider"]).get_inputs()[0].shape
        return int(sh[2]) if len(sh) >= 4 and isinstance(sh[2], int) else d
    except Exception:
        return d


Host._perf_onnx_threads = _perf_onnx_threads
Host._perf_val = _perf_val
Host._read_onnx_input_size = _read_onnx_input_size
Host.pick_sess = ns["pick_sess"]


def new_host():
    h = Host()
    h._yolo_net = None
    h._yolo_sess = None
    h._yolo_sess_cpu = None
    h._yolo_backend = None
    h._yolo_iname = "images"
    h._yolo_input = 640
    h._yolo_model_path = MODEL
    h._yolo_fail_t = 0
    return h


def one_frame(h):
    """真跑一帧: 走盘上的 _init_yolo, 再按盘上的取槽行取会话 run 一次。"""
    if not h._init_yolo():
        return None
    sess = h.pick_sess()
    if sess is None:
        return None
    blob = np.zeros((1, 3, h._yolo_input, h._yolo_input), dtype=np.float32)
    t0 = time.time()
    sess.run(None, {h._yolo_iname: blob})
    return (time.time() - t0) * 1000.0


RESULTS = {}
FAIL = []


def gpu_thread(stop_at):
    h = RESULTS["host"]
    one_frame(h)
    RESULTS["gpu_sess"] = h._yolo_sess
    # 挂机侧连跑: 界面侧同时在作废+重建(实测崩形状)
    ms = []
    while time.time() < stop_at:
        m = one_frame(h)
        if m:
            ms.append(m)
        time.sleep(0.01)
    RESULTS["gpu_frames"] = len(ms)
    RESULTS["gpu_ms_all"] = ms


def ui_thread(stop_at):
    h = RESULTS["host"]
    rounds = 0
    err = []
    bad_prov = []
    while time.time() < stop_at:
        try:
            # 模拟界面"换模型/切方案"三处置空点的真实动作(31419/6672/6842 都是这么写的)
            h._yolo_net = None
            h._yolo_sess = None          # 显卡槽照旧置空(实测置空不崩, 引用计数会护住正在run的对象)
            h._yolo_sess_cpu = None
            h._yolo_backend = None
            h._yolo_iname = "images"
            h._yolo_fail_t = 0
            # ★判据修正规格(20:30): 原来查的是"共享宿主上 h._yolo_sess 是否为 None",
            #   但显卡槽本就是挂机线程建的 → 那条判据测的是别人的动作, 属误报。
            #   正确判据 = 本线程 pick_sess() 拿到的会话必须是纯CPU, 且绝不出现在显卡槽的写入上。
            h._init_yolo()
            s = h.pick_sess()
            if s is None:
                err.append("本线程拿不到会话")
            else:
                pv = "+".join(s.get_providers())
                if pv != "CPUExecutionProvider":
                    bad_prov.append(pv)
                blob = np.zeros((1, 3, h._yolo_input, h._yolo_input), dtype=np.float32)
                s.run(None, {h._yolo_iname: blob})
                rounds += 1
        except Exception as e:
            err.append(repr(e))
        time.sleep(RESULTS.get("ui_gap", 0.05))
    RESULTS["ui_rounds"] = rounds
    RESULTS["ui_err"] = err
    RESULTS["ui_bad_prov"] = bad_prov


def main():
    if not os.path.exists(MODEL):
        raise SystemExit("找不到真模型: %s" % MODEL)
    print("\n===== ① 两条线程各自拿到什么会话 =====")
    h = new_host()
    RESULTS["host"] = h
    got = {}

    def probe(name, key):
        hh = new_host()
        def f():
            hh._init_yolo()
            got[key] = (hh._yolo_sess, hh._yolo_sess_cpu, threading.current_thread().name)
        t = threading.Thread(target=f, name=name)
        t.start(); t.join()
        return got[key]

    g_sess, g_cpu, gname = probe("detect_monster", "g")
    u_sess, u_cpu, uname = probe("tk_like_ui", "u")
    def prov(s):
        return "+".join(s.get_providers()) if s is not None else "None"
    print("   白名单线程%s → 显卡槽=%s  CPU槽=%s" % (gname, prov(g_sess), prov(g_cpu)))
    print("   普通线程  %s → 显卡槽=%s  CPU槽=%s" % (uname, prov(u_sess), prov(u_cpu)))
    HAS_GPU = any(("Dml" in prov(g_sess)) or ("Cuda" in prov(g_sess)) for _ in [0])
    if HAS_GPU:
        if "Dml" not in prov(g_sess) and "Cuda" not in prov(g_sess):
            FAIL.append("①白名单线程没拿到显卡会话")
        if prov(u_sess) != "None":
            FAIL.append("①反面不成立: 普通线程竞然建出了显卡槽会话")
        if "CPUExecutionProvider" not in prov(u_cpu) or len(prov(u_cpu).split("+")) != 1:
            FAIL.append("①普通线程的CPU槽不是纯CPU: %s" % prov(u_cpu))
        print("   [%s] ①正向: 显卡槽只被白名单线程建出来; 反面: 普通线程碰不到显卡槽" % ("过" if not FAIL else "否"))
    else:
        print("   [注意] 本机白名单线程也只拿到 %s → ①的显卡断言本轮不适用(按CPU跑的机器就该这样)" % prov(g_sess))
    # 两槽不同对象(独立会话, 不共用)
    h2 = new_host()
    th = threading.Thread(target=lambda: h2._init_yolo(), name="detect_monster"); th.start(); th.join()
    tu = threading.Thread(target=lambda: h2._init_yolo(), name="tk_like_ui"); tu.start(); tu.join()
    same = (h2._yolo_sess is not None and h2._yolo_sess is h2._yolo_sess_cpu)
    print("   [%s] ②两槽是否为同一对象: %s(应为 False=各自独立会话)" % ("过" if not same else "败", same))
    if same:
        FAIL.append("②两槽共用同一会话对象 → 分槽没生效")

    print("\n===== ③ 并发长跑(挂机用显卡 + 界面侧作废重建CPU) =====")

    def run_case(tag, gap, secs, with_ui):
        hh = new_host()
        RESULTS["host"] = hh
        RESULTS["ui_gap"] = gap
        RESULTS["ui_rounds"] = 0
        RESULTS["ui_err"] = []
        RESULTS["ui_bad_prov"] = []
        stop_at = time.time() + secs
        t1 = threading.Thread(target=lambda: gpu_thread(stop_at), name="detect_monster")
        t2 = threading.Thread(target=lambda: ui_thread(stop_at), name="ThreadPoolExecutor-0_1") if with_ui else None
        t1.start()
        if t2:
            t2.start()
        t1.join(timeout=secs + 30)
        if t2:
            t2.join(timeout=secs + 30)
        ms = RESULTS.get("gpu_ms_all", [])
        med = statistics.median(ms) if ms else 0
        print("   [%s] 挂机(显卡) %d 帧 / 中位 %.1fms / 最慢 %.1fms / 每秒 %.1f 贞  | 界面作废重建 %d 轮, 异常 %s, 非CPU会话 %s" % (
            tag, len(ms), med, max(ms) if ms else 0, len(ms) / secs,
            RESULTS["ui_rounds"], RESULTS["ui_err"][:2], RESULTS["ui_bad_prov"][:2]))
        if not ms:
            FAIL.append("③%s 挂机 0 帧" % tag)
        if RESULTS["ui_bad_prov"]:
            FAIL.append("③%s 界面线程拿到了非CPU会话: %s" % (tag, RESULTS["ui_bad_prov"][:1]))
        if RESULTS["ui_err"]:
            FAIL.append("③%s 界面侧异常: %s" % (tag, RESULTS["ui_err"][:2]))
        if t1.is_alive() or (t2 and t2.is_alive()):
            FAIL.append("③%s 线程没退出(疑似卡死)" % tag)
        return med, len(ms)

    base_med, base_n = run_case("基线-只有挂机", 0.05, 4, False)
    hard_med, hard_n = run_case("手点很密-每0.05s一轮", 0.05, 6, True)
    gen_med, gen_n = run_case("接近真实-每1.5s一轮", 1.5, 6, True)
    print("   互相影响: 中位 %.1fms(基线) → %.1fms(密集) → %.1fms(稀疏);  帧数 %d → %d → %d" % (
        base_med, hard_med, gen_med, base_n, hard_n, gen_n))
    if not FAIL:
        print("   [过] ③两条线程都正常退出、进程存活, 界面侧始终只碰CPU会话(该形状未分槽前实测必 0xC0000005)")

    print("\n===== 日志留痕(挑道口新加的那条该出现) =====")
    hit = [x for x in LOGS if "不在显卡白名单" in x]
    print("   命中 %d 条: %s" % (len(hit), hit[0][:96] if hit else "(无)"))
    if not hit:
        FAIL.append("非白名单建会话没留痕")

    print("\n================ L2 结论 ================")
    if FAIL:
        for x in FAIL:
            print("   败因: %s" % x)
        sys.exit(2)
    print("   全过")


if __name__ == "__main__":
    main()
