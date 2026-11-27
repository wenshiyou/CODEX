# -*- coding: utf-8 -*-
"""独立诊断④：绝对色相+形状能不能干净检出红箭头（彻底告别时间差分）。

真机量出来的色相分界：
  红箭头      H ≈ 5~12   (橙红)
  两侧幕布    H ≈ 172~175(品红)   ← 旧代码 RED_H 把 172~180 也算"红"，所以分不开
  SUCCESS字   H ≈ 177~178(粉红)
所以只要 H≤14 就同时甩掉幕布和结束文案。再加形状门(面积/宽/高/贴槽)。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np

REAL = os.path.join("C:" + os.sep + "Users", "wenwen", "Videos", "Captures",
                    "MapleStory 2026-10-28 14-21-18.mp4")
SLOTS = [477, 580, 684, 788]


def scan(fr, hmax=14, smin=140, vmin=130, amin=200):
    hsv = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    m = ((h <= hmax) & (s >= smin) & (v >= vmin)).astype(np.uint8)
    band = m[245:350, 430:860]
    n, _lab, st, cen = cv2.connectedComponentsWithStats(band, 8)
    out = []
    for i in range(1, n):
        x, y, w, hh, a = st[i]
        if a < amin or not (16 <= w <= 46) or not (20 <= hh <= 62):
            continue
        cx = float(cen[i][0]) + 430
        j = int(np.argmin([abs(cx - sx) for sx in SLOTS]))
        if abs(cx - SLOTS[j]) > 40:
            continue
        out.append((j + 1, int(cx), int(w), int(hh), int(a)))
    return out


def main():
    t0 = float(sys.argv[1]) if len(sys.argv) > 1 else 148.0
    t1 = float(sys.argv[2]) if len(sys.argv) > 2 else 188.0
    step = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
    cap = cv2.VideoCapture(REAL)
    hit, tot = 0, 0
    for t in np.arange(t0, t1, step):
        cap.set(cv2.CAP_PROP_POS_MSEC, float(t) * 1000.0)
        ok, fr = cap.read()
        if not ok:
            break
        tot += 1
        r = scan(fr)
        if r:
            hit += 1
            print("%6.1fs 箭头 %s" % (t, r))
    cap.release()
    print("检出 %d/%d 帧" % (hit, tot))


if __name__ == "__main__":
    main()
