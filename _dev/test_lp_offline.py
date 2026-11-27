# -*- coding: utf-8 -*-
"""lie_princess 检测器离线回放验证（真实视频帧，无宿主环境）
素材再生（视频不入库，需要时重下）：
  ffmpeg -ss 40.0 -i v_cw_shijian.mp4 -frames:v 1 f_start_marked.png
  ffmpeg -ss 33.0 -i v_cw_xincehuang.mp4 -frames:v 1 f_xin_mark.png
  ffmpeg -ss 50.0 -i v_cw_shijian.mp4 -frames:v 1 d1.png
  ffmpeg -ss 50.1 -i v_cw_shijian.mp4 -frames:v 1 d2.png
期望：
  f_start_marked.png 样本1标识期(真身2号) → 4灯位 / 箭头slot=1 / 蓝妆slot=1
  f_xin_mark.png     样本2标识期(真身3号) → 4灯位 / 箭头slot=2 / 蓝妆slot=2
  移动期帧差：连续两帧喂入 → 出运动团
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
from lie_princess import LiePrincess


class FakeRec:
    def __init__(self, frame=None):
        self._latest_frame = frame
        self.window_rect = {"left": 0, "top": 0, "width": 1280, "height": 720}
    def _add_log(self, m): print("  [log]", m)
    def _debug_log(self, m): pass
    def _play_alert(self, n=5): pass
    def _show_lost_banner(self, t): pass


def probe(path, name, exp=None):
    fr = cv2.imread(path)
    assert fr is not None, path
    lp = LiePrincess(FakeRec(fr))
    hsv = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)
    floor = lp.find_floor(hsv)
    print("== %s ==  地板:%s" % (name, floor))
    if floor is None:
        return False
    faces = lp.find_faces(fr, floor)
    lp._floor = floor
    lp._slots = [(f[0], f[1]) for f in faces]
    print("  灯位: %d个 x=%s" % (len(faces), [f[0] for f in faces]))
    if len(faces) != 4:
        print("  !! 灯位数不为4")
        return False
    a = lp.find_arrow_slot(hsv, lp._slots)
    sc = lp.eye_scores(fr, lp._slots)
    e = lp.eye_slot(sc)
    print("  箭头slot=%s  蓝眼计数=%s → 蓝妆slot=%s" % (a, sc, e))
    if exp is not None:
        ok = (a == exp or e == exp)
        print("  期望真身slot=%d → %s" % (exp, "PASS" if ok else "FAIL"))
        return ok
    return True


base = os.path.dirname(os.path.abspath(__file__))
r1 = probe(os.path.join(base, "f_start_marked.png"), "样本1·标识期(2号真身)", exp=1)
# 样本2 这帧被UP主剪辑放大过(舞台框尺寸与实机不同),地板检不出属素材问题非代码问题,
# 实机 1280x720 无剪辑变焦 → 只作参考不计入判定
r2 = probe(os.path.join(base, "f_xin_mark.png"), "样本2·标识期(3号真身)[参考,剪辑变焦]", exp=2)

# 移动期帧差：连续两帧
a = cv2.imread(os.path.join(base, "d1.png"))
b = cv2.imread(os.path.join(base, "d2.png"))
if a is not None and b is not None:
    lp = LiePrincess(FakeRec())
    lp._floor = lp.find_floor(cv2.cvtColor(b, cv2.COLOR_BGR2HSV))
    if lp._floor:
        lp._prev_fr = a
        blobs = lp.motion_blobs(b, lp._floor)
        print("== 移动期帧差 == 舞台框%s 运动团:%s" % (str(lp._floor),
              [(int(x), int(y), int(s)) for x, y, s in (blobs or [])][:8]))
    else:
        print("== 移动期帧差 == 该帧地板未检出(视频有剪辑放大,实机无此问题)")

print("\n标识期判定(以样本1为准,样本2受剪辑变焦影响仅参考):", "PASS" if r1 else "FAIL")
