#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
calib_boxes.py  —  离线框位置校准工具（防封安全版）
====================================================
不直接在游戏窗口上画任何东西、不创建 WDA 窗口、不碰游戏进程、不挂常驻窗。
只在【一张游戏画面截图】上手动把框拖到正确位置，实时看到框移动，
然后把坐标写回运行时配置（data/chat_color_config.json 的 roi / color_roi）。

为什么安全：旧版的"聊天识别框调整"是画在游戏上方/控制面板里的（WDA 窗口），
那正是被 Nexon 判定、一封就封的红线。本工具只读一张图片文件，纯离线拖动保存，
窗口是普通 cv2 窗（非 WDA、不覆盖游戏），跑完即关。

用法：
  python calib_boxes.py                  # 自动找背景图：优先 data/calib_bg.png，否则最新 F4 快照
  python calib_boxes.py 我的截图.png      # 用指定截图（建议是 1280x720 客户区画布）

建议背景图：游戏 1280x720 客户区画面（不要带 Windows 边框）。
  · 最快：把一张干净的截图命名为 data/calib_bg.png 放好；
  · 或任意 PrintScreen 后裁掉边框存成 png 传入；
  · 或先用 F4 快照生成的 data/debug_snapshot/snap_*.png（上面已画了参考框，也能当背景拖）。

操作：
  鼠标左键拖动框体         = 移动
  鼠标左键拖动矩形四角手柄 = 缩放（仅聊天字框/色框；血条/蓝条阈值是竖框，只移不动）
  [s] 保存  [r] 复位到已存配置  [q] 退出
坐标：图片像素 = 运行时客户区坐标（与 chat_color_config.json 同一套），保存即生效。
"""
import sys
import os
import json
import cv2
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
CFG = os.path.join(DATA, "chat_color_config.json")
CALIB = os.path.join(DATA, "calib_boxes.json")
FRAME_CALIB = os.path.join(DATA, "frame_calib.json")  # 单一数据源(与 F4 共用)
SNAP_DIR = os.path.join(DATA, "debug_snapshot")

# 三模板搜索框（固定参考，只读）
TRI = (0, 0, 380, 280)


def _imread(path):
    """读中文路径图片（项目铁律：cv2 读中文路径必须 np.fromfile + imdecode）。"""
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), 1)


def load_cfg():
    cfg = {"roi": [10, 678, 745, 702], "color_roi": [10, 684, 25, 700]}
    if os.path.exists(CFG):
        try:
            with open(CFG, "r", encoding="utf-8-sig") as f:
                d = json.load(f)
            if isinstance(d.get("roi"), list) and len(d["roi"]) == 4:
                cfg["roi"] = [int(x) for x in d["roi"]]
            if isinstance(d.get("color_roi"), list) and len(d["color_roi"]) == 4:
                cfg["color_roi"] = [int(x) for x in d["color_roi"]]
        except Exception as e:
            print("[warn] 读取 chat_color_config.json 失败: %s" % e)
    return cfg


def load_calib():
    if os.path.exists(CALIB):
        try:
            with open(CALIB, "r", encoding="utf-8-sig") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


class Box:
    def __init__(self, key, label, color, kind, bbox):
        self.key = key
        self.label = label
        self.color = color        # BGR
        self.kind = kind          # 'rect' | 'bar'
        self.bbox = list(bbox)    # [x, y, w, h]

    def contains(self, x, y):
        bx, by, bw, bh = self.bbox
        return bx <= x <= bx + bw and by <= y <= by + bh

    def handle_at(self, x, y, tol=9):
        """矩形四角手柄命中检测：0=左上 1=右上 2=右下 3=左下，否则 -1。"""
        bx, by, bw, bh = self.bbox
        pts = [(bx, by), (bx + bw, by), (bx + bw, by + bh), (bx, by + bh)]
        for i, (px, py) in enumerate(pts):
            if abs(px - x) <= tol and abs(py - y) <= tol:
                return i
        return -1

    def marker_point(self):
        """竖框的标记点 = 顶中 (hx, hy)。"""
        bx, by, bw, bh = self.bbox
        return (bx + bw // 2, by)


def build_boxes(cfg, calib):
    boxes = []
    x1, y1, x2, y2 = cfg["roi"]
    boxes.append(Box("chat_roi", "聊天字框", (0, 255, 0), "rect", [x1, y1, x2 - x1, y2 - y1]))
    x1, y1, x2, y2 = cfg["color_roi"]
    boxes.append(Box("chat_color_roi", "聊天色框", (255, 255, 0), "rect", [x1, y1, x2 - x1, y2 - y1]))
    hpk = calib.get("hp_marker")
    if hpk and len(hpk) >= 2:
        hx, hy = int(hpk[0]), int(hpk[1])
    else:
        hx, hy = 460, 700  # 默认落在血条附近，用户拖到正确位置
    boxes.append(Box("hp_marker", "血条阈值点", (0, 0, 255), "bar", [hx - 3, hy, 6, 10]))
    mpk = calib.get("mp_marker")
    if mpk and len(mpk) >= 2:
        mx, my = int(mpk[0]), int(mpk[1])
    else:
        mx, my = 560, 700
    boxes.append(Box("mp_marker", "蓝条阈值点", (255, 0, 0), "bar", [mx - 3, my, 6, 10]))
    return boxes


def draw(img, boxes):
    canvas = img.copy()
    h, w = canvas.shape[:2]
    # 只读参考：三模板搜索框（细绿）
    cv2.rectangle(canvas, (TRI[0], TRI[1]), (TRI[0] + TRI[2], TRI[1] + TRI[3]), (0, 200, 0), 1)
    cv2.putText(canvas, "参考:三模板搜索框", (TRI[0] + 4, TRI[1] + 16),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 200, 0), 1)
    for b in boxes:
        bx, by, bw, bh = b.bbox
        if b.kind == "bar":
            # 竖框：6x10 描边（复刻 2026-10-24 前蒙板画法）
            cv2.rectangle(canvas, (bx, by), (bx + bw, by + bh), b.color, 1)
            cv2.line(canvas, (bx + bw // 2, by), (bx + bw // 2, by + bh), b.color, 1)
        else:
            cv2.rectangle(canvas, (bx, by), (bx + bw, by + bh), b.color, 2)
            for (px, py) in [(bx, by), (bx + bw, by), (bx + bw, by + bh), (bx, by + bh)]:
                cv2.rectangle(canvas, (px - 4, py - 4), (px + 4, py + 4), b.color, -1)
        # 标签
        lab = b.label
        if b.key in ("hp_marker", "mp_marker"):
            px, py = b.marker_point()
            lab += " (%d,%d)" % (px, py)
        else:
            lab += " [%d,%d,%d,%d]" % (bx, by, bx + bw, by + bh)
        cv2.putText(canvas, lab, (bx, by - 6 if by > 14 else by + bh + 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, b.color, 1)
    # 底部说明
    tip = "[左键拖动]移动  [拖四角]缩放(矩形框)  [s]保存  [r]复位  [q]退出"
    cv2.rectangle(canvas, (0, h - 22), (w - 1, h - 1), (0, 0, 0), -1)
    cv2.putText(canvas, tip, (8, h - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (220, 220, 220), 1)
    return canvas


def save_all(boxes):
    # 备份原配置
    if os.path.exists(CFG):
        try:
            import shutil
            shutil.copy2(CFG, CFG + ".bak")
        except Exception:
            pass
    # 读回现有配置（保留频道色等其它字段）
    d = {}
    if os.path.exists(CFG):
        try:
            with open(CFG, "r", encoding="utf-8-sig") as f:
                d = json.load(f)
        except Exception:
            d = {}
    kv = {}
    for b in boxes:
        if b.key == "chat_roi":
            bx, by, bw, bh = b.bbox
            kv["roi"] = [bx, by, bx + bw, by + bh]
        elif b.key == "chat_color_roi":
            bx, by, bw, bh = b.bbox
            kv["color_roi"] = [bx, by, bx + bw, by + bh]
    d.update(kv)
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    # 血条/蓝条阈值点存到 calib_boxes.json（供 F4 快照/后续覆盖用）
    cb = {}
    for b in boxes:
        if b.key in ("hp_marker", "mp_marker"):
            cb[b.key] = list(b.marker_point())
    with open(CALIB, "w", encoding="utf-8") as f:
        json.dump(cb, f, ensure_ascii=False, indent=2)
    # 同步写 frame_calib.json(单一数据源,与 F4 共用):chat/血蓝点 + 固定三模板搜索框
    fc = {"base_point": None, "frame_size": [1280, 720], "fixed": {
        "chat_roi": kv.get("roi"),
        "chat_color_roi": kv.get("color_roi"),
        "tri_search": list(TRI),
        "hp_marker": cb.get("hp_marker"),
        "mp_marker": cb.get("mp_marker"),
    }}
    try:
        if os.path.exists(FRAME_CALIB):
            import shutil
            shutil.copy2(FRAME_CALIB, FRAME_CALIB + ".bak")
        with open(FRAME_CALIB, "w", encoding="utf-8") as f:
            json.dump(fc, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print("[warn] 写 frame_calib.json 失败: %s" % e)
    print("[保存] chat_color_config.json roi=%s color_roi=%s" % (kv.get("roi"), kv.get("color_roi")))
    print("[保存] calib_boxes.json %s" % cb)
    print("[保存] frame_calib.json (单一数据源，F4 与之共用)")


def find_background(arg):
    if arg and os.path.exists(arg):
        return arg
    bg = os.path.join(DATA, "calib_bg.png")
    if os.path.exists(bg):
        return bg
    if os.path.isdir(SNAP_DIR):
        fs = sorted([os.path.join(SNAP_DIR, f) for f in os.listdir(SNAP_DIR)
                     if f.lower().endswith(".png")])
        if fs:
            return fs[-1]
    return None


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    path = find_background(arg)
    if not path:
        print("找不到背景图。请把一张 1280x720 游戏客户区截图放到 data/calib_bg.png，")
        print("或传入路径：python calib_boxes.py 我的截图.png")
        return
    img = _imread(path)
    if img is None:
        print("图片读取失败: %s" % path)
        return
    h, w = img.shape[:2]
    print("背景图: %s  尺寸=%dx%d" % (path, w, h))
    if (w, h) != (1280, 720):
        print("[注意] 不是 1280x720 客户区画布，坐标会按本图像素写回，"
              "若图含 Windows 边框请先裁掉再存，否则运行时对不上。")

    cfg = load_cfg()
    calib = load_calib()
    boxes = build_boxes(cfg, calib)

    state = {"mode": None, "box": None, "hi": -1, "ox": 0, "oy": 0}

    def on_mouse(ev, x, y, flags, param):
        if ev == cv2.EVENT_LBUTTONDOWN:
            # 先判四角手柄（仅矩形）
            for b in reversed(boxes):
                if b.kind == "rect":
                    hi = b.handle_at(x, y)
                    if hi >= 0:
                        state["mode"], state["box"], state["hi"] = "resize", b, hi
                        return
            # 再判框体
            for b in reversed(boxes):
                if b.contains(x, y):
                    state["mode"], state["box"] = "move", b
                    state["ox"], state["oy"] = x - b.bbox[0], y - b.bbox[1]
                    return
        elif ev == cv2.EVENT_MOUSEMOVE and state["mode"]:
            b = state["box"]
            if state["mode"] == "move":
                b.bbox[0], b.bbox[1] = x - state["ox"], y - state["oy"]
            elif state["mode"] == "resize" and b.kind == "rect":
                bx, by, bw, bh = b.bbox
                if state["hi"] == 0:      # 左上
                    b.bbox[0], b.bbox[1], b.bbox[2], b.bbox[3] = x, y, bx + bw - x, by + bh - y
                elif state["hi"] == 1:    # 右上
                    b.bbox[1], b.bbox[2], b.bbox[3] = y, x - bx, by + bh - y
                elif state["hi"] == 2:    # 右下
                    b.bbox[2], b.bbox[3] = x - bx, y - by
                elif state["hi"] == 3:    # 左下
                    b.bbox[0], b.bbox[2], b.bbox[3] = x, bx + bw - x, y - by
                # 防止负宽高
                if b.bbox[2] < 4:
                    b.bbox[2] = 4
                if b.bbox[3] < 4:
                    b.bbox[3] = 4
        elif ev == cv2.EVENT_LBUTTONUP:
            state["mode"], state["box"], state["hi"] = None, None, -1

    cv2.namedWindow("calib", cv2.WINDOW_NORMAL)
    cv2.setMouseCallback("calib", on_mouse)
    print("打开校准窗口。拖动各框到正确位置（血条/蓝条用红/蓝竖框，聊天字框绿、色框黄），")
    print("确认后按 [s] 保存，[q] 退出。")
    while True:
        cv2.imshow("calib", draw(img, boxes))
        k = cv2.waitKey(30) & 0xFF
        if k == ord("q"):
            break
        elif k == ord("s"):
            save_all(boxes)
            print("[ok] 已保存。下次运行 MapleBot 会自动加载新 roi/color_roi。")
        elif k == ord("r"):
            boxes = build_boxes(load_cfg(), load_calib())
            print("[reset] 已复位到已存配置")
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
