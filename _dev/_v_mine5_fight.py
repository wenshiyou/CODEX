# -*- coding: utf-8 -*-
"""打怪页（照设计稿 page-fight 还原，PAGE_ORDER=20）

对接后台（只对接，不增不减功能，不改 dt_main.py 一行）：
  基础按键（主攻/副攻/群攻/跳跃/瞬移）→ BUFF 按键（6 技能位）→ 定时休息
所有键位/数字/勾选统一读写 rec._field_values + rec._save_input_config()，
战斗循环经 rec._get_fight_config() 从同一字典取值（dt_main.py:21513）。

旧 cv2 弹窗（Y范围/搜索范围/选台）在 Qt 模式下画在屏幕外画布（dt_main.py:6040
cv2.moveWindow(-2000,-2000)），Qt 下不可见，故在本文件内用 QDialog 原样复刻，
字段与旧弹窗一一对应，确定才写回、取消不写，行为与旧版备份/确认/回滚等价。
"""
import time

from PyQt6.QtWidgets import (
    QWidget, QLineEdit, QDialog, QDialogButtonBox, QVBoxLayout, QHBoxLayout,
    QRadioButton, QButtonGroup, QScrollArea, QLabel, QFrame, QCheckBox,
    QGridLayout, QSpacerItem, QSizePolicy, QAbstractButton, QPushButton,
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QEvent, QSize, QRect, QRectF, QPointF
from PyQt6.QtGui import QPainter, QPen, QColor, QPixmap, QImage
from ui_common import card, inp, button, label, check, warn_text, H, V, G


class _SoftSpacer(QSpacerItem):
    """占位固定宽度，但不撑大页面最小宽度：空间够时占 w，空间不足时缩到 0。"""
    def __init__(self, w):
        super().__init__(w, 1, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def minimumSize(self):
        return QSize(0, 0)


def _overlay_two_line_hint(edit, text, font_px=9):
    """给单行输入框叠一个小字提示（QLineEdit 原生 placeholder 不支持多行）。
    框内有文字时自动隐藏；默认 9px。

    ★[2026-10-30 10:03 用户「填了数字就该消失,现在还在」]真凶=binder.fill() 回填时用
      blockSignals(True) 包住 setText → textChanged 被屏蔽 → 提示层永远不隐藏
      (配置里 skill_random=50,框里显示50,但灰色"毫秒"还叠在上面)。
      修=加一个 300ms 轮询兜底(不依赖 textChanged),任何路径 setText 都能同步隐藏。
      timer 挂在 edit 上 → edit 销毁 timer 一起销毁,无泄漏。
    ★[2026-10-30 10:03 用户「灰色的字放大二倍」]font_px 参数:9→18(数字框同号)。
    """
    holder = QLabel(text, edit)
    holder.setAlignment(Qt.AlignmentFlag.AlignCenter)
    holder.setStyleSheet("color:#9a9a9a; font-size:%dpx; background:transparent;" % int(font_px))
    holder.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    class _Fit(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Type.Resize:
                holder.setGeometry(0, 0, obj.width(), obj.height())
            return False

    edit.installEventFilter(_Fit(edit))
    holder.setGeometry(0, 0, edit.width(), edit.height())

    def _sync(t):
        holder.setVisible(not bool(t))

    edit.textChanged.connect(_sync)
    _sync(edit.text())

    # 兜底轮询:blockSignals 回填/程序化 setText 时 textChanged 不发,靠这个保证提示层同步
    _poll = QTimer(edit)
    _poll.setInterval(300)
    _poll.timeout.connect(lambda: _sync(edit.text()))
    _poll.start()
    return holder

PAGE_NAME = "打怪"
PAGE_ORDER = 20

# ===== Windows VK 码 → 后台键名（与 dt_main.VK_TO_NAME 同一口径，dt_main.py:1642）=====
# F5-F12 是全局热键、Backspace/Esc 是取消键，均不录入；Esc 在本控件内=取消录入。
VK_NAME = {
    0x09: "tab", 0x0D: "enter", 0x10: "shift", 0x11: "ctrl", 0x12: "alt",
    0x14: "capslock", 0x20: "space",
    0x21: "pgup", 0x22: "pgdn", 0x23: "end", 0x24: "home",
    0x25: "left", 0x26: "up", 0x27: "right", 0x28: "down",
    0x2D: "insert", 0x2E: "delete",
    **{0x30 + i: str(i) for i in range(10)},
    **{0x41 + i: chr(ord('a') + i) for i in range(26)},
    **{0x60 + i: "num%d" % i for i in range(10)},
    0x6A: "num*", 0x6B: "num+", 0x6D: "num-", 0x6E: "num.", 0x6F: "num/",
    0x70: "f1", 0x71: "f2", 0x72: "f3", 0x73: "f4",
    0xA0: "lshift", 0xA1: "rshift", 0xA2: "lctrl", 0xA3: "rctrl",
    0xA4: "lalt", 0xA5: "ralt",
    0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".",
    0xBF: "/", 0xC0: "`", 0xDB: "[", 0xDC: "\\", 0xDD: "]", 0xDE: "'",
}

# 旧弹窗"空值预填默认"（与 dt_main 常量同值，仅作弹窗显示/确定落盘默认；
# 留空不确定时后台 _get_fight_config 自带同值兜底）
Y_DEFAULTS = {
    "attack_y_up": "-60", "attack_y_down": "30",
    "aoe_y_up": "-60", "aoe_y_down": "30",
    "slope_jump_y_min": "", "slope_jump_y_max": "",
}
# 寻怪范围弹窗（与 dt_main 常量同值，dt_main.py:918-927）
COMBAT_FAR_RANGE = "1300"
SEARCH_DEFAULTS = {
    "far_range_x": "1300", "far_range_y_up": "150", "far_range_y_down": "150",
    "far_range_x2": "2000", "far_range_y_up2": "300", "far_range_y_down2": "200",
}
# [2026-11-22 字样统一·用户「面板提示也要改成3-4秒后放大」] 原 1.5 秒死常量已删
#   (引擎侧每段是 3~4s 随机摇点, 面板这条只是说明文字, 固定写"3~4秒", 不再有数值源)。


class KeyCaptureEdit(QLineEdit):
    """键位录入框：只读，点击进入"按键盘…"待录态，按下任意键即录入。

    必须能单录 Ctrl/Alt（QKeySequenceEdit 做不到），故用 nativeVirtualKey
    走 Windows VK 码映射，键名与后台 VK_TO_NAME 完全一致（ctrl/alt/x/pgdn…）。
    录入结果通过 captured 信号送出；外部回填用 set_value（不触发写回）。
    """

    captured = pyqtSignal(str)

    _ARM_STYLE = ("QLineEdit{border:1px solid #f59e0b; border-radius:3px;"
                  "background:#fff8ec; color:#d97706;}")

    def __init__(self, text="", placeholder="键", width=None, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setProperty("num", "true")
        self._placeholder = placeholder
        self._armed = False
        self._val = ""
        self.set_value(text)
        if width is not None:
            self.setFixedWidth(width)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy(),
                           self.sizePolicy().verticalPolicy())

    def set_value(self, v):
        """外部回填/初值，不触发录入信号。"""
        self._val = str(v or "")
        self._armed = False
        self.setStyleSheet("")
        self.setText(self._val)
        self.setPlaceholderText(self._placeholder)

    def _arm(self):
        self._armed = True
        # ★[2026-10-27 用户定]进入待录态【保留当前键名】——原来 setText("")清空+提示语盖上,
        #   =点开后看不出原来绑的是什么键。现在有值就继续显示值,只换琥珀色边框提示"正在录";
        #   空值才显示"按键盘…(Esc取消)"提示语。
        self.setText(self._val)
        self.setPlaceholderText(self._placeholder if self._val else "按键盘…(Esc取消)")
        self.setStyleSheet(self._ARM_STYLE)
        self.setFocus()

    def _cancel(self):
        self._armed = False
        self.setStyleSheet("")
        self.setText(self._val)
        self.setPlaceholderText(self._placeholder)

    def mousePressEvent(self, e):
        if not self._armed:
            self._arm()
        super().mousePressEvent(e)

    def focusOutEvent(self, e):
        if self._armed:
            self._cancel()
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        if not self._armed:
            return super().keyPressEvent(e)
        vk = int(e.nativeVirtualKey() or 0)
        if vk == 0x1B:  # Esc 取消
            self._cancel()
            return
        # ★[2026-10-27 用户定]Backspace/Delete=【清空键位】(删除绑定,发空值走解绑);
        #   原来没有删除途径,只能按别的键顶替。清空分支必须在键名查找之前(backspace原可被绑成键)。
        if vk in (0x08, 0x2E):
            self._val = ""
            self._armed = False
            self.setStyleSheet("")
            self.setText("")
            self.setPlaceholderText(self._placeholder)
            self.captured.emit("")
            return
        if 0x74 <= vk <= 0x7B:  # F5~F12 全局热键，不录入
            return
        name = VK_NAME.get(vk)
        if not name:
            return
        self._val = name
        self._armed = False
        self.setStyleSheet("")
        self.setText(name)
        self.setPlaceholderText(self._placeholder)
        self.captured.emit(name)


class _TickBox(QAbstractButton):
    """黄框绿勾的勾选框（用户 10:50 指定样式）。

    为什么不用 QCheckBox：QSS 画不出对勾（checked 态要图片资源），
    这里自绘——未勾=黄框白底，勾上=黄框内画绿色对勾。
    """
    YELLOW = "#F0B429"   # 调试标记已还原(00:49红大勾确认=代码生效,用户看到"向上"是放大2倍的视觉偏移)
    GREEN = "#107C10"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(18, 18)   # 已还原正常大小(00:50)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("background:transparent;")

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1.5, 1.5, 15.0, 15.0)
        p.setPen(QPen(QColor(self.YELLOW), 2.0))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(r, 3.0, 3.0)
        if self.isChecked():
            pen = QPen(QColor(self.GREEN), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(4.5, 9.5), QPointF(7.5, 12.5))
            p.drawLine(QPointF(7.5, 12.5), QPointF(13.5, 5.5))
        p.end()


class _PickCell(QWidget):
    """背包一格(用户12:31参考图定稿):卡片式边框,左侧「主动/捡」两勾竖排,右侧缩略图,X在图右上角。"""

    changed = pyqtSignal()          # 勾/删任何变化 → 父窗刷新数据

    def __init__(self, tpl, dialog, parent=None):
        super().__init__(parent)
        self._tpl = tpl             # 引用 rec._pickup_templates 里的 dict
        self._dialog = dialog
        # ★卡片式:白底+灰边+圆角(参考图每格一个带边框的卡片)
        #   ★QWidget子类画stylesheet背景/边框必须开 WA_StyledBackground,否则边框不渲染(实测踩到)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("_PickCell{background:#ffffff;border:1px solid #c8c8c8;border-radius:6px;}")
        row = H(spacing=10)
        row.setContentsMargins(10, 8, 8, 8)
        # ---- 左列:主动(上) + 捡(下) 两勾竖排(参考图) ----
        col = V(spacing=12)
        chk_ac = QCheckBox("主动")
        chk_ac.setChecked(bool(tpl.get("active", False)))
        chk_ac.setToolTip(
            "主动捡=不停地捡捡到为止:来回2次去捡(提前100~120px随机压着捡物键走过去),"
            "走过后检测物品还在=不松键原路回来再捡一次再松开;不在=直接松开;"
            "还没捡到→主动捡歇5-8秒随机(期间照常被动路过捡),时间到恢复;"
            "等待期先打怪不干等,打完怪离物品500px内再来一轮。"
            "不勾=被动:路过(100~120px内)压着捡物键走过去,2.5~3秒随机后松开")
        chk_ac.toggled.connect(lambda v, t=tpl: self._set_field(t, "active", v))
        col.addWidget(chk_ac)
        chk_on = QCheckBox("捡")
        chk_on.setChecked(bool(tpl.get("enabled", True)))
        chk_on.setToolTip("这个物品要捡:勾上=参与捡物检测;取消=完全不捡")
        chk_on.toggled.connect(lambda v, t=tpl: self._set_field(t, "enabled", v))
        col.addWidget(chk_on)
        col.addStretch(1)
        row.addLayout(col)
        row.addStretch(1)
        # ---- 右侧:缩略图(没图=灰色空背景) ----
        img = QLabel()
        try:
            import base64
            buf = base64.b64decode(tpl.get("thumb_b64", "") or "")
            qimg = QImage.fromData(buf)
            if not qimg.isNull():
                img.setPixmap(QPixmap.fromImage(qimg).scaled(
                    72, 72, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation))
        except Exception:
            pass
        img.setFixedSize(76, 76)
        img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if img.pixmap() is None or img.pixmap().isNull():
            img.setStyleSheet("background:#e0e0e0;border:1px solid #d0d0d0;")   # ★没图=灰色空背景
        else:
            img.setStyleSheet("background:#fafafa;border:1px solid #e0e0e0;")
        row.addWidget(img)
        # ---- X 删除:贴图右上角(AlignTop) ----
        delb = QPushButton("X")
        delb.setFixedSize(20, 20)
        delb.setStyleSheet("QPushButton{color:#e81123;border:none;background:transparent;"
                           "font-weight:700;font-size:14px;padding:0;}")
        delb.setToolTip("删除这条模板")
        delb.clicked.connect(self._on_del)
        row.addWidget(delb, 0, Qt.AlignmentFlag.AlignTop)
        self.setLayout(row)

    def _set_field(self, tpl, key, val):
        try:
            tpl[key] = bool(val)
        except Exception as _e:
            print("[捡物格] 勾选写入异常: %r" % (_e,))
        self.changed.emit()

    def _on_del(self):
        try:
            self._dialog.remove_template(self._tpl)
        except Exception:
            pass


class _PickThumbCanvas(QWidget):
    """录入底图画布(用户13:20「你把自动捡物的功能都弄没了」按参考图恢复):
    冻结帧 + 左键拖框描点(可多个) + ★点一下该位置放大3倍、在放大窗里精描。
    ★纯 Qt 交互,帧由后端主循环抓好放 rec._pick_cap_frame,这里只读(UI绝不碰sct铁律)。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pix = None
        self._scale = 1.0
        self._boxes = []           # 已描的点 [[x,y,w,h],...](帧坐标)
        self._drag_o = None        # 正在拖的起点(帧坐标)
        self._drag_c = None
        self._zoom = None          # 放大中心(帧坐标);None=无放大窗
        self._ZM = 3               # 放大倍数
        self._ZS = 220             # 放大窗边长(显示像素)
        self._zdrag_o = None       # 放大窗内拖框起点(帧坐标)
        self._zdrag_c = None
        self.setFixedSize(640, 270)   # [13:45 用户「高度太高了,减少1/4留3/4」]360→270
        self.setCursor(Qt.CursorShape.CrossCursor)

    def set_frame(self, frame_bgr):
        try:
            import cv2
            rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb.shape
            img = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
            self._src_size = (w, h)
            self._scale = min(640.0 / w, 270.0 / h)   # [13:45]高度上限270=3/4
            self._pix = QPixmap.fromImage(img)
            self.setFixedSize(int(w * self._scale), int(h * self._scale))
            self._zoom = None
            self.update()
        except Exception as _e:
            print("[捡物录入] 帧显示异常: %r" % (_e,))

    def clear_boxes(self):
        self._boxes = []
        self.update()

    def boxes(self):
        return [list(b) for b in self._boxes]

    # ---- 放大窗几何:面板显示坐标→帧坐标 ----
    def _zoom_src_side(self):
        """放大窗对应的帧区域边长 = ZS / (画布缩放×放大倍数)"""
        return self._ZS / (self._scale * self._ZM)

    def _zoom_panel_rect(self):
        zw = min(self._ZS, self.width() - 8)
        return (self.width() - zw - 6, 6, zw, zw)

    def _zoom_to_frame(self, dx, dy):
        cx, cy = self._zoom
        L = self._zoom_src_side()
        k = self._scale * self._ZM
        fx = cx - L / 2.0 + dx / k
        fy = cy - L / 2.0 + dy / k
        return fx, fy

    def mousePressEvent(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton or self._pix is None:
            return
        pos = ev.position().toPoint()
        if self._zoom is not None:
            rx, ry, rw, rh = self._zoom_panel_rect()
            if rx <= pos.x() <= rx + rw and ry <= pos.y() <= ry + rh:
                fx, fy = self._zoom_to_frame(pos.x() - rx, pos.y() - ry)
                self._zdrag_o = [fx, fy]
                self._zdrag_c = [fx, fy]
                self.update()
                return
            self._zoom = None            # 点放大窗外=关放大窗
            self.update()
            return
        fx, fy = pos.x() / self._scale, pos.y() / self._scale
        self._drag_o = [fx, fy]
        self._drag_c = [fx, fy]

    def mouseMoveEvent(self, ev):
        pos = ev.position().toPoint()
        if self._zdrag_o is not None:
            fx, fy = self._zoom_to_frame(pos.x() - self._zoom_panel_rect()[0],
                                         pos.y() - self._zoom_panel_rect()[1])
            self._zdrag_c = [fx, fy]
            self.update()
        elif self._drag_o is not None:
            self._drag_c = [pos.x() / self._scale, pos.y() / self._scale]
            self.update()

    def mouseReleaseEvent(self, ev):
        def _mkbox(a, b):
            x1, x2 = sorted((a[0], b[0]))
            y1, y2 = sorted((a[1], b[1]))
            bw, bh = int(x2 - x1), int(y2 - y1)
            if bw >= 6 and bh >= 6:
                return [int(x1), int(y1), bw, bh]
            return None
        if self._zdrag_o is not None and self._zdrag_c is not None:
            _b = _mkbox(self._zdrag_o, self._zdrag_c)
            if _b:
                self._boxes.append(_b)
            self._zdrag_o = self._zdrag_c = None
            self.update()
            return
        if self._drag_o is not None and self._drag_c is not None:
            _b = _mkbox(self._drag_o, self._drag_c)
            if _b:
                self._boxes.append(_b)
                self._drag_o = self._drag_c = None
                self.update()
                return
            # 没拖动=单击:没开放大→在点处开放大;已开→关
            self._zoom = [self._drag_o[0], self._drag_o[1]]
            self._drag_o = self._drag_c = None
            self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        if self._pix is not None:
            p.drawPixmap(0, 0, self._pix)
        p.setPen(QPen(QColor("#00C853"), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for (bx, by, bw, bh) in self._boxes:
            p.drawRect(int(bx * self._scale), int(by * self._scale),
                       int(bw * self._scale), int(bh * self._scale))
        if self._drag_o is not None and self._drag_c is not None:
            p.setPen(QPen(QColor("#FFEB3B"), 2))
            p.drawRect(int(min(self._drag_o[0], self._drag_c[0]) * self._scale),
                       int(min(self._drag_o[1], self._drag_c[1]) * self._scale),
                       int(abs(self._drag_c[0] - self._drag_o[0]) * self._scale),
                       int(abs(self._drag_c[1] - self._drag_o[1]) * self._scale))
        # ---- 放大窗(右上角悬浮) ----
        if self._zoom is not None and self._pix is not None:
            rx, ry, rw, rh = self._zoom_panel_rect()
            cx, cy = self._zoom
            L = self._zoom_src_side()
            W, H = self._src_size
            sx = max(0, min(W - L, cx - L / 2.0))
            sy = max(0, min(H - L, cy - L / 2.0))
            k = self._scale * self._ZM
            p.drawPixmap(rx, ry, self._pix,
                         int(sx), int(sy), int(L), int(L),
                         rx, ry, rw, rh)
            p.setPen(QPen(QColor("#00C853"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for (bx, by, bw, bh) in self._boxes:
                px = (bx - sx) * k
                py = (by - sy) * k
                if -bw * k < px < rw and -bh * k < py < rh:
                    p.drawRect(rx + int(px), ry + int(py), int(bw * k), int(bh * k))
            if self._zdrag_o is not None and self._zdrag_c is not None:
                p.setPen(QPen(QColor("#FFEB3B"), 2))
                p.drawRect(rx + int((min(self._zdrag_o[0], self._zdrag_c[0]) - sx) * k),
                           ry + int((min(self._zdrag_o[1], self._zdrag_c[1]) - sy) * k),
                           int(abs(self._zdrag_c[0] - self._zdrag_o[0]) * k),
                           int(abs(self._zdrag_c[1] - self._zdrag_o[1]) * k))
            p.setPen(QPen(QColor("#FFFFFF"), 1))
            p.drawRect(rx, ry, rw, rh)
            p.setPen(QPen(QColor("#FFEB3B"), 1))
            p.drawText(rx + 4, ry + 14, "放大描点(拖框) 点外面关闭")
        p.end()


class _VisionWindow(QDialog):
    """★[2026-10-30 20:50 用户「就像小地图这种一样,直接映射过去实时的画面」]
    实时视野窗:把打怪范围(人物居中,左右各500/上150/下150)实时映射过来,叠识别标记。
    数据全部来自 rec._vision_payload(后端主循环打包,只 numpy 拷贝):
      img=BGR裁剪图, pp=人物点, marks=[(x,y,tid)], lock=(x,y), hp=[(x,y,w,h)], pick=[(x,y,act)]
    UI 只置 rec._vision_req=True 要数据,绝不碰抓屏/cv2 窗口(铁律:UI线程不得触 sct)。"""

    def __init__(self, rec, parent=None):
        # ★[2026-10-30 21:02 用户「脚本关闭,这个也关闭;脚本最小化,这个不受影响」]
        #   刻意【不挂父窗】(parent 仍可为 None):挂父窗的话 Windows 会把"被拥有的窗口"跟着主人
        #   一起最小化/隐藏 → 面板最小化后视野窗也没了。关面板统一由 home.py 里装的
        #   Close 事件过滤器关掉本窗(只看 Close,不看最小化),两件事分开控制。
        super().__init__(parent)
        self.rec = rec
        self.setWindowTitle("实时视野 · 打怪范围(人物居中)")
        # ★[2026-11-01 22:58 用户拍板] 无边框+固定大小(画面700x320的0.5倍=350x160)+可拖动,
        #   说明文字/统计行全部去掉,就一个纯画面窗口。关闭=再点一次面板「实时视野」按钮(开关)。
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Window)
        self.setStyleSheet("background:#111111;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._lbl = QLabel()
        # ★[20:22 用户定稿「750*400」]固定显示尺寸:整帧拉伸到 750x400(不再按比例算,窗体恒定)
        self._fixed_sz = (750, 400)
        self._scale = 1.0
        self._lbl_sz = None
        self._lbl.setFixedSize(750, 400)
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl.setStyleSheet("background:#111111;")
        lay.addWidget(self._lbl)
        self.setFixedSize(750, 400)
        self._drag_pos = None
        self._tm = QTimer(self)
        self._tm.setInterval(33)      # ★[2026-11-20 用户「视觉窗刷新弄快一点,现在好慢」]100→33ms(30fps)
        self._last_pt = None          # 后端没出新帧就不重复缩放重绘(提速不加CPU)
        self._tm.timeout.connect(self._tick)
        self._tm.start()
        # ★[2026-11-02 20:31 用户「控制器等比放大缩小」→ 20:39 用户「右下角是空的,最少弄个-+号」]
        #   不再用子控件 QPushButton(实测可能不显示),改为【每帧画进画面右下角】的 [-][+] 标记块:
        #   必定可见;点击命中在 mousePressEvent 判定,滚轮同样缩放。0.5~2.0 倍,步进0.1。
        self._zoom = 1.0
        # ★★[2026-11-20 用户「所有字缩小到2/3」]
        #   全窗字号只有这一个旋钮: 改这里=全窗同步, 不分散落点
        self._font_k = 2.0 / 3.0

    def _zoom_step(self, sign):
        try:
            self._zoom = max(0.5, min(2.0, round(self._zoom + 0.1 * sign, 2)))
        except Exception:
            pass

    def wheelEvent(self, ev):
        # 滚轮=等比放大缩小(与右下角 [-][+] 同一步进)
        try:
            _d = ev.angleDelta().y()
            if _d:
                self._zoom_step(1 if _d > 0 else -1)
                ev.accept()
                return
        except Exception:
            pass
        super().wheelEvent(ev)

    # ★[22:58 无边框拖动] 按住画面任意位置拖动窗口(QLabel默认吞不掉鼠标事件,会传到本窗)
    # ★[23:20 用户「右键点击他,直接关闭」] 右键=关闭本窗(无边框没有X钮的关闭方式)
    def mousePressEvent(self, ev):
        try:
            if ev.button() == Qt.MouseButton.RightButton:
                self.close()
                return
            # ★[20:39]右下角 [-][+] 标记块点击=等比缩放(命中则不启动拖动)
            try:
                _pw, _ph = self.width(), self.height()
                _pxc, _pyc = ev.position().x(), ev.position().y()
                if _pyc >= _ph - 26 and _pxc >= _pw - 62:
                    self._zoom_step(1 if _pxc >= _pw - 30 else -1)
                    return
            except Exception:
                pass
            self._drag_pos = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
        except Exception:
            self._drag_pos = None
        super().mousePressEvent(ev)

    def contextMenuEvent(self, ev):
        # 兜底:右键若被走成上下文菜单事件(某些合成器/高DPI下) → 一样关闭
        try:
            self.close()
        except Exception:
            pass
        ev.accept()

    def mouseMoveEvent(self, ev):
        try:
            if getattr(self, '_drag_pos', None) is not None \
                    and (ev.buttons() & Qt.MouseButton.LeftButton):
                self.move(ev.globalPosition().toPoint() - self._drag_pos)
        except Exception:
            pass
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        self._drag_pos = None
        super().mouseReleaseEvent(ev)

    def _tick(self):
        try:
            try:
                self.rec._vision_req = True
            except Exception:
                pass
            p = getattr(self.rec, "_vision_payload", None)
            # ★[2026-10-30 22:19 用户「窗口黑了」]黑屏=后端拿不到画面(游戏窗口不在前台/最小化,
            #   或人物基点丢失时后端直接 return,payload 从未生成),以前只会留一块纯黑底,看不出原因。
            #   现在明确显示等待提示,画面恢复后自动切回。
            if (not isinstance(p, dict)) or p.get("img") is None \
                    or getattr(p.get("img"), "size", 0) == 0:
                if not getattr(self, "_waiting", False):
                    self._waiting = True
                    self._lbl.clear()
                    self._lbl.setText("等待游戏画面…（游戏窗口需在前台、未最小化）")
                    self._lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    self._lbl.setStyleSheet("background:#1b1b1b;color:#cfcfcf;font-size:12px;")
                return
            if getattr(self, "_waiting", False):
                self._waiting = False
                self._lbl.setStyleSheet("background:#111111;")
            # ★[2026-11-20] 同一帧(后端 t 没变)直接跳过: 33ms 定时器只在真有新画面时才缩放重绘
            _pt_now = p.get("t")
            if _pt_now is not None and _pt_now == getattr(self, "_last_pt", None):
                return
            self._last_pt = _pt_now
            img = p.get("img")
            import numpy as _np
            import cv2 as _cv2v
            _sc = float(getattr(self, '_scale', 0.5) or 1.0)
            # ★[2026-11-02 20:22 用户定稿「750*400」]固定尺寸模式:整帧拉伸到 _fixed_sz,
            #   标记按缩后坐标画(字保持原大小清晰),窗体恒定 750x400。
            # ★[20:31 用户「控制器等比放大缩小」]实际显示=基准750x400 × zoom(0.5~2.0)
            _fixsz = getattr(self, '_fixed_sz', None)
            if _fixsz:
                _fixsz = (max(80, int(_fixsz[0] * float(getattr(self, '_zoom', 1.0)))),
                          max(50, int(_fixsz[1] * float(getattr(self, '_zoom', 1.0)))))
            _raw = img
            h0, w0 = _raw.shape[:2]
            if _fixsz:
                _raw = _cv2v.resize(_raw, (int(_fixsz[0]), int(_fixsz[1])),
                                    interpolation=_cv2v.INTER_AREA)
            elif _sc != 1.0:
                _raw = _cv2v.resize(_raw, (max(1, int(w0 * _sc)), max(1, int(h0 * _sc))),
                                  interpolation=_cv2v.INTER_AREA)
            h, w = _raw.shape[:2]
            _kx, _ky = (w / float(w0)), (h / float(h0))    # 原图坐标 → 显示坐标
            q = QImage(_np.ascontiguousarray(_raw).data, w, h, 3 * w,
                       QImage.Format.Format_BGR888).copy()
            pix = QPixmap.fromImage(q)
            pt = QPainter(pix)
            try:
                pt.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                # ★★[2026-11-20 用户「所有字缩小到2/3」] 字号只在这一处设:
                #   拿控件默认字体 × _font_k。本窗 22 处画字全用同一个画笔 pt,
                #   所以这一行改完全窗同步, 不留第二处字号落点。
                _vf = pt.font()
                _vps = _vf.pixelSize()
                if _vps <= 0:
                    _vps = int(round(_vf.pointSize() * 96.0 / 72.0))
                _vf.setPixelSize(max(7, int(round(_vps * float(getattr(self, "_font_k", 1.0))))))
                pt.setFont(_vf)
                # ★★[2026-10-30 21:37 用户「我要 人物的寻怪框,技能框,人物的基点,还有怪物的特征点,明白,
                #   你弄 我都用不上」]窗口只画这四样,别的全撤:
                #   ①寻怪框(青虚线)= far_range_x / up / down,以人物基点为中心;
                #   ②技能框(绿实线)= atk1_distance + attack_y_up/down;
                #   ③人物基点(红十字);④怪物特征点(绿点)。怪框聚类/编号/血伤带横线全部取消。
                _pp0 = p.get("pp")
                _Px = _Py = None
                if _pp0:
                    _Px, _Py = _pp0[0] * _kx, _pp0[1] * _ky

                    def _tag(_tx, _ty, _s):
                        pt.setPen(QPen(QColor(0, 0, 0), 1))
                        for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                            pt.drawText(int(_tx) + _ddx, int(_ty) + _ddy, _s)
                        pt.setPen(QPen(QColor(255, 255, 255), 1))
                        pt.drawText(int(_tx), int(_ty), _s)

                    # ★[21:42]两个框的四边由后端按人物原点算好(far_box/skt_box,crop 坐标),
                    #   这里只做缩放平移 —— 保证框跟红十字/特征点严格同源,不会再"框跑到人头顶"。
                    # ★[21:50 用户红框:寻怪框底边横在画面中间] 画面边界【就是】寻怪范围,
                    #   这条框不再画(画出来等于在画面里横一条线,把画面切成两半)。
                    _sb = p.get("skt_box")
                    # ★[2026-11-08 用户定稿「面板=F4=快速添加的框，都按人名基点来改」]
                    #   后端 _skill_range_rect 以人名基点算框;拿不到基点时下发 None →
                    #   这里不画(原来 else 会按 150x95 硬画一个假框,位置与面板无关,已删除)。
                    if isinstance(_sb, (list, tuple)) and len(_sb) == 4:
                        _ax1, _ay1 = _sb[0] * _kx, _sb[1] * _ky
                        _aw, _ah = _sb[2] * _kx, _sb[3] * _ky
                        pt.setPen(QPen(QColor(0, 230, 90), 2))
                        pt.drawRect(int(_ax1), int(_ay1), int(_aw), int(_ah))
                        _tag(_ax1 + 3, _ay1 - 4 if _ay1 > 14 else _ay1 + 12, "技能范围")
                # 物品(紫点)+主动标记
                for (_x, _y, _act) in (p.get("pick") or []):
                    _x, _y = _x * _kx, _y * _ky
                    pt.setPen(QPen(QColor(170, 60, 220), 2))
                    pt.drawEllipse(_x - 5, _y - 5, 10, 10)
                    if _act:
                        pt.drawText(_x + 5, max(10, _y - 4), "P")
                # 怪物特征点:就是"这套模板在哪认到了什么",一点一处,不做聚类
                # ★[2026-11-01 21:03 用户「所有点都要看得见,幻影点也要看得见」]分数分色:
                #   >=面板怪物相似度 = 绿色实心点+编号(能打的);<阈值 = 灰色空心圈+编号+分数(噪声/幻影)
                _sim_t = 0.70
                try:
                    _sim_t = float((getattr(rec, '_match_sim', {}) or {}).get('monster', '0.70') or 0.70)
                except Exception:
                    pass
                for _mk in (p.get("marks") or []):
                    try:
                        _x, _y, _tid = _mk[0], _mk[1], _mk[2]
                        _sc = float(_mk[3]) if len(_mk) > 3 else 0.0
                        # ★[20:31 用户五项⑤「怪物的标记框」]条目 rect(x1,y1,x2,y2)=绿框框住怪
                        _rc5 = (int(_mk[5]), int(_mk[6]), int(_mk[7]), int(_mk[8])) if len(_mk) >= 9 else None
                    except Exception:
                        continue
                    _x, _y = _x * _kx, _y * _ky
                    if _sc >= _sim_t:
                        if _rc5 and (_rc5[2] - _rc5[0]) >= 4 and (_rc5[3] - _rc5[1]) >= 4:
                            pt.setPen(QPen(QColor(0, 230, 90), 1))
                            pt.drawRect(int(_rc5[0] * _kx), int(_rc5[1] * _ky),
                                        int((_rc5[2] - _rc5[0]) * _kx), int((_rc5[3] - _rc5[1]) * _ky))
                        pt.setPen(QPen(QColor(0, 230, 90), 2))
                        pt.setBrush(QColor(0, 230, 90))
                        pt.drawEllipse(_x - 3, _y - 3, 6, 6)
                        pt.setBrush(Qt.BrushStyle.NoBrush)
                        _tx, _ty = int(_x + 5), int(max(12, _y - 4))
                        pt.setPen(QPen(QColor(0, 0, 0), 1))
                        for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                            pt.drawText(_tx + _ddx, _ty + _ddy, "#%s" % _tid)
                        pt.setPen(QPen(QColor(255, 255, 255), 1))
                        pt.drawText(_tx, _ty, "#%s" % _tid)
                    else:
                        pt.setPen(QPen(QColor(150, 150, 150), 1))
                        pt.setBrush(Qt.BrushStyle.NoBrush)
                        pt.drawEllipse(_x - 4, _y - 4, 8, 8)
                        _tx, _ty = int(_x + 5), int(max(12, _y - 4))
                        pt.setPen(QPen(QColor(0, 0, 0), 1))
                        for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                            pt.drawText(_tx + _ddx, _ty + _ddy, "#%s %.2f" % (_tid, _sc))
                        pt.setPen(QPen(QColor(230, 230, 230), 1))
                        pt.drawText(_tx, _ty, "#%s %.2f" % (_tid, _sc))
                # 血条(橙框)+HP字 ★[2026-11-03 23:43 用户「检测到就要有标志,我要看到」]加标签一眼认
                for (_x, _y, _w, _h) in (p.get("hp") or []):
                    _vx1, _vy1 = int(_x * _kx), int(_y * _ky)
                    pt.setPen(QPen(QColor(255, 150, 0), 2))
                    pt.drawRect(_vx1, _vy1, max(2, int(_w * _kx)), max(2, int(_h * _ky)))
                    pt.setPen(QPen(QColor(0, 0, 0), 1))
                    for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        pt.drawText(_vx1 + _ddx, max(10, _vy1 - 3) + _ddy, u"血条")
                    pt.setPen(QPen(QColor(255, 150, 0), 1))
                    pt.drawText(_vx1, max(10, _vy1 - 3), u"血条")
                # ★[21:13]伤害数字(天蓝框)+DMG字:未运行时也是只读扫描出来的,和血条分开画
                for (_x, _y, _w, _h) in (p.get("dmg") or []):
                    _vx1, _vy1 = int(_x * _kx), int(_y * _ky)
                    pt.setPen(QPen(QColor(80, 190, 240), 2))
                    pt.drawRect(_vx1, _vy1, max(2, int(_w * _kx)), max(2, int(_h * _ky)))
                    pt.setPen(QPen(QColor(0, 0, 0), 1))
                    for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        pt.drawText(_vx1 + _ddx, max(10, _vy1 - 3) + _ddy, u"伤害")
                    pt.setPen(QPen(QColor(80, 190, 240), 1))
                    pt.drawText(_vx1, max(10, _vy1 - 3), u"伤害")
                # ★[2026-11-18 用户定稿] 血伤检测带(橙虚框)+「检测带」字:
                #   伤害模板只在带里找——伤害数字没进带=检测不到, 进带了没框=模板没匹配上,
                #   两边一眼对出来, 不用猜。
                _vb = p.get("vital_band")
                if isinstance(_vb, (list, tuple)) and len(_vb) == 4:
                    _bx, _by = int(_vb[0] * _kx), int(_vb[1] * _ky)
                    _bw, _bh = int(_vb[2] * _kx), int(_vb[3] * _ky)
                    _pen = QPen(QColor(255, 140, 0), 2)
                    _pen.setStyle(Qt.PenStyle.DashLine)
                    pt.setPen(_pen)
                    pt.drawRect(_bx, _by, max(2, _bw), max(2, _bh))
                    _tx2, _ty2 = _bx + 3, max(12, _by - 4)
                    pt.setPen(QPen(QColor(0, 0, 0), 1))
                    for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        pt.drawText(_tx2 + _ddx, _ty2 + _ddy, "伤害检测带")
                    pt.setPen(QPen(QColor(255, 140, 0), 1))
                    pt.drawText(_tx2, _ty2, "伤害检测带")
                # ★[2026-11-02 19:47 用户定稿「动态视野窗直接显示:寻怪框+血条蓝条框+双基点+
                #   锁定框绿=有特征/红=空打备注哪个模板引起」]新增四样标记:
                # ①寻怪框(★20:31 用户「黄色的寻怪框 虚线改成实线」)=黄实线
                _sk = p.get("seek_box")
                if isinstance(_sk, (list, tuple)) and len(_sk) == 4:
                    pt.setPen(QPen(QColor(255, 215, 0), 1))
                    pt.drawRect(int(_sk[0] * _kx), int(_sk[1] * _ky),
                                int(_sk[2] * _kx), int(_sk[3] * _ky))
                # ①定位框(★20:31)=小地图框(黄绿实线+「定位」字)
                _mb = p.get("mm_box")
                if isinstance(_mb, (list, tuple)) and len(_mb) == 4:
                    pt.setPen(QPen(QColor(180, 255, 60), 1))
                    pt.drawRect(int(_mb[0] * _kx), int(_mb[1] * _ky),
                                int(_mb[2] * _kx), int(_mb[3] * _ky))
                    _mtx, _mty = int(_mb[0] * _kx) + 3, int(max(12, _mb[1] * _ky) - 2)
                    pt.setPen(QPen(QColor(0, 0, 0), 1))
                    for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        pt.drawText(_mtx + _ddx, _mty + _ddy, "定位")
                    pt.setPen(QPen(QColor(180, 255, 60), 1))
                    pt.drawText(_mtx, _mty, "定位")
                # ③HP/MP条(★20:45 用户「用黄色的来框住」=黄框)+检测条(白竖框,加药判空同一位置)
                for _nm in ("hp_slot", "mp_slot"):
                    _sl = p.get(_nm)
                    if isinstance(_sl, (list, tuple)) and len(_sl) >= 3:
                        pt.setPen(QPen(QColor(0, 255, 255), 1))
                        pt.drawRect(int(_sl[0] * _kx), int(_sl[1] * _ky),
                                    max(2, int(_sl[2] * _kx)),
                                    max(2, int((_sl[3] if len(_sl) > 3 else 10) * _ky)))
                for _ckn in ("hp_chk", "mp_chk"):
                    _ck = p.get(_ckn)
                    if isinstance(_ck, (list, tuple)) and len(_ck) == 4:
                        pt.setPen(QPen(QColor(255, 255, 255), 1))
                        pt.drawRect(int(_ck[0] * _kx), int(_ck[1] * _ky),
                                    max(2, int(_ck[2] * _kx)), max(2, int(_ck[3] * _ky)))
                # 锁定目标(红/绿框+怪物基点) ★[2026-11-19用户] 删#编号;有锁就画(绿=有特征/红=无),便于看锁怪
                _lk = p.get("lock")
                if _lk:
                    # ★★[2026-11-23 用户「OpenCV上只有血条和伤害数字这二个模板, 怪物都是YOLO」
                    #   「画面上出不来任何东西, 不知道打空打的是什么」] 颜色与「空打」只认 lock_feat
                    #   一条出口(后端=锁点附近当贞 YOLO 怪框有无, dt_main 与 _atk_mark_record 同表同尺)。
                    #   旧写法把 atk_mark.n 排在第一优先: n 取自已退役的怪物特征表(11-18 起全工程无人填,
                    #   恒空→n恒0), 于是 `n == 0` 恒成立 → 压着 0.88 分真怪框出手也判红框+「空打」,
                    #   而 lock_feat 这条正确判据在 else 分支里永远轮不到 → 对象名/相似度从不上屏。
                    #   atk_mark 后端已改 YOLO 同源, 这里不再用它的 n 判色(一个结论只在一个地方算)。
                    _lf = bool(p.get("lock_feat"))
                    _lc = QColor(0, 230, 90) if _lf else QColor(235, 40, 40)
                    _is_empty = not _lf
                    pt.setPen(QPen(_lc, 2))
                    _lx, _ly = _lk[0] * _kx, _lk[1] * _ky
                    _brc = QRect(int(_lx - 22 * _kx), int(_ly - 55 * _ky),
                                 int(44 * _kx), int(70 * _ky))
                    pt.drawRect(_brc)
                    # 怪物基点(黄十字)——第二个基点
                    pt.setPen(QPen(QColor(255, 215, 0), 1))
                    pt.drawLine(_lx - 5, _ly, _lx + 5, _ly)
                    pt.drawLine(_lx, _ly - 5, _lx, _ly + 5)
                    # ★[2026-11-19用户·删#编号] 编号机制已废,框内不再写"#编号/#?",只保留"空打"提示
                    def _box_text(_rc, _s, _tc):
                        pt.setPen(QPen(QColor(0, 0, 0), 1))
                        for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                            pt.drawText(_rc.adjusted(_ddx, _ddy, _ddx, _ddy),
                                        Qt.AlignmentFlag.AlignCenter, _s)
                        pt.setPen(QPen(_tc, 1))
                        pt.drawText(_rc, Qt.AlignmentFlag.AlignCenter, _s)

                    if _is_empty:
                        _box_text(_brc.adjusted(0, 4, 0, -38), "空打", QColor(255, 90, 90))
                    # ★★[2026-11-20 用户「备注上对象名」] 锁住的那一框到底锁的是啥:
                    #   怪(红=真检出) / 血条(橙=血条补的假框) / 伤害 / 无(锁在空处)
                    # ★★[2026-11-20 用户「就写二个字」] 「对象:」前缀去掉,
                    #   锁框里只剩 怪物 / 血条 / 伤害 / 无, 配色与怪框同一套语言
                    # ★★[2026-11-21 用户定稿「如果没有打空就不要出现, 打空了也要看打的是
                    #   什么, 如果实在不是那三个对象就最后用这个无代替」]
                    #   旧写法 `or "无"` 是【无条件兜底】: 只要锁点吸附不到当帧怪框就写"无",
                    #   跟"打没打空"毫无关系 —— 所以正常追怪/走位途中也满屏"无", 白字废信息。
                    #   新口径三步, 只读现成值(_is_empty 就是上面"空打"红字用的同一个信号,
                    #   lock_src 就是后端 _vsrc_of 给的 怪/血条/伤害/无), 不新增任何判据:
                    #     ① 是三个对象之一(怪物/血条/伤害) → 照旧显示对象名(这才是有用信息);
                    #     ② 不是三者【且】此刻在打空 → 才落一个字: 无;
                    #     ③ 不是三者、又没在打空 → 什么都不写(不误导, 也不占框)。
                    _ls = str(p.get("lock_src") or "").strip()
                    if _ls == u"怪":
                        _ls = u"怪物"
                    if _ls == u"无":
                        _ls = ""
                    if _ls:
                        _box_text(_brc.adjusted(0, -30, 0, -4), _ls,
                                  QColor(0, 230, 90) if _ls == u"怪物"
                                  else QColor(255, 150, 0) if _ls == u"血条"
                                  else QColor(80, 190, 240))
                    elif _is_empty:
                        # ★★[2026-11-23 批5 用户「对像只能有血条, 伤害数字, 怪物, 和其他【写明是什么】」]
                        #   11-21 你定的「实在不是那三个对象就最后用这个无代替」按本轮新口径顶掉:
                        #   "无"不说明任何东西。改成写明是哪一种空 —— 只数本页现成的当贞怪表(mon_all),
                        #   不在 UI 新增任何判据; 框位置/尺寸/配色一律不动(只动文字, 用户 11-12 铁律)。
                        _box_text(_brc.adjusted(0, -30, 0, -4),
                                  (u"容差外怪" if (p.get("mon_all") or []) else u"当贞无怪"),
                                  QColor(255, 90, 90))
                    # ★★[2026-11-21 用户「给锁定的怪加一个标志, 我看下是打的问题还是锁的问题」]
                    #   在锁框【上方】另起一行, 只读后端两个现成事实(不新增判据):
                    #     锁龄 = 这只锁了多久; 已出手/未出手 = 对这只出过刀没有。
                    #   读法: 锁龄一直涨却"未出手"=打的问题(出手侧被拦);
                    #         框里写"血条/无"=锁的问题(锁到了假对象/空处)。
                    #   不动框尺寸/颜色/已有文字, 避免字被裁(用户2026-11-12铁律)。
                    _lage = p.get("lock_age")
                    if _lage is not None:
                        _lhit = bool(p.get("lock_hit"))
                        _lsec = max(0, int(_lage)) / 1000.0
                        # ★[2026-11-21 用户「写的太长显示不了, 就写个锁定 后面写时间」]
                        #   只留"锁定 2.5"/"锁定 1"; 出不出手改由颜色表达(绿=已出手/红=超3秒未出手/黄=刚锁)。
                        _ltag = u"锁定 %s" % (('%.1f' % _lsec).rstrip('0').rstrip('.'))
                        _lcol = (QColor(0, 230, 90) if _lhit
                                 else QColor(255, 80, 80) if _lsec >= 3.0
                                 else QColor(255, 210, 60))
                        # ★[2026-11-21 用户「直接写在锁定框上」] 从框上方挪进框内正中,
                        #   避开框内已有的两处字(对象名/空打都落在框上半 _ly-37 一带)。
                        #   文字区比框略宽一点点, 只为了不裁字; 框本身尺寸/颜色一律不动。
                        _lrc = QRect(int(_lx - 30 * _kx), int(_ly - 9 * _ky),
                                     int(60 * _kx), int(18 * _ky))
                        _box_text(_lrc, _ltag, _lcol)
                # ★★[2026-11-23 批5 用户「只要打的对像, 空打的也算, 都要显示出来」
                #   「不想看到有哪一次空打, 找不到对像是什么的, 显示不出来的」]
                #   这段原本画的是「空打点(原地连打5次)」红叉: 11-13 被你令关掉(_es=None 写死),
                #   且它引用的 empty_spot / lock_tids 后端早在 11-22 随拉黑机制整套退役 → 死分支。
                #   这里【复用这条现成绘制出口】, 数据源换成后端出手留痕 atk_mark, 语义改为
                #   「上一刀打的是谁」, 于是同时解决 R2(视觉窗从没画过出手点) 与 R3(本段位置
                #   本就在上面 if _lk 之外, 不挂锁 → 锁解除、怪表清空后它照样钉在画面,
                #   直到下一刀覆盖), 空打也照画并标「(空打)」。
                #   文字只读后端出手那贞算好的现成值(what/n/monN/hpN/dmgN/locked/age_ms),
                #   UI 不重算任何判据; 配色沿用本页既有对象语言; 框尺寸沿用原 48x72 口径不动,
                #   两行字写在框上/下沿外侧(不挤框内、不裁字, 用户 11-12 铁律)。
                _am5 = p.get("atk_mark")
                if isinstance(_am5, dict):
                    _ax5 = int(_am5.get("cx", 0) or 0) * _kx
                    _ay5 = int(_am5.get("cy", 0) or 0) * _ky
                    _n5 = int(_am5.get("n", 0) or 0)
                    _what5 = str(_am5.get("what") or u"")
                    if _what5.startswith(u"怪物"):
                        _c5 = QColor(0, 230, 90)
                    elif _what5.startswith(u"血条"):
                        _c5 = QColor(255, 150, 0)
                    elif _what5.startswith(u"伤害"):
                        _c5 = QColor(80, 190, 240)
                    else:
                        _c5 = QColor(255, 80, 80)
                    _ew, _eh = max(20, int(48 * _kx)), max(30, int(72 * _ky))
                    _ex1, _ey1 = int(_ax5 - _ew // 2), int(_ay5 - _eh // 2)
                    pt.setBrush(Qt.BrushStyle.NoBrush)
                    pt.setPen(QPen(_c5, 2))
                    pt.drawRect(_ex1, _ey1, _ew, _eh)
                    # 出手那一针: 打的精确就是这个点, 与「当贞还剩不剩框」无关, 所以永不消失
                    pt.setPen(QPen(_c5, 1))
                    pt.drawLine(int(_ax5) - 6, int(_ay5), int(_ax5) + 6, int(_ay5))
                    pt.drawLine(int(_ax5), int(_ay5) - 6, int(_ax5), int(_ay5) + 6)
                    _age5 = _am5.get("age_ms")
                    _t1 = u"这刀 %s%s" % (_what5, u"(空打)" if _n5 == 0 else u"")
                    _t2 = u"框%d 怪%d 血%d 伤%d%s%s" % (
                        _n5, int(_am5.get("monN", 0) or 0),
                        int(_am5.get("hpN", 0) or 0), int(_am5.get("dmgN", 0) or 0),
                        u"" if bool(_am5.get("locked")) else u" 无锁",
                        (u" %.1fs前" % (max(0, int(_age5)) / 1000.0))
                        if _age5 is not None else u"")

                    def _txt5(_ty, _tt, _tc):
                        pt.setPen(QPen(QColor(0, 0, 0), 1))
                        for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                            pt.drawText(_ex1 + _ddx, int(_ty) + _ddy, _tt)
                        pt.setPen(QPen(_tc, 1))
                        pt.drawText(_ex1, int(_ty), _tt)

                    _txt5(max(12, _ey1 - 4), _t1, _c5)
                    _txt5(_ey1 + _eh + 12, _t2, QColor(235, 235, 235))
                # ★★[2026-11-11 用户「我要看到能打的全部怪,哪怕是背景」] 当帧所有目标框全画;
                #   ★[2026-11-20 用户定稿] 颜色=对象名(怪物红/血条橙/伤害蓝), 文字只写对象名(+怪物相似度)。
                for _ma in (p.get("mon_all") or []):
                    try:
                        _mx = int(_ma.get("cx", 0) or 0) * _kx
                        _my = int(_ma.get("cy", 0) or 0) * _ky
                        _mw = max(4, int((_ma.get("w", 20) or 20) * _kx))
                        _mh = max(4, int((_ma.get("h", 40) or 40) * _ky))
                        # ★[2026-11-12 用户「以当前的相似度为准」]相似度仍取当帧值(每帧重绘自动同步);
                        #   ★[2026-11-20 用户「就写二个字,怪物后面加一个相似度」]
                        #   可打/框外与 YOLO 分不再写(在不在寻怪框里看黄框位置就够)
                        _sim = float(_ma.get("sim") or 0.0)
                        # ★★[2026-11-20 用户「框上面就写二个字: 血条/伤害/怪物,
                        #   怪物后面加一个相似度」] 后端 src 的"怪"在这里成为两个字"怪物"
                        _vsrc2 = str(_ma.get("src") or u"怪")
                        _vobj = u"怪物" if _vsrc2 == u"怪" else _vsrc2
                        _vtxt = ((u"%s%.2f" % (_vobj, _sim))
                                 if (_vobj == u"怪物" and _sim > 0) else _vobj)
                        pt.setBrush(Qt.BrushStyle.NoBrush)
                        # ★[2026-11-13 用户「实时视野也弄上YOLO框」]框一律画;
                        #   ★[2026-11-20] 颜色按对象名区分: 怪物=红 血条=橙 伤害=蓝
                        _yolo_red = (QColor(255, 150, 0) if _vsrc2 == u'血条'
                                       else QColor(80, 190, 240) if _vsrc2 == u'伤害'
                                       else QColor(235, 40, 40))
                        pt.setPen(QPen(_yolo_red, 2))
                        pt.drawRect(int(_mx - _mw // 2), int(_my - _mh // 2), _mw, _mh)
                        pt.setPen(QPen(_yolo_red, 1))
                        pt.drawText(int(_mx - _mw // 2), max(10, int(_my - _mh // 2) - 2),
                                    _vtxt)
                    except Exception:
                        continue
                # ★[2026-11-11 用户「预览看不到空打的是什么」] 每条空打的红框(该点 5 秒内有效),
                #   框上写"空打 #编号"; 与上面"连打5次空打点"不同: 这个不随换目标清空。
                for _wm in []:  # 2026-11-13 用户:视野窗不画空打框(原 p.get("whiff_marks"))
                    try:
                        _wx = int(_wm.get("cx", 0) or 0) * _kx
                        _wy = int(_wm.get("cy", 0) or 0) * _ky
                        _ww, _wh = max(16, int(46 * _kx)), max(24, int(66 * _ky))
                        _wx1, _wy1 = int(_wx - _ww // 2), int(_wy - _wh // 2)
                        pt.setPen(QPen(QColor(255, 140, 0), 2, Qt.PenStyle.DashLine))
                        pt.setBrush(Qt.BrushStyle.NoBrush)
                        pt.drawRect(_wx1, _wy1, _ww, _wh)
                        pt.setPen(QPen(QColor(255, 140, 0), 1))
                        pt.drawText(_wx1, max(12, _wy1 - 3),
                                    "空打 #%s" % str(_wm.get("txt") or "?"))
                    except Exception:
                        continue
                # 人物红十字(照小地图口径:横6竖6+半径2实心点)
                _pp = p.get("pp")
                if _pp:
                    _px0, _py0 = _pp[0] * _kx, _pp[1] * _ky
                    pt.setPen(QPen(QColor(235, 40, 40), 1))
                    pt.drawLine(_px0 - 6, _py0, _px0 + 6, _py0)
                    pt.drawLine(_px0, _py0 - 6, _px0, _py0 + 6)
                    pt.setBrush(QColor(235, 40, 40))
                    pt.drawEllipse(_px0 - 2, _py0 - 2, 4, 4)
                    pt.setBrush(Qt.BrushStyle.NoBrush)
            finally:
                pt.end()
            # ★[22:58] 底部统计行已随说明文字一起删除(纯画面窗口)
            # ★[2026-10-30 21:09 用户「标记不见了」]一次性显示:图已按0.5缩好、标记与参考线都画完了,
            #   这里才 setPixmap(原来在参考线之前 set,且又把 pix 缩了一次 → 画面变小、线和点都没了)
            # ★[21:50]label 尺寸跟着画面走(★20:15 画面=整帧×0.5,尺寸=游戏窗口一半,随窗口变),尺寸变了才重设,避免每帧布局抖动
            # ★[20:31 控制器]窗体尺寸变化时同步移动右下角 ＋/－ 钮
            try:
                if self._lbl_sz != (w, h):
                    self._lbl.setFixedSize(w, h)
                    self.setFixedSize(w, h)   # ★[20:15 用户「原窗口的1/2」]窗体同步跟随画面尺寸
                    self._lbl_sz = (w, h)
                    self._move_zoom_btns(w, h)
            except Exception:
                pass
            # ★[20:39 用户「右下角弄个标记,最少弄个-+号」]右下角 [-][+] 标记块:
            #   画进画面必现可见;点击命中在 mousePressEvent,滚轮同样缩放。
            try:
                _zbh, _zbw = 22, 28
                _zby = h - _zbh - 4
                for _zi, _ztxt in ((0, "-"), (1, "+")):
                    _zbx = w - 62 + _zi * (_zbw + 2)
                    pt.fillRect(_zbx, _zby, _zbw, _zbh, QColor(25, 25, 25, 215))
                    pt.setPen(QPen(QColor(0, 200, 255), 1))
                    pt.drawRect(_zbx, _zby, _zbw, _zbh)
                    pt.setPen(QPen(QColor(127, 220, 255), 2))
                    pt.drawText(_zbx + 9, _zby + 16, _ztxt)
            except Exception:
                pass
            # ★[21:13]强制对齐标签尺寸:裁剪尺寸一旦不是 1000x300,QLabel 不会自动缩放 pixmap,
            #   会出现"画面铺不满/人物不在中间"的错位。这里统一缩到标签大小(尺寸已固定,不会变形)。
            try:
                if pix.width() != self._lbl.width() or pix.height() != self._lbl.height():
                    pix = pix.scaled(self._lbl.width(), self._lbl.height(),
                                     Qt.AspectRatioMode.IgnoreAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
            except Exception:
                pass
            self._lbl.setPixmap(pix)
        except Exception as _te:
            # 排障:渲染失败必须能看见(原来静默 pass → 用户只看到黑屏)
            try:
                import traceback as _tb
                print("[实时视野] 渲染异常: %r\n%s" % (_te, _tb.format_exc()))
            except Exception:
                pass

    def closeEvent(self, ev):
        try:
            self.rec._vision_req = False
        except Exception:
            pass
        try:
            self._tm.stop()
        except Exception:
            pass
        super().closeEvent(ev)


class _PickupDialog(QDialog):
    """自动捡物录入窗(用户13:20按参考图恢复全套):
    开始录入/完成录入/重拍/清空描点 四按钮 + 底图画布(拖框描点+点一下放大3倍精描)
    + 背包缩略图 + 保存到当前方案(自动保存,按钮保留双保险)。"""

    def __init__(self, rec):
        super().__init__(None)          # ★独立顶层(无parent):parent最小化=弹窗看不见的铁律
        self._rec = rec
        self.setWindowTitle("自动捡物")
        self.setModal(False)
        self.setFixedWidth(700)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 10)
        v.setSpacing(8)

        # ---- 顶行:说明 ----
        top = H(spacing=10)
        hint = QLabel("每格:〔捡〕=这个物品要捡 〔主动〕=主动捡(来回捡,捡到为止);不勾主动=被动(路过才捡)。"
                      "点「开始录入」抓一帧画面→拖框描点(可多个)→单击画面某处=放大3倍精描→「完成录入」生成缩略图,X=删除")
        hint.setObjectName("hintTxt")
        hint.setWordWrap(True)
        top.addWidget(hint, 1)
        v.addLayout(top)

        # ---- 录入行:四按钮(参考图) ----
        cap_row = H(spacing=8)
        self._btn_cap = QPushButton("开始录入")
        self._btn_cap.setObjectName("primary")
        self._btn_cap.setFixedWidth(90)
        self._btn_cap.clicked.connect(self._on_cap)
        cap_row.addWidget(self._btn_cap)
        self._btn_done = QPushButton("按回车保存")    # ★[14:24 用户改名]锚点法下确认=回车,此钮=补存
        self._btn_done.setObjectName("accentTxt")
        self._btn_done.setFixedWidth(110)    # ★[14:38 用户「框太短了,字没有显示完整」]5个字,90不够
        self._btn_done.setEnabled(False)
        self._btn_done.clicked.connect(self._on_done)
        cap_row.addWidget(self._btn_done)
        self._btn_retake = QPushButton("重拍")
        self._btn_retake.setFixedWidth(64)
        self._btn_retake.setEnabled(False)
        self._btn_retake.clicked.connect(self._on_cap)
        cap_row.addWidget(self._btn_retake)
        self._btn_clear = QPushButton("清空描点")
        self._btn_clear.setFixedWidth(80)
        self._btn_clear.setEnabled(False)
        self._btn_clear.clicked.connect(self._on_clear_boxes)
        cap_row.addWidget(self._btn_clear)
        # ★[2026-10-30 15:58 用户「做个物品相似度上去到这个位置,默认0.75,我自己调」]
        #   捡物物品识别阈值:低于此分不认。textChanged+500ms防抖=打完即存即生效(请求式落盘)。
        self._sim_lab = QLabel("物品相似度")
        self._sim_lab.setObjectName("hintTxt")
        cap_row.addWidget(self._sim_lab)
        self._sim_e = QLineEdit(str(round(float(getattr(rec, "_pickup_sim", 0.75) or 0.75), 2)))
        self._sim_e.setFixedWidth(56)
        self._sim_e.setToolTip("捡物物品识别阈值(0.30~0.99):低于此分的物品不认。\n打完0.5秒自动保存生效,不用点别处")
        cap_row.addWidget(self._sim_e)

        def _save_pick_sim():
            try:
                fv = float(self._sim_e.text().strip())
                if not (0.30 <= fv <= 0.99):
                    return          # 打字中间态/超范围不提交,保留上一有效值
                self._rec._pickup_sim = fv
                self._rec._pickup_sim_save_req = True   # 后端主循环落盘(请求式,不与后端并发写文件)
            except Exception:
                pass
        _sim_deb = QTimer()
        _sim_deb.setSingleShot(True)
        _sim_deb.setInterval(500)
        _sim_deb.timeout.connect(_save_pick_sim)
        self._sim_e.textChanged.connect(lambda _n: _sim_deb.start())
        self._sim_e.editingFinished.connect(_save_pick_sim)
        # ★[2026-11-02 11:10 用户「这里加一个捡物范围,也是识别范围,不以寻怪范围为准,自己单独设一个」]
        #   捡物/识别范围半径R(像素):人物左右各R、上下各R/2内的物品才识别才捡;留空/0=沿用寻怪范围。
        #   请求式落盘(同相似度款):Qt只置标志,后端主循环写方案json(range_x),防并发写文件。
        self._pkr_btn = QPushButton("捡物范围")
        self._pkr_btn.setStyleSheet("background:#0078D4;color:#fff;font-weight:600;")
        self._pkr_btn.setToolTip("捡物/识别范围:以人物为基点,四个方向各自独立设(像素)。\n"
                                 "0=该方向沿用寻怪范围。确定后立即生效并自动保存")
        cap_row.addWidget(self._pkr_btn)

        def _open_pk_range_dlg():
            """★★[2026-11-02 15:59 用户「最少四个框,二个X二个Y,弄个弹窗」]四向独立弹窗(仿失帧清怪款)。"""
            from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                         QSpinBox, QPushButton)
            from PyQt6.QtGui import QFont
            _cur = dict(getattr(rec, "_pk_range", None) or {}) or {"x1": 0, "x2": 0, "yu": 0, "yd": 0}
            dlg = QDialog(None)
            dlg.setWindowTitle("捡物范围(识别范围)")
            dlg.setFixedWidth(360)
            lay = QVBoxLayout(dlg)
            lay.setContentsMargins(16, 12, 16, 12)
            lay.setSpacing(10)
            tip = QLabel("Y:以基点为0,上Y填10=向上10,下Y填20=向下20;0=贴基点;负=越基点反方向。\nX:不变(0=沿用寻怪范围,负=越过基点);四个全0 = 沿用寻怪范围")
            tip.setStyleSheet("font-size:12px;color:#555;")
            tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(tip)
            sps = {}
            for rkey, lkey in ((("x1", "x2"), ("左X", "右X")),
                               (("yu", "yd"), ("上Y", "下Y"))):
                row = QHBoxLayout()
                row.addStretch(1)
                for k, lab in zip(rkey, lkey):
                    lb = QLabel(lab)
                    lb.setStyleSheet("font-size:14px;font-weight:600;")
                    row.addWidget(lb)
                    sp = QSpinBox()
                    sp.setRange(-2000, 2000)   # ★[16:08 用户]支持负数:负=边界越过基点向反方向收
                    sp.setValue(int(_cur.get(k, 0) or 0))
                    sp.setFixedWidth(80)
                    sp.setStyleSheet("font-size:14px;")
                    row.addWidget(sp)
                    sps[k] = sp
                row.addStretch(1)
                lay.addLayout(row)
            note = QLabel("确定后立即生效,并自动保存到当前方案")
            note.setStyleSheet("font-size:11px;color:#888;")
            note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(note)
            brow = QHBoxLayout()
            bok = QPushButton("确定")
            bok.setStyleSheet("background:#0078D4;color:#fff;font-weight:600;padding:5px 18px;")
            bcan = QPushButton("取消")
            bcan.setStyleSheet("padding:5px 18px;")
            brow.addStretch(1)
            brow.addWidget(bok)
            brow.addWidget(bcan)
            lay.addLayout(brow)

            def _ok4():
                rec._pk_range = {"x1": int(sps["x1"].value()), "x2": int(sps["x2"].value()),
                                 "yu": int(sps["yu"].value()), "yd": int(sps["yd"].value())}
                rec._pk_range_x_save_req = True   # 后端主循环落盘(请求式)
                dlg.accept()
            bok.clicked.connect(_ok4)
            bcan.clicked.connect(dlg.reject)
            dlg.exec()

        self._pkr_btn.clicked.connect(_open_pk_range_dlg)
        self._cap_status = QLabel("")
        self._cap_status.setObjectName("hintTxt")
        self._cap_status.setWordWrap(True)
        cap_row.addWidget(self._cap_status, 1)
        v.addLayout(cap_row)

        # ---- 录入画布(默认隐藏) ----
        self._canvas = _PickThumbCanvas()
        self._canvas.setVisible(False)
        v.addWidget(self._canvas)

        # ---- 背包网格 ----
        self._grid_holder = QWidget()
        self._grid = QGridLayout(self._grid_holder)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(8)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setWidget(self._grid_holder)
        sa.setMinimumHeight(440)      # 用户「弹窗加高到二倍」
        v.addWidget(sa, 1)

        # ---- 底行:保存 ----
        bot = H(spacing=8)
        self._save_status = QLabel("")
        self._save_status.setObjectName("hintTxt")
        bot.addWidget(self._save_status, 1)
        _btn_save = QPushButton("保存到当前方案")
        _btn_save.setObjectName("primary")
        _btn_save.setFixedWidth(160)
        _btn_save.clicked.connect(self._on_save)
        bot.addWidget(_btn_save)
        v.addLayout(bot)

        self._last_cnt = -1
        self._autosave_at = 0.0
        self._cap_wait = False
        self._cap_wait_t = 0.0
        self._cap_base_t = 0.0
        self._refresh_grid()

        self._poll = QTimer(self)
        self._poll.timeout.connect(self._poll_tick)
        self._poll.start(150)

    # ---------- 数据 ----------
    def _tpls(self):
        t = getattr(self._rec, "_pickup_templates", None)
        return t if isinstance(t, list) else []

    def _refresh_grid(self):
        while self._grid.count():
            it = self._grid.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        tpls = self._tpls()
        cols = 3                     # ★[16:12 用户「二排一个弄成三排一个,多录几个上去匹配」]一行3格
        for i, tpl in enumerate(tpls):
            cell = _PickCell(tpl, self)
            cell.setFixedHeight(100)
            cell.changed.connect(self._refresh_grid)
            cell.changed.connect(self._schedule_autosave)
            self._grid.addWidget(cell, i // cols, i % cols)
        self._grid.setRowStretch((len(tpls) + cols - 1) // cols if tpls else 1, 1)
        if not tpls:
            empty = QLabel("还没有录入,点上面「开始录入」抓一帧画面框出物品特征")
            empty.setObjectName("hintTxt")
            self._grid.addWidget(empty, 0, 0)

    def remove_template(self, tpl):
        try:
            tpls = self._tpls()
            if tpl in tpls:
                tpls.remove(tpl)
        except Exception:
            pass
        self._refresh_grid()
        self._schedule_autosave()

    def _schedule_autosave(self):
        """任何变化(录入/勾选/删除)后2秒自动保存(防抖);走请求式。"""
        try:
            self._autosave_at = time.time() + 2.0
        except Exception:
            pass

    # ---------- 录入 ----------
    def _on_cap(self):
        try:
            # ★[2026-10-30 14:06 用户「截图方式改成和人名截图基点一样的,用锚点法,要放大」]
            #   开始录入=人名/基点同款cv2锚点采集(_capture_role_anchor("pickup")):
            #   点物品中心→放大3倍→描点→回车确认→自动进背包并自动保存。
            #   (Qt画布描点路径保留:完成录入按钮在画布有框时仍走老路径,两法并存)
            setattr(self._rec, "_pick_poly_req", True)
            self._cap_status.setText("采集画面已弹出:点物品中心→放大框里描点→回车确认(或完成后点「完成录入」)")
        except Exception as _e:
            self._cap_status.setText("录入请求失败: %r" % (_e,))

    def _on_clear_boxes(self):
        try:
            self._canvas.clear_boxes()
        except Exception:
            pass

    def _on_done(self):
        try:
            boxes = self._canvas.boxes()
            if not boxes and not self._canvas.isVisible():
                # ★[2026-10-30 14:06 用户「按回车键保存或者点上面的完成录入」]锚点法模式下
                #   完成录入=立即保存请求(锚点采集回车时已进背包,这里补一刀保存)
                setattr(self._rec, "_pickup_save_req", True)
                self._cap_status.setText("已请求保存到当前方案")
                return
            if not boxes:
                self._cap_status.setText("还没框任何描点,先在画面上拖框(或点一下放大后精描)")
                return
            import cv2, base64
            frame = getattr(self._rec, "_pick_cap_frame", None)
            if frame is None or not hasattr(frame, "shape"):
                self._cap_status.setText("画面丢失,请重新录入")
                return
            xs1 = min(b[0] for b in boxes); ys1 = min(b[1] for b in boxes)
            xs2 = max(b[0] + b[2] for b in boxes); ys2 = max(b[1] + b[3] for b in boxes)
            x1, y1 = max(0, xs1 - 6), max(0, ys1 - 6)
            x2, y2 = min(frame.shape[1], xs2 + 6), min(frame.shape[0], ys2 + 6)
            crop = frame[y1:y2, x1:x2]
            ok, buf = cv2.imencode(".png", crop)
            thumb_b64 = base64.b64encode(buf).decode("utf-8") if ok else ""
            tpls = self._tpls()
            nid = (max([t.get("id", 0) for t in tpls] or [0]) + 1)
            tpls.append({
                "id": nid,
                "enabled": True,
                "active": False,     # 新录默认被动,用户自己勾主动
                "points": boxes,     # [[x,y,w,h],...]帧坐标
                "thumb_b64": thumb_b64,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            })
            self._exit_cap_mode()
            self._refresh_grid()
            self._schedule_autosave()   # ★自动保存(2秒防抖)
            self._cap_status.setText("已录入第 %d 条,2秒后自动保存到当前方案" % nid)
        except Exception as _e:
            print("[捡物录入] 完成录入异常: %r" % (_e,))
            self._cap_status.setText("完成录入异常: %r" % (_e,))

    def _exit_cap_mode(self):
        self._canvas.setVisible(False)
        self._btn_cap.setEnabled(True)
        self._btn_done.setEnabled(False)
        self._btn_retake.setEnabled(False)
        self._btn_clear.setEnabled(False)
        self._cap_wait = False

    def _poll_tick(self):
        try:
            if self._cap_wait:
                _t = getattr(self._rec, "_pick_cap_frame_t", 0)
                _t = float(_t) if isinstance(_t, (int, float)) else 0.0
                if _t > self._cap_base_t:
                    f = getattr(self._rec, "_pick_cap_frame", None)
                    if not hasattr(f, "shape"):
                        f = None
                    self._cap_wait = False
                    if f is None:
                        self._cap_status.setText("抓帧失败:游戏窗口未显示?请确认游戏开着再录")
                        self._btn_cap.setEnabled(True)
                        return
                    self._canvas.clear_boxes()
                    self._canvas.set_frame(f)
                    self._canvas.setVisible(True)
                    self._btn_done.setEnabled(True)
                    self._btn_retake.setEnabled(True)
                    self._btn_clear.setEnabled(True)
                    self._cap_status.setText("拖框描点(可多个);单击画面=放大3倍精描;完成→「完成录入」")
                    return
                if time.time() - self._cap_wait_t > 5.0:
                    self._cap_wait = False
                    self._cap_status.setText("抓帧超时:程序是否在运行?运行中才有画面")
                    self._btn_cap.setEnabled(True)
            _cnt = len(self._tpls())
            if _cnt != self._last_cnt:
                self._last_cnt = _cnt
                self._refresh_grid()
            if getattr(self._rec, "_pickup_dirty", False):
                try:
                    self._rec._pickup_dirty = False
                except Exception:
                    pass
                self._refresh_grid()
            # 自动保存:防抖到点→请求式落盘
            if self._autosave_at and time.time() >= self._autosave_at:
                self._autosave_at = 0.0
                try:
                    setattr(self._rec, "_pickup_save_req", True)
                    print("[捡物窗] 自动保存请求已发", flush=True)
                except Exception as _ase:
                    print("[捡物窗] 自动保存请求失败: %r" % (_ase,))
        except Exception as _e:
            print("[PickupDialog] poll异常: %r" % (_e,))

    # ---------- 保存 ----------
    def _on_save(self):
        try:
            setattr(self._rec, "_pickup_save_req", True)
            self._save_status.setText("已请求保存到当前方案…")
            QTimer.singleShot(800, lambda: self._save_status.setText(""))
        except Exception as _e:
            self._save_status.setText("保存请求失败: %r" % (_e,))

    def closeEvent(self, ev):
        try:
            self._poll.stop()
        except Exception:
            pass
        super().closeEvent(ev)


class _Binder:
    """把控件绑到 rec._field_values：回填 + 编辑写回落盘。

    后端未就绪时 rec 是 RecSlot 空壳（getattr 返回 _NullBackend，非 dict），
    所有写操作静默无害；QTimer 轮询到真实 _field_values 后一次性回填。"""

    def __init__(self, rec):
        self.rec = rec
        self.nums = {}    # fid -> QLineEdit
        self.keys = {}    # fid -> KeyCaptureEdit
        self.checks = {}  # fid -> 勾选框(QAbstractButton)
        self.filled = False

    def bind_num(self, fid, edit):
        self.nums[fid] = edit
        edit.editingFinished.connect(lambda f=fid, e=edit: self._write_num(f, e))

    def bind_key(self, fid, edit):
        self.keys[fid] = edit
        edit.captured.connect(lambda v, f=fid: self._write(f, v))

    def _fv(self):
        fv = getattr(self.rec, "_field_values", None)
        return fv if isinstance(fv, dict) else None

    def bind_check(self, fid, box):
        """绑定勾选框：勾上写 '1'，取消删掉该键（与 _field_dialog 的勾选框同约定）。"""
        self.checks[fid] = box
        box.toggled.connect(lambda v, f=fid: self._write_check(f, v))

    def _write_check(self, fid, on):
        fv = self._fv()
        if fv is None:
            return
        if on:
            fv[fid] = "1"
        else:
            fv.pop(fid, None)
        try:
            self.rec._save_input_config()
        except Exception:
            pass

    def _write(self, fid, val):
        fv = self._fv()
        if fv is None:
            return
        val = str(val or "").strip()
        if val:
            fv[fid] = val
        else:
            fv.pop(fid, None)
        try:
            self.rec._save_input_config()
        except Exception:
            pass

    def _write_num(self, fid, edit):
        self._write(fid, edit.text())

    def fill(self):
        """返回 True=后端已就绪并完成回填；False=继续等。"""
        fv = self._fv()
        if fv is None:
            return False
        for fid, edit in self.nums.items():
            edit.blockSignals(True)
            _v = str(fv.get(fid, "") or "")
            # ★[2026-10-30 09:08 用户「跳的距离75没有设为默认值」]jump_distance没存过时
            #   fill回填空串会把输入框里的初始75盖掉——回填为空补默认75(与后端默认一致,不改就是75)。
            if fid == "jump_distance" and not _v.strip():
                _v = "75"
            # ★[2026-11-04]持续框没存过时补默认(与后端 _get_fight_config 默认一致,不改就是它)
            # ★[2026-11-04 17:33 用户]「持续」默认改 1 秒;有存过盘的值就显示存的那个(记最后数据)
            if fid == "atk1_hold" and not _v.strip():
                _v = "1000"
            if fid == "aoe_hold" and not _v.strip():
                _v = "1000"
            if fid == "atk2_hold" and not _v.strip():
                _v = "1000"
            edit.setText(_v)
            edit.blockSignals(False)
        for fid, edit in self.keys.items():
            edit.set_value(fv.get(fid, ""))
        for fid, box in self.checks.items():
            box.blockSignals(True)
            box.setChecked(str(fv.get(fid, "") or "") == "1")
            box.blockSignals(False)
        self.filled = True
        return True


def _field_dialog(parent, rec, title, rows, checks=(), hint=None):
    """Y范围/搜索范围同款 Qt 弹窗（字段与旧 cv2 弹窗一一对应，不增不减）。

    rows: [(标签, fid, 默认显示值), ...]；checks: [(标签, fid), ...]
    打开时现值优先，空值显示默认（旧弹窗"打开预填默认"）；确定才写回+落盘，
    取消完全不写（等价旧版 backup/restore）。
    """
    fv = getattr(rec, "_field_values", None)
    fv = fv if isinstance(fv, dict) else {}
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setMinimumWidth(360)
    v = QVBoxLayout(dlg)
    v.setContentsMargins(16, 14, 16, 12)
    v.setSpacing(8)
    if hint:
        h = QLabel(hint)
        h.setStyleSheet("color:#666; font-size:9pt;")
        h.setWordWrap(True)
        v.addWidget(h)

    edits = {}
    for lab, fid, default in rows:
        r = QHBoxLayout()
        r.setSpacing(8)
        lb = QLabel(lab)
        lb.setStyleSheet("font-size:10pt;")
        lb.setMinimumWidth(190)
        e = QLineEdit(str(fv.get(fid, "") or default))
        e.setAlignment(Qt.AlignmentFlag.AlignCenter)
        r.addWidget(lb)
        r.addWidget(e, 1)
        v.addLayout(r)
        edits[fid] = e

    chks = {}
    for lab, fid in checks:
        c = QCheckBox(lab)
        c.setChecked(fv.get(fid, "") == "1")
        v.addWidget(c)
        chks[fid] = c

    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                          | QDialogButtonBox.StandardButton.Cancel)
    bb.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
    bb.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
    v.addWidget(bb)

    def _apply():
        live = getattr(rec, "_field_values", None)
        if isinstance(live, dict):
            for fid, e in edits.items():
                val = e.text().strip()
                if val:
                    live[fid] = val
                else:
                    live.pop(fid, None)
            for fid, c in chks.items():
                if c.isChecked():
                    live[fid] = "1"
                else:
                    live.pop(fid, None)
            try:
                rec._save_input_config()
            except Exception:
                pass
        dlg.accept()

    bb.accepted.connect(_apply)
    bb.rejected.connect(dlg.reject)
    dlg.exec()


def _search_range_dialog(parent, rec):
    """寻怪范围弹窗（1:1 复刻 dt_main._draw_search_dialog，dt_main.py:21373）。

    标题「寻怪范围(px) X共用/Y上下独立」：
      ① 常规寻怪范围：X 左右各 / Y 上方 / Y 下方 + 群怪优先/群攻双向（只属第一套）
      ② 无怪3~4秒后自动扩大：X 左右各 / Y 上方 / Y 下方
    打开时空值预填默认，确定才写回+落盘，取消完全不写（等价原版 backup/restore）。
    """
    fv = getattr(rec, "_field_values", None)
    fv = fv if isinstance(fv, dict) else {}
    dlg = QDialog(parent)
    dlg.setWindowTitle("寻怪范围(px) X共用/Y上下独立")
    dlg.setMinimumWidth(360)
    v = QVBoxLayout(dlg)
    v.setContentsMargins(16, 14, 16, 12)
    v.setSpacing(8)

    edits = {}
    chk_gp = QCheckBox("群怪优先")
    chk_gp.setChecked(fv.get("group_priority", "") == "1")
    chk_dual = QCheckBox("群攻双向")
    chk_dual.setChecked(fv.get("aoe_dual", "") == "1")

    # 两套共用一个栅格：label 列 / 输入框列 / 勾选列，上下框位置完全对齐
    g = QGridLayout()
    g.setHorizontalSpacing(10)
    g.setVerticalSpacing(8)

    def _grid_title(ri, text):
        l = QLabel(text)
        l.setStyleSheet("color:#1565C0; font-size:10pt; font-weight:bold;")
        g.addWidget(l, ri, 0, 1, 3)

    def _grid_row(ri, lab, fid, default):
        l = QLabel(lab)
        l.setStyleSheet("font-size:10pt;")
        e = QLineEdit(str(fv.get(fid, "") or default))
        e.setAlignment(Qt.AlignmentFlag.AlignCenter)
        g.addWidget(l, ri, 0)
        g.addWidget(e, ri, 1)
        edits[fid] = e

    # ① 常规寻怪范围（勾选框只属第一套，在第三列与 X/Y上 对齐）
    _grid_title(0, "① 常规寻怪范围")
    _grid_row(1, "X 左右各:", "far_range_x", SEARCH_DEFAULTS["far_range_x"])
    _grid_row(2, "Y 上方:", "far_range_y_up", SEARCH_DEFAULTS["far_range_y_up"])
    _grid_row(3, "Y 下方:", "far_range_y_down", SEARCH_DEFAULTS["far_range_y_down"])
    g.addWidget(chk_gp, 1, 2)
    g.addWidget(chk_dual, 2, 2)
    # ② 无怪3~4秒后自动扩大（勾选框不复制，输入框列与第一套同一列，位置同步）
    _grid_title(4, "② 无怪3~4秒后自动扩大")
    _grid_row(5, "X 左右各:", "far_range_x2", SEARCH_DEFAULTS["far_range_x2"])
    _grid_row(6, "Y 上方:", "far_range_y_up2", SEARCH_DEFAULTS["far_range_y_up2"])
    _grid_row(7, "Y 下方:", "far_range_y_down2", SEARCH_DEFAULTS["far_range_y_down2"])
    g.setColumnStretch(1, 1)
    v.addLayout(g)

    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                          | QDialogButtonBox.StandardButton.Cancel)
    bb.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
    bb.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
    v.addWidget(bb)

    def _apply():
        live = getattr(rec, "_field_values", None)
        if isinstance(live, dict):
            for fid, e in edits.items():
                val = e.text().strip()
                if val:
                    live[fid] = val
                else:
                    live.pop(fid, None)
            live["group_priority"] = "1" if chk_gp.isChecked() else None
            live["aoe_dual"] = "1" if chk_dual.isChecked() else None
            for _k in ("group_priority", "aoe_dual"):
                if live.get(_k) is None:
                    live.pop(_k, None)
            try:
                rec._save_input_config()
            except Exception:
                pass
        dlg.accept()

    bb.accepted.connect(_apply)
    bb.rejected.connect(dlg.reject)
    dlg.exec()


def _rest_platform_dialog(parent, rec, mode):
    """定时休息·录打怪/休息平台：单选弹窗（复刻旧选台面板 fight/rest 单选分支）。

    平台编号 = 平台列表下标+1（dt_main.py:14905 _pn=_idx+1），写回
    _rest_fight_platform_id / _rest_rest_platform_id 后 _rest_save_cfg()。
    """
    dlg = QDialog(parent)
    is_fight = (mode == "fight")
    dlg.setWindowTitle("选择打怪平台（单选）" if is_fight else "选择休息平台（单选）")
    dlg.setMinimumWidth(320)
    dlg.setMinimumHeight(400)
    v = QVBoxLayout(dlg)
    v.setContentsMargins(14, 12, 14, 10)
    v.setSpacing(8)

    platforms = getattr(rec, "platforms", None)
    platforms = platforms if isinstance(platforms, list) else []
    cur_id = getattr(rec, "_rest_fight_platform_id" if is_fight
                     else "_rest_rest_platform_id", None)

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    inner = QWidget()
    il = QVBoxLayout(inner)
    il.setContentsMargins(4, 4, 4, 4)
    il.setSpacing(6)
    group = QButtonGroup(dlg)
    radios = []
    for idx in range(len(platforms)):
        pn = idx + 1
        rb = QRadioButton("平台 %d" % pn)
        if pn == cur_id:
            rb.setChecked(True)
        group.addButton(rb, pn)
        il.addWidget(rb)
        radios.append((pn, rb))
    if not platforms:
        empty = QLabel("暂无平台，请先在首页录制平台")
        empty.setStyleSheet("color:#888; font-size:9pt;")
        il.addWidget(empty)
    il.addStretch(1)
    scroll.setWidget(inner)
    v.addWidget(scroll, 1)

    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                          | QDialogButtonBox.StandardButton.Cancel)
    bb.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
    bb.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
    v.addWidget(bb)

    def _apply():
        pn = group.checkedId()
        if pn >= 1:
            if is_fight:
                rec._rest_fight_platform_id = pn
            else:
                rec._rest_rest_platform_id = pn
            try:
                rec._rest_save_cfg()
            except Exception:
                pass
        dlg.accept()

    bb.accepted.connect(_apply)
    bb.rejected.connect(dlg.reject)
    dlg.exec()


def _grid3_bind(rows, binder):
    """rows = [(行标签, 键字段, 键占位, (列标签, 数字字段), ...)]
    主攻/群攻行：键位框 + 间隔 + 持续 + 距离（数字列照原布局，可扩展）。"""
    g = G(6, 12, 15)
    last_col = 1
    for i, row in enumerate(rows):
        a, kf, kph = row[0], row[1], row[2]
        la = label(a, "label"); la.setFixedWidth(48)
        ke = KeyCaptureEdit(placeholder=kph)
        binder.bind_key(kf, ke)
        g.addWidget(la, i, 0)
        g.addWidget(ke, i, 1)
        col = 2
        for lb_text, fid in row[3:]:
            lb = label(lb_text, "label"); lb.setFixedWidth(40)
            e = inp("", num=True)
            binder.bind_num(fid, e)
            g.addWidget(lb, i, col)
            g.addWidget(e, i, col + 1)
            col += 2
        last_col = col
    for c in range(1, last_col, 2):
        g.setColumnStretch(c, 1)
    return g


def build(rec, ctx):
    page = QWidget()
    root = V(spacing=5, margins=(20, 0, 20, 5))
    binder = _Binder(rec)

    # ================= 基础按键 =================
    c, cv = card("基础按键", hint="近战150 / 远程350", icon_name="fight")
    cv.addLayout(_grid3_bind([
        ("主攻", "atk1_key", "键", ("间隔", "atk1_interval"), ("持续", "atk1_hold"), ("距离", "atk1_distance")),
        ("副攻", "atk2_key", "键", ("间隔", "atk2_interval"), ("持续", "atk2_hold"), ("距离", "atk2_distance")),
        ("群攻", "aoe_key", "键", ("间隔", "aoe_interval"), ("持续", "aoe_hold"), ("距离", "aoe_distance")),
    ], binder))

    # 跳跃/瞬移两行：标签列、键位列、输入框列全部对齐，排整齐
    # ★[2026-10-30 10:50]原来这两行共用一个 QGridLayout(gb),已改为【每行独立 H 布局】
    #   (原因:共用栅格 + 跨列尾段容器 ⇒ 加内容时栅格去挤前面的列,位移量算不准)

    def _lab_fixed(t, w):
        l = label(t, "label"); l.setFixedWidth(w); return l

    # ★[22:43 用户「拉长的恢复原样,本来就不够位」]键框恢复 64(面板宽度有限,242 太占位)。
    jump_e = KeyCaptureEdit(placeholder="键", width=64)
    binder.bind_key("jump_key", jump_e)
    # ★[2026-10-30 09:14 用户「毫秒可以去掉,放在空框没有值时显示在框内,有值了就消失」「字小一点」「灰色」]
    #   去掉旁边的"毫秒"标签,改用框内小灰字提示(_overlay_two_line_hint:9px/灰#9a9a9a/有值自动隐藏)。
    skr_e = inp("", width=64, num=True)
    binder.bind_num("skill_random", skr_e)
    # ★[2026-10-30 10:03 用户「灰色的字放大二倍」]9px→18px(与数字框同号)
    _overlay_two_line_hint(skr_e, "毫秒", font_px=18)
    # ★[2026-10-30 08:34 用户「跳跃加一个手动设距离的输入口,我画框的位置」]
    #   跳跃·距离=游戏窗口px,跨口子"一跳能不能过"的判断阈值(后端÷k换算成小地图px比),
    #   留空=默认75游戏窗口px(÷k换算)。存 fight 配置键 jump_distance。
    # [2026-10-30 08:58 用户「这几个字去掉,默认填75,不改就是75」]去掉placeholder,默认文本75
    jdd_e = inp("75", width=72, num=True)
    binder.bind_num("jump_distance", jdd_e)
    # ★[2026-10-30 09:13 用户「空出来一下位,放捡物的按键」]捡物键:暂只录入存配置键
    #   pickup_key(与跳跃/瞬移键同一存取),后端何时按(打死怪后/落地后)待用户定再接线。
    pk_e = KeyCaptureEdit(placeholder="键", width=64)
    binder.bind_key("pickup_key", pk_e)

    tp_e = KeyCaptureEdit(placeholder="键", width=64)
    binder.bind_key("teleport_key", tp_e)
    tpx_e = inp("", width=72, num=True)
    binder.bind_num("teleport_distance", tpx_e)
    tpy_e = inp("", width=72, num=True)
    binder.bind_num("teleport_distance_y", tpy_e)
    _overlay_two_line_hint(tpy_e, "没有就\n留空")

    # 列：0行标签(48) 1键框(64) 2软间距(28,放不下自动缩) 3中标签(64) 4输入框(72) 5起尾段自行布局
    # ★[2026-10-30 09:13 用户「这一排向左重新排整齐一点,字和对应的框近一点,
    #   然后空出来一下位,放捡物的按键」]软间距60→28整体向左;跳跃行尾整段重排:
    #   毫秒/距离紧贴各自的框+留空位放「捡物」键(pickup_key)。
    # ★[2026-10-30 10:50 用户「捡物和框向后移 20PX,前面的随机时间和框向后移 10,
    #   距离和框向后移 20,以当前的位置为准来移,要重叠 一起了」
    #   +「捡物二字改成 自动捡物,前面打一个勾选的功能,用黄色实心框,上面打一个绿色的勾子」]
    #
    # ★★ 为什么改成【每行独立 H 布局】而不是原来的共享 QGridLayout:
    #   实测(离屏渲染)原方案三处位移全部不准——因为跳跃/瞬移两行共用同一批栅格列,
    #   尾段容器(tw)又是「跨 3 列」的一个整体 widget,栅格要同时满足两行的 min 宽度,
    #   空间不够时会去挤前面的列 ⇒ 实测「随机时间」反而左移了 6px(要右移 10)。
    #   改成每行自己一条 H 布局后,每一段的 x 完全由本行内部控件宽度+间距决定,
    #   「右移 N px」= 在该段前面插一段 N px 的空白 ⇒ 位置绝对可控、互不干扰。
    #
    # ★ 基准位置(改动前,离屏实测的全局 x):
    #   跳跃 33 | 键框 89 | 随机时间 167 | 毫秒框 239 | 距离 321 | 75框 361 | 捡物 467 | 键框 507
    #   ⇒ 目标:随机时间 167→177(+10)、毫秒框 239→249(+10)、
    #           距离 321→341(+20)、75框 361→381(+20)、
    #           自动捡物 467→487(+20)、捡物键框 507→527(+20)
    #   (注意:「自动捡物」比原「捡物」多两个字,标签宽 34→58,
    #    所以键框要额外让开,才能保证标签本身正好右移 20px)

    # ★ 下面两行用 spacing=0 + 逐段 addSpacing 手写每个间隙,
    #   这样每个控件的绝对 x 完全由本行内部宽度累加决定 ⇒ 位移量精确、可预测。
    #   基准(改动前实测,页面绝对 x;行首 X0=33):
    #     跳跃33 键框89 随机时间167 毫秒框239 距离321 75框361 捡物467 键框507
    #   目标(用户 10:50 指定):
    #     随机时间/毫秒框 → +10 (167→177 / 239→249)
    #     距离/75框      → +20 (321→341 / 361→381)
    #     自动捡物(文字) → +20 (467→487)  ★键框随文字一起右移(文字多两字,键框须让开)
    #   换算成相对行首 X0=33 的偏移:
    #     随机时间 144 / 毫秒框 216 / 距离 308 / 75框 348 / 自动捡物 454 / 捡物键框 516

    _pk_parts = {}     # ★[22:10]把 ☑/自动捡物字 存出来给网格用(它们是 _row_jump 的局部变量)

    def _row_jump():
        """跳跃行(仅用于创建控件;实际摆放由下面的 QGridLayout 统一接管)"""
        r = H(spacing=0)
        r.addWidget(_lab_fixed("跳跃", 48))      # 0..48
        r.addSpacing(8)
        r.addWidget(jump_e)                       # 56..120
        r.addSpacing(24)
        # ★[2026-10-30 21:33 用户「随机时间放到箭头指向处,后面的距离向左移到原来随机时间的位置上」]
        #   新顺序:跳跃 | 键 | 距离 | 75框 | ☑自动捡物 | 自动捡物 | 捡物键 | … | 随机时间 | 毫秒框(行末)
        #   距离@144 = 瞬移行「X距离」同列;75框@216 = 瞬移行「X框」同列 ⇒ 两行前段仍然对齐;
        #   ☑自动捡物/自动捡物字/捡物键 相对关系不动(勾选紧跟文字),只把随机时间组整体挪到行末。
        #   离屏实测(页面绝对 x):距离177 / 75框249 / 勾选463 / 自动捡物487 / 捡物键549 /
        #                          随机时间637 / 毫秒框709 —— 与瞬移行 X距离177、X框249 仍对齐。
        r.addWidget(_lab_fixed("距离", 34))        # 144..178  (原随机时间的位置)
        r.addSpacing(38)                          # 让 75框 落在 216(对齐瞬移行 X框)
        r.addWidget(jdd_e)                        # 216..288
        # ★[2026-10-30 22:05 用户「上面的红框(☑自动捡物+捡物键)移到下面红框的位置上,这是第一步」]
        #   下面红框=瞬移行 Y距离框(x=381)。这里把间距从 142 收到 60 → 勾选框落到 381,
        #   整组(勾/文字/键框)左移到与瞬移行 Y距离框上下对齐。
        # ★★[2026-10-30 22:07 用户截图:红箭头指"☑自动捡物 的左沿 = 下面 Y距离框的左沿"]
        #   ⇒ 勾选框左沿 = 381(瞬移行 Y距离框左沿)。整组(勾/文字/键框)跟着左移;
        #   随机时间组仍在它右边(行末),顺序与用户示意图一致。
        r.addSpacing(60)                          # 勾选框 x=381 = 与下面 Y距离框左沿对齐
        # ★「捡物」→「自动捡物」,前面加黄框绿勾的勾选框(功能:是否自动捡物)
        _pick_chk = _TickBox()
        _pk_parts["chk"] = _pick_chk
        _pick_chk.setToolTip("勾上=打怪时自动捡物")
        binder.bind_check("auto_pickup", _pick_chk)
        r.addWidget(_pick_chk)                    # 430..448
        r.addSpacing(6)
        # ★[2026-10-30 11:36 用户「点这四个字,点开后出一个捡物的截图录入功能」]
        #   「自动捡物」文字可点击 → 打开录入窗(_PickupDialog:多描点录入+背包缩略图+主动开关+存方案)。
        #   弹窗引用持有在闭包列表里防GC;已开着就 raise 前台不重复开。
        _pk_lab = _lab_fixed("自动捡物", 56)
        _pk_parts["lab"] = _pk_lab
        _pk_lab.setCursor(Qt.CursorShape.PointingHandCursor)
        _pk_lab.setToolTip("点开自动捡物录入窗:多描点模板/背包缩略图/主动捡物开关/保存到当前方案")
        _pick_dlg_holder = []

        def _open_pickup_dialog():
            try:
                dlg = _pick_dlg_holder[0] if _pick_dlg_holder else None
                if dlg is not None and dlg.isVisible():
                    dlg.raise_()
                    dlg.activateWindow()
                    return
                dlg = _PickupDialog(rec)
                _pick_dlg_holder.clear()
                _pick_dlg_holder.append(dlg)
                dlg.show()
            except Exception as _e:
                print("[捡物窗] 打开异常: %r" % (_e,))

        class _PkLabClick(QObject):
            def eventFilter(self, obj, ev):
                try:
                    if ev.type() == QEvent.Type.MouseButtonPress:
                        _open_pickup_dialog()
                        return True
                except Exception as _e:
                    print("[捡物窗] 点击异常: %r" % (_e,))
                return False

        _pk_lab.installEventFilter(_PkLabClick(_pk_lab))
        r.addWidget(_pk_lab)
        r.addSpacing(6)
        r.addWidget(pk_e)                         # 516..580
        # ★[21:33]随机时间组挪到行末(捡物键之后),整组一起走,标签+输入框不拆
        r.addSpacing(24)
        r.addWidget(_lab_fixed("随机时间", 64))   # 604..668
        r.addSpacing(8)
        r.addWidget(skr_e)                        # 676..748
        r.addStretch(1)
        return r

    def _row_tp():
        """瞬移行:标签 | 键框 | X距离 | X框 | Y距离 | Y框(位置与改动前完全一致)"""
        r = H(spacing=0)
        r.addWidget(_lab_fixed("瞬移", 48))      # 0..48
        r.addSpacing(8)
        r.addWidget(tp_e)                         # 56..120
        # ★[2026-10-30 11:59 用户「X距离和框对齐上面的框和字,Y距离也是」]
        #   X距离@177/框@249 = 跳跃行「随机时间」@177/毫秒框@249 同列;
        #   Y距离@341/框@381 = 跳跃行「距离」@341/75框@381 同列(标签56→40,否则压住381的框)。
        r.addSpacing(24)
        r.addWidget(_lab_fixed("X距离", 64))      # 144..208 → 页面 x=177..241 ★对齐随机时间
        r.addSpacing(8)
        r.addWidget(tpx_e)                        # 216..288 → x=249..321 ★对齐毫秒框
        r.addSpacing(20)
        r.addWidget(_lab_fixed("Y距离", 40))      # 308..348 → x=341..381 ★对齐距离
        r.addWidget(tpy_e)                        # 348..420 → x=381..453 ★对齐75框
        r.addStretch(1)
        return r

    # ★★[2026-10-30 22:10 用户「我只告诉你,要移到红框的位置上,具体你自己想办法」]
    #   根治"移个控件好费劲":跳跃行/瞬移行改成【QGridLayout 按列摆放】。
    #   关键:「☑自动捡物」和下面「Y距离框」放【同一列(col5)】→ 同一列必然左沿对齐,
    #   不管面板多宽/DPI/字体,都不会再错开;我也不用再手算 addSpacing 累加。
    #   (手算间距的布局,改一个控件就要重算整条链,这就是之前反复出错的原因。)
    _row_jump()      # 只为创建控件+绑定;它返回的 H 布局不再使用,控件会被网格接管
    _row_tp()
    _rowbox = QWidget()
    _rowbox.setStyleSheet("background:transparent;")
    _grid_kr = QGridLayout()
    _grid_kr.setContentsMargins(0, 0, 0, 0)
    _grid_kr.setHorizontalSpacing(6)
    _grid_kr.setVerticalSpacing(12)
    # ★★[2026-10-30 23:59 用户「把补丁删除,找到勾的坐标定义,向右移12就可以了,别的不想」]
    #   之前反复打的补丁(minWidth/margin 堆砌)已全部删除。现在按列摆放,列定义:
    #     col0 标签(48) | col1 键框(64) | col2 距离/X距离(64) | col3 75框/X框(72)
    #     col4 随机时间/Y距离(56) | col5 50框/Y框(72) | col6 ☑勾 | col7 自动捡物(56) | col8 z(64)
    #   两行同列 → 天然上下对齐;总宽约 594 < 680(你的面板宽),不会再跑出屏幕。
    _grid_kr.addWidget(_lab_fixed("跳跃", 48), 0, 0)
    _grid_kr.addWidget(jump_e, 0, 1)
    _grid_kr.addWidget(_lab_fixed("距离", 34), 0, 2,
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    _grid_kr.addWidget(jdd_e, 0, 3)
    # ★[2026-10-31 01:07 用户「随机时间+Y距离,和它们配套的框一起向右移30」]
    #   col4 前插 24px 空列(24+列距6=30)→ 随机时间/50框、Y距离/Y框 整体右移30(文字和框一起)。
    _grid_kr.setColumnMinimumWidth(4, 24)
    _grid_kr.addWidget(_lab_fixed("随机时间", 56), 0, 5)
    _grid_kr.addWidget(skr_e, 0, 6)
    _grid_kr.addWidget(_lab_fixed("瞬移", 48), 1, 0)
    _grid_kr.addWidget(tp_e, 1, 1)
    _xl = _lab_fixed("X距离", 84)   # ★宽64→84:左内边距20后文字完整
    _xl.setContentsMargins(41, 0, 0, 0)   # ★[01:10 用户「X距离文字右移21,框不动」]20+21=41;label宽84不变→col2宽度不变→X框( col3)不动
    _grid_kr.addWidget(_xl, 1, 2)
    _grid_kr.addWidget(tpx_e, 1, 3)
    _grid_kr.addWidget(_lab_fixed("Y距离", 40), 1, 5)
    _grid_kr.addWidget(tpy_e, 1, 6)
    # ─── ☑+自动捡物+z 三件捆成【一个组】,整组一起动 ─────
    #   ★[01:04 用户「把框移过去,就移了字有什么用」「勾选的还在原地」]不再单独移字/移勾:
    #   组内固定 勾→12px→自动捡物→6px→z;整组右移量=下面这一个数字(54)。
    #   要整组再往哪移,只改 54,勾/文字/z 永远成一组跟着走。
    _pk_grp = QWidget()
    _pk_gh = QHBoxLayout(_pk_grp)
    _pk_gh.setContentsMargins(24, 0, 0, 0)  # ★整组右移量(唯一定义;01:07列右移30已由54→24抵消,组位置不变)
    _pk_gh.setSpacing(0)
    _pk_gh.addWidget(_pk_parts["chk"])
    _pk_gh.addSpacing(12)
    _pk_gh.addWidget(_pk_parts["lab"])
    _pk_gh.addSpacing(6)
    _pk_gh.addWidget(pk_e)
    _grid_kr.addWidget(_pk_grp, 1, 7)
    _grid_kr.setColumnStretch(8, 1)
    _rowbox.setLayout(_grid_kr)
    # ★[2026-10-31 01:14 用户「那二排一起向下,跳跃开始和下面那排」]两排整体下移10
    cv.addSpacing(10)
    cv.addWidget(_rowbox)

    # ★[01:14 用户「单位提示直接放在自动捡物上方」]:row0 col7,贴左+贴下,正好压在自动捡物组头顶
    _grid_kr.addWidget(warn_text("*间隔单位是毫秒"), 0, 7, 1, 2,
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
    rb = H(spacing=10)
    rb.addWidget(button("Y范围",
                        lambda: _field_dialog(
                            page.window(), rec, "Y范围",
                            [("主攻·上方范围（上负下正）", "attack_y_up", Y_DEFAULTS["attack_y_up"]),
                             ("主攻·下方范围", "attack_y_down", Y_DEFAULTS["attack_y_down"]),
                             ("群攻·上方范围", "aoe_y_up", Y_DEFAULTS["aoe_y_up"]),
                             ("群攻·下方范围", "aoe_y_down", Y_DEFAULTS["aoe_y_down"]),
                             ("跳高打下限（负，离基点近的，留空=不启用）", "slope_jump_y_min", ""),
                             ("跳高打上限（负，更高的，留空=不启用）", "slope_jump_y_max", "")],
                            [("法师模式（空中放不出技能，落地再放）", "slope_jump_mage")],
                            hint="以人物脚底为基点：上方为负、下方为正；跳高打都填负数，下限=离基点近的(如-100)、上限=更高的(如-200)，两框都填才启用，任一留空=不启用。"),
                        ctx), 1)
    rb.addWidget(button("寻怪范围",
                        lambda: _search_range_dialog(page.window(), rec),
                        ctx), 1)
    cv.addLayout(rb)
    root.addWidget(c)

    # ================= BUFF 按键 =================
    c2, c2v = card("BUFF 按键", hint="6 个技能位", icon_name="buff")
    for n in range(1, 7):
        g = G(6, 12, 6)
        key_fid = "buff%d_key" % n
        cd_fid = "buff%d_cd" % n
        dl_fid = "buff%d_delay" % n
        ke = KeyCaptureEdit(placeholder="键")
        cde = inp("", placeholder="毫秒", num=True)
        dle = inp("", placeholder="毫秒", num=True)
        binder.bind_key(key_fid, ke)
        binder.bind_num(cd_fid, cde)
        binder.bind_num(dl_fid, dle)
        for col, t in enumerate(["技能", "冷却", "后摇"]):
            lb = label(t, "label"); lb.setFixedWidth(40)
            g.addWidget(lb, 0, col * 2)
        g.addWidget(ke, 0, 1)
        g.addWidget(cde, 0, 3)
        g.addWidget(dle, 0, 5)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        g.setColumnStretch(5, 1)
        c2v.addLayout(g)

    r3 = H(spacing=8)
    lb = label("随机时间", "label"); lb.setFixedWidth(64)
    r3.addWidget(lb)
    br_e = inp("", placeholder="±毫秒")
    binder.bind_num("buff_random", br_e)
    r3.addWidget(br_e, 1)
    r3.addWidget(label("毫秒", "unitTxt"))
    c2v.addLayout(r3)
    c2v.addWidget(warn_text("*按键设置时，直接按压对应键盘即可自动录入　*冷却和后摇单位是毫秒"))
    root.addWidget(c2)

    # ================= 定时休息 =================
    c3, c3v = card("定时休息", hint="打怪一段时间去休息平台挂机", icon_name="clock")
    rest_chk = check("启用定时休息")
    c3v.addWidget(rest_chk)

    fight_min_e = inp("30", width=58, num=True)
    rest_min_e = inp("10", width=58, num=True)

    def _fill_rest():
        # 后端就绪后回填定时休息状态（rec 直属性，不走 _field_values）
        try:
            rest_chk.blockSignals(True)
            rest_chk.setChecked(bool(getattr(rec, "_rest_enabled", False)))
            rest_chk.blockSignals(False)
            fight_min_e.blockSignals(True)
            fight_min_e.setText(str(getattr(rec, "_rest_fight_minutes", "30") or "30"))
            fight_min_e.blockSignals(False)
            rest_min_e.blockSignals(True)
            rest_min_e.setText(str(getattr(rec, "_rest_rest_minutes", "10") or "10"))
            rest_min_e.blockSignals(False)
        except Exception:
            pass

    def _on_rest_toggle(checked):
        # 复刻旧 cv2 勾选分支（dt_main.py:13851-13871）：勾选即重置阶段与计时起点，
        # 否则第一帧会按"已打怪N小时"立刻跑去休息台。只 setattr 现成属性+调现成保存。
        try:
            rec._rest_enabled = bool(checked)
            rec._rest_phase = "fighting"
            rec._rest_goto_request = None
            rec._rest_goto_result = None
            if checked:
                rec._rest_phase_start = time.time() * 1000
                rec._rest_fight_elapsed = 0
                rec._rest_goto_sent_at = 0
            rec._rest_save_cfg()
        except Exception:
            pass

    rest_chk.toggled.connect(_on_rest_toggle)

    def _save_rest_min(edit, attr):
        try:
            v = edit.text().strip() or "0"
            setattr(rec, attr, v)
            rec._rest_save_cfg()
        except Exception:
            pass

    fight_min_e.editingFinished.connect(lambda: _save_rest_min(fight_min_e, "_rest_fight_minutes"))
    rest_min_e.editingFinished.connect(lambda: _save_rest_min(rest_min_e, "_rest_rest_minutes"))

    r4 = H(spacing=8)
    r4.addWidget(label("每打怪", "label"))
    r4.addWidget(fight_min_e)
    r4.addWidget(label("分钟", "unitTxt"))
    r4.addWidget(label("去休息", "label"))
    r4.addWidget(rest_min_e)
    r4.addWidget(label("分钟", "unitTxt"))
    r4.addWidget(label("再继续打怪", "label"))
    r4.addStretch(1)
    c3v.addLayout(r4)
    r5 = H(spacing=10)
    r5.addWidget(button("录打怪平台",
                        lambda: _rest_platform_dialog(page.window(), rec, "fight"),
                        ctx, style="accentTxt"), 1)
    r5.addWidget(button("录休息平台",
                        lambda: _rest_platform_dialog(page.window(), rec, "rest"),
                        ctx, style="accentTxt"), 1)
    c3v.addLayout(r5)
    root.addWidget(c3)

    root.addStretch(1)
    page.setLayout(root)

    # ===== 后端就绪后回填：rec 是 RecSlot 占位时每 1s 试一次，attach 后立即回填 =====
    def _tick_fill():
        if binder.fill():
            _fill_rest()
            timer.stop()

    timer = QTimer(page)
    timer.setInterval(1000)
    timer.timeout.connect(_tick_fill)
    timer.start()
    _tick_fill()  # 后端已就绪时首帧直接回填

    return page
