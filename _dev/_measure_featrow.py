# -*- coding: utf-8 -*-
"""无头测量怪物特征行高, 用于确定列表可视高度(用户要"最少显示十行")"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
from unittest.mock import MagicMock
from PyQt6.QtWidgets import QApplication, QScrollArea
import dt_ui_pyqt
from ui_common import PageCtx, QSS
from ui_pages import load_pages
from ui_pages import feature as FP

_FAIL = []
def _chk(name, cond, extra=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + ("   " + extra if extra else ""))
    if not cond:
        _FAIL.append(name)

def _build(n):
    rec = MagicMock()
    rec._monster_templates = [{"id": 40 + i, "img": np.zeros((7, 9, 3), dtype=np.uint8),
                               "width": 9, "height": 7, "offset_x": 0, "offset_y": 0,
                               "direction": "right", "sim": 0.0} for i in range(n)]
    rec._match_sim = {"monster": "0.70"}
    pg = FP.build(rec, PageCtx(lambda fn, label="执行中": None))
    pg.setFixedWidth(720); pg.adjustSize(); pg.show(); app.processEvents()
    sc = pg.findChildren(QScrollArea)[0]
    return sc, sc.widget().sizeHint().height()

app = QApplication(sys.argv)
app.setStyleSheet(QSS)

print("[1] 20 行(上限):可视区必须=10行,内容更高靠滚动")
sc, content = _build(20)
print("     滚动区高=%d  内容高=%d" % (sc.height(), content))
_chk("可视高度=10行(362px)", sc.height() == 362, "实际%d" % sc.height())
_chk("内容高度>可视高度(说明超出部分靠滚动)", content > sc.height())
_chk("行数=20", sc.widget().layout().count() == 20)

print("[2] 10 行:正好铺满,不该出现滚动条")
sc10, c10 = _build(10)
print("     滚动区高=%d  内容高=%d" % (sc10.height(), c10))
_chk("10行可视=362", sc10.height() == 362)
_chk("10行时内容不超过可视(无滚动条)", c10 <= sc10.height() + 2)

print("[3] 3 行:贴合内容,不留大片空白")
sc3, c3 = _build(3)
print("     滚动区高=%d  内容高=%d" % (sc3.height(), c3))
_chk("3行高度=3*35+12=117", sc3.height() == 117, "实际%d" % sc3.height())

print("[4] 0 行:只显示'暂无'提示一行")
sc0, c0 = _build(0)
print("     滚动区高=%d" % sc0.height())
_chk("空列表高度=1行(47)", sc0.height() == 47, "实际%d" % sc0.height())

print("")
if _FAIL:
    print("RESULT: FAILED %d -> %s" % (len(_FAIL), _FAIL))
    sys.exit(1)
print("RESULT: ALL PASS")
