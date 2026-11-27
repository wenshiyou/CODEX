# -*- coding: utf-8 -*-
"""独立诊断⑥：交换事件检测器在真机换位期到底看到了什么？

用户口径（2026-10-28 定稿）：移动是【相邻两只一组】交换，可能两组同时
（1↔2 且 3↔4，或 2↔3 且 …），同时开始同时停。所以正确解法是"数交换事件 +
叠排列"，不是连续跟点。本脚本把每一帧的运动团 x、贴槽/贴中判定、以及检出的
交换全部打出来，用来核对 _swap_track 的判据对不对。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np

from lie_princess import LiePrincess

REAL = os.path.join("C:" + os.sep + "Users", "wenwen", "Videos", "Captures",
                    "MapleStory 2026-10-28 14-21-18.mp4")
SLOTS = [477, 580, 684, 788]


class FakeRec:
    def __init__(self):
        self._latest_frame = None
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
    t0 = float(sys.argv[1]) if len(sys.argv) > 1 else 153.0
    t1 = float(sys.argv[2]) if len(sys.argv) > 2 else 166.0
    lp = LiePrincess(FakeRec())
    lp.mode = 1
    lp._floor = lp._floor_locked = (435, 330, 847, 455)
    lp._slots = [(s, 392) for s in SLOTS]
    lp._gap = 103.0
    lp._roi = (SLOTS[0] - 36, 322, SLOTS[3] + 36, 482)
    cap = cv2.VideoCapture(REAL)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_MSEC, t0 * 1000.0)
    t = t0
    prev = None
    while t < t1:
        ok, fr = cap.read()
        if not ok:
            break
        t += 1.0 / fps
        xs = lp._motion_obs(fr)          # 依赖 _prev_fr 做帧差
        lp._prev_fr = fr                      # ★诊断脚本必须自己喂上一帧，否则永远零团
        gp = lp._gap
        near_slot, near_mid = set(), set()
        for x in xs:
            ds = [abs(x - s) for s in SLOTS]
            j = int(np.argmin(ds))
            if ds[j] < gp * 0.30:
                near_slot.add(j)
            for k in range(3):
                mid = (SLOTS[k] + SLOTS[k + 1]) / 2.0
                if abs(x - mid) < gp * 0.28:
                    near_mid.add(k)
        line = "%6.2fs 团=%-26s 贴槽=%-8s 贴中=%s" % (
            t, " ".join("%d" % int(x) for x in xs), sorted(z + 1 for z in near_slot),
            sorted("%d-%d" % (k + 1, k + 2) for k in near_mid))
        if line != prev:
            print(line)
            prev = line
    cap.release()


if __name__ == "__main__":
    main()
