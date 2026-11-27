# -*- coding: utf-8 -*-
"""实测: DirectML(GPU) 与 CPU 在【线上同一个模型、同一套预处理】下的耗时与结果一致性.

预处理口径照抄 dt_main._detect_monsters: letterbox 到模型导出尺寸(640)、pad=114、/255、swapRB.
跑法: & 'G:\\conda\\envs\\yolo26\\python.exe' -X utf8 _dev\\_q_gpu_bench.py
判读: ①sess.get_providers() 里到底有没有 Dml; ②单次推理 ms 前后; ③输出张量最大绝对差(算子算错就爆大);
     ④按线上 conf 过滤后框数/坐标是否一致; ⑤只指定 CPU 时必须照常跑(没显卡的机器不能崩).
"""
import os
import statistics
import sys
import time

import cv2
import numpy as np
import onnxruntime as ort

MODEL = r'G:\DeskTools_src\YOLO\射手村训练场1.onnx'
IMGS = [r'G:\DeskTools_src\_dev\_shots_out_real\shot_2_fight.png',
        r'G:\DeskTools_src\_dev\_shots_out_real\shot_0_home.png']
CONF = 0.25          # 线上面板默认量级, 只用于计数对比
N = 20

# 现场抓一张(游戏在跑就有真怪; 没跑也无妨, 只当第三张对照图)
_LIVE = r'G:\DeskTools_src\_dev\_q_live.png'
try:
    import mss as _mss
    with _mss.mss() as _s:
        _im = np.array(_s.grab(_s.monitors[1]))[:, :, :3]     # BGR
    cv2.imwrite(_LIVE, _im)
    IMGS.insert(0, _LIVE)
    print('现场抓图=%dx%d' % (_im.shape[1], _im.shape[0]))
except Exception as _e:
    print('现场抓图失败(不影响另两张对照): %r' % (_e,))


def prep(frame, inp):
    h, w = frame.shape[:2]
    scale = min(inp / w, inp / h)
    nw, nh = int(w * scale), int(h * scale)
    px, py = (inp - nw) // 2, (inp - nh) // 2
    padded = np.full((inp, inp, 3), 114, dtype=np.uint8)
    padded[py:py + nh, px:px + nw] = cv2.resize(frame, (nw, nh))
    blob = cv2.dnn.blobFromImage(padded, 1 / 255.0, (inp, inp), swapRB=True, crop=False)
    return np.ascontiguousarray(blob, dtype=np.float32)


def make(providers, threads):
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    try:
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    except Exception:
        pass
    return ort.InferenceSession(MODEL, sess_options=so, providers=providers)


def bench(tag, sess, x):
    name = sess.get_inputs()[0].name
    for _ in range(3):                      # 预热(DML 首跑要建图, 不计入)
        sess.run(None, {name: x})
    ms = []
    out_last = None
    for _ in range(N):
        t0 = time.perf_counter()
        out_last = sess.run(None, {name: x})
        ms.append((time.perf_counter() - t0) * 1000.0)
    ms.sort()
    p50 = statistics.median(ms)
    print('  %-10s 实际执行器=%s' % (tag, sess.get_providers()))
    print('  %-10s 单次ms: P50=%.1f  最快=%.1f  最慢=%.1f  (n=%d)'
          % ('', p50, ms[0], ms[-1], N))
    return p50, out_last


def boxes(out):
    o = np.asarray(out[0])
    o = o[0] if o.ndim == 3 else o          # (300,6): x1,y1,x2,y2,score,cls
    keep = [r for r in o if float(r[4]) >= CONF]
    return len(keep), [(int(r[0]), int(r[1]), int(r[2]), int(r[3]), round(float(r[4]), 4)) for r in keep]


def topk(out, k=5):
    o = np.asarray(out[0])
    o = o[0] if o.ndim == 3 else o
    idx = np.argsort(-o[:, 4])[:k]
    return [(int(r[0]), int(r[1]), int(r[2]), int(r[3]), round(float(r[4]), 4), int(r[5])) for r in o[idx]]


def compare(ca, cb):
    """分通道比: 空槽(双方都 0 分)的坐标是垃圾值, 不算不一致; 只比有分数的槽."""
    A = np.asarray(ca[0], dtype=np.float64)
    B = np.asarray(cb[0], dtype=np.float64)
    A = A[0] if A.ndim == 3 else A
    B = B[0] if B.ndim == 3 else B
    if A.shape != B.shape:
        return '形状不同 %s vs %s' % (A.shape, B.shape)
    sd = float(np.max(np.abs(A[:, 4] - B[:, 4])))          # 分数通道
    live = (np.maximum(A[:, 4], B[:, 4]) >= 0.01)          # 任一方认为有目标
    bd = float(np.max(np.abs(A[live, :4] - B[live, :4]))) if live.any() else 0.0
    return '分数最大差=%.6f  有目标槽=%d  这些槽坐标最大差=%.3fpx' % (sd, int(live.sum()), bd)


print('onnxruntime %s  可用执行器=%s' % (ort.__version__, ort.get_available_providers()))
print('模型=%s' % os.path.basename(MODEL))
ncpu = os.cpu_count() or 4
print('逻辑核=%d\n' % ncpu)

sess_cpu = make(['CPUExecutionProvider'], ncpu)
try:
    sess_gpu = make([('DmlExecutionProvider', {'device_id': 0}), 'CPUExecutionProvider'], ncpu)
except Exception as e:
    print('!! DML 会话建不起来(该环境不能上显卡): %r' % (e,))
    sess_gpu = None

for p in IMGS:
    if not os.path.isfile(p):
        print('跳过无图: %s' % p)
        continue
    fr = cv2.imread(p)
    inp = int(sess_cpu.get_inputs()[0].shape[2] if isinstance(sess_cpu.get_inputs()[0].shape[2], int) else 640)
    x = prep(fr, inp)
    print('图=%s %dx%d 输入=%d' % (os.path.basename(p), fr.shape[1], fr.shape[0], inp))
    c_ms, c_out = bench('CPU', sess_cpu, x)
    if sess_gpu is None:
        continue
    g_ms, g_out = bench('DML', sess_gpu, x)
    nb, cb = boxes(c_out)
    nbg, gb = boxes(g_out)
    print('  对比: 提速 %.1f 倍(CPU %.1fms → DML %.1fms)  框数(>=%.2f) CPU=%d/DML=%d'
          % ((c_ms / g_ms) if g_ms > 0 else 0, c_ms, g_ms, CONF, nb, nbg))
    print('  %s' % compare(c_out, g_out))
    print('   CPU top5=%s' % (topk(c_out),))
    print('   DML top5=%s' % (topk(g_out),))
    print()

print('=' * 72)
print('判读口径: 只有"DML 实际执行器含 Dml + 提速明显 + 输出差极小或逐框一致"三条同时成立才算可上;')
print('          任一条不成立 → 代码仍写 DML 优先但真机保持 CPU, 并回滚此包.')
