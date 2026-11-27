# -*- coding: utf-8 -*-
"""
DeskTools PyQt6 UI 公共层 —— 严格照 ui-design/index.html 的 Win10 Fluent 浅色稿还原

设计令牌（取自设计稿 :root）:
  窗口灰 #f0f0f0 / 白卡片 #ffffff / 描边 #d0d0d0 / 按钮边 #adadad / 输入边 #b0b0b0
  文字 #1f1f1f / #555555 / #8a8a8a
  强调蓝 #0078d4 / 成功绿 #107c10 / 危险红 #e81123

提供:
- QSS          浅色主题全局样式
- icon()       用内联 SVG 渲染图标（和设计稿图标同源）
- card()       白卡片 + 蓝色分节条 + 标题 + hint
- hintbar()    蓝色提示条
- inp/combo/button/label/section  照稿控件
- H/V/G        布局快捷函数
- BotWorker / PageCtx / tick_minimap  线程与小地图刷新
"""
import os
import tempfile
import threading
import time

from PyQt6.QtWidgets import (
    QFrame, QLabel, QPushButton, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLineEdit, QComboBox, QCheckBox, QSizePolicy, QToolButton, QMenu,
    QCompleter,
)
from PyQt6.QtCore import QThread, pyqtSignal, Qt, QByteArray, QSize, QRectF, QPoint, QObject
from PyQt6.QtGui import QImage, QPixmap, QPainter, QIcon, QColor, QPen, QAction

# [2026-10-26] 小地图人物光点标注的公共实现(检测黄色部分→蓝色空心圆包住→取圆心)。
#   独立模块, 只依赖 numpy/cv2 —— 老面板(dt_main)和新UI预览(本文件)共用同一份画法。
from map_hub_marker import find_yellow_hub_center, draw_yellow_hub_marker

try:
    from PyQt6.QtSvg import QSvgRenderer
    _HAS_SVG = True
except Exception:
    _HAS_SVG = False


# --------------------------------------------------------------------------
# SVG 图标（路径取自设计稿，同源）
# --------------------------------------------------------------------------
_ICON_PATHS = {
    # 页签
    "home": '<path d="M4 11l8-7 8 7M6 10v10h12V10"/>',
    "feature": '<circle cx="12" cy="8" r="3.5"/><path d="M5 20c0-3.6 3.1-6 7-6s7 2.4 7 6"/>',
    "fight": '<path d="M14.5 3.5l6 6M4 20l1-4 9-9 3 3-9 9-4 1zM13 8l3 3"/>',
    "potion": '<rect x="3.5" y="9" width="17" height="10" rx="5" transform="rotate(45 12 14)"/><path d="M8.5 8.5l7 7"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4v-4z"/>',
    "lie": '<path d="M12 3l8 3v6c0 4.5-3.2 7.6-8 9-4.8-1.4-8-4.5-8-9V6z"/>',
    # 卡片标题
    "map": '<circle cx="12" cy="12" r="9"/><path d="M12 8v.5M12 12v4"/>',
    "window": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 9h18"/>',
    "route": '<path d="M5 19V8l5-4 5 4v11M15 19v-7l4 3v4z"/>',
    "ladder": '<path d="M8 3v18M16 3v18M8 8h8M8 16h8"/>',
    "action": '<circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2.4"/>',
    "shield": '<path d="M12 3l8 3v6c0 4.5-3.2 7.6-8 9-4.8-1.4-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
    "monster": '<path d="M4 8l3-3 4 2 3-2 3 3 3-2v10H4z"/><path d="M9 12h.1M15 12h.1"/>',
    "wave": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "ban": '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
    "buff": '<path d="M12 3l2.5 5 5.5.8-4 4 1 5.5L12 16l-5 2.3 1-5.5-4-4 5.5-.8z"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "up": '<path d="M12 3v18M7 8l5-5 5 5"/>',
    "chat2": '<path d="M4 6h16v12H8l-4 3z"/><path d="M8 10h8M8 14h5"/>',
    "plug": '<rect x="4" y="6" width="16" height="12" rx="2"/><path d="M8 12h8M8 9h8M8 15h5"/>',
    "alert": '<circle cx="12" cy="12" r="9"/><path d="M12 10.5V16M12 7.5v.5"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.3-5.6M20 4v4h-4"/>',
    "search": '<circle cx="11" cy="11" r="6"/><path d="M15.5 15.5L20 20"/>',
    "save": '<path d="M5 4h11l3 3v13H5z"/>',
    "play": '<path d="M7 5l12 7-12 7z"/>',
    "stopbox": '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
    "layer": '<path d="M4 4h16v5H4zM4 11h16v5H4zM4 18h10v3H4z"/>',
    "grid": '<path d="M4 6h16M4 12h16M4 18h16"/>',
}


def icon(name, color="#444444", size=17):
    """把内联 SVG 渲染成 QIcon（同设计稿图标）。失败返回空图标。"""
    if not _HAS_SVG:
        return QIcon()
    inner = _ICON_PATHS.get(name, "")
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           'stroke="%s" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">%s</svg>'
           % (color, inner))
    try:
        r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r.render(p)
        p.end()
        return QIcon(pm)
    except Exception:
        return QIcon()


# --------------------------------------------------------------------------
# 生成复选框对勾 PNG（QSS 里用 url 引用）
# --------------------------------------------------------------------------
def _ensure_check_png():
    """生成复选框对勾 PNG（用 QImage，无需 QApplication，可在模块导入期安全调用）"""
    path = os.path.join(tempfile.gettempdir(), "_dt_ui_check.png")
    try:
        if not os.path.exists(path):
            img = QImage(17, 17, QImage.Format.Format_ARGB32)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor("#ffffff"))
            pen.setWidth(2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawPolyline([QPoint(4, 9), QPoint(7, 12), QPoint(13, 5)])  # 对勾
            p.end()
            img.save(path, "PNG")
        return path.replace("\\", "/")
    except Exception:
        return ""


_CHECK_PNG = _ensure_check_png()


# --------------------------------------------------------------------------
# Win10 浅色主题
# --------------------------------------------------------------------------
QSS = """
* { font-family:"Segoe UI","Microsoft YaHei UI","Microsoft YaHei",sans-serif; }
QWidget { background:#f0f0f0; color:#1f1f1f; font-size:13px; }
QMainWindow { background:#f0f0f0; }
QScrollArea { border:none; background:#f0f0f0; }
QScrollArea > QWidget > QWidget { background:#f0f0f0; }
QScrollBar:vertical { background:#f0f0f0; width:10px; margin:0; }
QScrollBar::handle:vertical { background:#c2c2c2; border-radius:5px; min-height:24px; }
QScrollBar::handle:vertical:hover { background:#a6a6a6; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }

/* 卡片 */
QFrame#card { background:#ffffff; border:1px solid #d0d0d0; border-radius:5px; }
QFrame#card { background:#ffffff; border:1px solid #d0d0d0; border-radius:5px; }
QFrame#hintbar { background:#e5f1fb; border:1px solid #b9d9f2; border-radius:3px; }
QFrame#featlist { background:#fafafa; border:1px solid #e6e6e6; border-radius:4px; }
QFrame#featrow { background:transparent; border:none; border-bottom:1px solid #ececec; }
QFrame#logbox { background:#fcfcfc; border:1px solid #d0d0d0; border-radius:3px; }
QFrame#subbox { background:#fafafa; border:1px solid #e6e6e6; border-radius:4px; }
QFrame#mmpreview { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #1c2b1c, stop:1 #0d1a0d);
    border:1px solid #3a3a3a; border-radius:4px; }
QFrame#bottombar { background:#ffffff; border-top:1px solid #d0d0d0; }

/* 文本 */
QLabel { background:transparent; }
QLabel#cardTitle { font-size:14.5px; font-weight:600; color:#1f1f1f; }
QLabel#cardHint  { font-size:10.5px; color:#8a8a8a; }
QLabel#sec       { font-size:12px; font-weight:700; color:#0078d4; }
QLabel#hintTxt   { font-size:11px; color:#8a8a8a; }
QLabel#warnTxt   { font-size:11px; color:#c0392b; }
QLabel#unitTxt   { font-size:12px; color:#8a8a8a; }
QLabel#label     { font-size:14px; color:#1f1f1f; }
QLabel#hintbarTxt{ font-size:11px; color:#11588a; }
QLabel#greenTxt  { font-size:12.5px; color:#107c10; }
QLabel#redTxt    { font-size:12.5px; color:#e81123; }

/* 按钮 */
QPushButton { background:#ffffff; border:1px solid #adadad; border-radius:3px;
    min-height:38px; padding:0 14px; font-size:13.5px; font-weight:500; color:#1f1f1f; }
QPushButton:hover { background:#e5f1fb; border-color:#0078d4; }
QPushButton:pressed { background:#cce4f7; }
QPushButton:disabled { color:#b0b0b0; }
QPushButton#primary { background:#0078d4; border-color:#0078d4; color:#ffffff; font-weight:600; }
QPushButton#primary:hover { background:#1988e0; border-color:#1988e0; }
QPushButton#run { background:#107c10; border-color:#107c10; color:#ffffff; font-weight:600; font-size:14px; }
QPushButton#run:hover { background:#1b9c1b; border-color:#1b9c1b; }
QPushButton#stop { background:#333333; border-color:#333333; color:#ffffff; font-weight:600; font-size:14px; }
QPushButton#stop:hover { background:#555555; border-color:#555555; }
QPushButton#danger { color:#e81123; }
QPushButton#accentTxt { color:#0078d4; }
QPushButton#greenTxt { color:#107c10; }
QPushButton#blueTxt2 { color:#1975c2; }
QPushButton#pinkTxt { color:#ffb3b3; }
QPushButton#blackTxt { color:#000000; }
QPushButton#sm { min-height:28px; padding:0 12px; font-size:12.5px; }
/* ★[2026-10-27 从根上修"按钮高度和对齐"] 全局 QPushButton 的 min-height:38px 对紧凑小按钮
   是灾难(setFixedHeight 会被 QSS min-height 盖过→实际38高,和20px的标签对不齐,用户截图实锤)。
   正统出口=组件层提供 #mini 档:20px 高小按钮,和紧凑标签同高同中心,各页直接 style="mini" 用。 */
/* ★[2026-10-27 用户定] mini档高度 20→27(加高1/3),文字仍居中;药品页截图录入用 */
QPushButton#mini { min-height:27px; max-height:27px; padding:0 10px; font-size:12.5px; }
/* ★[2026-10-27 用户定] 精确校准等中号按钮:高度压到2/3(27px)+青色底白字 */
QPushButton#cyanBtn { min-height:27px; max-height:27px; padding:0 12px; font-size:12.5px;
    background:#00BCD4; border:1px solid #0097A7; color:#ffffff; font-weight:600; }
QPushButton#cyanBtn:hover { background:#26C6DA; border-color:#0097A7; }
QPushButton#cyanBtn:pressed { background:#00A5BB; }

/* 输入框 / 下拉 */
QLineEdit, QComboBox { background:#ffffff; border:1px solid #b0b0b0; border-radius:3px;
    min-height:38px; padding:0 12px; font-size:14px; color:#1f1f1f; }
QComboBox { font-size:12.5px; }
QLineEdit[num="true"] { font-size:18px; font-weight:600; padding:0 6px; }
QComboBox { font-size:12.5px; padding:0 9px; }
QLineEdit:hover, QComboBox:hover { border-color:#7a7a7a; }
QLineEdit:focus, QComboBox:focus { border-color:#0078d4; }
QComboBox::drop-down { border:none; width:20px; }
QComboBox QAbstractItemView { background:#ffffff; border:1px solid #adadad; selection-background-color:#e5f1fb;
    selection-color:#1f1f1f; }

/* 复选框 */
QCheckBox { background:transparent; color:#1f1f1f; font-size:12.5px; spacing:7px; }
QCheckBox::indicator { width:17px; height:17px; border:1px solid #7a7a7a; border-radius:2px; background:#ffffff; }
QCheckBox::indicator:checked { background:#0078d4; border-color:#0078d4;
    image:url("%s"); }

/* 页签按钮（图标在上，文字在下） */
QToolButton#tab { background:transparent; border:1px solid transparent; border-bottom:none;
    border-top-left-radius:3px; border-top-right-radius:3px; color:#555555; font-size:12.5px; padding:8px 2px 9px; }
QToolButton#tab:hover { background:rgba(0,0,0,0.05); color:#1f1f1f; }
QToolButton#tab:checked { background:#ffffff; color:#1f1f1f; font-weight:600;
    border:1px solid #d0d0d0; border-bottom:none; border-top:2px solid #0078d4; }

/* 设计稿 38px 白底标题栏（图标 + 标题 + 最小化/最大化/关闭） */
QWidget#titlebar { background:#ffffff; border-bottom:1px solid #e6e6e6; }
QLabel#titleTxt { font-size:12.5px; font-weight:600; color:#1f1f1f; }
QToolButton#wbMin, QToolButton#wbMax, QToolButton#wbClose {
    background:transparent; border:none; width:46px; height:38px; }
QToolButton#wbMin:hover, QToolButton#wbMax:hover { background:#e8e8e8; }
QToolButton#wbClose:hover { background:#e81123; }
""" % (_CHECK_PNG or "")


# --------------------------------------------------------------------------
# 布局快捷函数
# --------------------------------------------------------------------------
def H(spacing=8, margins=(0, 0, 0, 0)):
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    return lay


def V(spacing=8, margins=(0, 0, 0, 0)):
    lay = QVBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    return lay


def G(cols=2, hspacing=8, vspacing=8):
    lay = QGridLayout()
    lay.setHorizontalSpacing(hspacing)
    lay.setVerticalSpacing(vspacing)
    return lay


# --------------------------------------------------------------------------
# 控件快捷函数
# --------------------------------------------------------------------------
def label(text, kind="label"):
    lb = QLabel(text)
    lb.setObjectName(kind)
    return lb


def section(text):
    return label(text, "sec")


def hint_text(text):
    lb = QLabel(text)
    lb.setObjectName("hintTxt")
    lb.setWordWrap(True)
    return lb


def warn_text(text):
    lb = QLabel(text)
    lb.setObjectName("warnTxt")
    lb.setWordWrap(True)
    return lb


def card(title=None, hint=None, icon_name=None, mid=None):
    """白卡片 + 蓝色分节条 + 图标 + 标题 + 中间副标(mid) + 右侧 hint。
    返回 (QFrame, QVBoxLayout)。"""
    f = QFrame()
    f.setObjectName("card")
    f._hint_lb = None        # 暴露给页面: 需要动态改 hint 时(如"当前方案"随模式变)用它
    f._title_row = None      # 暴露给页面: 需要在标题后面插自定义控件时用(如左上角状态字)
    v = QVBoxLayout(f)
    # 设计稿 card padding: 9px 12px 10px
    v.setContentsMargins(12, 9, 12, 10)
    v.setSpacing(8)
    if title:
        # 标题栏容器（蓝色分节条贴在左边框上，用负边距）
        h = H(spacing=9, margins=(-6, 0, 0, 0))
        f._title_row = h
        bar = QFrame()
        bar.setFixedSize(3, 15)
        bar.setStyleSheet("background:#0078d4;border:none;border-radius:2px;")
        h.addWidget(bar)
        if icon_name:
            ic = QLabel()
            ic.setFixedSize(16, 16)
            ic.setPixmap(icon(icon_name, "#0078d4", 16).pixmap(16, 16))
            h.addWidget(ic)
        h.addWidget(label(title, "cardTitle"))
        if mid:
            lb = QLabel(mid)
            lb.setStyleSheet("font-size:12px;color:#555555;")
            h.addWidget(lb)
        h.addStretch(1)
        if hint:
            _hlb = label(hint, "cardHint")
            h.addWidget(_hlb)
            f._hint_lb = _hlb
        v.addLayout(h)
        # 设计稿 card-h: padding-bottom:11px; border-bottom:1px solid #ececec; margin-bottom:8px
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background:#ececec;border:none;margin:0 -12px;")
        v.addWidget(line)
    return f, v


def hintbar(text):
    """蓝色提示条（设计稿 .hintbar）"""
    f = QFrame()
    f.setObjectName("hintbar")
    h = H(spacing=7, margins=(10, 7, 10, 7))
    ic = QLabel()
    ic.setFixedSize(15, 15)
    ic.setPixmap(icon("alert", "#0078d4", 15).pixmap(15, 15))
    h.addWidget(ic)
    h.addWidget(label(text, "hintbarTxt"), 1)
    f.setLayout(h)
    return f


def inp(text="", width=None, num=False, placeholder="", height=None):
    e = QLineEdit("" if text is None else str(text))
    if placeholder:
        e.setPlaceholderText(placeholder)
    if width is not None:
        e.setFixedWidth(width)
    if num:
        e.setAlignment(Qt.AlignmentFlag.AlignCenter)
        e.setProperty("num", "true")
    if height is not None:
        e.setFixedHeight(height)
    e.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return e


def combo(text="", items=None, width=None):
    c = QComboBox()
    if items:
        for it in items:
            c.addItem(str(it))
        if text:
            c.setCurrentText(str(text))
    else:
        c.addItem(str(text))
    if width is not None:
        c.setFixedWidth(width)
    c.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return c


def _ui_err(msg):
    """★[2026-11-19] UI槽异常留证:打印+落盘ui_err.log(控制台被隐藏时也能抓到真因)。"""
    try:
        print(msg)
    except Exception:
        pass
    try:
        import os as _os
        with open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "ui_err.log"), "a", encoding="utf-8") as _f:
            import time as _t
            _f.write("[%s] %s\n" % (_t.strftime("%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def combo_search(text="", quick_items=None, all_items=None, on_pick=None,
                 placeholder="搜索…", width=None, popup_h=320):
    """★[2026-11-11 用户定稿 v2] 可搜索下拉框：**点开就出列表，同时能打字搜**。

    用户原话：「他要搜才能出来，不搜不出来……先把下拉菜单给搞出来，和搜索并行出现」
    ⇒ 不能用 QComboBox+QCompleter：editable 时点击会被 completer 抢走，item 列表弹不出来。
       改成 QToolButton + 自绘弹出层，**上面搜索框、下面列表同时在场**：
         · 点开 → 列表显示 quick_items（最多 15 个快捷位），一眼就能选；
         · 打字 → 列表切到【全量】做包含匹配（前 15 之外的也能搜到，上限 200 条防卡）；
         · 单击 / 双击 / 回车 → 选中，回填按钮文字并回调 on_pick(显示名, 数据)。
    点击弹层外部自动关闭（Qt.Popup）。
    ★Qt 槽内全程 try：PyQt6 回调抛异常是 qFatal→abort（见 MEMORY 第十章）。
    """
    from PyQt6.QtWidgets import (QToolButton, QFrame, QVBoxLayout, QLineEdit,
                                 QListWidget, QListWidgetItem, QAbstractItemView)
    from PyQt6.QtCore import Qt

    def _norm(lst):
        out = []
        for it in (lst or []):
            if isinstance(it, (tuple, list)) and len(it) >= 2:
                out.append((str(it[0]), it[1]))
            else:
                out.append((str(it), str(it)))
        return out

    st = {'quick': _norm(quick_items)}
    st['every'] = _norm(all_items) if all_items else list(st['quick'])

    def _reindex():
        m = {}
        for _n, _d in st['every']:
            m.setdefault(_n, _d)
        for _n, _d in st['quick']:
            m.setdefault(_n, _d)
        st['data_of'] = m

    _reindex()

    btn = QToolButton()
    btn.setText(str(text) if text else "请选择")
    btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    btn.setStyleSheet("""
        QToolButton { background:#ffffff; border:1px solid #b0b0b0; border-radius:3px;
            min-height:38px; padding:0 26px 0 12px; font-size:14px; color:#1f1f1f;
            text-align:left; }
        QToolButton:hover { border-color:#7a7a7a; }
        QToolButton::menu-indicator { image:none; width:0px; }
    """)
    if width is not None:
        btn.setFixedWidth(width)

    pop = QFrame(btn, Qt.WindowType.Popup)
    pop.setObjectName("dtSearchPop")
    pop.setStyleSheet("""
        QFrame#dtSearchPop { background:#ffffff; border:1px solid #adadad; }
        QLineEdit { background:#ffffff; border:1px solid #b0b0b0; border-radius:3px;
            min-height:30px; padding:0 8px; font-size:13px; }
        QLineEdit:focus { border-color:#0078d4; }
        QListWidget { background:#ffffff; border:1px solid #e0e0e0; font-size:13px; outline:none; }
        QListWidget::item { padding:5px 8px; color:#1f1f1f; }
        QListWidget::item:selected { background:#e5f1fb; color:#1f1f1f; }
    """)
    lay = QVBoxLayout(pop)
    lay.setContentsMargins(6, 6, 6, 6)
    lay.setSpacing(4)
    se = QLineEdit()
    se.setPlaceholderText(placeholder)
    lw = QListWidget()
    lw.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    lw.setUniformItemSizes(True)
    lay.addWidget(se)
    lay.addWidget(lw)

    def _fill(items):
        try:
            lw.clear()
            for _n, _d in items:
                _it = QListWidgetItem(_n)
                _it.setData(Qt.ItemDataRole.UserRole, _d)
                lw.addItem(_it)
        except Exception as _eF:
            _ui_err("[combo_search] _fill异常(列表不显示真因): %r" % (_eF,))

    def _on_text(t):
        try:
            _q = str(t or "").strip().lower()
            if not _q:
                _fill(st['quick'])                      # 没输入 → 回到快捷 15 个
                return
            _hits = [(_n, _d) for _n, _d in st['every'] if _q in _n.lower()]
            _fill(_hits[:200])                          # 搜索 → 全量匹配(上限200防卡)
        except Exception:
            pass

    def _choose():
        try:
            _it = lw.currentItem()
            if _it is None:
                return
            _n = _it.text()
            _d = _it.data(Qt.ItemDataRole.UserRole)
            btn.setText(_n)
            pop.hide()
            if on_pick:
                on_pick(_n, _d)
        except Exception:
            pass

    def _on_return():
        try:
            if lw.count() == 0:
                return
            if lw.currentRow() < 0:
                lw.setCurrentRow(0)                     # 回车 = 选当前/第一项
            _choose()
        except Exception:
            pass

    def _open():
        try:
            se.setText("")
            _fill(st['quick'])
            for _i in range(lw.count()):
                if lw.item(_i).text() == btn.text():
                    lw.setCurrentRow(_i)
                    break
            _w = max(int(btn.width()), 340)
            pop.resize(_w, int(popup_h))
            pop.move(btn.mapToGlobal(btn.rect().bottomLeft()))
            pop.show()
            se.setFocus()
        except Exception as _eO:
            _ui_err("[combo_search] _open异常(下拉没反应真因): %r" % (_eO,))

    def _set_items(q, a):
        """外部重建菜单用（选完文件夹/就绪补建）：换数据但保持控件不重建。"""
        try:
            st['quick'] = _norm(q)
            st['every'] = _norm(a) if a else list(st['quick'])
            _reindex()
            if pop.isVisible():
                _fill(st['quick'])
        except Exception as _eS:
            _ui_err("[combo_search] _set_items异常(列表不刷新真因): %r" % (_eS,))

    btn.clicked.connect(_open)
    se.textChanged.connect(_on_text)
    se.returnPressed.connect(_on_return)
    lw.itemClicked.connect(lambda _it: _choose())
    try:
        btn._set_items = _set_items
    except Exception:
        pass
    return btn


def combo_menu(text="", items=None, width=None, on_select=None):
    """Win10 风格下拉菜单（和设计稿 .combo 一致：左边文字 + 右边箭头，点击弹出选项）。
    text=当前显示文字, items=选项列表, on_select=选中回调(text)。"""
    btn = QToolButton()
    btn.setText(str(text) if text else "请选择")
    btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    btn.setStyleSheet("""
        QToolButton { background:#ffffff; border:1px solid #b0b0b0; border-radius:3px;
            min-height:38px; padding:0 12px; font-size:14px; color:#1f1f1f; }
        QToolButton:hover { border-color:#7a7a7a; }
        QToolButton::menu-indicator { image:none; subcontrol-position:right center; subcontrol-origin:padding; width:20px; }
        QToolButton::menu-arrow { image:none; border-left:5px solid transparent; border-right:5px solid transparent; border-top:6px solid #666; width:0; height:0; }
        QMenu { background:#ffffff; border:1px solid #adadad; border-radius:3px; padding:4px; }
        QMenu::item { padding:6px 24px; border-radius:2px; font-size:13px; color:#1f1f1f; }
        QMenu::item:selected { background:#e5f1fb; color:#1f1f1f; }
    """)
    if items:
        menu = QMenu(btn)
        for it in items:
            act = QAction(str(it), btn)
            def _mk(t=it):
                def _h():
                    btn.setText(str(t))
                    if on_select:
                        on_select(t)
                return _h
            act.triggered.connect(_mk())
            menu.addAction(act)
        btn.setMenu(menu)
    else:
        # items为空时也要弹出来一个空菜单（加占位项）
        menu = QMenu(btn)
        empty_act = QAction("暂无选项", btn)
        empty_act.setEnabled(False)
        menu.addAction(empty_act)
        btn.setMenu(menu)
    if width is not None:
        btn.setFixedWidth(width)
    return btn


def panel_min_then(rec, attr, val):
    """★[2026-10-27 修"校准/框选点不进"] 抓屏类操作(精确校准/HP取样/MP取样/血条蓝条长度)
    前先把主面板【最小化移开】——面板挡住游戏时抓屏闸判"非游戏画面",校准重锁必失败
    (debug.log实锤:重锁3.0s后_screen_locked仍False)。然后置请求标志,由后端主循环执行。
    恢复:校准退出/失败时后端置 _panel_restore_req → MainWindow._tick_hint 里 showNormal。"""
    try:
        from PyQt6.QtWidgets import QApplication
        _w = QApplication.activeWindow()
        if _w is not None:
            _w.showMinimized()
    except Exception:
        pass
    try:
        setattr(rec, attr, val)
    except Exception:
        pass


def button(text, fn=None, ctx=None, style="", icon_name=None, width=None, height=None, checkable=False):
    """标准按钮。fn 为 None 时不连后端（纯 UI 占位）。style: ''/primary/run/stop/danger/accentTxt/sm
    checkable: 有持续状态的按钮，激活时显示淡绿色，再点一次关闭后恢复正常。
    """
    b = QPushButton(text)
    if style:
        b.setObjectName(style)
    if icon_name:
        b.setIcon(icon(icon_name, "#444444", 15))
        b.setIconSize(QSize(15, 15))
    if width is not None:
        b.setFixedWidth(width)
    if height is not None:
        b.setFixedHeight(height)
    if checkable:
        b.setCheckable(True)
        # 激活时淡绿色，常态恢复正常
        b.setStyleSheet("""
            QPushButton { background-color: #f0f0f0; }
            QPushButton:checked { background-color: #c8e6c9; }
        """)
    if fn is not None and ctx is not None:
        b.clicked.connect(lambda _=False: ctx.run_backend(fn, text))
    else:
        # fn=None时点击弹提示框，让用户知道按钮是有反应的
        from PyQt6.QtWidgets import QMessageBox
        b.clicked.connect(lambda _=False: QMessageBox.information(b, "提示", f"「{text}」功能对接中..."))
    return b


def check(text, checked=False):
    c = QCheckBox(text)
    c.setChecked(bool(checked))
    return c


def logbox(lines, height=88):
    """灰底日志框（设计稿 .logbox），lines = [(时间, 颜色, 内容), ...]"""
    f = QFrame()
    f.setObjectName("logbox")
    f.setFixedHeight(height)
    v = V(spacing=1, margins=(10, 6, 10, 6))
    for t, color, msg in lines:
        lb = QLabel('<span style="color:#8a8a8a">[%s]</span> <span style="color:%s">%s</span>' % (t, color, msg))
        lb.setTextFormat(Qt.TextFormat.RichText)
        lb.setStyleSheet("font-size:11.5px;")
        v.addWidget(lb)
    v.addStretch(1)
    f.setLayout(v)
    return f


# --------------------------------------------------------------------------
# T1 后台任务
# --------------------------------------------------------------------------
class BotWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            self.finished.emit(self._fn())
        except Exception as e:
            self.error.emit(repr(e))


class PageCtx:
    def __init__(self, run_backend):
        self.run_backend = run_backend


# --------------------------------------------------------------------------
# T2 小地图刷新
# --------------------------------------------------------------------------
_frame_lock = threading.Lock()

_mm_diag_t = [0.0]


def _mm_diag(why, rec, extra=""):
    """[2026-11-12 用户「小地图突然不同步、F4也不出来了」·诊断] 取不到帧时落一行原因:
    合成帧 `_map_display_ui` 龄 与 原帧 `_raw_frame` 龄 各多少秒 —— 用来分清
    A: `draw()` 没跑(合成龄大) 还是 B: 检测线程没抓屏(原帧龄大)。1秒节流, 不刷屏, 只写 debug.log。"""
    _now = time.time()
    # ★★[2026-11-12 用户「不要重复报了」] 节流 1 秒 → 60 秒:
    #   小地图真断的时候(用户上次实测断了45分钟)同一句话会写成 2698 条, 全是重复;
    #   失败原因一分钟看一条就够定位, 恢复后不再提。信息不丢, 只是不重复。
    if _now - _mm_diag_t[0] < 60.0:
        return
    _mm_diag_t[0] = _now
    try:
        _mdt = float(getattr(rec, "_map_display_ui_t", 0) or 0)
        _rft = float(getattr(rec, "_raw_frame_t", 0) or 0)
        # ★★[2026-11-12 用户「把不要的直接清掉」] 原帧自己三十秒没更新 = 检测线程根本没在跑
        #   (没点运行/已经停止), 这时候小地图当然不出图, 【不是小地图故障】。
        #   实测: 停止后 40 分钟这条写了 1900 条, 全是假报警(合成龄=原帧龄=403秒, 两边一样)。
        #   真故障的样子是"原帧还新鲜、只是合成帧没更新", 那种才报。
        if (not _rft) or (_now - _rft) > 30.0:
            return
        _ma = ("%.1fs" % (_now - _mdt)) if _mdt else "无"
        _ra = ("%.1fs" % (_now - _rft)) if _rft else "无"
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug.log"),
                  "a", encoding="utf-8") as _f:
            _f.write("[%s] [小地图] 取不到帧(%s): 合成龄=%s 原帧龄=%s %s\n" % (
                time.strftime("%H:%M:%S"), why, _ma, _ra, extra))
    except Exception:
        pass


def _ui_map_frame(rec):
    """UI 专用取图：**只读缓存帧，绝不触发 mss 抓屏**。

    ★★[2026-10-26 根因修复] 为什么不能直接调 rec._capture_map()：
      `_capture_map()` 在复用帧超龄（>0.8s）时会去 `self._capture_window()` → `self.sct.grab()` 全屏抓屏；
      而 `self.sct` 是**抓屏线程共用的 mss 实例**，本函数是在 **Qt(GUI) 线程**里每 100ms 调一次 ——
      跨线程抢 GDI → 截图变脏/失败。实测后果（21:42~21:57 一整轮）：
        · 日志 `[MP界面] 底部横带匹配度 0.46~0.537 < 0.85` → 判定"非游戏画面"
        · 抓屏闸反复"小窗校验未命中→关闸→全屏找回"，rect 被改来改去
        · **F4/校准全部失效**：`_f4_calibrate` 里 `self.sct.grab(wr)` 失败 → 只写内存
          `_add_log("校准截图失败")` → debug.log 一片空白，用户看到的就是"按了没反应"
      （同一类病已在 21:27 用 `access violation` 直接闪退过一次，那次是 _tri_capture。）
    现在 UI 侧只从检测线程的 `_raw_frame` 里裁剪（`_capture_map` 的缓存分支，纯 numpy 切片），
    超龄就返回 None → 本帧不刷新（保留上一张），**永不碰 sct**。

    ★★[2026-10-28 对接"台子编号/绿线显示"] 优先返回后端 draw() 合成好的小地图
      （`rec._map_display_ui`，含平台绿线+台子编号+梯子线叠加层）——用户实锤"后端代码上有
      这个编号，前端没有对接上没有显示出来"。合成帧超 1.5 秒（停机位/校准态/老面板隐藏不画）
      就回退到原裁剪模式，行为与旧版完全一致。
    """
    _mdi = getattr(rec, "_map_display_ui", None)
    if _mdi is not None and hasattr(_mdi, "size") and _mdi.size:
        _mdt = float(getattr(rec, "_map_display_ui_t", 0) or 0)
        if _mdt and (time.time() - _mdt) <= 1.5:
            return _mdi
    _mm_diag("合成帧不可用(走回退)", rec)
    _rf = getattr(rec, "_raw_frame", None)
    _rft = getattr(rec, "_raw_frame_t", 0) or 0
    if _rf is None:
        _mm_diag("原帧None", rec)
        return None
    try:
        if (time.time() - float(_rft)) > 1.5:      # 比后端 0.8s 宽一点：空闲检测周期 700ms 容易踩线
            _mm_diag("原帧超龄", rec)
            return None
    except Exception:
        _mm_diag("原帧龄异常", rec)
        return None
    r = getattr(rec, "map_area_rect", None)
    if not r or int(r.get("width", 0) or 0) <= 0 or int(r.get("height", 0) or 0) <= 0:
        return None
    try:
        _h, _w = _rf.shape[:2]
        _x0, _y0 = int(r["left"]), int(r["top"])
        _x1 = min(_x0 + int(r["width"]), _w)
        _y1 = min(_y0 + int(r["height"]), _h)
        if _x1 <= _x0 or _y1 <= _y0:
            return None
        return _rf[_y0:_y1, _x0:_x1].copy()         # 纯内存切片，不抓屏
    except Exception:
        return None


def tick_minimap(label_widget, rec):
    """小地图实时预览 + 人物光点标记（**照抄老面板的画法**）。

    [2026-10-26 用户定稿]"把光点弄出来先，用以前的代码对接"。
    直接复用老面板 dt_main.py 第 15205~15212 行那一段（`_draw_ui` 里）：
        _dcx = int(player_pos[0] * scale_x) ; _dcy = int(player_pos[1] * scale_y)
        cv2.line(横 6px) + cv2.line(竖 6px) + cv2.circle(半径2 实心) ，颜色 BGR(0,0,255) 红
    老代码的注释原话:
        "在find_player_dot算出的光点正中心叠红色十字+实心点。红十字正好压住游戏自带黄光点
         =中心定准;压住录制线最新端=线从中心出,一眼验证100%重合。"
    所以这里**不是新加的装饰**，就是把老面板那一套原样搬过来 —— 红十字压在游戏黄点上，
    是刻意设计（用来目视校验光点中心准不准），不是"两个点"。

    数据源也用老面板同一个字段 `_player_map_pos`（小地图块原始像素坐标，和取到的图同一坐标空间）；
    丢点时后端置 None（用户 2026-09-22 定"绝不钉旧值"）→ 这里自然不画。
    缩放不用 Qt 的 scaled（拿不到精确比例，坐标换算会偏），改 cv2.resize 自己算 dw/dh，
    插值用 INTER_NEAREST 与老面板一致。

    ★取图必须走 `_ui_map_frame()`（只读缓存、不抓屏）—— 不能在 Qt 线程调 `_capture_map()`，
      原因见该函数注释（跨线程抢 self.sct 会把画面和 F4 校准一起搞坏）。
    """
    try:
        f = _ui_map_frame(rec)
    except Exception:
        return
    if f is None:
        return
    try:
        import numpy as np
        import cv2
        arr = np.ascontiguousarray(f)
        h, w = arr.shape[:2]
        if w <= 2 or h <= 2:
            return
        tw = max(1, int(label_widget.width()))
        th = max(1, int(label_widget.height()))
        s = min(tw / float(w), th / float(h))          # 等比缩放比(等同 KeepAspectRatio)
        dw = max(1, int(round(w * s)))
        dh = max(1, int(round(h * s)))
        disp = cv2.resize(arr, (dw, dh), interpolation=cv2.INTER_NEAREST)

        # ★★[2026-10-28 15:35 用户定稿「本来就是有完整的源码,又写了一套垃圾加上去」]
        #   本帧若来自后端 draw() 合成图(_map_display_ui),里面【已画好全部叠加层】:
        #   光点红十字/录制红线/梯子橙线/平台绿线/台子编号/打怪区边界线/Y界高亮 ——
        #   Qt 侧再画一遍 = 第二套准星(带偏移)+重复线条。合成模式下【全部跳过】,只缩放显示。
        #   仅在回退到原始裁剪帧(后端停机/校准态,合成图过期)时才走下面的 Qt 绘制兜底。
        _is_composite = (f is getattr(rec, "_map_display_ui", None))
        if not _is_composite:
            _qt_overlay_draw(label_widget, disp, rec, dw, dh, w, h)

        disp = np.ascontiguousarray(disp)
        img = QImage(disp.data, dw, dh, disp.strides[0], QImage.Format.Format_BGR888)
        label_widget.setPixmap(QPixmap.fromImage(img.copy()))   # copy:脱离 disp 缓冲区
    except Exception:
        pass


def _qt_overlay_draw(label_widget, disp, rec, dw, dh, w, h):
    """[2026-10-28 从 tick_minimap 拆出] 仅回退裁剪帧时走的 Qt 侧叠加绘制(兜底)。
    合成模式下后端已画全部层,本函数不被调用 —— 原样保留代码,行为不变。"""
    try:
        import numpy as np
        import cv2

        # ── 人物光点：检测黄色部分 → 蓝色空心圆包住 → 取圆心画红十字 ──
        # ★[2026-10-26 用户定稿] 用户原话:
        #   "检测黄色的 部分，弄个空心圆 蓝色框 ，把黄色部分包住，然后取他的中心"
        # 旧画法(源坐标×缩放比 + int() 截断) 会让十字系统性偏到黄点左上方(用户截图实测偏1px):
        #   源块 202x111 → 显示图 273x150 用 INTER_NEAREST, 源 1px 摊成显示 1~2px,
        #   源黄心 6px 在显示图里变 8~9px, 显示图上的"真实中心" ≠ round(源中心×缩放比)。
        # 现在直接在【已缩放的 disp】上检测黄色部分, 量到什么就是什么, 零误差。
        # 与老面板(dt_main.draw)共用 map_hub_marker 里同一份实现, 两边画法完全一致。
        _hub = find_yellow_hub_center(disp)
        if _hub is not None:
            draw_yellow_hub_marker(disp, _hub[0], _hub[1], _hub[2])
        else:
            # 兜底: 显示图上没找到黄色(游戏画面没小地图/被遮) → 沿用旧的源坐标换算, 至少有个位置指示
            _pp = getattr(rec, "_player_map_pos", None)
            if _pp is not None:
                try:
                    _sx = dw / float(w)
                    _sy = dh / float(h)
                    _dcx = int(float(_pp[0]) * _sx)
                    _dcy = int(float(_pp[1]) * _sy)
                    if 0 <= _dcx < dw and 0 <= _dcy < dh:
                        cv2.line(disp, (_dcx - 6, _dcy), (_dcx + 6, _dcy), (0, 0, 255), 1)  # 红十字横
                        cv2.line(disp, (_dcx, _dcy - 6), (_dcx, _dcy + 6), (0, 0, 255), 1)  # 红十字竖
                        cv2.circle(disp, (_dcx, _dcy), 2, (0, 0, 255), -1)                 # 中心红实心点
                except Exception:
                    pass

        # ── 录制中的平台/梯子「红线」──
        # ★[2026-10-27 对接] 老面板把红线画在 cv2 画布的 display 上(dt_main 15227~15232):
        #     if self.recording_platform and len(self.platform_points) > 1:
        #         cv2.polylines(display, [...], False, COLOR_RECORDING, 1)   # 红 (0,0,255)
        #   新 UI 预览取的是【原始帧 _raw_frame】, 不经过老画布 → 红线根本没画到预览上,
        #   用户看到的就是"按了录制, 小地图上一根线都没有, 不知道录没录上" = "录不了"。
        #   这里按老面板同一条件、同一颜色补画到预览图上(点从块坐标 × 缩放比 → disp 坐标)。
        try:
            _sx2 = dw / float(w)
            _sy2 = dh / float(h)
            _rec_plat = bool(getattr(rec, "recording_platform", False))
            _rec_ladd = bool(getattr(rec, "recording_ladder", False))
            if _rec_plat:
                _pts = getattr(rec, "platform_points", None) or []
                # 平台点是三元组(mapX,mapY,winX) → 只取前两维(老面板同款修复, 否则画成乱三角形)
                if len(_pts) > 1:
                    _a = np.array([[float(_p[0]) * _sx2, float(_p[1]) * _sy2] for _p in _pts],
                                  np.int32).reshape(-1, 1, 2)
                    cv2.polylines(disp, [_a], False, (0, 0, 255), 1)
            if _rec_ladd:
                _pts2 = getattr(rec, "ladder_points", None) or []
                if len(_pts2) > 1:
                    _b = np.array([[float(_p[0]) * _sx2, float(_p[1]) * _sy2] for _p in _pts2],
                                  np.int32).reshape(-1, 1, 2)
                    cv2.polylines(disp, [_b], False, (0, 0, 255), 1)
        except Exception:
            pass

        # ── 已保存的 梯子(橙线) / 平台(绿线) ──
        # ★[2026-10-27 对接·用户报"结束后, 画好的东西不见了"]
        #   老面板在 dt_main 15292~15310 画【已提取/已保存的】梯子与平台:
        #     梯子: cv2.line(map_display, (lx,ly1),(lx,ly2), COLOR_LADDER=(255,100,0), 2)
        #     平台: cv2.polylines(map_display, [...], False, COLOR_PLATFORM=(0,255,0), 2)
        #   新 UI 预览此前【只画了录制中的红线】, 这两类持久线一条都没画 →
        #   结束录制(recording_platform=False)后红线消失, 而持久的绿/橙线又不存在
        #   → 用户看到"东西不见了"。这里按老面板同一颜色/线宽/顺序补画。
        try:
            _sx4 = dw / float(w)
            _sy4 = dh / float(h)
            # ① 梯子橙线(先画)
            for _l in (getattr(rec, "ladders", None) or []):
                try:
                    _lx = int(float(_l["x"]) * _sx4)
                    _ly1 = int(float(_l["y_top"]) * _sy4)
                    _ly2 = int(float(_l["y_bottom"]) * _sy4)
                    _lx = max(0, min(_lx, dw - 1))      # 与老面板同款边界 clamp
                    _ly1 = max(0, min(_ly1, dh - 1))
                    _ly2 = max(0, min(_ly2, dh - 1))
                    cv2.line(disp, (_lx, _ly1), (_lx, _ly2), (255, 100, 0), 2)
                except Exception:
                    continue
            # ② 平台绿线(最后画, 始终在最上层 —— 老面板同款顺序)
            _pf_fn = getattr(rec, "_platform_points", None)
            for _p in (getattr(rec, "platforms", None) or []):
                try:
                    if callable(_pf_fn):
                        _pp2 = _pf_fn(_p) or []          # 兼容旧格式{x_min,x_max,y_base}
                    else:
                        _pp2 = _p.get("points", []) or []
                    if len(_pp2) < 2:
                        continue
                    _c = np.array([[float(_q[0]) * _sx4, float(_q[1]) * _sy4] for _q in _pp2],
                                  np.int32).reshape(-1, 1, 2)
                    cv2.polylines(disp, [_c], False, (0, 255, 0), 2)
                except Exception:
                    continue
            # ③ 跳跃标记(黑线+白描边, 长度=人物光点直径; 与平台/梯子同一张图)
            #   [2026-11-05]后台合成图(_map_display_ui)正常时已画好,这里只是回退帧兜底。
            _jm_len = 4   # [2026-11-05 用户"再缩短四分之一"]8→6→4
            for _jm in (getattr(rec, "_jump_marks", None) or []):
                try:
                    _jx = int(float(_jm["x"]) * _sx4)
                    _jy = int(float(_jm["y"]) * _sy4)
                    if _jx < 0 or _jy < 0 or _jx >= dw or _jy >= dh:
                        continue
                    _h = max(3, int(round(_jm_len * 0.5)))
                    _x0 = max(0, _jx - _h)
                    _x1 = min(dw - 1, _jx + _h)
                    # [2026-11-05 用户定]不要描边,直接一条 3px 白色线段
                    cv2.line(disp, (_x0, _jy), (_x1, _jy), (255, 255, 255), 3, cv2.LINE_AA)
                except Exception:
                    continue
        except Exception:
            pass

        # ── 打怪区边界竖线（左/右）──
        # ★[2026-10-27 用户定稿] 边界线【只在自由模式(route_mode=='随机')显示和有效】——
        #   台子模式下不显示(在台子上打怪用不到边界),自由模式才画。
        try:
            _free_mode = (getattr(rec, 'route_mode', '') == '随机')
            _bln = rec._get_bound_lines() if _free_mode else None
            if _bln is not None:
                _sx3 = dw / float(w)
                _bedit = bool(getattr(rec, "_bound_edit", False))
                # 编辑中=橙色(0,165,255)、常态=青色(255,255,0) —— cv2 BGR
                _bcol = (0, 165, 255) if _bedit else (255, 255, 0)
                _bl = 2  # 线宽
                _bxl = int(float(_bln['l']) * _sx3)
                _bxr = int(float(_bln['r']) * _sx3)
                cv2.line(disp, (_bxl, 0), (_bxl, dh), _bcol, _bl)
                cv2.line(disp, (_bxr, 0), (_bxr, dh), _bcol, _bl)
        except Exception:
            pass

        disp = np.ascontiguousarray(disp)
        img = QImage(disp.data, dw, dh, disp.strides[0], QImage.Format.Format_BGR888)
        label_widget.setPixmap(QPixmap.fromImage(img.copy()))   # copy:脱离 disp 缓冲区
    except Exception:
        pass


# --------------------------------------------------------------------------
# 方案/保存/清除 三个弹窗（新 UI 版）
# --------------------------------------------------------------------------
# [2026-10-27 对接] 老面板这三个弹窗全是 tkinter 建的:
#   _save_current_confirm → tk messagebox
#   _open_plan_window      → tk Toplevel
#   _open_clear_window     → tk Toplevel
# 新 UI 模式下 tk 面板根本不建(甚至 _tk_root 都是 None) → 点了没反应。
# 这里按老弹窗的**布局与功能 1:1** 还原成 Qt 版, 只调后端现成方法, 不重写业务逻辑。
#
# 统一原则(踩过的坑):
#   · 任何 qt 回调里都不许抛异常 —— PyQt6 槽里抛异常 = qFatal → abort,
#     crash.log 里什么都没有(见项目记忆"★★PyQt6 槽函数里绝不能抛异常")。
#     所以每个回调都套 try/except, 且 Qt 消息框一律用 QMessageBox(不走 tk)。
#   · 后端方法一律 getattr 取, 拿不到就静默跳过(后端可能还没加载完)。


def qt_msg_box(kind="yesno", title="", message="", parent=None, accent="blue"):
    """Qt 版确认/提示框 —— 新 UI 浅色卡片风(2026-10-27 重做)。

    [2026-10-27 用户定] 保存弹窗"要加长" + "把标题去掉";
    用户接着吐槽"这个保存的弹窗也太垃圾了" → 整体重做成与新 UI 一致的浅色卡片风格。

    ★为什么不用 QMessageBox:
      ① 自带系统标题栏 —— 用户明确要求【把标题去掉】
      ② 宽度固定, 文字一多就挤成竖条("现在好短")
      ③ 深灰系统样式跟新 UI(白卡/蓝主色)完全不搭 = 用户说的"太垃圾"

    样式(照设计稿令牌: 白卡 / 蓝#0078d4 / 红#e81123):
      · 白底圆角卡片 + 细边框 + 投影; 主按钮蓝(普通确认) / 红 accent='red'(删除等危险操作)
      · 无系统标题栏: 必须 setWindowFlags() 全量覆盖, setWindowFlag() 只是叠加,
        Qt 默认 WindowTitleHint 仍在 → 标题栏去不掉(实测踩过)
      · 宽度按最长行自适应(380~620), 高度按行数自适应, 屏幕居中
      · Esc=取消 / Enter=确定(键盘也能操作)

    kind: 'yesno' → 取消/确定 ; 其它 → 确定
    返回 True/False。
    """
    from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                 QPushButton, QFrame, QGraphicsDropShadowEffect)
    from PyQt6.QtGui import QColor
    from PyQt6.QtCore import Qt

    _res = {"v": False}

    dlg = QDialog(parent)
    dlg.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
    dlg.setModal(True)
    dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)   # 圆角+投影需要

    _lines = str(message).split("\n")
    _maxlen = max((len(_l) for _l in _lines), default=12)
    _w = max(380, min(620, _maxlen * 16 + 96))
    _h = 104 + len(_lines) * 26 + (28 if title else 0)
    dlg.setFixedSize(_w, _h)
    try:
        _g = dlg.screen().availableGeometry() if dlg.screen() else None
        if _g is not None:
            dlg.move(_g.center().x() - _w // 2, _g.center().y() - _h // 2)
    except Exception:
        pass

    _outer = QVBoxLayout(dlg)
    _outer.setContentsMargins(12, 12, 12, 12)      # 外圈留给投影
    _outer.setSpacing(0)

    _card = QFrame()
    _card.setObjectName("msgcard")
    _card.setStyleSheet(
        "QFrame#msgcard{background:#ffffff;border:1px solid #dcdcdc;border-radius:6px;}")
    _outer.addWidget(_card)

    try:
        _sh = QGraphicsDropShadowEffect(dlg)
        _sh.setBlurRadius(18)
        _sh.setOffset(0, 3)
        _sh.setColor(QColor(0, 0, 0, 55))
        _card.setGraphicsEffect(_sh)
    except Exception:
        pass

    _v = QVBoxLayout(_card)
    _v.setContentsMargins(22, 18, 22, 16)
    _v.setSpacing(12)

    if title:
        _t = QLabel(str(title))
        _t.setStyleSheet("color:#1f1f1f;font-size:13.5px;font-weight:bold;background:transparent;")
        _v.addWidget(_t)

    _m = QLabel(str(message))
    _m.setWordWrap(True)
    _m.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    _m.setStyleSheet("color:#3c3c3c;font-size:12.5px;background:transparent;line-height:175%;")
    _v.addWidget(_m, 1)

    _row = QHBoxLayout()
    _row.setSpacing(10)
    _row.addStretch(1)

    _PRI = "#0078d4" if accent != "red" else "#e81123"
    _PRI_HOVER = "#005a9e" if accent != "red" else "#c00f1d"

    def _mk(txt, val, primary):
        _b = QPushButton(txt)
        _b.setFixedSize(92, 32)
        _b.setCursor(Qt.CursorShape.PointingHandCursor)
        if primary:
            _b.setStyleSheet(
                "QPushButton{background:%s;color:#ffffff;border:0;border-radius:4px;"
                "font-size:12.5px;} QPushButton:hover{background:%s;}" % (_PRI, _PRI_HOVER))
        else:
            _b.setStyleSheet(
                "QPushButton{background:#ffffff;color:#3c3c3c;border:1px solid #c9c9c9;"
                "border-radius:4px;font-size:12.5px;} "
                "QPushButton:hover{background:#f2f2f2;}")
        _b.clicked.connect(lambda _=False: _done(val))
        return _b

    def _done(val):
        _res["v"] = bool(val)
        try:
            dlg.accept() if val else dlg.reject()
        except Exception:
            try:
                dlg.close()
            except Exception:
                pass

    if kind == "yesno":
        # [2026-10-27 用户定] 按钮就是"是 / 否"(老面板同款, 别搞"取消/确定"那套);
        #   顺序: 【是】在左、【否】在右(用户要求对换: 原来 否/是 → 现在 是/否)
        _row.addWidget(_mk("是", True, True))
        _row.addWidget(_mk("否", False, False))
    else:
        _row.addWidget(_mk("确定", True, True))
    _v.addLayout(_row)

    # Esc=取消 / Enter=确定(键盘也能操作, 不用非得点按钮)
    try:
        def _key(e):
            try:
                if e.key() == Qt.Key.Key_Escape:
                    _done(False)
                elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    _done(True)
                else:
                    QDialog.keyPressEvent(dlg, e)
            except Exception:
                pass
        dlg.keyPressEvent = _key
    except Exception:
        pass

    try:
        dlg.exec()
    except Exception:
        pass
    return _res["v"]


def _plan_data(rec):
    """取后端方案索引数据(拿不到返回 None)。"""
    try:
        _d = getattr(rec, "plans_data", None)
        if isinstance(_d, dict):
            return _d
    except Exception:
        pass
    return None


def plan_id_to_num(plan_id):
    """route_001 → 1(与 dt_main.plan_id_to_num 同口径; 页面不能 import dt_main, 这里本地一份)。"""
    try:
        return int(str(plan_id).split("_")[1])
    except Exception:
        return 0


def _map_sort_key(mp):
    """地图名排序: 阿拉伯数字优先, 其次中文数字, 最后按名排(照抄老面板 _map_key)。"""
    import re
    nm = mp.get("name", "")
    _m = re.search(r'(\d+)', nm)
    if _m:
        return (0, int(_m.group(1)), nm)
    _cn_num = {'零': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
               '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}
    for _ch, _v in _cn_num.items():
        if _ch in nm:
            return (0, _v, nm)
    return (1, 0, nm)


# ★[2026-10-27 "只要一种状态"] 当前打开着的行内编辑框(存各自的 cancel 函数)。
#   全局同时只允许一个：新开编辑框前把还开着的全部取消。
_INLINE_EDIT_OPEN = []


def _inline_rename(lay, lbl, old_text, on_ok, height=18, width=120):
    """【原位双击改名】在原文字【后面】加一个编辑框，回车保存 / Esc 取消，不弹任何窗口。

    ★★[2026-10-27 用户定] 交互口径(用户原话："双击也只是在原来的文字后加一个编辑的状态，
       可以删除，可以修改，回车就是保存")：
         ① 原文字【不消失、不移位】，在它【后面】多出一个编辑框(编辑状态)；
         ② 可以【删除】(清空重打)、可以【修改】、【回车 = 保存】；
         ③ ★行高【绝不变化】——双击前一行多高，双击后还是多高，字不会被顶出去看不见。
            (用户原话："不管双不双击，都要固定他的大小，不要随意变化")
         ④ ★★[2026-10-27 用户定"把放大的功能都删除掉,只要一种状态"] 编辑框视觉尺寸
            【必须和行完全一致】——全局 QSS 给 QLineEdit 定了 min-height:38px/padding:0 12px，
            会把编辑框撑到 38px 高、压到下一行(截图实锤"双击变大")。
            现在【min-height:0 + max-height=行高 + padding:0 3px】全量覆盖 → 编辑框=行高，绝不变大。
            且【全局同时只允许一个编辑框】：新开一个会自动取消上一个(单一编辑状态)。

    ★实现要点(★"不撑高行"的关键)：
      编辑框 **不占布局位置** —— 它是 lbl 的【子控件】，按"文字右侧"手动定位
      (x = 文字宽度 + 间隙, y = 垂直居中)。
      → 布局里没有任何 item 增减 ⇒ 行的 sizeHint/高度【绝对不变】，字不会被顶走。
      (之前用 replaceWidget 把 QLabel 换成 QLineEdit：QLineEdit 的 sizeHint 高度(20~24)
       大于 QLabel(16) → 行被撑高 → 整列往下错位、文字被顶出可视区 = 用户截图那样。)

    ★★[2026-10-27 修"方案管理里地图改名没实装好"] 另一个关键坑：
      `QLineEdit(text, dlg)` —— 创建时给了父对象(弹窗)，被 replaceWidget 加进布局时
      Qt 不会把它 reparent 回那一行 → 飘到弹窗左上角盖住标题栏。
      现在编辑框是 lbl 的子控件，天然不会飘。

    on_ok(new_text) → 返回"最终要显示的文字"(重名/非法时返回旧名即可)。
    """
    # 已经在编辑中 → 不重复创建
    try:
        if getattr(lbl, "_editing", False):
            return getattr(lbl, "_editor", None)
    except Exception:
        pass

    # ★[2026-10-27 "只要一种状态"] 全局同时只允许一个编辑框：先取消别的行上还开着的
    _while_guard = 0
    while _INLINE_EDIT_OPEN and _while_guard < 10:
        _while_guard += 1
        try:
            _prev_cancel = _INLINE_EDIT_OPEN.pop()
            _prev_cancel()
        except Exception:
            pass

    _ed = QLineEdit(old_text, lbl)          # ★子控件：叠在 label 里，不参与行布局
    # ★全量覆盖全局QSS(否则 min-height:38px/padding:0 12px 把编辑框撑大=用户说的"双击变大")
    _ed.setStyleSheet(
        "QLineEdit{background:#ffffff;color:#1f1f1f;"
        "border:1px solid #0078d4;border-radius:3px;padding:0 3px;"
        "font-size:12px;min-height:0px;max-height:%dpx;}"
        "QLineEdit:focus{border:1px solid #0078d4;}" % int(height))
    _ed.setFixedHeight(height)
    _ed.setFixedWidth(width)
    _ed.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _place():
        """把编辑框放到【原文字右侧】、垂直居中。"""
        try:
            _fm = lbl.fontMetrics()
            _tw = _fm.horizontalAdvance(old_text)
            _x = min(_tw + 6, max(0, lbl.width() - width))
            _y = max(0, (lbl.height() - height) // 2)
            _ed.move(_x, _y)
            _ed.raise_()
        except Exception:
            pass

    _ed.show()
    _place()
    _ed.setFocus()
    _ed.selectAll()
    try:
        lbl._editing = True
        lbl._editor = _ed
    except Exception:
        pass

    _state = {"done": False}

    def _drop():
        try:
            _ed.hide()
            _ed.setParent(None)
            _ed.deleteLater()
        except Exception:
            pass
        try:
            if _cancel in _INLINE_EDIT_OPEN:
                _INLINE_EDIT_OPEN.remove(_cancel)
        except Exception:
            pass
        try:
            lbl._editing = False
            lbl._editor = None
        except Exception:
            pass

    def _confirm():
        try:
            _new = _ed.text().strip()
            _show = _new or old_text
            if _new and _new != old_text:
                try:
                    _r = on_ok(_new)
                    if isinstance(_r, str) and _r:
                        _show = _r
                except Exception:
                    pass
            try:
                lbl.setText(_show)
            except Exception:
                pass
        finally:
            _drop()

    def _cancel():
        _state["done"] = True
        try:
            lbl.setText(old_text)
        except Exception:
            pass
        _drop()

    # ★[2026-10-27 "只要一种状态"] 登记到全局：下一个编辑框打开前会先调它取消
    try:
        _INLINE_EDIT_OPEN.append(_cancel)
    except Exception:
        pass

    # ★returnPressed 和 editingFinished 会【同时】触发(回车时先 returnPressed 再 editingFinished)
    #   → 不加一次性门闩的话改名会被调两次。
    def _confirm_once():
        if _state["done"]:
            return
        _state["done"] = True
        _confirm()

    # Esc = 取消(不保存)
    # ★必须【持有 filter 引用】：installEventFilter 传进去的 QObject 若没有 parent
    #   且 Python 侧不保留引用 → 立刻被 GC → 过滤器失效（实测 Esc 点了没反应）。
    _esc_f = _RenameEscFilter(_cancel)
    _esc_f.setParent(_ed)          # 挂到编辑框下 → 生命周期跟着编辑框
    _ed._esc_filter = _esc_f       # 再存一份，防任何情况被回收
    _ed.installEventFilter(_esc_f)

    _ed.returnPressed.connect(_confirm_once)
    _ed.editingFinished.connect(_confirm_once)
    return _ed


class _RenameEscFilter(QObject):
    """编辑框里按 Esc → 取消改名（不影响其它按键）。"""

    def __init__(self, on_cancel):
        super().__init__()
        self._on_cancel = on_cancel

    def eventFilter(self, obj, ev):
        try:
            from PyQt6.QtCore import QEvent
            # ★PyQt6 里没有旧式的 Qt.Key_Escape(也没有 Qt.Key.Escape)，只有 Qt.Key.Key_Escape ——
            #   写错会抛 AttributeError 被下面 except 静默吞掉 → Esc 永远不生效。
            _esc_key = getattr(Qt.Key, "Key_Escape", None)
            if (ev.type() == QEvent.Type.KeyPress and _esc_key is not None
                    and ev.key() == _esc_key):
                try:
                    self._on_cancel()
                except Exception:
                    pass
                return True
        except Exception:
            pass
        return super().eventFilter(obj, ev)


# [2026-10-27] 方案管理窗口的全局引用（改成非模态 show() 后必须自己持有，否则被 GC 回收）
_PLAN_DLG = None


def _forbid_minimize(dlg):
    """去掉最小化/最大化按钮 + 被最小化时立刻还原（"不能最小化，一直展示在窗口上"）。"""
    from PyQt6.QtCore import Qt
    try:
        dlg.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, False)
        dlg.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)
    except Exception:
        pass

    class _NoMinGuard:
        """监听窗口状态：被最小化 → 立刻还原。"""

        def __init__(self, w):
            self.w = w

        def eventFilter(self, obj, ev):
            try:
                from PyQt6.QtCore import QEvent
                if ev.type() == QEvent.Type.WindowStateChange:
                    if self.w.isMinimized():
                        # ★强制还原成正常窗口（不能被最小化藏到任务栏）
                        self.w.showNormal()
                        self.w.raise_()
            except Exception:
                pass
            return False

    try:
        _g = _NoMinGuard(dlg)
        dlg.installEventFilter(_g)
        dlg._min_guard = _g      # 防 GC
    except Exception:
        pass
    return dlg


def _show_no_minimize(dlg, on_closed=None):
    """显示一个【不能最小化】的顶层窗口，且【非模态】——主界面照常可用。

    ★★[2026-10-27 用户定] 原话："方案管理不能最小化放在任务栏上，导致别的功能都失效了，
       改成要不就关闭，要不就一直展示在窗口上，不能最小化"
       拆成三件事，全做掉：
         ① 只保留【关闭】按钮：去掉最小化/最大化（"要不就关闭"）；
         ② 事件里若被最小化(比如 Win+D / 任务栏点一下)，立刻还原成正常窗口
            （"一直展示在窗口上"）;
         ③ ★改成【非模态】show()，不再 exec()：
            原来 exec() 是模态 → 主界面被锁死 → 用户说的"别的功能都失效"；
            非模态下方案管理开着，主面板的其它按钮/热键全都照常工作。
    """
    from PyQt6.QtCore import Qt
    try:
        # 只留"关闭"按钮（Windows 上 = WindowCloseButtonHint，去掉最小化/最大化）
        # ★WindowStaysOnTopHint = "一直展示在窗口上"（非模态时也不会被主面板盖住找不到）
        dlg.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowTitleHint |
                           Qt.WindowType.WindowCloseButtonHint |
                           Qt.WindowType.WindowStaysOnTopHint)
    except Exception:
        pass
    _forbid_minimize(dlg)
    try:
        dlg.setModal(False)
    except Exception:
        pass

    if on_closed is not None:
        try:
            dlg.finished.connect(lambda _r: on_closed())
        except Exception:
            pass
    try:
        dlg.show()
        dlg.raise_()
    except Exception:
        pass
    return dlg


def plan_dialog(rec, ctx=None):
    """方案管理弹窗（Qt 版）—— 照老面板 _open_plan_window 的布局与功能 1:1 还原。

    功能(全部调后端现成方法, 不重写逻辑):
      · 按地图分组, 地图名可折叠/展开
      · 地图名双击改名 → _rename_map
      · 地图行右侧 [+] → _add_empty_plan_to_map(该地图)
      · 方案行: 勾选框 → _set_plan_selected; 单击方案名 → _switch_route(切换当前方案)
      · 方案名双击改名 → _rename_plan
      · 当前方案行金色高亮
      · 底部: 新建地图 / 导出方案 / 导入方案 / 关闭
    """
    from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
                                 QLabel, QCheckBox, QScrollArea, QWidget,
                                 QLineEdit, QMessageBox, QApplication)
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QFont

    _data = _plan_data(rec)
    if not _data:
        try:
            QMessageBox.warning(None, "方案管理", "后端尚未就绪，无法打开方案管理")
        except Exception:
            pass
        return

    global _PLAN_DLG

    dlg = QDialog()
    dlg.setWindowTitle("方案管理")
    dlg.resize(360, 520)

    root = QVBoxLayout(dlg)
    root.setContentsMargins(8, 8, 8, 8)
    root.setSpacing(6)

    _collapsed = dict(getattr(rec, "_plan_collapsed", {}) or {})

    def _reload():
        """重建列表(切方案/改名/折叠后刷新)。"""
        try:
            for _i in reversed(range(_scroll_layout.count())):
                _w = _scroll_layout.itemAt(_i).widget()
                if _w is not None:
                    _w.setParent(None)
            _data2 = _plan_data(rec)
            if not _data2:
                return
            _cid = _data2.get("current_id", "")
            for _mp in sorted(_data2.get("maps", []), key=_map_sort_key):
                # ---- 地图标题行 ----
                # ★[2026-10-27 用户定] 布局三改:
                #   ① 左中用 "+" / "-" 表示"可下拉有内容"(展开=-、收起=+), 原来那个 ▼/▶ 三角
                #      在小尺寸下渲染不出来, 看着像空的 → 用户说"现在是空的"。
                #   ② 右端那块小方块【去掉】(用户要求)。
                #   ③ 灰底条高度缩小到约 2/3(原 ~30px → 22px)。
                _mrow = QWidget()
                _mrow.setFixedHeight(22)
                _mh = QHBoxLayout(_mrow)
                _mh.setContentsMargins(0, 0, 0, 0)
                _mh.setSpacing(4)
                _is_col = bool(_collapsed.get(_mp["name"], False))
                _tri = QPushButton("+" if _is_col else "-")
                _tri.setFixedWidth(20)
                _tri.setStyleSheet("QPushButton{border:0;background:#c0c0c0;font-size:14px;"
                                   "font-weight:bold;color:#1f1f1f;}")
                _mlbl = QLabel(_mp["name"])
                _mlbl.setStyleSheet("background:#c0c0c0;font-weight:bold;padding:1px 4px;")
                _mlbl.setFont(QFont("微软雅黑", 9, QFont.Weight.Bold))
                # ★固定大小：双击加编辑框时地图行高度不变
                _mlbl.setFixedHeight(20)
                _mlbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                _mh.addWidget(_tri)
                _mh.addWidget(_mlbl, 1)
                _scroll_layout.addWidget(_mrow)

                def _mk_toggle(mname=_mp["name"]):
                    def _h():
                        try:
                            _collapsed[mname] = not _collapsed.get(mname, False)
                            try:
                                rec._plan_collapsed = dict(_collapsed)
                            except Exception:
                                pass
                            _reload()
                        except Exception:
                            pass
                    return _h

                # 右端 [+] 新建方案按钮已按用户要求去掉(_mk_plus 一并删除)

                _tri.clicked.connect(_mk_toggle())

                # 地图名双击改名 —— 与方案改名【完全同一套代码】(原位双击→就地变输入框→回车确认)
                def _mk_mrename(mname=_mp["name"], lbl=_mlbl, lay=_mh):
                    def _h(*_a):
                        try:
                            def _ok(_new):
                                # 重名不许改(与后端 _rename_map 同口径)
                                try:
                                    if rec._find_map(_new):
                                        return mname
                                except Exception:
                                    pass
                                try:
                                    rec._rename_map(mname, _new)
                                except Exception:
                                    return mname
                                # 折叠状态是按【地图名】记的 → 改名后要把 key 一起搬过去
                                try:
                                    if mname in _collapsed:
                                        _collapsed[_new] = _collapsed.pop(mname)
                                        rec._plan_collapsed = dict(_collapsed)
                                except Exception:
                                    pass
                                return _new
                            _inline_rename(lay, lbl, mname, _ok, height=20)
                        except Exception:
                            pass
                    return _h

                _mlbl.mouseDoubleClickEvent = _mk_mrename()

                # ---- 方案行 ----
                if _collapsed.get(_mp["name"], False):
                    continue
                for _plan in _mp["plans"]:
                    _pid = _plan["id"]
                    _prow = QWidget()
                    # ★[2026-10-27 用户定] 每一行都固定高度(与地图行一致 22px)：
                    #   双击改名时行高【绝不变化】，字不会被顶出去。
                    _prow.setFixedHeight(22)
                    _ph = QHBoxLayout(_prow)
                    _ph.setContentsMargins(16, 0, 0, 0)
                    _ph.setSpacing(4)
                    _chk = QCheckBox()
                    _chk.setChecked(bool(_plan.get("selected", False)))
                    _pnl = QLabel(_plan["name"])
                    _is_cur = (_pid == _cid)
                    _bg = "#ffd700" if _is_cur else "#ffffff"
                    _pnl.setStyleSheet("background:%s;padding:2px 4px;" % _bg)
                    _pnl.setFont(QFont("微软雅黑", 9))
                    # ★固定大小：label 高度锁死，双击加编辑框时不会把行撑高
                    _pnl.setFixedHeight(20)
                    _pnl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                    _ph.addWidget(_chk)
                    _ph.addWidget(_pnl, 1)
                    _scroll_layout.addWidget(_prow)

                    def _mk_chk(pid=_pid, c=_chk):
                        def _h(checked):
                            try:
                                rec._set_plan_selected(pid, bool(checked))
                            except Exception:
                                pass
                        return _h

                    def _mk_activate(pid=_pid, lbl=_pnl):
                        """单击方案名 -> 切换当前方案。

                        ★★[2026-10-27 实锤修复] 原来单击【立刻】_switch_route + _reload()
                        -> _reload 会【重建整个列表】(旧 widget 被 setParent(None) 销毁)，
                        双击的第二次点击就落在已销毁的 label 上 -> 双击改名失效，
                        而且编辑框会出现在【错的那一行】(用户截图现象)。
                        修法：单击【延迟一个双击间隔】再执行切换；
                        若期间收到双击 -> 取消这个延迟切换 -> 直接进改名。
                        """
                        def _do_switch():
                            try:
                                rec._switch_route(plan_id_to_num(pid))
                                _reload()
                            except Exception:
                                pass

                        def _h(*_a):
                            try:
                                _tm = QTimer(lbl)
                                _tm.setSingleShot(True)
                                try:
                                    _iv = int(QApplication.doubleClickInterval())
                                except Exception:
                                    _iv = 400
                                _tm.setInterval(max(120, _iv))
                                _tm.timeout.connect(_do_switch)
                                _tm.start()
                                lbl._switch_timer = _tm      # 供双击时取消
                            except Exception:
                                _do_switch()
                        return _h

                    _chk.stateChanged.connect(_mk_chk())

                    # 单击方案名 → 切换当前方案
                    _pnl.mousePressEvent = _mk_activate()

                    # 双击方案名 → 改名（与地图名【完全同一套代码】）
                    def _mk_prename(pid=_pid, lbl=_pnl, lay=_ph, old=_plan["name"]):
                        def _h(*_a):
                            try:
                                # ★取消单击的延迟切换（否则会重建列表 -> 编辑框落在错行）
                                try:
                                    _t = getattr(lbl, "_switch_timer", None)
                                    if _t is not None:
                                        _t.stop()
                                        lbl._switch_timer = None
                                except Exception:
                                    pass

                                def _ok(_new):
                                    try:
                                        rec._rename_plan(pid, _new)
                                    except Exception:
                                        return old
                                    return _new
                                _inline_rename(lay, lbl, old, _ok, height=20)
                            except Exception:
                                pass
                        return _h

                    _pnl.mouseDoubleClickEvent = _mk_prename()
        except Exception:
            pass

    # ---- 滚动区 ----
    _scroll = QScrollArea()
    _scroll.setWidgetResizable(True)
    _holder = QWidget()
    _scroll_layout = QVBoxLayout(_holder)
    _scroll_layout.setContentsMargins(2, 2, 2, 2)
    _scroll_layout.setSpacing(2)
    _scroll_layout.addStretch(1)
    _scroll.setWidget(_holder)
    root.addWidget(_scroll, 1)

    # ---- 底部按钮 ----
    _brow = QHBoxLayout()
    _brow.setSpacing(4)

    def _mk_btn(text, fn, primary=False):
        _b = QPushButton(text)
        _b.setFixedHeight(26)
        if primary:
            _b.setStyleSheet("background:#0078d4;color:#fff;border:0;border-radius:3px;")
        else:
            _b.setStyleSheet("background:#fff;border:1px solid #b0b0b0;border-radius:3px;")
        _b.clicked.connect(fn)
        return _b

    def _new_map():
        """新建地图 —— 老面板 _show_new_map_input 是 tk 弹窗(新 UI 下弹不出), 这里做 Qt 版,
           只调后端现成的 _create_plan(业务逻辑一个没动)。"""
        try:
            from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                         QLineEdit, QPushButton)
            _d = QDialog()
            _d.setWindowTitle("新地图")
            _forbid_minimize(_d)
            _d.setFixedSize(300, 150)
            _v = QVBoxLayout(_d)
            _v.setContentsMargins(14, 14, 14, 10)
            _v.setSpacing(8)
            _v.addWidget(QLabel("请输入当前地图名"))
            _ed = QLineEdit()
            _ed.setFocus()
            _v.addWidget(_ed)
            _row = QHBoxLayout()
            _row.addStretch(1)

            def _ok():
                try:
                    _name = _ed.text().strip()
                    if not _name:
                        qt_msg_box("ok", "提示", "请输入地图名")
                        return
                    if rec._find_map(_name):
                        qt_msg_box("ok", "提示", "地图名已存在")
                        return
                    rec._create_plan(_name)
                    _d.close()
                    _reload()
                except Exception:
                    pass

            _b1 = QPushButton("确定")
            _b1.setStyleSheet("background:#0078d4;color:#fff;border:0;border-radius:3px;font-size:12px;")
            _b1.clicked.connect(_ok)
            _b2 = QPushButton("取消")
            _b2.setStyleSheet("background:#fff;border:1px solid #b0b0b0;border-radius:3px;font-size:12px;")
            _b2.clicked.connect(lambda: _d.close())
            _row.addWidget(_b1)
            _row.addWidget(_b2)
            _v.addLayout(_row)
            _ed.returnPressed.connect(_ok)
            _d.exec()
        except Exception:
            pass

    def _export():
        """导出方案 —— 老面板 _export_plan_dialog 是 tk 弹窗(勾选要导出的方案),
           这里做 Qt 版, 确定后调后端现成的 _ask_export_dir(导出目录固定为脚本根目录)。"""
        try:
            from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                         QCheckBox, QPushButton, QScrollArea, QWidget)
            _all = []
            _d2 = _plan_data(rec)
            if not _d2:
                return
            for _m in _d2.get("maps", []):
                for _p in _m.get("plans", []):
                    _all.append((_m["name"], _p))
            if not _all:
                qt_msg_box("ok", "提示", "还没有方案，先保存一个再导出")
                return
            _d = QDialog()
            _d.setWindowTitle("导出方案（勾选要导出的）")
            _forbid_minimize(_d)
            _d.resize(400, 420)
            _v = QVBoxLayout(_d)
            _v.setContentsMargins(10, 10, 10, 8)
            _v.setSpacing(6)
            _v.addWidget(QLabel("勾选要导出的方案（没勾的不导出）"))
            _sa = QScrollArea()
            _sa.setWidgetResizable(True)
            _hold = QWidget()
            _hl = QVBoxLayout(_hold)
            _chks = []
            for _mname, _p in _all:
                _c = QCheckBox("%s / %s  (方案%d)" % (_mname, _p["name"], plan_id_to_num(_p["id"])))
                _c.setChecked(False)   # 老面板默认不勾
                _hl.addWidget(_c)
                _chks.append((plan_id_to_num(_p["id"]), _c))
            _hl.addStretch(1)
            _sa.setWidget(_hold)
            _v.addWidget(_sa, 1)

            def _ok():
                try:
                    _ids = [rid for rid, c in _chks if c.isChecked()]
                    if not _ids:
                        return
                    _d.close()
                    rec._ask_export_dir(_ids)
                except Exception:
                    pass

            _row = QHBoxLayout()
            _row.addStretch(1)
            _b1 = QPushButton("确定导出")
            _b1.setStyleSheet("background:#0078d4;color:#fff;border:0;border-radius:3px;font-size:12px;")
            _b1.clicked.connect(_ok)
            _b2 = QPushButton("取消")
            _b2.setStyleSheet("background:#fff;border:1px solid #b0b0b0;border-radius:3px;font-size:12px;")
            _b2.clicked.connect(lambda: _d.close())
            _row.addWidget(_b1); _row.addWidget(_b2)
            _v.addLayout(_row)
            _d.exec()
        except Exception:
            pass

    def _import():
        """导入方案 —— 老面板 _import_plan_menu 是 tk 弹窗(按文件夹/按单文件),
           这里做 Qt 版, 两个选项分别调后端现成的 _import_plan_folder / _import_plan_file。"""
        try:
            from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                         QPushButton)
            _d = QDialog()
            _d.setWindowTitle("导入方案")
            _forbid_minimize(_d)
            _d.setFixedSize(320, 170)
            _v = QVBoxLayout(_d)
            _v.setContentsMargins(14, 14, 14, 10)
            _v.setSpacing(8)
            _v.addWidget(QLabel("选择导入方式"))
            _row = QHBoxLayout()

            def _folder():
                try:
                    _d.close()
                    rec._import_plan_folder()
                    _reload()
                except Exception:
                    pass

            def _file():
                try:
                    _d.close()
                    rec._import_plan_file(None)
                    _reload()
                except Exception:
                    pass

            for _t, _fn in (("按文件夹全部导入", _folder), ("按单文件导入", _file)):
                _b = QPushButton(_t)
                _b.setStyleSheet("background:#fff;border:1px solid #b0b0b0;border-radius:3px;font-size:12px;")
                _b.clicked.connect(_fn)
                _row.addWidget(_b)
            _v.addLayout(_row)
            _b2 = QPushButton("取消")
            _b2.setStyleSheet("background:#fff;border:1px solid #b0b0b0;border-radius:3px;font-size:12px;")
            _b2.clicked.connect(lambda: _d.close())
            _v.addWidget(_b2)
            _d.exec()
        except Exception:
            pass

    _brow.addWidget(_mk_btn("新建地图", _new_map))
    _brow.addWidget(_mk_btn("导出方案", _export))
    _brow.addWidget(_mk_btn("导入方案", _import))
    _brow.addWidget(_mk_btn("关闭", lambda: dlg.close()))
    root.addLayout(_brow)

    _reload()
    # ★[2026-10-27 用户定] 不能最小化到任务栏（最小化后别的功能全失效），
    #   而且不能挡死主界面 → 非模态 show()，只留"关闭"按钮。
    try:
        if _PLAN_DLG is not None:
            try:
                _PLAN_DLG.close()
            except Exception:
                pass
        _PLAN_DLG = dlg

        def _clear_ref():
            global _PLAN_DLG
            try:
                if _PLAN_DLG is dlg:
                    _PLAN_DLG = None
            except Exception:
                pass

        _show_no_minimize(dlg, on_closed=_clear_ref)
    except Exception:
        try:
            dlg.exec()
        except Exception:
            pass


def save_plan_dialog(rec, ctx=None):
    """保存确认弹窗（Qt 版）—— 照老面板 _save_current_confirm。

    流程 1:1: 没当前方案 → 提示先在方案管理里选; 有 → 确认框(地图名+方案名) → 覆盖保存。
    后端 _save_current_confirm 用的是 tk messagebox(新 UI 下弹不出), 所以这里
    只借它的判定逻辑(_find_plan / _save_to_route), 弹窗本身走 Qt。
    """
    # [2026-10-27 用户定] 用 qt_msg_box(照老面板 _show_msg: 无标题栏 + 宽度按文字算),
    #   不用 QMessageBox —— 后者自带系统标题栏、且宽度固定把文字挤成竖条。
    try:
        _data = _plan_data(rec)
        if not _data:
            qt_msg_box("ok", "保存", "后端尚未就绪，无法保存")
            return
        _cid = _data.get("current_id", "")
        _plan = None
        _mp = None
        for _m in _data.get("maps", []):
            for _p in _m.get("plans", []):
                if _p.get("id") == _cid:
                    _plan = _p
                    _mp = _m
                    break
            if _plan is not None:
                break
        if _plan is None or _mp is None:
            qt_msg_box("ok", "保存", "请先在「方案管理」中选择要保存的方案")
            return

        # ★★[2026-10-27 修"能录但保存不了"] 还在录制中就点保存 = 会把【空数据】写盘,
        #   把该方案原来的平台/梯子全覆盖掉(实测: 录完直接保存 → 文件里 platforms=[])。
        #   原因: 录制中的点还在 platform_points / ladder_points,
        #   只有按 F5/F6【结束录制】时 extract_platform/extract_ladder 才把它们
        #   提取进 self.platforms / self.ladders —— 而 _save 写的就是后者。
        #   所以这里必须先拦住, 提示用户先结束录制。
        try:
            if bool(getattr(rec, "recording_platform", False)) or bool(getattr(rec, "recording_ladder", False)):
                qt_msg_box("ok", "无法保存",
                           "还在录制中，请先再按一次【平台】/【梯子】按钮结束录制，\n"
                           "录制的点才会被提取，然后再保存。")
                return
        except Exception:
            pass

        # ★[2026-10-27 用户定] "保存的弹窗做简单一点, 文字也简单一点, 就一句话,
        #   保存后将覆盖当前方案, 下面选 是 和 否" → 不显示标题, 正文一句话, 按钮是/否
        if not qt_msg_box("yesno", "", "保存后将覆盖当前方案"):
            return
        # ★改调后端现成的 _save()(老面板 F8 就是它), 不再自己拼 _save_to_route:
        #   _save() 内含 "无当前方案" 提示 + 防误存空闸(刚F7清空3秒内拒绝) + 写盘
        #   + 提示"保存成功"(走 _flash_hint → 已接新 UI 提示条/置顶浮窗)。
        try:
            _sv = getattr(rec, "_save", None)
            if callable(_sv):
                _sv()
            else:
                rec._save_to_route(plan_id_to_num(_cid))
        except Exception as e:
            qt_msg_box("ok", "保存", "保存失败: %s" % e)
    except Exception:
        pass


def clear_plan_dialog(rec, ctx=None):
    """删除方案弹窗（Qt 版）—— 照老面板 _open_clear_window。

    功能 1:1: 扁平列表(地图在前, 方案缩进在后), 双击地图删地图 / 双击方案删方案,
    删前确认, 删完刷新列表。
    """
    from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
                                 QLabel, QListWidget, QListWidgetItem, QMessageBox)

    _data = _plan_data(rec)
    if not _data:
        try:
            QMessageBox.warning(None, "删除方案", "后端尚未就绪")
        except Exception:
            pass
        return

    dlg = QDialog()
    dlg.setWindowTitle("删除方案")
    dlg.resize(300, 420)
    root = QVBoxLayout(dlg)
    root.setContentsMargins(8, 8, 8, 8)
    root.setSpacing(6)

    _hint = QLabel("双击地图名删地图，双击方案删方案")
    _hint.setStyleSheet("color:#666;font-size:11px;")
    root.addWidget(_hint)

    _lst = QListWidget()
    _lst.setStyleSheet("QListWidget{font-size:12px;} QListWidget::item{padding:3px;}"
                       "QListWidget::item:selected{background:#ffd700;color:#000;}")
    root.addWidget(_lst, 1)

    def _reload():
        try:
            _lst.clear()
            _d = _plan_data(rec)
            if not _d:
                return
            for _mp in _d.get("maps", []):
                _it = QListWidgetItem("[地图] " + _mp.get("name", ""))
                _it.setData(Qt.ItemDataRole.UserRole, ("map", _mp.get("name", "")))
                _lst.addItem(_it)
                for _plan in _mp.get("plans", []):
                    _it2 = QListWidgetItem("    " + _plan.get("name", ""))
                    _it2.setData(Qt.ItemDataRole.UserRole, ("plan", _plan.get("id", "")))
                    _lst.addItem(_it2)
        except Exception:
            pass

    def _on_double():
        try:
            _row = _lst.currentRow()
            if _row < 0:
                return
            _it = _lst.item(_row)
            _kind, _id = _it.data(Qt.ItemDataRole.UserRole)
            if _kind == "map":
                # 删除=危险操作 → 主按钮用红(accent='red')
                if not qt_msg_box("yesno", "删除地图",
                                  "确定要删除地图「%s」吗？\n该地图下的所有方案都会一起清空，且无法恢复。"
                                  % (_id or ""), accent="red"):
                    return
                rec._delete_map(_id)
            else:
                if not qt_msg_box("yesno", "删除方案",
                                  "确定要删除此方案吗？\n删除后无法恢复。", accent="red"):
                    return
                rec._delete_plan(_id)
            _reload()
        except Exception:
            pass

    _lst.itemDoubleClicked.connect(_on_double)

    _brow = QHBoxLayout()
    _b = QPushButton("关闭")
    _b.setFixedHeight(26)
    _b.setStyleSheet("background:#fff;border:1px solid #b0b0b0;border-radius:3px;")
    _b.clicked.connect(lambda: dlg.close())
    _brow.addStretch(1)
    _brow.addWidget(_b)
    root.addLayout(_brow)

    _reload()
    try:
        dlg.exec()
    except Exception:
        pass


# --------------------------------------------------------------------------
# 三模板偏移弹窗（新 UI 版）
# --------------------------------------------------------------------------
def tri_dialog(rec, ctx=None):
    """[2026-10-26 对接·按老面板布局 1:1 恢复] 小地图三模板设置 —— PyQt 版。

    为什么要有这个：老面板的 `_tri_open_dialog()` 只是把 `_show_tri_dialog = True`，
    弹窗本体由 cv2 主循环**画在老面板画布上**；新 UI 模式下那块画布在 (-2000,-2000) 屏幕外
    → 点了什么都没发生 = 用户说的“三模板弹窗没有对接”。

    ★布局照老弹窗 `_draw_tri_dialog` 还原，**不能再丢功能**：
        标题「小地图三模板（换游戏时各录一遍）」+ 三行 + 相似度 + 应用/取消
        每行 = [缩略图] [名称 + 自定义/默认(尺寸)] [该行的偏移输入] [录制] [默认]
      · 录制 → rec._tri_capture(kind)：全屏截图 + 框选窗（和老弹窗完全同一个函数）
               录制前先把输入框的值落盘（老弹窗也是这么做的），录制时把弹窗收起让框选窗独占画面
      · 默认 → rec._tri_set_slot(kind, None) + _save_minimap_tri_templates()（置空=改用内置默认图）
      · 偏移 → 写 rec._field_values['tri_*'] 再调 rec._tri_sync_offsets_from_fields()
               （clamp / 落盘 / 停手2秒自动重定位 全在那条链里，不重写业务逻辑）
    """
    from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox,
                                 QHBoxLayout, QPushButton)
    from PyQt6.QtCore import QTimer

    _KINDS = (("left", "左模板"), ("right", "右模板"), ("bottom", "下模板"))
    _FIELDS = {"left": (("left_x", "左边"), ("left_y", "上边")),
               "right": (("right_x", "右边"),),
               "bottom": (("bottom_y", "下边"),)}

    _parent = None
    try:
        _parent = ctx.window() if ctx is not None else None
    except Exception:
        _parent = None
    dlg = QDialog(_parent)
    dlg.setWindowTitle("小地图三模板（换游戏时各录一遍）")
    dlg.setMinimumWidth(620)

    v = QVBoxLayout(dlg)
    v.setContentsMargins(14, 12, 14, 10)
    v.setSpacing(8)
    v.addWidget(label("偏移越大 = 小地图区域往外扩；点【应用】立即生效且不关窗，关窗点【取消】", "cardHint"))

    _off = getattr(rec, "_tri_offsets", {}) or {}
    spins = {}      # fid -> QDoubleSpinBox
    thumbs = {}     # kind -> QLabel（缩略图）
    stats = {}      # kind -> QLabel（自定义/默认 + 尺寸）

    def _thumb_pixmap(kind, h=36):
        try:
            import numpy as np
            import cv2
            img = rec._tri_get_slot(kind)
            if img is None:
                img = rec._tri_default_img(kind)
            if img is None:
                return None
            arr = np.ascontiguousarray(img)
            ih, iw = arr.shape[:2]
            if ih <= 0 or iw <= 0:
                return None
            w = max(1, int(round(iw * h / float(ih))))
            disp = np.ascontiguousarray(cv2.resize(arr, (w, h), interpolation=cv2.INTER_NEAREST))
            qi = QImage(disp.data, w, h, disp.strides[0], QImage.Format.Format_BGR888)
            return QPixmap.fromImage(qi.copy())
        except Exception:
            return None

    def _refresh_row(kind):
        # 缩略图：有自定义用自定义，没有就显示内置默认图（与老弹窗同口径）
        pm = _thumb_pixmap(kind)
        if pm is not None:
            thumbs[kind].setPixmap(pm)
        else:
            thumbs[kind].setText("无")
        img = rec._tri_get_slot(kind)
        if img is None:
            # [2026-10-28] 旧的 data/templates 默认图已彻底停用 → 空就是没录
            stats[kind].setText("未录（点【录制】框一次）")
        else:
            stats[kind].setText("自定义（%dx%d）" % (img.shape[1], img.shape[0]))

    for _kind, _nm in _KINDS:
        row = QHBoxLayout()
        row.setSpacing(10)
        th = QLabel()
        th.setFixedSize(64, 40)
        th.setAlignment(Qt.AlignmentFlag.AlignCenter)
        th.setStyleSheet("background:#2b2b2b;border:1px solid #666666;")
        thumbs[_kind] = th
        row.addWidget(th)

        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(QLabel(_nm))
        st = QLabel("")
        st.setObjectName("cardHint")
        stats[_kind] = st
        col.addWidget(st)
        row.addLayout(col)

        fbox = QHBoxLayout()
        fbox.setSpacing(6)
        for _key, _lab in _FIELDS[_kind]:
            fbox.addWidget(QLabel(_lab + "："))
            sp = QDoubleSpinBox()
            sp.setRange(-300.0, 300.0)
            sp.setDecimals(1)
            sp.setSingleStep(1.0)
            try:
                sp.setValue(float(_off.get(_key, 0) or 0))
            except Exception:
                sp.setValue(0.0)
            sp.setFixedWidth(76)
            spins["tri_" + _key] = sp
            fbox.addWidget(sp)
        row.addLayout(fbox)
        row.addStretch(1)

        b_cap = QPushButton("录制")
        b_cap.setFixedSize(58, 26)
        b_def = QPushButton("默认")
        b_def.setFixedSize(58, 26)

        def _mk_cap(k):
            def _do():
                # ★[2026-10-26 修闪退] 这里只置标志，真正的截图+框选窗交给【后端主循环线程】：
                #   _tri_capture 里用了 self.sct 全屏抓图 + 开 cv2 框选窗，都不能跨线程
                #   （self.sct 与抓屏线程共用 → GDI 争用 → 实测 access violation 闪退）。
                #   和老弹窗一样：点击只是"发起请求"，动作永远在同一线程里发生。
                _push_fields()          # 录制前先保存当前偏移（与老弹窗一致）
                try:
                    rec._tri_cap_req = k
                    rec._add_log("三模板录制：请在屏幕上框选%s模板"
                                 % {"left": "左", "right": "右", "bottom": "下"}.get(k, k))
                except Exception:
                    pass
            return _do

        def _mk_def(k):
            def _do():
                try:
                    rec._tri_set_slot(k, None)      # 置空 = 改用内置默认图
                    rec._save_minimap_tri_templates()
                except Exception:
                    pass
                _refresh_row(k)
            return _do

        b_cap.clicked.connect(_mk_cap(_kind))
        b_def.clicked.connect(_mk_def(_kind))
        row.addWidget(b_cap)
        row.addWidget(b_def)
        v.addLayout(row)

    # 相似度（老弹窗也是单独一行）
    hb = QHBoxLayout()
    hb.addWidget(QLabel("相似度："))
    sim = QDoubleSpinBox()
    sim.setRange(0.05, 1.0)
    sim.setDecimals(2)
    sim.setSingleStep(0.01)
    try:
        sim.setValue(float(_off.get("sim", 0.55) or 0.55))
    except Exception:
        sim.setValue(0.55)
    sim.setFixedWidth(76)
    spins["tri_sim"] = sim
    hb.addWidget(sim)
    hb.addStretch(1)
    v.addLayout(hb)

    # 当前小地图区域（只读）：F4 里拖完框保存后这里会跟着变 → 一眼看出“同步了没”
    rect_lb = label("当前小地图区域：-", "cardHint")
    v.addWidget(rect_lb)

    def _refresh_rect():
        r = getattr(rec, "map_area_rect", None) or {}
        try:
            rect_lb.setText("当前小地图区域：L%s T%s %sx%s"
                            % (r.get("left", "-"), r.get("top", "-"),
                               r.get("width", "-"), r.get("height", "-")))
        except Exception:
            pass

    _refresh_rect()

    def _tick_all():
        # 录制是"交给后端主线程异步做"的，所以这里定时把三行状态/缩略图也刷一遍
        # ——录完自动变成"自定义(w x h)"，不用关掉重开。
        _refresh_rect()
        for _k, _ in _KINDS:
            try:
                _refresh_row(_k)
            except Exception:
                pass

    _tm = QTimer(dlg)
    _tm.setInterval(600)
    _tm.timeout.connect(_tick_all)
    _tm.start()

    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                          | QDialogButtonBox.StandardButton.Cancel)
    try:
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("应用")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
    except Exception:
        pass
    v.addWidget(bb)

    def _push_fields():
        # 灌进后端认的字段表，再走后端唯一写回入口（clamp/落盘/2秒后重定位都在里面）
        try:
            _fv = rec._field_values
        except Exception:
            return
        for _fid, _w in spins.items():
            try:
                _fv[_fid] = "%g" % float(_w.value())
            except Exception:
                pass
        try:
            rec._tri_sync_offsets_from_fields()
        except Exception:
            pass

    def _apply():
        # ★[2026-10-27 用户定稿] 点【应用】不关窗——要反复微调偏移看效果；关窗走【取消】或右上角X
        _push_fields()

    bb.accepted.connect(_apply)
    bb.rejected.connect(dlg.reject)

    for _kind, _ in _KINDS:
        _refresh_row(_kind)
    dlg.exec()


def platform_selector_dialog(rec, ctx=None):
    """平台选择弹窗 —— PyQt 版。

    老面板的 `_show_platform_selector=True` 只是在 cv2 画布上画面板，
    新 UI 模式下画布在屏幕外 → 点了什么都没发生。
    这里改成 Qt 弹窗：列出所有平台（编号从1开始），勾选后写回 rec._selected_platforms。
    """
    from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QVBoxLayout,
                                 QCheckBox, QScrollArea, QWidget, QLabel, QFrame)

    _parent = None
    try:
        _parent = ctx.window() if ctx is not None else None
    except Exception:
        _parent = None

    dlg = QDialog(_parent)
    dlg.setWindowTitle("平台选择（勾选要在哪些平台上打怪，空=全部）")
    dlg.setMinimumWidth(320)
    dlg.setMinimumHeight(400)

    v = QVBoxLayout(dlg)
    v.setContentsMargins(14, 12, 14, 10)
    v.setSpacing(8)

    _hint = QLabel("勾选要在哪些平台上打怪，不勾=全部平台")
    _hint.setStyleSheet("color:#666; font-size:9pt;")
    v.addWidget(_hint)

    # 平台列表
    platforms = getattr(rec, "platforms", []) or []
    selected = set(getattr(rec, "_selected_platforms", []) or [])

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    inner = QWidget()
    il = QVBoxLayout(inner)
    il.setContentsMargins(4, 4, 4, 4)
    il.setSpacing(6)

    checks = []
    for idx, _pf in enumerate(platforms):
        pf_num = idx + 1  # 编号从1开始
        cb = QCheckBox("平台 %d" % pf_num)
        cb.setChecked(pf_num in selected)
        il.addWidget(cb)
        checks.append((pf_num, cb))

    il.addStretch(1)
    scroll.setWidget(inner)
    v.addWidget(scroll, 1)

    # 按钮
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    bb.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
    bb.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
    v.addWidget(bb)

    def _apply():
        try:
            new_sel = [pn for pn, cb in checks if cb.isChecked()]
            rec._selected_platforms = new_sel
            # ★[2026-11-11 修·真机实锤] 老面板点选后是【即时落盘】的(_save_route_config, dt_main 19773)，
            #   这个 Qt 弹窗原来只写内存 → 重启后回到磁盘上的空列表 → 台子模式变"没勾台"，
            #   掉台归位(_fall_return_tick 未勾选直接 return)和平台边界守护全部不生效:
            #   人走出台子不掉头、掉下去也不回来。实测 data/route_config.json 里 selected_platforms=[]。
            try:
                rec._prune_selected_platforms(save=False)   # 先按当前方案平台数清洗非法编号
            except Exception:
                pass
            try:
                rec._save_route_config()                    # 再落盘(与老面板同口径)
            except Exception:
                pass
        except Exception:
            pass
        dlg.accept()

    bb.accepted.connect(_apply)
    bb.rejected.connect(dlg.reject)

    dlg.exec()


def perf_dialog(rec, ctx=None):
    """性能档弹窗 —— PyQt 版。

    老面板的 `_show_perf_dialog=True` 只是在 cv2 画布上画，
    新 UI 模式下画布在屏幕外 → 点了什么都没发生。
    这里改成 Qt 弹窗：三个档位（慢/正常/快）单选，选完调 rec._set_perf_level(lv)。
    """
    from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QRadioButton,
                                 QDialogButtonBox, QButtonGroup)

    _parent = None
    try:
        _parent = ctx.window() if ctx is not None else None
    except Exception:
        _parent = None

    # 档位顺序和中文名（和 dt_main.PERF_LEVEL_ORDER / PERF_LEVEL_CN 一致）
    _LEVELS = [("slow", "慢速"), ("normal", "正常"), ("fast", "快速")]

    dlg = QDialog(_parent)
    dlg.setWindowTitle("性能档")
    dlg.setMinimumWidth(260)

    v = QVBoxLayout(dlg)
    v.setContentsMargins(14, 12, 14, 10)
    v.setSpacing(8)

    v.addWidget(label("选择运行性能档，切换后立即生效", "cardHint"))

    cur = getattr(rec, "_perf_level", "normal") or "normal"
    group = QButtonGroup(dlg)
    radios = {}
    for lv, cn in _LEVELS:
        rb = QRadioButton(cn + "（" + lv + "）")
        rb.setChecked(lv == cur)
        group.addButton(rb)
        v.addWidget(rb)
        radios[lv] = rb

    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    bb.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
    bb.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
    v.addWidget(bb)

    def _apply():
        try:
            for lv, rb in radios.items():
                if rb.isChecked():
                    rec._set_perf_level(lv)
                    break
        except Exception:
            pass
        dlg.accept()

    bb.accepted.connect(_apply)
    bb.rejected.connect(dlg.reject)

    dlg.exec()


def learn_dialog(rec, ctx=None):
    """手动学习窗口 —— PyQt 版。

    老面板的 `_open_learn_window()` 是 tkinter Toplevel，
    新 UI 模式下可能被挡住或看不到。
    这里改成 Qt 窗口：状态/当前动作/学习按钮/6个学习值。
    后台数据每500ms轮询刷新。
    """
    from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
                                 QLabel, QLineEdit, QPushButton, QGroupBox)
    from PyQt6.QtCore import QTimer

    _parent = None
    try:
        _parent = ctx.window() if ctx is not None else None
    except Exception:
        _parent = None

    dlg = QDialog(_parent)
    dlg.setWindowTitle("手动学习")
    dlg.setMinimumWidth(420)
    dlg.setMinimumHeight(380)

    v = QVBoxLayout(dlg)
    v.setContentsMargins(14, 12, 14, 10)
    v.setSpacing(8)

    # 状态行
    state_lb = QLabel("学习状态：待命·点「学习」开始取样")
    state_lb.setStyleSheet("color:#00695C; font-weight:bold; font-size:11pt;")
    v.addWidget(state_lb)

    # 当前动作行
    act_lb = QLabel("当前动作：—")
    act_lb.setStyleSheet("color:#1565C0; font-size:10pt;")
    v.addWidget(act_lb)

    # 按钮行
    btn_row = QHBoxLayout()
    learn_btn = QPushButton("学习")
    # ★[2026-10-30 13:16 用户实锤「按回车就相当于把学习点开了」]QDialog里所有QPushButton
    #   默认autoDefault=True→输入框里按回车会去点默认按钮(学习)而不是让QLineEdit走
    #   editingFinished→学习被误点亮+采样接管字段=「改了又回去」的总根。全部关掉。
    learn_btn.setAutoDefault(False)
    learn_btn.setDefault(False)
    learn_btn.setStyleSheet("background-color:#009688; color:white; font-weight:bold; padding:6px 20px;")
    learn_btn.setMinimumHeight(36)
    btn_row.addWidget(learn_btn)
    btn_row.addStretch(1)
    v.addLayout(btn_row)

    tip_lb = QLabel("· 点「学习」开始高频取样，在死区左右走+跳约10秒，再点「保存」结算")
    tip_lb.setStyleSheet("color:#9E9E9E; font-size:8pt;")
    v.addWidget(tip_lb)

    # 学习值分组
    val_group = QGroupBox(" 学习值(瞬移/倍率原样·跑/跳/梯手动学+自动学) ")
    val_group.setStyleSheet("QGroupBox { font-weight:bold; color:#5D4037; }")
    # ★[2026-10-30 09:34 用户「中间的学习和背景删掉,留下y瞬移;250框向左移20」]
    #   原网格2列布局:X瞬移的单项钮(0行2列)与Y瞬移标签(0行2列)同格重叠=截图中间那团。
    #   改为竖排:可编辑项一行一项(标签+框+学习钮紧挨=「一组内的字和框要在一起」),
    #   自动项一行三个并排只读。标签定宽64→三个框左缘对齐(向左收拢,不再被错位钮挤开)。
    vl = QVBoxLayout(val_group)
    vl.setContentsMargins(16, 10, 16, 10)
    vl.setSpacing(6)
    val_edits = {}
    val_labels = {}
    # ★[2026-11-11] 每个可编辑框的"用户最后一次真实敲键时刻"(textEdited 打戳):
    #   轮询刷新只回填 1.5 秒没被动过的框,彻底杜绝"打完字半秒跳回旧数字"。
    _edit_guard = {}

    # ★[2026-10-30 09:47 修「手动学习还是点不开」]09:34 布局重排把本函数 `_item_click`
    #   定义与 `items` 列表一起删掉了→构建弹窗时 `for ... in items` NameError→弹窗崩→按钮槽异常被吞→点开毫无反应
    #   (09:36 那次只补了 val_edits/val_labels,漏了这两个)。此处按原样补回。
    # ★[2026-10-30 09:22]单项「学习/保存」点击(与旧tk学习窗同一后端入口 _learn_item_toggle)。
    #   ⚠clicked信号会传checked=False——必须由首参收掉;否则默认参数b被顶掉,
    #   b.setText打在bool上抛异常被except吞=按钮永远不翻字。异常不再静默,打stdout留痕。
    def _item_click(b, f):
        try:
            rec._learn_item_toggle(f)
            _on = bool((getattr(rec, '_learn_item_on', None) or {}).get(f))
            b.setText("保存" if _on else "学习")
            b.setStyleSheet("background:#E53935;color:white;" if _on
                            else "background:#009688;color:white;")
        except Exception as _e:
            print("[learn_dialog] %s 单项钮异常: %r" % (f, _e))

    # ★★[2026-11-12 用户定稿]左列三行原样不动(X瞬移/Y瞬移/X倍率);
    #   右列刚好三个位置: 跑 / 跳(高+远两个框) / 梯, 每项都是「框+学习」=手动学;
    #   自动学不用开关(默认开), 手动学期间该行自动关。底部旧「跑/跳高/梯(自动)」只读行删除。
    _rows = [
        (("X瞬移", '_pred_learn_tp'), (("跑", '_learn_run'),)),
        (("Y瞬移", '_pred_learn_tp_y'), (("跳高", '_learn_jump_high'),
                                        ("跳远", '_learn_jump_far'))),
        (("X倍率", '_pred_learn_kx'), (("梯", '_learn_climb'),)),
    ]

    # ★[2026-10-30 13:15 用户定稿「只要手动输了数字就是保存,除非再输新数字,或者学习,才能改这个结果」]
    #   打字即存:textChanged→500ms防抖→解析合法立即落盘(_tp_dist_save),不等回车/焦点离开/学习键。
    #   打字中途的非法中间态(如打到"3"还没到"320")跳过不存,等最终态;越界由 editingFinished 红框提示。
    def _typing_save(f, e):
        try:
            _s = e.text().strip().translate(str.maketrans("０１２３４５６７８９．。", "0123456789.."))
            _s = _s.replace(" ", "").replace("px", "").replace("PX", "").replace("Px", "")
            if not _s:
                return
            _v = int(float(_s))
            rng = _LEARN_RANGE.get(f)
            if rng and not (rng[0] < _v < rng[1]):
                return                      # 中间态/越界:不存,等最终态
            setattr(rec, f, _v)
            if f == '_pred_learn_kx':
                try:
                    rec._purple_k = float(_v)
                    rec._purple_k_learned = True
                except Exception:
                    pass
            # ★[2026-11-11 修「瞬移手填了但实际还用旧值」]老 tk 学习窗 _on_commit_learn_val 会同步
            #   战斗/预测真正读的面板字段 teleport_distance(_y) 并落盘;新 PyQt 学习窗漏了这一步
            #   →只写 _pred_learn_tp,面板 teleport_distance 不动 → 打怪瞬移距离还是旧值。
            #   口径与老窗完全一致:只对 X/Y 瞬移回写,写后立刻 _save_fight_config 落盘。
            if f in ('_pred_learn_tp', '_pred_learn_tp_y'):
                try:
                    _key = 'teleport_distance' if f == '_pred_learn_tp' else 'teleport_distance_y'
                    _fc = rec._get_fight_config() or {}
                    _fc[_key] = _v
                    rec._save_fight_config()
                except Exception:
                    pass
            rec._tp_dist_save()
            print("[学习窗] 打字即存 %s=%s" % (f, _v), flush=True)
        except Exception:
            pass                            # 打字中途残文本(如"3e")正常,不算错

    def _mk_edit_row(lab, fld, right=()):
        _row = QHBoxLayout()
        _row.setSpacing(8)
        _lb = QLabel(lab + "：")
        _lb.setFixedWidth(64)
        _row.addWidget(_lb)
        _le = QLineEdit()
        _le.setMaximumWidth(60)
        _le.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _row.addWidget(_le)
        val_edits[fld] = _le
        # ★[2026-11-11 用户「学不进去值/打完字半秒内自己跳回旧数字」]
        #   真凶①：_refresh 每500ms 用 hasFocus() 判断"用户是否在编辑"→焦点判定不可靠
        #     (中文输入法候选窗/弹窗刚开/鼠标点过别处 都会让 hasFocus() 为假)，
        #     于是用户敲完最后一个字的瞬间，轮询把后端旧值 setText 回框 = 肉眼看到"自己跳回去"。
        #   真凶②：轮询间隔500ms 与打字防抖500ms 同周期，两者抢同一时刻，轮询常常先到。
        #   修法：改用"用户真实编辑"信号 textEdited(只有人手敲才触发, setText 不触发)打时间戳，
        #     最近 1.5 秒内被用户编辑过的框，轮询一律不碰；回填时 blockSignals 防止
        #     误触发 textChanged→防抖→再存一次。
        _et = {'t': 0.0}

        def _on_user_edit(_t=''):
            try:
                _et['t'] = time.time()
            except Exception:
                pass

        _le.textEdited.connect(_on_user_edit)
        _edit_guard[fld] = _et
        # ★打字即存(用户13:15定稿):每敲一下重启500ms防抖,停手即存,不依赖回车/学习键
        _tst = QTimer(_le)
        _tst.setSingleShot(True)
        _tst.setInterval(500)
        _tst.timeout.connect(lambda f=fld, e=_le: _typing_save(f, e))
        _le.textChanged.connect(lambda _t, t=_tst: t.start())
        if True:   # ★[2026-11-12]所有可编辑项(含新增跑/跳高/跳远/梯)都给「学习/保存」钮
            _ib = QPushButton("学习")
            _ib.setAutoDefault(False)
            _ib.setDefault(False)
            _ib.setMaximumWidth(56)
            _ib.setStyleSheet("background:#009688;color:white;")
            _ib.clicked.connect(lambda _c=False, b=_ib, f=fld: _item_click(b, f))
            if bool((getattr(rec, '_learn_item_on', None) or {}).get(fld)):
                _ib.setText("保存")
                _ib.setStyleSheet("background:#E53935;color:white;")
            _row.addWidget(_ib)
        _row.addStretch(1)
        # ★★[2026-11-12 用户定稿]右列: 跑[框][学习] / 跳高[框]跳远[框][学习](两框共用一个钮,
        #   点一次两个字段一起学、一起结算) / 梯[框][学习]; 标签44+框46, 整行与左列持平。
        _rflds = [f for (_l, f) in right]
        # ★★[2026-11-12 用户定稿]跳=一项:「跳：」+ 小字「高」「远」两个框 + 末尾一个学习钮
        _is_jump = (len(_rflds) == 2 and _rflds[0] == '_learn_jump_high'
                    and _rflds[1] == '_learn_jump_far')
        if _is_jump:
            # ★[2026-11-12 用户「跳再向右移15」]右列右对齐,addSpacing 会被左侧 stretch 吃掉,
            #   真正生效的做法=整个右列(跳+框+钮)按行宽右移15px,左列不动。
            _jlb = QLabel("跳：")
            _jlb.setFixedWidth(40)
            # ★[2026-11-12 用户「跳的字右移」]只挪字,不挪框:标签仍40宽,文字改右对齐,
            #   字相对原来右移 (40−字宽)≈14px;高/远框、学习钮、字号全部不动。
            _jlb.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            _row.addWidget(_jlb)
        for _rlab, _rfld in right:
            _rlb = QLabel((_rlab[1:] if _is_jump else _rlab) + "：")
            _rlb.setFixedWidth(18 if _is_jump else 44)
            _row.addWidget(_rlb)
            _rle = QLineEdit()
            # ★[2026-11-12 用户「跑/梯三个字显示不了,拉长一点」]单框行(跑/梯)加宽到58,
            #   跳行两框保持46(一行里两个框+一个钮,不能撑宽)
            # ★[2026-11-12 用户]跳的两个框缩到2/3(46→31),跑/梯保持58
            # ★[2026-11-12 用户「不要把字压缩,只缩小框」]只缩框宽,字体字号不动,
            #   内边距收到0(去掉默认4px边框内留白),34px 里一位数字完整可见。
            _rle.setMaximumWidth(34 if _is_jump else 58)
            if _is_jump:
                _rle.setMinimumWidth(34)
                # ★[2026-11-12 用户「文本框拉到黑框大小」]去掉默认2~4px内留白,文字区=整个框内沿:
                #   5/7 居中显示,字号不动;外框线仍1px灰线,视觉尺寸不变。
                _rle.setTextMargins(0, 0, 0, 0)
                _rle.setStyleSheet("QLineEdit{border:1px solid #9E9E9E; border-radius:2px; padding:0px;}")
                _rle.setAlignment(Qt.AlignmentFlag.AlignCenter)
            _rle.setAlignment(Qt.AlignmentFlag.AlignCenter)
            _row.addWidget(_rle)
            val_edits[_rfld] = _rle
            _ret = {'t': 0.0}
            _rle.textEdited.connect(lambda _t='', _e=_ret: _e.__setitem__('t', time.time()))
            _edit_guard[_rfld] = _ret
            _rtst = QTimer(_rle)
            _rtst.setSingleShot(True)
            _rtst.setInterval(500)
            _rtst.timeout.connect(lambda f=_rfld, e=_rle: _typing_save(f, e))
            _rle.textChanged.connect(lambda _t, t=_rtst: t.start())
        if _rflds:
            _rib = QPushButton("学习")
            _rib.setAutoDefault(False)
            _rib.setDefault(False)
            # ★[2026-11-12 用户「跳强制右移」]右列右对齐,跳左侧位置=右沿−(右侧各件宽之和);
            #   跳行学习钮 56→46,跳+高+远+钮整组右移10px,框尺寸不变。
            _rib.setMaximumWidth(46 if _is_jump else 56)
            _rib.setStyleSheet("background:#009688;color:white;")

            def _multi_click(_c=False, b=_rib, fs=tuple(_rflds)):
                """跳高+跳远共用钮: 一次把该行所有字段切到同一态(一起学/一起保存)。"""
                try:
                    _on0 = getattr(rec, '_learn_item_on', None) or {}
                    _want = not all(bool(_on0.get(f)) for f in fs)
                    for f in fs:
                        _now = bool((getattr(rec, '_learn_item_on', None) or {}).get(f))
                        if _now != _want:
                            rec._learn_item_toggle(f)
                    _on1 = getattr(rec, '_learn_item_on', None) or {}
                    _all = all(bool(_on1.get(f)) for f in fs)
                    b.setText("保存" if _all else "学习")
                    if len(fs) > 1:   # 跳钮: 文字区=整个绿块(仅此钮,尺寸不变)
                        b.setStyleSheet("background:%s;color:white;border:none;border-radius:3px;padding:0px;"
                                        % ("#E53935" if _all else "#009688"))
                    else:
                        b.setStyleSheet("background:#E53935;color:white;" if _all
                                        else "background:#009688;color:white;")
                except Exception as _e:
                    print("[learn_dialog] 多字段钮异常: %r" % (_e,))

            _rib.clicked.connect(_multi_click)
            if _is_jump:
                # ★[2026-11-12 用户「只有跳这个学习钮:文字框左右拉宽到和绿块一样宽,别的不动」]
                #   根因:全局 QSS QPushButton{padding:0 14px} 左右各14px,56px 的钮只剩28px → 「学习」被裁。
                #   只给这一个钮 padding:0(文字区=整个绿块),尺寸仍 56x38 与别的钮一致。
                _rib.setStyleSheet("background:#009688;color:white;border:none;border-radius:3px;padding:0px;")
                _rib.setFixedSize(56, 38)
            _on_now = getattr(rec, '_learn_item_on', None) or {}
            if all(bool(_on_now.get(f)) for f in _rflds):
                _rib.setText("保存")
                _rib.setStyleSheet("background:#E53935;color:white;")
            _row.addWidget(_rib)
        vl.addLayout(_row)

    for _left, _right in _rows:
        _mk_edit_row(_left[0], _left[1], _right)

    v.addWidget(val_group)

    # 取样结果
    res_group = QGroupBox(" 取样结果 ")
    res_group.setStyleSheet("QGroupBox { font-weight:bold; color:#1565C0; }")
    rl = QVBoxLayout(res_group)
    res_lb = QLabel("尚未取样（点「学习」开始，走完点「保存」）")
    res_lb.setStyleSheet("color:#333; font-size:9pt;")
    res_lb.setWordWrap(True)
    rl.addWidget(res_lb)
    v.addWidget(res_group)

    # 学习/保存按钮切换
    def _toggle_learn():
        try:
            rec._learn_toggle()
        except Exception:
            pass

    learn_btn.clicked.connect(_toggle_learn)

    # 可编辑输入框：改完写回后台
    # ★[2026-10-30 12:10 用户两个问题一起修]:
    #   ①「设置时不能清空」——旧行为:清空→_write_back直接return→轮询_refresh把rec旧值填回框
    #     =清空瞬间被顶回,看起来"清不掉"。修=清空=该项重置为默认值(X/Y瞬移250/X倍率15),
    #     焦点离开后框里显示默认值,行为明确。
    #   ②「重启后又恢复到了默认值」——根因=_write_back只setattr改运行时内存,**从不落盘**;
    #     启动时后端 _apply_char_learn_vals 用角色套 tp_dist 覆盖内存 → 手输的值全丢。
    #     修=写回后调 rec._tp_dist_save()(现成写端:写当前角色套tp_dist+_save_role_recognize落盘,
    #     学习结算端同款)。
    #   ★k(X倍率)特殊:生效值是后端 _purple_k(打怪位移·光点×k 用它),_pred_learn_kx 只是显示值
    #     ——只改显示不改 _purple_k = 面板显示16实际还用旧k。手输=人工设定,同步 _purple_k 并标 learned。
    _LEARN_DEFAULTS = {'_pred_learn_tp': 250, '_pred_learn_tp_y': 250, '_pred_learn_kx': 15}
    _LEARN_RANGE = {'_pred_learn_tp': (30, 2000), '_pred_learn_tp_y': (30, 2000),
                    '_pred_learn_kx': (5.0, 40.0),
                    # ★[2026-11-12]跳/跑/梯 手动值合法带(小地图px / px每秒)
                    '_learn_jump_high': (1, 60), '_learn_jump_far': (1, 60),
                    '_learn_run': (1, 3000), '_learn_climb': (1, 3000)}

    def _write_back(fld, le):
        try:
            _raw = le.text()
            _s = _raw.strip()
            # ★[2026-10-30 13:15 修「瞬移改了又回去」最可能真因]中文输入法(IME)开着的时侯
            #   打的数字是【全角】(３２０),float()解析失败→except静默吞→刷新把旧值填回
            #   =用户看到的"改了又回去了"(离屏用ASCII 320实测全通,唯独漏了全角这条路)。
            #   修=全角数字/全角点 归一成半角再去空格;解析失败不再静默,红框提示+stdout留痕。
            _s = _s.translate(str.maketrans("０１２３４５６７８９．。", "0123456789.."))
            _s = _s.replace(" ", "").replace("px", "").replace("PX", "").replace("Px", "")
            if not _s:
                _v = _LEARN_DEFAULTS.get(fld)
                if _v is None:
                    return
            else:
                _v = int(float(_s))
            rng = _LEARN_RANGE.get(fld)
            if rng and not (rng[0] < _v < rng[1]):
                _v = _LEARN_DEFAULTS.get(fld, _v)   # 越界回默认(与后端灌入校验同口径)
            setattr(rec, fld, _v)
            # ★[2026-11-12 用户「一定要进磁盘」]手动填的 跑/跳高/跳远/梯 = 手动值:同步写<fld>_manual,
            #   并清掉该键自动样本,保证 _tp_dist_save 存的就是这个数、重启读回不回落默认。
            if fld in ('_learn_jump_high', '_learn_jump_far', '_learn_run', '_learn_climb'):
                try:
                    setattr(rec, fld + '_manual', float(_v))
                    _ab = getattr(rec, '_learn_auto_buf', None)
                    if isinstance(_ab, dict):
                        _ab[fld] = []
                except Exception as _e:
                    print("[学习窗] 手动值落盘失败 %s: %r" % (fld, _e), flush=True)
            if fld == '_pred_learn_kx':
                try:
                    rec._purple_k = float(_v)
                    rec._purple_k_learned = True
                except Exception:
                    pass
            # ★[2026-11-11] 瞬移值同步战斗真正读的面板字段(与 _typing_save / 老tk窗同口径)
            if fld in ('_pred_learn_tp', '_pred_learn_tp_y'):
                try:
                    _key = 'teleport_distance' if fld == '_pred_learn_tp' else 'teleport_distance_y'
                    _fc = rec._get_fight_config() or {}
                    _fc[_key] = _v
                    rec._save_fight_config()
                except Exception:
                    pass
            rec._tp_dist_save()
            # ★探针:下次用户测"改不了",console必有一行=写回链路走到了哪
            print("[学习窗] 写回OK %s=%s 后端现值=%s" % (fld, _v, getattr(rec, fld, None)), flush=True)
        except Exception as _e:
            print("[学习窗] ★写回失败 fld=%s 原文=%r err=%r" % (fld, le.text(), _e), flush=True)
            le.setStyleSheet("QLineEdit{border:1px solid #e81123;}")   # 红框=这个数没认进去
            QTimer.singleShot(1500, lambda l=le: l.setStyleSheet(""))

    for fld, le in val_edits.items():
        le.editingFinished.connect(lambda fld=fld, le=le: _write_back(fld, le))

    # 轮询刷新
    def _refresh():
        try:
            # 状态
            _ml = bool(getattr(rec, '_manual_learning', False))
            state_lb.setText("学习状态：%s" % (
                "取样中·高频记录每帧，走完点「保存」结算" if _ml else "待命·点「学习」开始取样"))
            learn_btn.setText("保存" if _ml else "学习")
            learn_btn.setStyleSheet(
                "background-color:#E53935; color:white; font-weight:bold; padding:6px 20px;" if _ml
                else "background-color:#009688; color:white; font-weight:bold; padding:6px 20px;")

            # 当前动作（后台实际变量是 _fp_status_last，需要映射）
            _act_raw = getattr(rec, '_fp_status_last', '') or ''
            _amap = {'校准': '基点跟随', '光点+校准': '基点跟随', '光点': '光点跟踪',
                     '瞬移注入': '瞬移', '瞬移待向': '瞬移(方向待定)',
                     '意图左': '跑步(左)', '意图右': '跑步(右)',
                     '意图左上梯': '爬梯(左)', '意图右上梯': '爬梯(右)',
                     '静止回退': '静止'}
            _act = _amap.get(_act_raw, _act_raw or '—')
            act_lb.setText("当前动作：%s" % _act)

            # 学习值（★[2026-11-11]用户编辑过的框不回填,见 _mk_edit_row 里的 _edit_guard 说明）
            _now_s = time.time()
            for fld, le in val_edits.items():
                _v = getattr(rec, fld, None)
                _sv = str(int(_v)) if _v is not None else ""
                _g = _edit_guard.get(fld) or {}
                # 用户最近1.5秒内敲过这个框 → 绝不覆盖(他在改,回填就是"自己跳回旧数字")
                if _now_s - float(_g.get('t', 0) or 0) < 1.5:
                    continue
                # 有焦点也视为在编辑(双保险,焦点判定不可靠但聊胜于无)
                try:
                    if le.hasFocus():
                        continue
                except Exception:
                    pass
                _s = le.text()
                if _s != _sv:
                    le.blockSignals(True)      # 防误触发 textChanged→防抖→重复存
                    try:
                        le.setText(_sv)
                    finally:
                        le.blockSignals(False)
            for fld, lb in val_labels.items():
                _v = getattr(rec, fld, None)
                lb.setText(str(int(_v)) if _v is not None else "—")
        except Exception:
            pass

    t = QTimer(dlg)
    t.setInterval(500)
    t.timeout.connect(_refresh)
    t.start()
    _refresh()

    # ★[2026-10-30 09:22 用户「框向左移一点」]弹窗贴屏幕左半区居中(默认随父窗偏右,右缘被裁)
    try:
        from PyQt6.QtGui import QGuiApplication as _QGA
        dlg.adjustSize()
        _scr = _QGA.primaryScreen().availableGeometry()
        dlg.move(max(0, _scr.center().x() - dlg.width() // 2 - 300),
                 max(0, _scr.center().y() - dlg.height() // 2))
    except Exception:
        pass
    dlg.exec()


# ==================== 新UI 框选覆盖窗（替代老 cv2 框选窗） ====================
# [2026-10-28 用户定稿·"那个旧的UI老是跳出来"]
#   老流程：后端 `_interactive_box_select` 自己 namedWindow + waitKey 循环画一个 cv2 框选窗
#   → 新UI模式下它照样弹到屏幕上，用户看到的就是"旧UI跳出来"。
#   新流程：后端只把【底图 + 屏幕位置 + 提示】挂到 rec._qt_sel，然后等结果；
#   本文件负责用 Qt 覆盖窗 1:1 把底图铺在游戏画面上，拖框→回车/松开确认，Esc/右键取消。
#   坐标口径与老框选完全一致（底图内相对坐标），所以 11 处调用方零改动。
class _BoxSelectOverlay(QWidget):
    """框选覆盖窗：底图 1:1、无边框、置顶。"""

    def __init__(self, rec, sel):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.rec = rec
        self.sel = sel
        self._p1 = None
        self._p2 = None
        self._drag = False
        self._done = False
        f = sel.get("frame")
        h, w = f.shape[:2]
        self._fw, self._fh = int(w), int(h)
        import numpy as np
        arr = np.ascontiguousarray(f)
        qi = QImage(arr.data, self._fw, self._fh, int(arr.strides[0]),
                    QImage.Format.Format_BGR888)
        self._pix = QPixmap.fromImage(qi.copy())
        self.resize(self._fw, self._fh)
        try:
            px, py = sel.get("pos") or (0, 0)
            self.move(int(px), int(py))
        except Exception:
            self.move(0, 0)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._hint = str(sel.get("hint") or "")

    def paintEvent(self, e):
        # PyQt6 里槽内未捕获异常 = qFatal→abort(整个进程没),所以绘制全程兜住
        try:
            self._paint_impl()
        except Exception:
            pass

    def _paint_impl(self):
        from PyQt6.QtCore import QRect
        p = QPainter(self)
        p.drawPixmap(0, 0, self._pix)
        msg = "拖框选择（松开=确认，回车也行）　Esc/右键=取消"
        if self._hint:
            msg += "　" + self._hint
        p.fillRect(QRect(0, 0, self._fw, 24), QColor(0, 0, 0, 160))
        p.setPen(QPen(QColor(255, 255, 255)))
        p.drawText(QRect(8, 0, self._fw - 16, 24),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, msg)
        if self._p1 and self._p2:
            r = QRect(self._p1, self._p2).normalized()
            p.setPen(QPen(QColor(0, 120, 215), 2))
            p.drawRect(r)
            p.setPen(QPen(QColor(255, 255, 0)))
            p.drawText(r.adjusted(5, 3, 0, 0),
                       Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                       "%dx%d" % (r.width(), r.height()))
        p.end()

    def mousePressEvent(self, e):
        try:
            if e.button() == Qt.MouseButton.RightButton:
                self._finish(None)
                return
            if e.button() == Qt.MouseButton.LeftButton:
                self._drag = True
                self._p1 = e.position().toPoint()
                self._p2 = self._p1
                self.update()
        except Exception:
            pass

    def mouseMoveEvent(self, e):
        try:
            if self._drag:
                self._p2 = e.position().toPoint()
                self.update()
        except Exception:
            pass

    def mouseReleaseEvent(self, e):
        try:
            if self._drag:
                self._drag = False
                self._p2 = e.position().toPoint()
                self.update()
                self._confirm()
        except Exception:
            pass

    def keyPressEvent(self, e):
        try:
            k = e.key()
            if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._confirm()
            elif k == Qt.Key.Key_Escape:
                self._finish(None)
        except Exception:
            pass

    def _confirm(self):
        try:
            self._confirm_impl()
        except Exception:
            pass

    def _confirm_impl(self):
        from PyQt6.QtCore import QRect
        if not (self._p1 and self._p2):
            return
        r = QRect(self._p1, self._p2).normalized()
        x = max(0, min(r.left(), self._fw))
        y = max(0, min(r.top(), self._fh))
        x2 = max(0, min(r.right() + 1, self._fw))
        y2 = max(0, min(r.bottom() + 1, self._fh))
        w, h = x2 - x, y2 - y
        if w <= 0 or h <= 0:
            return
        self._finish((x, y, w, h))

    def _finish(self, rect):
        if self._done:
            return
        self._done = True
        try:
            self.sel["result"] = rect
            self.sel["done"] = True
        except Exception:
            pass
        self.close()

    def closeEvent(self, e):
        if not self._done:                       # 用户点X/被系统关 = 取消
            self._done = True
            try:
                self.sel["result"] = None
                self.sel["done"] = True
            except Exception:
                pass
        try:
            super().closeEvent(e)
        except Exception:
            pass


def install_box_select(rec, ctx=None):
    """装一个 80ms 轮询：后端要框选时挂 rec._qt_sel，这里弹覆盖窗。
    必须保持返回值的引用（timer 挂在它身上），否则会被回收。"""
    from PyQt6.QtCore import QTimer
    holder = QObject()
    state = {"seq": None, "win": None}

    def _tick():
        try:
            sel = getattr(rec, "_qt_sel", None)
            if state["win"] is not None:
                try:
                    if state["win"].isVisible():
                        return
                except Exception:
                    pass
                state["win"] = None
            if not isinstance(sel, dict) or sel.get("done"):
                return
            if sel.get("seq") == state["seq"]:
                return
            state["seq"] = sel.get("seq")
            w = _BoxSelectOverlay(rec, sel)
            state["win"] = w
            sel["taken"] = True                  # 告诉后端"已接手"，后端据此不再退回 cv2
            w.show()
            w.raise_()
            w.activateWindow()
            w.setFocus()
        except Exception:
            pass

    tm = QTimer(holder)
    tm.setInterval(80)
    tm.timeout.connect(_tick)
    tm.start()
    holder._tm = tm
    holder._tick = _tick
    holder.state = state          # 自测/排障用：能看到当前覆盖窗实例
    return holder
