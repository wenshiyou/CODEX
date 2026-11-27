# -*- coding: utf-8 -*-
"""独立诊断②：箭头差分该用【相邻帧】还是【标识期基准帧】？

实机结论(诊断①)：相邻帧差分只在淡入那一瞬有信号，整个标识期只投出 1 票，
而蓝妆投出 4 票→模块靠"蓝妆(箭头未捕获)"锁的身份。离线校准时 16 帧连对
用的正是"和淡入前的静止基准比"。本脚本把两种差分的逐帧票数并排打出来。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np

from lie_princess import LiePrincess

REAL = os.path.join("C:" + os.sep + "Users", "wenwen", "Videos", "Captures",
                    "MapleStory 2026-10-28 14-21-18.mp4")


class FakeRec:
    def __init__(self, frame=None):
        self._latest_frame = frame
        self.window_rect = {"left": 0, "top": 0, "width": 1280, "height": 720}
        self.logs = []

    def _add_log(self, m):
        self.logs.append(m)

    def _debug_log(self, m):
        pass

    def _play_alert(self, n=5):
        pass

    def _show_lost_banner(self, t):
        pass


def main():
    seek = float(sys.argv[1]) if len(sys.argv) > 1 else 148.0
    span = float(sys.argv[2]) if len(sys.argv) > 2 else 14.0
    LP_THR = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    r = FakeRec()
    lp = LiePrincess(r)
    lp.mode = 1
    # 诊断用：钉死在 MARK 状态跑完整个标识期（不让它锁身份/超时退场），
    # 才能看到"相邻帧差分"与"基准帧差分"各自到底能攒几票。
    lp._lock = lambda *a, **k: None
    lp._lowconf = lambda *a, **k: None
    cap = cv2.VideoCapture(REAL)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_MSEC, seek * 1000.0)
    t, base, prev, hist = seek, None, None, []
    while t < seek + span:
        ok, fr = cap.read()
        if not ok:
            break
        t += 1.0 / fps
        r._latest_frame = fr
        lp._last = 0
        lp.tick()
        if lp._st not in ("MARK",) or not getattr(lp, "_band_set", False):
            continue
        cur = lp._red_band(fr)
        if base is None:
            base = cur.copy()
            print("基准帧 @%.2fs band y0=%d x0=%d 红像素=%d 槽=%s"
                  % (t, lp._band_y0, lp._band_x0, int(cur.sum()),
                     [s[0] for s in lp._slots]))
        xs = [sl[0] for sl in lp._slots]
        out = []
        for tag, ref in (("相邻", prev), ("基准", base)):
            if ref is None or ref.shape != cur.shape:
                out.append("%s=-" % tag)
                continue
            col = cv2.absdiff(cur, ref).sum(axis=0)
            if col.max() < LP_THR:
                out.append("%s=无(m=%d)" % (tag, int(col.max())))
                continue
            x = int(np.argmax(col)) + lp._band_x0
            j = int(np.argmin([abs(x - sx) for sx in xs]))
            d = abs(x - xs[j])
            out.append("%s=%d号@%d(距%d,m=%d)%s"
                       % (tag, j + 1, x, d, int(col.max()),
                          "" if d < getattr(lp, "_gap", 100.0) * 0.5 else " ✗超门"))
        hist.append((t, out, list(lp._votes_arrow)))
        prev = cur
    cap.release()
    print("\n--- 标识期逐帧（阈值 dmax>=%d）---" % LP_THR)
    for t_, out, v in hist:
        print("  %6.2fs  %-34s %-40s 模块票=%s" % (t_, out[0], out[1] if len(out) > 1 else "", v))
    for which in (0, 1):
        seq = [o[which].split("=")[1].split("号")[0] for _, o, _ in hist
               if len(o) > which and "无" not in o[which] and "超门" not in o[which]]
        print("%s命中分布: %s" % (["相邻帧", "基准帧"][which],
                                  dict((s, seq.count(s)) for s in set(seq))))


if __name__ == "__main__":
    main()
