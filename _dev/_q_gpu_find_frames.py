# -*- coding: utf-8 -*-
"""先找出【真有怪】的帧, 再在那些帧上做 CPU vs DirectML 的框一致性对比.

为什么还要这一步: 上一轮三张对照图最高分只有 0.0019(=没怪), 只能证"数值管线一致",
证不了"有怪时两边出同样的框". 本脚本用 CPU 会话把盘上所有图扫一遍, 挑出真检出怪(>=0.30)的图,
再在那些图上做 DML 对比——有实证才收.
跑法: & 'G:\\conda\\envs\\yolo26\\python.exe' -X utf8 _dev\\_q_gpu_find_frames.py
"""
import os
import sys

import cv2
import numpy as np
import onnxruntime as ort

ROOT = r'G:\DeskTools_src'
ALT = r'G:\DeskTools'
MODEL = os.path.join(ROOT, 'YOLO', '射手村训练场1.onnx')
CONF = 0.30
MAX_SCAN = 400


def prep(frame, inp):
    h, w = frame.shape[:2]
    scale = min(inp / w, inp / h)
    nw, nh = int(w * scale), int(h * scale)
    px, py = (inp - nw) // 2, (inp - nh) // 2
    padded = np.full((inp, inp, 3), 114, dtype=np.uint8)
    padded[py:py + nh, px:px + nw] = cv2.resize(frame, (nw, nh))
    blob = cv2.dnn.blobFromImage(padded, 1 / 255.0, (inp, inp), swapRB=True, crop=False)
    return np.ascontiguousarray(blob, dtype=np.float32)


def make(providers):
    so = ort.SessionOptions()
    so.intra_op_num_threads = os.cpu_count() or 4
    so.inter_op_num_threads = 1
    return ort.InferenceSession(MODEL, sess_options=so, providers=providers)


def hits(out, conf=CONF):
    o = np.asarray(out[0])
    o = o[0] if o.ndim == 3 else o
    return [(round(float(r[0]), 1), round(float(r[1]), 1), round(float(r[2]), 1),
             round(float(r[3]), 1), round(float(r[4]), 4)) for r in o if float(r[4]) >= conf]


cand = []
for base in (ROOT, ALT):
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in ('.git', 'conda', '__pycache__', '_internal')]
        for fn in filenames:
            if fn.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp')):
                cand.append(os.path.join(dirpath, fn))
print('盘上候选图=%d 张, 最多扫 %d 张' % (len(cand), min(len(cand), MAX_SCAN)))

sess = make(['CPUExecutionProvider'])
iname = sess.get_inputs()[0].name
inp = int(sess.get_inputs()[0].shape[2])
found = []
for p in cand[:MAX_SCAN]:
    fr = cv2.imread(p)
    if fr is None:
        continue
    try:
        h = hits(sess.run(None, {iname: prep(fr, inp)}))
    except Exception:
        continue
    if h:
        found.append((p, fr.shape, h))
print('真有检出的图=%d 张' % len(found))
for p, sh, h in found[:12]:
    print('  %s %dx%d 检出%d个 最高分%.3f' % (os.path.relpath(p, ROOT), sh[1], sh[0], len(h),
                                              max(x[4] for x in h)))

if not found:
    print('\n!! 盘上没有一张带怪的图 —— 有怪帧的 CPU/DML 框一致性【未验证】, 需要真机跑一轮抓帧再测。')
    sys.exit(0)

sess_d = make([('DmlExecutionProvider', {'device_id': 0}), 'CPUExecutionProvider'])
print('\n===== 在有检出的帧上做 CPU vs DML 对比 =====')
print('DML 会话实际执行器=%s' % (sess_d.get_providers(),))
for p, sh, _ in found[:8]:
    fr = cv2.imread(p)
    x = prep(fr, inp)
    hb = hits(sess.run(None, {iname: x}))
    hd = hits(sess_d.run(None, {iname: x}))
    a = np.asarray(sess.run(None, {iname: x})[0], dtype=np.float64)
    b = np.asarray(sess_d.run(None, {iname: x})[0], dtype=np.float64)
    a = a[0] if a.ndim == 3 else a
    b = b[0] if b.ndim == 3 else b
    sd = float(np.max(np.abs(a[:, 4] - b[:, 4])))
    same = (hb == hd)
    bd = float(np.max(np.abs(np.array([h[:4] for h in hb]) - np.array([h[:4] for h in hd])))) if (hb and hd and same) else -1
    print('  %s 框数 CPU=%d/DML=%d 逐框一致=%s 分数最大差=%.6f 坐标最大差=%.2fpx'
          % (os.path.basename(p)[:26], len(hb), len(hd), same, sd, bd))
    if not same:
        print('     CPU=%s' % (hb[:5],))
        print('     DML=%s' % (hd[:5],))
