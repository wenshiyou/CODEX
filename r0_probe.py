# -*- coding: utf-8 -*-
"""R0 反应探针（方案 v6.2 D8 · 阶段A③）—— 只测边界, 零行为变化, 零判定。

四个边界（绝不插进已搬迁方法体, 保 hash 门禁）:
  ① det  : B线程整包发布后        → 检测周期/快慢档/最近怪dx,dy/发布延迟
  ② read : 主线 _combat_tick 读包后 → 包龄(发布→主线读到), 仅 seq 变化时落日志防刷屏
  ③ key  : 统一按键注入出口 _inject_key 顶部 → 按键时刻距最近检测帧/读包帧的 ms
  ④ perf : 5秒 daemon 线程采样进程 CPU%/RSS/线程数（同崩溃心跳先例, 不占主循环）

开关 = fight config 'r0_probe'（默认开, 不新增控件; 验收完可关）。
日志标签 [R0] —— 日志瘦身 L3 白名单须登记保留（任务#3）。
离线分析: _dev/_r0_analyze.py 读 debug.log 出"好几拍"ms 数与环占比。
内存纪律: 只存标量, 无增长容器; 所有入口 try/except 兜底, 探针故障绝不许影响行为。
"""
import time
import threading

_debug_log = lambda *a, **k: None


def set_logger(fn):
    global _debug_log
    _debug_log = fn


_on = True
_lock = threading.Lock()
_last_det_t = 0.0      # 上一检测帧时刻(算周期)
_det_seq = 0           # 最近检测帧整包序号
_det_t = 0.0           # 最近检测帧时刻
_read_t = 0.0          # 最近读包时刻(每帧更新, 供 key 算 since_read)
_read_seq = 0          # 最近落日志的读包序号(去重防刷屏)
_perf_started = False


def det(seq, t_det, n, locked, gap, ch, monsters, on=True):
    """边界①: B线程整包发布后调。字段全只读; 最近怪只算 dx/dy, 范围判定留给离线分析。"""
    global _on, _last_det_t, _det_seq, _det_t
    _on = bool(on)
    if not _on:
        return
    try:
        now = time.time()
        dx = dy = None
        if ch is not None and monsters:
            best = None
            for b in monsters:
                try:
                    if len(b) < 4:
                        continue
                    bx = (b[0] + b[2]) // 2
                    by = (b[1] + b[3]) // 2
                    d = abs(bx - ch[0]) + abs(by - ch[1])
                    if best is None or d < best[0]:
                        best = (d, bx - ch[0], by - ch[1])
                except Exception:
                    continue
            if best is not None:
                dx, dy = best[1], best[2]
        with _lock:
            cycle = (t_det - _last_det_t) * 1000.0 if _last_det_t else 0.0
            _last_det_t = t_det
            _det_seq = int(seq or 0)
            _det_t = t_det
        _debug_log("[R0] det seq=%d t=%.3f cycle=%.0f gear=%s gap=%.2f n=%d dx=%s dy=%s pub=%.0f" % (
            int(seq or 0), t_det, cycle, ('慢' if locked else '快'), float(gap or 0), int(n),
            ('%d' % dx) if dx is not None else '-',
            ('%d' % dy) if dy is not None else '-',
            (now - t_det) * 1000.0))
        _ensure_perf()
    except Exception:
        pass


def read(seq, pkt_t):
    """边界②: 主线读决策包后调。每帧更新 _read_t(标量), 仅 seq 变化落一条日志。"""
    global _read_t, _read_seq
    if not _on or seq is None:
        return
    try:
        now = time.time()
        with _lock:
            _read_t = now
            if int(seq) == _read_seq:
                return
            _read_seq = int(seq)
        age = (now - float(pkt_t)) * 1000.0 if pkt_t else -1.0
        _debug_log("[R0] read seq=%d t=%.3f age=%.0f" % (int(seq), now, age))
    except Exception:
        pass


def key(vk, up):
    """边界③: 统一按键注入出口顶部调。按下/抬起都记(转身时长/按住时长离线算)。"""
    if not _on:
        return
    try:
        now = time.time()
        with _lock:
            sd = (now - _det_t) * 1000.0 if _det_t else -1.0
            sr = (now - _read_t) * 1000.0 if _read_t else -1.0
            seq = _det_seq
        _debug_log("[R0] key vk=0x%02X %s seq=%d t=%.3f since_det=%.0f since_read=%.0f" % (
            int(vk), 'up' if up else 'dn', seq, now, sd, sr))
    except Exception:
        pass


def _ensure_perf():
    global _perf_started
    if _perf_started:
        return
    _perf_started = True
    threading.Thread(target=_perf_loop, name='r0_perf', daemon=True).start()


def _rss_mb():
    """Windows 原生取进程工作集(WorkingSet), 不引第三方依赖。取不到返回 -1。
    ★GetCurrentProcess 必须显式 restype=HANDLE: 默认 c_int 会把 64 位伪句柄截断成坏句柄。"""
    try:
        import ctypes
        from ctypes import wintypes

        class _PMC(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                        ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                        ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]
        pmc = _PMC()
        pmc.cb = ctypes.sizeof(_PMC)
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        h = k32.GetCurrentProcess()
        fn = getattr(k32, 'K32GetProcessMemoryInfo', None)
        if fn is None:
            fn = ctypes.windll.psapi.GetProcessMemoryInfo
        fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]
        fn.restype = wintypes.BOOL
        if fn(h, ctypes.byref(pmc), pmc.cb):
            return pmc.WorkingSetSize / 1048576.0
    except Exception:
        pass
    return -1.0


def _perf_loop():
    """边界④: 5秒一拍。CPU%=进程全线程 CPU 时间增量/墙钟增量(多核可>100%)。"""
    last_cpu = time.process_time()
    last_wall = time.time()
    while True:
        time.sleep(5.0)
        try:
            cpu = time.process_time()
            wall = time.time()
            pct = (cpu - last_cpu) / max(1e-6, wall - last_wall) * 100.0
            last_cpu, last_wall = cpu, wall
            if not _on:
                continue
            _debug_log("[R0] perf cpu=%.0f%% rss=%.0fMB thr=%d" % (
                pct, _rss_mb(), threading.active_count()))
        except Exception:
            pass