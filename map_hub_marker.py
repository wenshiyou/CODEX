# -*- coding: utf-8 -*-
"""小地图人物光点的【标注绘制】公共实现(纯 numpy + cv2, 不依赖 Qt、不依赖 dt_main)。

★[2026-10-26 用户定稿] 画法:
  "检测黄色的 部分，弄个空心圆 蓝色框 ，把黄色部分包住，然后取他的中心"

  ① 检测黄色部分 —— 在【已缩放好的显示图】上直接找"亮黄"像素团(游戏自带黄光点)
  ② 蓝色空心圆 —— 把它完整包住(一眼看到"圈住了哪一块")
  ③ 取它的中心 —— 圆心 = 黄光点中心, 红色十字压上去

★为什么在【显示图】上检测, 而不是"源坐标 × 缩放比"再换算:
  小地图块 202×111 → 显示图 273×150, 缩放用 INTER_NEAREST —— 源里 1px 会摊成
  显示图里 1~2px。源黄心 6px 在显示图里变成 8~9px, 它在显示图上的**真实中心**
  并不等于 round(源中心 × 缩放比); 再叠加 `int()` 向零截断, 十字会系统性地偏到
  黄点的左上方(用户截图实测偏 1px)。
  直接在显示图上量, 量到什么就是什么 —— 零误差。

本模块被 dt_main.py(老面板 cv2 画布) 和 ui_common.py(新 UI 预览) 共用,
所以两边画出来完全一致。阈值与 dt_main.DOT_YELLOW_* 保持同一口径。
"""

import cv2
import numpy as np

# 亮黄阈值(与 dt_main.DOT_YELLOW_LO/HI 同口径: BGR 实测黄心 B≈34~68、G≈221~238、R=255)
DOT_YELLOW_LO = (0, 195, 210)      # BGR 亮黄心下限
DOT_YELLOW_HI = (110, 255, 255)    # BGR 亮黄心上限

# 蓝色空心圆(包住黄点) / 红色十字(压圆心)的 BGR
HUB_RING_COLOR = (255, 0, 0)        # 蓝色空心圆
HUB_CROSS_COLOR = (0, 0, 255)       # 红色十字 + 中心红实心点


def find_yellow_hub_center(disp_img, min_area=6):
    """在显示图上找游戏自带的【圆形】黄光点, 返回 (中心x, 中心y, 半径)。

    ★[2026-10-27 用户纠正] "是圆形的光点黄点" —— 光点是**圆**的, 不是方的:
      · 所以定位用 **最小外接圆**(cv2.minEnclosingCircle) 而不是外接框 ——
        最小外接圆对"被红线切断/局部缺失"的圆也稳健(用所有黄色像素算圆),
        外接框在缺一块时会明显偏移。
      · 圆心取**最小外接圆的圆心**, 不是外接框中心 —— 圆形光点的圆心才是真中心。
      · 加**圆度校验**(面积/外接圆面积) —— 真正的圆约 0.7~1.0, 细长黄条/箭头约 0.2~0.4,
        据此排除小地图上其它黄色元素。
      · 半径取"能把所有黄像素都装进去"的最小半径(用圆心到最远黄像素的距离),
        保证蓝色空心圆**完整包住黄色部分**。

    找不到返回 None。
    """
    try:
        if disp_img is None or getattr(disp_img, "size", 0) == 0:
            return None
        _m = cv2.inRange(disp_img, np.array(DOT_YELLOW_LO), np.array(DOT_YELLOW_HI))
        # ★用 findContours 拿【轮廓点集】(connectedComponentsWithStats 的第4个返回值是
        #   "每个连通域的质心", 不是像素坐标列表 —— 传给它会得到 r=0 的垃圾圆)
        _cnts, _hier = cv2.findContours(_m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        _H, _W = _m.shape[:2]
        _best = None
        for _c in _cnts:
            _a = int(cv2.contourArea(_c))
            if _a < min_area:
                continue
            _pts = _c.reshape(-1, 2).astype(np.float32)
            (_cx, _cy), _r0 = cv2.minEnclosingCircle(_pts)
            if _r0 < 1.5:
                continue
            # ★★圆形判据用【覆盖率】而不是圆度:
            #   圆度 = 轮廓面积/圆面积 —— 游戏光点黄心内部有深色纹路, 黄像素被挖空,
            #   圆度会从 0.64 掉到 0.29, 用圆度会把真光点误杀(实测踩过)。
            #   覆盖率 = 外接圆内的黄像素数/圆面积 —— 内纹挖空不影响(实测 0.77~0.83),
            #   而细长黄条/箭头只有 0.2~0.4, 照样能排除。
            _x0 = max(0, int(_cx) - int(_r0) - 2); _x1 = min(_W, int(_cx) + int(_r0) + 3)
            _y0 = max(0, int(_cy) - int(_r0) - 2); _y1 = min(_H, int(_cy) + int(_r0) + 3)
            if _x1 <= _x0 or _y1 <= _y0:
                continue
            _sub = _m[_y0:_y1, _x0:_x1]
            _yy, _xx = np.mgrid[_y0:_y1, _x0:_x1]
            _in = ((_xx - _cx) ** 2 + (_yy - _cy) ** 2) <= (_r0 * _r0)
            _cnt_in = int((_sub[_in] > 0).sum())
            _cover = _cnt_in / (np.pi * _r0 * _r0)
            if _cover < 0.45:
                continue
            if _best is None or _a > _best[0]:
                _best = (_a, float(_cx), float(_cy), float(_r0), _pts)
        if _best is None:
            return None
        _a, _cx, _cy, _r0, _pts = _best
        # 半径: 圆心到最远黄像素的距离(保证圆完整包住黄色部分), 再 +1 留边
        _d = np.hypot(_pts[:, 0] - _cx, _pts[:, 1] - _cy)
        _r = int(np.ceil(float(_d.max()))) + 1
        return (_cx, _cy, _r)
    except Exception:
        return None


def draw_yellow_hub_marker(disp_img, cx, cy, r):
    """在显示图上画"蓝色空心圆包住黄光点" + 红色十字压圆心。

    用户2026-10-26定稿的画法:
      ① 蓝色空心圆(粗2)完整包住黄色光点部分 —— 一眼看到"圈住了什么"
      ② 红色十字(横6/竖6)压在圆心 —— 老面板一直是这个标, 保持一致
      ③ 圆心红色实心点(半径2) —— 老面板一致
    返回是否画成功。
    """
    try:
        if disp_img is None:
            return False
        _ix = int(round(cx))
        _iy = int(round(cy))
        _ir = int(max(2, r))
        # 蓝圈粗1: 细一点才像"标注框", 粗2会把黄点整个盖住看不清
        cv2.circle(disp_img, (_ix, _iy), _ir, HUB_RING_COLOR, 1)                    # 蓝色空心圆
        cv2.line(disp_img, (_ix - 6, _iy), (_ix + 6, _iy), HUB_CROSS_COLOR, 1)      # 红十字横
        cv2.line(disp_img, (_ix, _iy - 6), (_ix, _iy + 6), HUB_CROSS_COLOR, 1)      # 红十字竖
        cv2.circle(disp_img, (_ix, _iy), 2, HUB_CROSS_COLOR, -1)                    # 中心红实心点
        return True
    except Exception:
        return False
