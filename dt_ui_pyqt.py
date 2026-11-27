# -*- coding: utf-8 -*-
"""
★★【唯一界面入口】★★
  所有按钮 / 布局 / 点击 / 文案改动，只改本文件 + ui_common.py + ui_pages/*。
  不要再回 dt_main.py 改 cv2 老面板（那是引擎，不是界面）。
  引擎层改动（判定 / 按键 / 巡路 / 打怪 / 停止逻辑）才去 dt_main.py。

DeskTools 新UI 主程序 (PyQt6) —— 严格照 ui-design/index.html 的 Win10 浅色稿

结构（与设计稿一致）:
  顶部 TabControl（6 页，图标在上文字在下，选中白底 + 蓝顶线）
  中间 内容区（每页独立 QScrollArea，可滚动）
  底部 固定栏（左 1/3：绿「运行」+ 红「停止」+ 状态灯；右 2/3：运行日志）

线程模型:
  T0 UI 主线程 / T1 BotWorker 后台 / T2 各页 QTimer 刷小地图
后端同进程直连 dt_main.MinimapRouteRecorder，无桥。dt_main.py 不修改。
"""
import os
import sys
import html
import time


def _hide_console_win():
    """★[2026-10-28 22:50 用户「重启时的黑框能隐藏不」] 隐藏自己的控制台(cmd黑框)。
    进程一起来就藏(SW_HIDE),控制台还在所以 print/日志照常,只是看不见窗口。
    BAT 里的 -WindowStyle Hidden 是第一道,这里是兜底(防止某些系统上 RunAs 忽略 WindowStyle)。"""
    try:
        import ctypes
        _h = ctypes.windll.kernel32.GetConsoleWindow()
        if _h:
            ctypes.windll.user32.ShowWindow(_h, 0)   # 0 = SW_HIDE
    except Exception:
        pass


_hide_console_win()

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QStackedWidget, QToolButton, QButtonGroup, QScrollArea, QLabel, QFrame,
    QSizePolicy, QMessageBox, QGraphicsDropShadowEffect,
    # [2026-10-27] _HintFloat 置顶提示浮窗要用 QWidget / QVBoxLayout
    QWidget, QVBoxLayout,
    # [2026-10-26 修闪退] _build_bottombar 里用了 QPushButton 但没导入 →
    #   NameError: name 'QPushButton' is not defined → MainWindow 构造失败 → 双击就闪退。
    QPushButton,
    # [2026-10-26 修"日志文字挤成一团"] 运行日志改用只读 QTextEdit（内部滚动）
    QTextEdit,
)
from PyQt6.QtCore import Qt, QSize, QPoint, QByteArray, QTimer, QEvent
from PyQt6.QtGui import QPainter, QPixmap, QIcon, QColor, QFont, QFontMetrics, QPainterPath, QImage, QLinearGradient, QBrush
from PyQt6.QtSvg import QSvgRenderer

# ★★[2026-11-16 用户「Qt6Core.dll就是这个问题出的事,能解决不」·槽异常免疫补丁]
#   崩溃转储取证(当天32次硬崩,全部 0xc0000409 @ Qt6Core.dll+0x1bbd8, fastfail子型=7,
#   崩溃线程各不相同、栈上带 Qt6Core/QtGui 帧, faulthandler 一律没抓到——fastfail 跳过异常过滤器):
#   这就是 PyQt6(≥6.4)的设计——【槽函数里未捕获的 Python 异常直接 qFatal→abort】。
#   本文件 10-27 注释早已自认此机制(当时只防了 rec=None 一例)。今天这套崩法把输入法宿主
#   (ctfmon/TextInputHost)都带崩过一回, 表现成"电脑打字卡死"。
#   修=单点补丁 pyqtBoundSignal.connect: 一切被连接的槽(含lambda/部分函数)自动包一层
#   try/except——异常照旧完整落 crash.log(带traceback), 但进程不再被一个槽的小错带走。
#   已验: pyqtBoundSignal.connect 可安全替换; str形式(Qt元类型连接)与已包过的不重复包。
_DT_GUARD_HIT = [0]


def _dt_slot_crash_log(tag, tb_text):
    try:
        _fp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'crash.log')
        with open(_fp, 'a', encoding='utf-8') as _f:
            _f.write("\n===== 槽异常已兜住 %s %s =====\n%s\n" % (
                tag, time.strftime('%Y-%m-%d %H:%M:%S'), tb_text))
    except Exception:
        pass


def _dt_safe_slot(fn):
    if not callable(fn) or isinstance(fn, str) or getattr(fn, '_dt_safe', False):
        return fn

    # ★★[2026-11-18 修·面板确定/取消全失灵的根] 原包装层 def _w(*a,...) 什么都接收,
    #   破坏了 PyQt 的"按被连函数签名截断信号参数"语义:
    #   clicked(bool) → 包装层全收 → 转发 dlg.accept(False) → TypeError: accept(self):
    #   too many arguments → 被 11-16 补丁自己吞掉 → 对话框不关/值不落盘,
    #   而标题栏X走系统消息不受影响 = 用户看到的"只有X能用"。
    #   crash.log 实锤: 每次 accept/reject 都是 TypeError: too many arguments。
    #   修=精准重试: TypeError 且消息为 "too many arguments" 时逐个剥掉位置参数再试
    #   (手工还原 PyQt 的签名截断语义); 其余 TypeError/异常照旧兜住落盘, 不吞不改。
    #   (inspect.signature 对 PyQt 绑定方法取不到签名 → 不能走静态截断, 只能动态重试。)
    def _w(*a, _fn=fn, **k):
        _aa = a
        while True:
            try:
                return _fn(*_aa, **k)
            except TypeError as _te:
                if 'too many arguments' in str(_te) and _aa:
                    _aa = _aa[:-1]       # 剥一个位置参数重试(=PyQt 原生截断)
                    continue
                import traceback as _tb
                _DT_GUARD_HIT[0] += 1
                try:
                    sys.stderr.write("[槽异常已兜住(第%d次)] %s\n" % (_DT_GUARD_HIT[0], _tb.format_exc()))
                except Exception:
                    pass
                _dt_slot_crash_log("hit#%d" % _DT_GUARD_HIT[0], _tb.format_exc())
                return None
            except Exception:
                import traceback as _tb
                _DT_GUARD_HIT[0] += 1
                try:
                    sys.stderr.write("[槽异常已兜住(第%d次)] %s\n" % (_DT_GUARD_HIT[0], _tb.format_exc()))
                except Exception:
                    pass
                _dt_slot_crash_log("hit#%d" % _DT_GUARD_HIT[0], _tb.format_exc())
                return None
    try:
        _w.__name__ = getattr(fn, '__name__', 'slot')
        _w.__doc__ = getattr(fn, '__doc__', None)
    except Exception:
        pass
    _w._dt_safe = True
    return _w


try:
    from PyQt6.QtCore import pyqtBoundSignal as _DT_BSIG

    if not getattr(_DT_BSIG.connect, '_dt_patched', False):
        _dt_orig_connect = _DT_BSIG.connect

        def _dt_connect(self, slot, *a, **k):
            return _dt_orig_connect(self, _dt_safe_slot(slot), *a, **k)
        _dt_connect._dt_patched = True
        _DT_BSIG.connect = _dt_connect
except Exception:
    pass   # 兜不住则维持原行为(补丁失败绝不允许自身把启动弄崩)


from ui_common import QSS, BotWorker, PageCtx, icon, button, H, V, label
from ui_pages import load_pages


# ==========================================================================
# 后端占位（修 0xc0000409 闪退，2026-10-26）
# --------------------------------------------------------------------------
# 起因：为了让"UI 先显示、后端后台加载"，MainWindow 会先拿到 rec=None。
# 但页面 builder 把 rec 闭包捕获进各自的 lambda / QTimer 槽里 —— rec=None 时：
#   · home.py 的 `QTimer.singleShot(1000, lambda: setattr(rec, "_anchor_score_req", True))`
#   · 各页按钮 `lambda: rec._open_perf_dialog()` …
# 一旦槽函数里抛出 AttributeError，**PyQt6 会走 qFatal → abort**，
#   Windows 上表现为 异常代码 0xc0000409 (BEX64)、错误模块 Qt6Core.dll，
#   **没有 Python traceback、crash.log 里也什么都没有** = 用户看到的"双击闪一下就没了"。
#   （已用最小用例复现：槽里 setattr(None,...) → 进程无输出直接死）
#
# 解法：给 UI 一个"可变占位槽"而不是 None。页面闭包捕获的是这个槽对象本身，
#   后端在后台线程加载完后 attach 进来，之后所有属性访问自动转发到真后端；
#   未加载期间任何属性访问/调用都返回安全空壳，**绝不抛异常** → 槽里就不会 abort。
# 这样 6 个页面的代码一行都不用改。
# ==========================================================================
class _NullBackend(object):
    """后端未就绪时的安全空壳：取属性/调用/迭代/取长度全都不抛异常。

    刻意【不】实现 __float__ / __getitem__：让真正要做数值换算的代码
    （如 tick_minimap 里 float(pos[0])）照常抛异常，由调用方已有的 try 兜住，
    宁可这一帧不画，也不把点画到 (0,0)。
    """
    __slots__ = ()

    def __getattr__(self, name):
        return _NullBackend()

    def __call__(self, *a, **k):
        return None

    def __bool__(self):
        return False

    def __iter__(self):
        return iter(())

    def __len__(self):
        return 0

    # 常见的 dict 风格调用（页面里 getattr(rec,'xxx',None) or {} 之后会用到）
    def get(self, *a, **k):
        return None

    def keys(self):
        return ()

    def items(self):
        return ()

    def values(self):
        return ()


class RecSlot(object):
    """后端占位槽：先给 UI 一个不崩的壳，后端加载完 attach 进来。"""
    _NULL_MARK = True
    # ★[2026-10-27] 挂载前设置的【请求标志】白名单(attach 时回灌给真后端);
    #   刻意不含 _field_values 等数据字段——回灌会覆盖后端自己的配置。
    _PENDING_REQ_KEYS = ("_slot_frame_req", "_bar_tpl_req", "_gate_cap_req",
                         "_hpmp_pick_req", "_hpmp_len_req", "_hpmp_auto_req",
                         "_precise_req", "_f4_req", "_tri_cap_req", "_selmap_req",
                         "_anchor_score_req", "_panel_restore_req", "_al_open_rec_req",
                         "_al_pick_game_req", "_al_pick_acct_req",
                         "_al_recipe_import_req", "_al_recipe_export_req",
                         # [2026-10-30] 新UI「自动登录」勾选框(请求式:UI只置标志,后端主循环消费)
                         "_al_enable_on_req", "_al_enable_off_req",
                         # [2026-10-30 11:36/12:25] 自动捡物:描点采集请求/保存到当前方案请求
                         "_pick_cap_req", "_pickup_save_req", "_pick_poly_req",
                         "_cfg_backup_export_req", "_cfg_backup_import_req",
                         "_lie_alarm_pick_req", "_lie_alarm_clear_req", "_lie_alarm_rm_req",
                         "_lie_alarm_shot_req", "_lie_alarm_poly_req", "_lie_alarm_snd_req",
                         # [2026-11-25] 地图报警:截图/清空请求(启动几秒内点击不丢,attach时回灌)
                         "_mchk_shot_req", "_mchk_clear_req",
                         "_chat_ocr_toggle_req",
                         # [2026-10-30] 血条/伤害数字录制请求(抓图+cv2框选窗必须在后端主循环跑)
                         "_vital_cap_req",
                         # [2026-10-30 20:50] 实时视野窗:开/关(后端按10fps打包裁剪帧,UI只读payload)
                         "_vision_req",
                         # [2026-10-28] 蘑菇公主测谎模块档位请求(启动几秒内点开关不丢)
                         "_lp_mode_req")

    # ★[2026-11-04 16:51 用户「关联窗为什么不存档」]后端还没加载时点"关联窗"改的值只落在占位槽上,
    #   attach 后不回灌 → 后端还是旧值,写盘自然写旧的(表现=改了没生效/不存档)。
    #   这几个是"量级小的标量设置",回灌不会覆盖后端配置,和 _field_values 那种整包数据不是一回事。
    # ★[2026-11-04 19:19 用户「发键记忆最后一次选择,记在磁盘上」] `_key_inject_mode` 也加进来:
    #   后端没加载完时在药品页改的发键方式只落在占位槽上,原来 attach 后不回灌 → 重启回旧值。
    _PENDING_DATA_KEYS = ("_mon_pool_win", "_vital_pool_win", "_key_inject_mode",
                          # [2026-11-06] 原地打怪独占开关:后端没加载完时勾/取消,attach 后必须回灌,
                          #   否则窗口显示已取消、后端还是旧值=运行仍走原地打怪(用户实锤)。
                          "_inplace_enabled",
                          # [2026-11-17] 两个失帧值也补进回灌:占位期改的失帧清怪/失帧换怪原来
                          #   静默丢(attach 后后端还是默认值), 与关联窗同款补回灌+补写盘。
                          "_flat_lock_miss_max", "_vital_miss_max")

    def __init__(self):
        object.__setattr__(self, "_src", None)

    # ── 给启动方用 ──
    def attach(self, src):
        object.__setattr__(self, "_src", src)
        # ★[2026-10-27 修"启动几秒内点按钮请求被吞"] 后端是后台线程加载的,加载完成前点击的
        #   按钮:setattr 只存在占位槽上(旧行为"不自动回灌")→请求永远不到后端,现象=点了没反应。
        #   现在:挂载后把【已知请求标志】白名单回灌给真后端(只回灌请求,绝不回灌_field_values
        #   这类数据,否则会覆盖后端自己的配置)。
        try:
            for _k in RecSlot._PENDING_REQ_KEYS:
                if _k in self.__dict__:
                    _v = self.__dict__.get(_k)
                    try:
                        setattr(src, _k, _v)
                    except Exception:
                        pass
            # ★[2026-11-04 16:51]占位期改过的标量设置也回灌,并顺手补一次写盘(否则重启就回旧值)
            for _k in RecSlot._PENDING_DATA_KEYS:
                if _k in self.__dict__:
                    try:
                        _v = self.__dict__.get(_k)
                        if _k == "_inplace_enabled" and hasattr(src, "_set_inplace_enabled"):
                            # 独占开关有唯一写入口:回灌也走它(关时顺带清会话/拉回残留)
                            src._set_inplace_enabled(bool(_v), "占位槽回灌")
                        else:
                            setattr(src, _k, _v)
                        if _k == "_mon_pool_win":
                            src._save_mon_pool_win()
                        elif _k == "_flat_lock_miss_max":
                            src._save_flat_miss_max()
                        elif _k == "_vital_miss_max":
                            src._save_vital_miss_max()
                        elif _k == "_key_inject_mode":
                            src._save_input_config()      # ★[19:19]占位期改的发键方式补写盘
                    except Exception:
                        pass
        except Exception:
            pass

    def ready(self):
        return object.__getattribute__(self, "_src") is not None

    # ── 转发 ──
    def __getattr__(self, name):
        # 只处理"正常查不到"的名字（_src/attach/ready 都在 __dict__ / 类里，不会走到这）
        src = object.__getattribute__(self, "_src")
        if src is None:
            return _NullBackend()
        return getattr(src, name)

    def __setattr__(self, name, value):
        if name == "_src":
            object.__setattr__(self, name, value)
            return
        src = self.__dict__.get("_src")
        if src is None:
            # 后端还没加载：暂存在槽上（不报错），加载完不自动回灌（那些多是请求标志位，丢了无妨）
            object.__setattr__(self, name, value)
            return
        try:
            setattr(src, name, value)
        except Exception:
            pass


# 页签名 -> 图标
_TAB_ICON = {
    "首页": "home", "特征录制": "feature", "打怪": "fight",
    "药品": "potion", "聊天": "chat", "测谎": "lie",
}


def _svg_icon(svg_inner, stroke="#1f1f1f", size=11):
    """把内联 SVG 渲染成 QIcon（用于窗口按钮）。"""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           'stroke="%s" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">%s</svg>'
           % (stroke, svg_inner))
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


def _logo_pixmap(size=15):
    """设计稿 favicon：蓝圆角方块 + 白圆点。"""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           '<rect x="3" y="3" width="18" height="18" rx="3" fill="#0078d4"/>'
           '<circle cx="12" cy="12" r="3.4" fill="white"/></svg>')
    try:
        r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r.render(p)
        p.end()
        return pm
    except Exception:
        return QPixmap(size, size)


class TitleBar(QWidget):
    """设计稿 38px 白底标题栏：图标 + 标题 + 最小化/最大化/关闭；可拖拽。"""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("titlebar")
        self.setFixedHeight(38)
        self._drag = None
        h = H(spacing=8, margins=(12, 0, 0, 0))
        ic = QLabel()
        ic.setFixedSize(15, 15)
        ic.setPixmap(_logo_pixmap(15))
        h.addWidget(ic)
        t = QLabel("DeskTools 控制面板")
        t.setObjectName("titleTxt")
        h.addWidget(t)
        h.addStretch(1)
        for kind, inner in (
            ("min", '<path d="M5 12h14"/>'),
            ("max", '<rect x="5" y="5" width="14" height="14" rx="1.5"/>'),
            ("close", '<path d="M6 6l12 12M18 6L6 18"/>'),
        ):
            b = QToolButton()
            b.setObjectName("wb" + kind.capitalize())
            b.setIcon(_svg_icon(inner))
            b.setIconSize(QSize(11, 11))
            b.clicked.connect(lambda _=False, k=kind: self._on_winbtn(k))
            h.addWidget(b)
        self.setLayout(h)

    def _on_winbtn(self, kind):
        if kind == "min":
            self.win.showMinimized()
        elif kind == "close":
            try:
                self.win._ui_mark("点[关闭窗]")   # [F2 观测] 关窗瞬间=闪退最爱对齐的一刻
            except Exception as _e:
                print("[UI动作打点失败·不影响关窗] %r" % (_e,))
            self.win.close()
        else:
            if self.win.isMaximized():
                self.win.showNormal()
                self.win.resize(720, 900)
            else:
                self.win.showMaximized()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.win.geometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            self.win.move(e.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag = None
        super().mouseReleaseEvent(e)


class _CenterToast(QLabel):
    """★[2026-11-03 15:03 用户定稿]运行/结束状态提示(离屏渲染+等比缩放):
    文字先离屏渲染(微软雅黑粗体+白色描边),再【等比缩放到正好350px宽】——
    不依赖任何字体度量(QFontMetrics在用户机器上曾把88px标定成49px),宽度永远精确、绝不变形。
    X=屏居中, Y=屏上边缘向下80px; 运行中=绿(sticky常驻,_running驱动) / 结束运行=红(3秒消失)。
    纪律同 _HintFloat: 独立顶层 + 不抢焦点(WA_ShowWithoutActivating) + 置顶 + 鼠标穿透。"""
    _TARGET_W = 233   # ★[15:13 用户定]350 留 2/3=233px(「整体减少1/3」)

    def __init__(self, text, color, ref_win=None, sticky=False):
        super().__init__(None)          # 独立顶层(无parent)
        self.setWindowTitle("DTToast")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)   # 透明背景
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)   # 不抢焦点
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # 鼠标穿透
        self._sticky = bool(sticky)
        self.setPixmap(self._render_text(text, QColor(color)))
        # ★[15:14 用户定]运行中加"流光"特效: 亮带每1.4秒从左向右扫过文字(体现"在动")。
        #   仅常驻模式开;20fps 轻量 QTimer(每帧只画一次渐变), 在 Qt 线程, 不碰识别。
        self._fx_t = 0.0
        self._fx = None
        if self._sticky:
            self._fx = QTimer(self)
            self._fx.timeout.connect(self._flow_tick)
            self._fx.start(50)
        self.setFixedSize(self.pixmap().size())
        try:
            _scr = ref_win.screen() if ref_win is not None else None
        except Exception:
            _scr = None
        try:
            from PyQt6.QtWidgets import QApplication as _QA
            _g = (_scr or _QA.primaryScreen()).availableGeometry()
        except Exception:
            _g = ref_win.screen().availableGeometry() if ref_win is not None else None
        if _g is not None:
            # ★用户定:X=屏居中, Y=屏上边缘向下80px(不要正中间)
            self.move(_g.center().x() - self.width() // 2, _g.top() + 40)   # ★[15:13 用户定]上移40px

    @staticmethod
    def _render_text(text, color, target_w=_TARGET_W):
        """离屏渲染: 100px字号画白描边字 → 按墨迹精确裁剪 → 等比缩放到 target_w 宽"""
        px = 100
        f = QFont("Microsoft YaHei")
        f.setBold(True)
        f.setPixelSize(px)
        fm = QFontMetrics(f)
        stroke = max(2, px // 24)
        pad = stroke + 4
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        pm = QPixmap(max(8, tw + pad * 2), max(8, th + pad * 2))
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setFont(f)
        x0, y0 = pad, pad + fm.ascent()
        p.setPen(QColor(255, 255, 255))
        for dx in (-stroke, 0, stroke):
            for dy in (-stroke, 0, stroke):
                if dx or dy:
                    p.drawText(x0 + dx, y0 + dy, text)
        p.setPen(color)
        p.drawText(x0, y0, text)
        p.end()
        # ★★[15:04 用户实测修正] 不能用字体度量算裁剪框——用户机器上度量虚大,
        #   裁剪窗过大 → 缩放后字只有49px(用户要求350px)。改为扫描实际墨迹(alpha>0包围盒)。
        img = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32)
        _w, _h = img.width(), img.height()
        _stride = img.bytesPerLine()
        _ptr = img.constBits()
        _ptr.setsize(img.sizeInBytes())
        _buf = bytes(_ptr)
        minx, miny, maxx, maxy = _w, _h, -1, -1
        for _y in range(_h):
            _base = _y * _stride
            _row = _buf[_base + 3:_base + _w * 4:4]        # 每像素BGRA第4字节=alpha
            if not _row:
                continue
            _first = next((i for i, a in enumerate(_row) if a), None)
            if _first is None:
                continue
            _last = len(_row) - 1 - next((i for i, a in enumerate(reversed(_row)) if a), 0)
            if _first < minx:
                minx = _first
            if _last > maxx:
                maxx = _last
            if _y < miny:
                miny = _y
            if _y > maxy:
                maxy = _y
        if maxx < 0 or maxy < 0 or maxx < minx or maxy < miny:
            crop = pm
        else:
            crop = pm.copy(max(0, minx - 1), max(0, miny - 1),
                           min(_w, maxx - minx + 3), min(_h, maxy - miny + 3))
        # ★等比缩放到目标宽(高度按同一比例手算,不用KeepAspectRatio以免取整偏差)
        if crop.width() > 0:
            nh = max(1, int(round(crop.height() * float(target_w) / crop.width())))
            crop = crop.scaled(target_w, nh,
                               Qt.AspectRatioMode.IgnoreAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        # ★[15:13 用户定]文字半透明: 以 55% 不透明度整体重绘(字芯+白描边一起变淡)
        try:
            _soft = QPixmap(crop.size())
            _soft.fill(Qt.GlobalColor.transparent)
            _p2 = QPainter(_soft)
            _p2.setOpacity(0.75)   # ★[15:27 用户定]透明度25%(原55%太透)
            _p2.drawPixmap(0, 0, crop)
            _p2.end()
            crop = _soft
        except Exception:
            pass
        return crop

    def _flow_tick(self):
        self._fx_t = (self._fx_t + 0.055) % 1.4
        self.update()   # 触发重绘(流光前进一格)

    def paintEvent(self, ev):
        p = QPainter(self)
        _pm = self.pixmap()
        if _pm is not None:
            p.drawPixmap(0, 0, _pm)
            if self._sticky:
                # 流光高光: CompositionMode_SourceAtop → 只落在文字像素上,背景不受影响
                try:
                    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
                    _w, _h = self.width(), self.height()
                    _band = max(24.0, _w * 0.3)
                    _cx = (self._fx_t / 1.4) * (_w + _band * 2) - _band
                    grad = QLinearGradient(_cx - _band, 0.0, _cx + _band, float(_h))
                    grad.setColorAt(0.0, QColor(255, 255, 255, 0))
                    grad.setColorAt(0.5, QColor(255, 255, 255, 95))
                    grad.setColorAt(1.0, QColor(255, 255, 255, 0))
                    p.fillRect(0, 0, _w, _h, QBrush(grad))
                except Exception:
                    pass

    def show_for(self, ms=3000):
        """显示 ms 毫秒后自动消失(结束运行=3秒)"""
        self.show()
        if ms and ms > 0:
            QTimer.singleShot(int(ms), self.close)

    def show_sticky(self):
        """常驻显示(运行中:只要在运行就不消失),由外部 close() 关掉"""
        self.show()

class _HintFloat(QWidget):
    """屏幕顶部的独立置顶提示浮窗（接后端 _flash_hint）。

    [2026-10-27 用户定] "提示的文字，你要让他置顶，不要在游戏后面放着"

    ★为什么独立浮窗: 主面板是普通窗, 游戏全屏/前台时会把面板压在后面 → 提示看不见。
    ★为什么不抢焦点: 录制中游戏必须待在前台; 提示窗一激活就把游戏压后台 →
      键鼠进不了游戏(用户2026-10-22就因此禁用过 tk 提示窗)。
      做法 = Tool(不在任务栏) + Frameless + WindowStaysOnTopHint + 透明穿透鼠标。
    """

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput   # 鼠标穿透, 绝不挡游戏操作
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        # ★★[2026-10-27 修"按F5后人物动不了"] Qt 的 QWidget.show() 默认会【激活窗口】
        #   (=抢焦点), 把游戏压到后台 → 键鼠进不了游戏, 用户看到的就是
        #   "点过游戏窗口, 一按 F5 人物就动不了, 要再点一次窗口才行"。
        #   WA_ShowWithoutActivating = 显示但【不激活】(底层走 SW_SHOWNA),
        #   配合下面的"显示后把焦点还给原前台窗口"兜底, 彻底不抢焦点。
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("DeskToolsHint")
        _lay = QVBoxLayout(self)
        _lay.setContentsMargins(0, 0, 0, 0)
        self._lb = QLabel("")
        self._lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lb.setStyleSheet(
            "QLabel{background:#202020;color:#ffffff;font-size:16px;font-weight:bold;"
            "padding:8px 22px;border:2px solid #ffffff;border-radius:4px;}"
        )
        _lay.addWidget(self._lb)
        self._cur = ""

    def set_text(self, txt, center=None):
        # ★[2026-10-29 01:50 用户「点保存后，提示下文字在屏中，保存成功二秒消失」]
        #   center=True → 屏幕正中(后端 _flash_hint(..., center=True) 带的 _af_hint_center);
        #   center=False/None → 老行为(屏幕顶部居中),所有现有提示不受影响。
        txt = str(txt or "")
        _c = bool(center)
        if txt == self._cur and _c == getattr(self, "_center", None):
            return
        self._cur = txt
        self._center = _c
        self._lb.setText(txt)
        if txt:
            self.adjustSize()
            # 屏幕顶部居中(老面板 _flash_hint 就是屏幕左右中心顶部)
            # ★[2026-10-27 修"界面变大"] 优先用【主窗口所在屏幕】—— 原来自取 self.screen()
            #   在浮窗还没 show 过时可能解析到另一块缩放比不同的显示器,首次 show 触发
            #   整个应用重算屏幕/DPI(frameless fixed 主窗没跟上重排) → UI 等比放大截断。
            try:
                _g = None
                _mw = getattr(self, "_main_win", None)
                if _mw is not None:
                    _wh = _mw.windowHandle()
                    if _wh is not None and _wh.screen() is not None:
                        _g = _wh.screen().availableGeometry()
                if _g is None:
                    _sc = self.screen()
                    _g = _sc.availableGeometry() if _sc else None
                if _g is not None:
                    if self._center:
                        self.move(_g.center().x() - self.width() // 2,
                                  _g.center().y() - self.height() // 2)
                    else:
                        self.move(_g.center().x() - self.width() // 2, 8)
            except Exception:
                pass
            if not self.isVisible():
                # ① 记下当前前台窗口(通常就是游戏)
                _prev = None
                try:
                    import ctypes
                    _prev = int(ctypes.windll.user32.GetForegroundWindow() or 0) or None
                except Exception:
                    _prev = None
                self.show()
                # ② 兜底: 万一 show() 还是把焦点抢到自己身上(游戏被压后台),
                #    立刻把焦点还给原来的前台窗口 —— 保证"按 F5 就能直接移动人物"。
                if _prev:
                    try:
                        import ctypes
                        _now = int(ctypes.windll.user32.GetForegroundWindow() or 0)
                        if _now and _now != _prev and _now == int(self.winId()):
                            ctypes.windll.user32.SetForegroundWindow(_prev)
                    except Exception:
                        pass
            # 置顶靠 WindowStaysOnTopHint 就够了; 不再 raise_()(它会激活窗口=抢焦点)
        else:
            if self.isVisible():
                self.hide()


class MainWindow(QMainWindow):
    def __init__(self, rec):
        super().__init__()
        self.rec = rec
        self.setWindowTitle("DeskTools · 智能助手")
        self.setFixedSize(720, 900)
        # 1:1 还原设计稿：去掉系统原生标题栏，改用设计稿自带的 38px 白底标题栏
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)

        # ★★[2026-10-27 修"点打怪区后界面变大"] 现象：进打怪区编辑态后整个 UI(含38px自绘标题栏)
        #   等比放大约1.25x、右列被截断；退出编辑又恢复。窗口 setFixedSize(720,900) 物理尺寸没变，
        #   但内容被放大渲染 = 窗口的 devicePixelRatio(DPI缩放)在运行中被人改了
        #   (典型诱因：第二个顶层窗口(提示浮窗)首次 show 触发 Qt 对主窗重算屏幕/DPI，
        #    frameless+fixed 的窗在重算时没跟着重排原生尺寸 → 内容画大、窗口不变 → 截断)。
        #   守卫两层：
        #   ① 监听 屏幕/DPI 变化事件 → 写 debug.log(带时间点,复发时可对账) + 重新 setFixedSize
        #      强制原生窗口按新 DPI 重排 → 内容不再被裁剪放大；
        #   ② 提示浮窗定位改用【主窗口所在屏幕】(原来自取 screen() 可能落到另一块缩放比不同的
        #      显示器上,正是触发屏幕重算的引信)。
        self._dpr_seen = None
        self.installEventFilter(self)
        QTimer.singleShot(0, self._log_dpr_baseline)

        self._ctx = PageCtx(self._run_backend)
        self._workers = []

        central = QWidget()
        central.setObjectName("rootbg")
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 设计稿标题栏（图标 + 标题 + 最小化/最大化/关闭）
        root.addWidget(TitleBar(self))

        # ---------- 屏幕提示（接后端 _flash_hint）----------
        # [2026-10-27 对接] F5/F6 录制平台/梯子的反馈走的是后端 _flash_hint
        #   (设 _af_hint_text + _af_hint_until)。
        # ★★[2026-10-27 用户定] 面板里【不再显示提示条】——原来那条一录台子就冒出来，
        #   把面板布局顶得"抖一下"(面板尺寸固定，出现/消失导致内容整体位移)。
        #   现在只留【独立置顶浮窗】：屏幕顶部居中，浮在游戏画面上面，不动面板布局。
        #
        # 独立置顶浮窗: 屏幕顶部居中, 不抢焦点(避免把游戏压后台导致键鼠进不去)
        self._hint_float = _HintFloat()
        self._hint_float._main_win = self   # 浮窗定位用主窗口所在屏幕(见 __init__ 注释②)
        self._hint_timer = QTimer(self)
        self._hint_timer.setInterval(200)
        self._hint_timer.timeout.connect(self._tick_hint)
        self._hint_timer.start()

        # ---------- 页签栏 ----------
        self._tabbar = QWidget()
        self._tabbar.setObjectName("tabbar")
        self._tabbar.setStyleSheet(
            "QWidget#tabbar{background:#f0f0f0;border-bottom:1px solid #d0d0d0;}")
        th = H(spacing=2, margins=(10, 8, 10, 0))
        self._tab_group = QButtonGroup(self)
        self._tab_group.setExclusive(True)
        root.addWidget(self._tabbar)

        # ---------- 内容区（堆叠 + 滚动） ----------
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        pages = load_pages()
        for i, (name, builder) in enumerate(pages):
            try:
                w = builder(self.rec, self._ctx)
            except Exception as e:
                w = QLabel("页面[%s]加载失败: %r" % (name, e))
            sa = QScrollArea()
            sa.setWidgetResizable(True)
            sa.setFrameShape(QFrame.Shape.NoFrame)
            sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            sa.setWidget(w)
            self.stack.addWidget(sa)

            tb = QToolButton()
            tb.setObjectName("tab")
            tb.setText(name)
            tb.setIcon(icon(_TAB_ICON.get(name, "home"), "#444444", 17))
            tb.setIconSize(QSize(17, 17))
            tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tb.setCheckable(True)
            tb.setMinimumHeight(52)
            tb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._tab_group.addButton(tb, i)
            th.addWidget(tb)
            tb.clicked.connect(lambda _=False, idx=i: self.stack.setCurrentIndex(idx))

        self._tabbar.setLayout(th)
        if pages:
            self._tab_group.button(0).setChecked(True)

        # ---------- 底部固定栏 ----------
        root.addWidget(self._build_bottombar())

        # 设计稿窗口外观：1px 边框 + 投影（frameless 后自行绘制）
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 76))
        central.setGraphicsEffect(shadow)

        self.setCentralWidget(central)

    # ------------------------------------------------------------------
    def _build_bottombar(self):
        bb = QFrame()
        bb.setObjectName("bottombar")
        bh = H(spacing=12, margins=(14, 10, 14, 10))

        # ---- 左 33%：运行 / 停止 / 状态（竖排）----
        left = QWidget()
        left.setFixedWidth(226)
        lv = V(spacing=0)
        run = button("运行", lambda: self._on_run_clicked(), self._ctx,
                     style="run", icon_name="play")
        run.setMinimumHeight(38)
        stop = button("停止", lambda: self._on_stop_clicked(), self._ctx,
                      style="stop", icon_name="stopbox")
        stop.setMinimumHeight(38)
        lv.addWidget(run)
        lv.addSpacing(6)
        lv.addWidget(stop)
        lv.addSpacing(6)
        sl = H(spacing=6)
        sl.addSpacing(15)  # 整体向右移15px
        self._status_dots = []
        for _ in range(3):
            d = QFrame()
            d.setFixedSize(8, 8)
            d.setStyleSheet("background:#9a9a9a;border:none;border-radius:4px;")
            sl.addWidget(d)
            self._status_dots.append(d)
        self._status_lb = QLabel("待运行")
        self._status_lb.setStyleSheet("color:#555555;font-size:11.5px;")
        sl.addWidget(self._status_lb)
        sl.addStretch(1)
        lv.addLayout(sl)
        # ★[2026-11-16 夜 用户「学习日志放状态栏下面·停机运行都可见·累计次数+当前值」] 常驻副行(不过 _ulog 运行闸)
        self._learn_status_lb = QLabel("学习: —")
        self._learn_status_lb.setStyleSheet("color:#7a5a00;font-size:10.5px;")
        self._learn_status_lb.setWordWrap(False)
        lv.addSpacing(3)
        lv.addWidget(self._learn_status_lb)
        lv.addStretch(1)
        left.setLayout(lv)

        # ---- 竖分隔线 ----
        div = QFrame()
        div.setFixedWidth(1)
        div.setStyleSheet("background:#d0d0d0;border:none;")

        # ---- 右 67%：运行日志 ----
        right = QWidget()
        rv = V(spacing=0, margins=(12, 0, 0, 0))
        lh = H(spacing=6)
        ttl = QLabel("运行日志")
        ttl.setStyleSheet("font-size:12px;font-weight:600;color:#555555;")
        lh.addWidget(ttl)
        # 日志标签按钮（打怪/行为/异常/状态），可点击切换
        self._log_btns = []
        for i, txt in enumerate(["打怪", "行为", "异常", "状态"]):
            b = QPushButton(txt)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            # 直接用代码强制设置高度，覆盖全局QSS的min-height:38px
            b.setMinimumHeight(12)
            b.setMaximumHeight(12)
            b.setFixedHeight(12)
            b.clicked.connect(lambda checked, idx=i: self._switch_log_tab(idx))
            lh.addWidget(b)
            self._log_btns.append(b)
        # 默认选中第一个（打怪）
        self._log_tab_idx = 0
        self._log_btns[0].setChecked(True)
        self._update_log_tab_style()
        lh.addStretch(1)
        rv.addLayout(lh)
        rv.addSpacing(4)
        rv.addWidget(_log_lines(100, self.rec, lambda: getattr(self, '_log_tab_idx', 0)))
        rv.addStretch(1)
        right.setLayout(rv)

        bh.addWidget(left, 0)
        bh.addWidget(div, 0)
        bh.addWidget(right, 1)
        bb.setLayout(bh)
        return bb

    # ------------------------------------------------------------------
    def _dbg_log(self, msg):
        """写后端 debug.log（后端没起来就忽略）"""
        try:
            _fn = getattr(self.rec, "_debug_log", None)
            if callable(_fn):
                _fn(msg)
        except Exception:
            pass

    def _log_dpr_baseline(self):
        try:
            _wh = self.windowHandle()
            _dpr = float(_wh.devicePixelRatio()) if _wh else -1.0
            self._dpr_seen = _dpr
            _sc = _wh.screen() if _wh else None
            self._dbg_log("[DPI] 基线 dpr=%.3f screen=%s geom=%s"
                          % (_dpr, _sc.name() if _sc else "?",
                             _sc.geometry().getRect() if _sc else "?"))
        except Exception:
            pass

    def eventFilter(self, obj, ev):
        """★[2026-10-27 修"界面变大"] 监听屏幕/DPI变化：记录+重新断言固定尺寸。
        重新 setFixedSize 会让 Qt 按新 DPI 重排原生窗口尺寸 → 内容不会再被
        '画大但不放大窗口' 地裁剪。debug.log 里 [DPI] 行可对账触发时间点。"""
        try:
            _t = ev.type()
            _scr = getattr(QEvent.Type, "ScreenChangeInternal", None)
            _dprT = getattr(QEvent.Type, "DevicePixelRatioChange", None)
            if (_scr is not None and _t == _scr) or (_dprT is not None and _t == _dprT):
                _wh = self.windowHandle()
                _dpr = float(_wh.devicePixelRatio()) if _wh else -1.0
                if self._dpr_seen is None or abs(_dpr - self._dpr_seen) > 1e-3:
                    self._dbg_log("[DPI] 变化! %.3f -> %.3f (event=%s) → 重新断言 720x900"
                                  % (self._dpr_seen if self._dpr_seen is not None else -1,
                                     _dpr, _t))
                    self._dpr_seen = _dpr
                self.setFixedSize(720, 900)
                self.update()
        except Exception:
            pass
        return super().eventFilter(obj, ev)

    # ------------------------------------------------------------------
    def _tick_hint(self):
        """轮询后端的屏幕大字提示(_flash_hint 设的 _af_hint_text)并显示到【置顶浮窗】。

        [2026-10-27 对接] 后端 _flash_hint(text, ms) 设:
            self._af_hint_text   = 文本
            self._af_hint_until  = 到期时间戳(ms=0 → 1e18 常驻)
        主循环会把过期的提示清空(_af_hint_text 置空)。这里只读不改, 免得两边打架。

        例: F5 录制平台 → _flash_hint("录制平台", 0) → 浮窗常驻显示"录制平台"
            再按 F5 结束 → _flash_hint("结束录制", 2000) → 显示2秒后自动消失

        ★[2026-10-27 用户定] 面板内不再显示提示条(会顶得面板"抖一下") → 只剩浮窗。
        ★诊断: 提示出现时把当前前台窗口标题记进 debug.log, 下次再出"抢焦点"可直接对账。
        """
        try:
            self._refresh_learn_status()   # ★[2026-11-16夜 用户]状态栏下面"学习累计次数+当前值"常驻副行(运行/停机都刷)
            # ★[2026-11-02 22:48 用户定稿]运行/结束状态大字提示消费:
            #   后端置 _ui_toast_req=(文字,颜色,序号) → 屏幕正中心透明大字2秒消失。
            try:
                _treq = getattr(self.rec, "_ui_toast_req", None)
                if isinstance(_treq, (tuple, list)) and len(_treq) >= 3 \
                        and int(_treq[2]) != int(getattr(self, "_toast_seq", -1)):
                    self._toast_seq = int(_treq[2])
                    try:
                        _tw = _CenterToast(str(_treq[0]), str(_treq[1]), self, sticky=False)
                        # ★★[23:06 修"字没出来"真凶]无parent窗口在Python引用丢失后立即销毁——
                        #   局部变量_tw出作用域=窗瞬间没了(弹了等于没弹)。必须持有引用。
                        self._toast_ref = _tw
                        _tw.show_for(3000)   # ★[13:57 用户定]结束运行=显示3秒后消失
                        QTimer.singleShot(3100, lambda: setattr(self, "_toast_ref", None))
                        print("[状态提示] 已弹出: %s %s (seq=%d)" % (_treq[0], _treq[1], int(_treq[2])))
                    except Exception as _te:
                        print("[状态提示] 弹出失败: %r" % (_te,))
                # ★[23:06 用户定稿]底部状态实时跟随挂机状态(对接F12/按钮/异常停所有路径):
                #   运行中=绿点"运行中" / 已结束=灰点"已结束"
                try:
                    _rn = bool(getattr(self.rec, "_running", False))
                    if _rn != getattr(self, "_last_run_state", None):
                        self._last_run_state = _rn
                        self._set_running_status(_rn)
                        # ★[2026-11-03 13:57 用户定]运行中=绿字常驻浮窗(只要在运行就不消失);
                        #   结束=先关常驻绿字,红色"结束运行"由 _ui_toast_req 弹3秒。
                        try:
                            if _rn:
                                self._run_float = _CenterToast("运行中", "#00c853", self, sticky=True)
                                self._run_float.show_sticky()
                                print("[状态提示] 运行中常驻显示(微软雅黑20号,X居中,Y=屏顶+80)")
                            else:
                                _rf = getattr(self, "_run_float", None)
                                if _rf is not None:
                                    try:
                                        _rf.close()
                                    except Exception:
                                        pass
                                    self._run_float = None
                        except Exception:
                            pass
                except Exception:
                    pass
            except Exception as _te:
                print("[状态提示] 消费异常: %r" % (_te,))
            # ★[2026-10-27 修"校准点不进"] 校准/框选前面板被最小化移开(防挡游戏抓屏),
            #   校准退出/失败时后端置 _panel_restore_req → 这里把面板还原回来。
            #   注意用 `is True` 判:后端未加载时 RecSlot 空壳会返回 shell 对象(真值)。
            if getattr(self.rec, "_panel_restore_req", False) is True:
                try:
                    self.rec._panel_restore_req = False
                except Exception:
                    pass
                try:
                    self.showNormal()
                except Exception:
                    pass
            # ★[2026-10-27 用户定稿"按X跳出来是否保存 是或否"] 后端在确认态会置 _f4_x_ask
            #   → 这里弹【是/否】对话框(键盘在校准画布上收不到,只有F4热键和鼠标可靠,
            #   所以弹窗是第二保险;画布上也有是/否按钮可点)。
            if getattr(self.rec, "_f4_x_ask", False) is True:
                try:
                    self.rec._f4_x_ask = False
                except Exception:
                    pass
                if getattr(self, "_f4_ask_dlg", None) is not None:
                    pass   # 已有确认框挂着,不重复弹
                else:
                  try:
                    from PyQt6.QtWidgets import QMessageBox
                    from PyQt6.QtGui import QGuiApplication
                    from PyQt6.QtCore import Qt
                    # ★★[2026-10-27 修"要点两次X才见确认框"] 两个根因:
                    #   ①QMessageBox(self)的parent=主面板,校准前面板被【最小化】→
                    #     子对话框跟随最小化=第一次弹了但看不见;
                    #   ②后端点X后重建+SW_SHOW显示校准窗=屏幕上"还有一个"。
                    #   修:①对话框【无parent】独立顶层(不随面板最小化消失);
                    #      ②非阻塞show+信号回填answer(不再exec阻塞UI定时器)。
                    _mb = QMessageBox()
                    _mb.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
                    _mb.setWindowTitle("DeskTools")
                    _mb.setIcon(QMessageBox.Icon.Question)
                    _mb.setText("是否保存再退出？")
                    _mb.setInformativeText("是 = 保存并退出\n否 = 不保存退出")
                    _yes = _mb.addButton("是", QMessageBox.ButtonRole.AcceptRole)
                    _no = _mb.addButton("否", QMessageBox.ButtonRole.RejectRole)

                    def _f4_x_done(_btn, _mb=_mb, _yes=_yes):
                        try:
                            self.rec._f4_x_answer = 'yes' if _btn is _yes else 'no'
                        except Exception:
                            pass
                        try:
                            self._f4_ask_dlg = None
                            _mb.close()
                        except Exception:
                            pass
                    # ★★[2026-10-27 修"点X关校准后下次打不开,按F4保存才能再开"] 真凶实锤:
                    #   原来连的是 _mb.clickedButton —— 那是 QMessageBox 的【方法】不是信号
                    #   (PyQt6 信号叫 buttonClicked),.connect 直接 AttributeError 被下面裸
                    #   except 吞掉 → 回调从没接上 → 点是/否没人理 → _f4_x_answer 永远空
                    #   → 后端 _f4_calib 永不清空 = "下次打不开";按F4='save'路径强制退出才解卡
                    #   (debug.log 实锤:19:51:22/19:53:21/20:12:20/20:36:16 四次点X全无下文)。
                    #   修=①换正确信号 buttonClicked;②再兜 finished:ESC/点框的X关掉确认框时
                    #   buttonClicked 也不触发 → _f4_ask_dlg 残留 → 之后永远"已有确认框挂着
                    #   不重复弹"。finished 里一律清 _f4_ask_dlg,没按过按钮就按【否】处理。
                    try:
                        _mb.buttonClicked.connect(_f4_x_done)
                    except Exception:
                        pass

                    def _f4_x_finished(_res, _mb=_mb):
                        try:
                            if self._f4_ask_dlg is not _mb:
                                return   # 已被按钮回调清掉/不是本框
                            self._f4_ask_dlg = None
                            if getattr(self.rec, "_f4_x_answer", None) in ("yes", "no"):
                                return   # 按钮已给出答案,不覆盖
                            self.rec._f4_x_answer = 'no'   # ESC/框X=当【否】:状态必须清,否则永远卡校准态
                        except Exception:
                            pass
                    try:
                        _mb.finished.connect(_f4_x_finished)
                    except Exception:
                        pass
                    self._f4_ask_dlg = _mb   # 持引用防GC+防重复
                    # 居中+置顶:先show()算出真实尺寸再move
                    try:
                        _scr = QGuiApplication.primaryScreen()
                        _mb.show()
                        _mb.adjustSize()
                        _cg = _scr.availableGeometry()
                        _mb.move(_cg.center() - _mb.rect().center())
                        _mb.raise_()
                        _mb.activateWindow()
                    except Exception:
                        pass
                  except Exception:
                    pass
            _txt = getattr(self.rec, "_af_hint_text", "") or ""
            _until = float(getattr(self.rec, "_af_hint_until", 0.0) or 0.0)
            _now = time.time() * 1000.0
            # 过期(且不是常驻) → 当成没有提示
            if _txt and _until < 1e17 and _now > _until:
                _txt = ""
            # ★[2026-11-03 13:57 用户定]运行/结束状态提示改由专属浮窗显示(绿/红,雅黑20号,Y=80),
            #   不再走顶部横幅(避免与常驻"运行中"重复)。
            if _txt in ("运行中", "停止运行"):
                _txt = ""
            if _txt:
                if self._hint_float._cur != _txt:
                    self._log_fg("[提示] 显示=%r 前台=%s" % (_txt, self._fg_title()))
                # center=True 的(保存成功等)贴屏幕正中显示,其余照旧顶部居中
                self._hint_float.set_text(_txt, center=bool(getattr(self.rec, "_af_hint_center", False)))
            else:
                self._hint_float.set_text("")
        except Exception:
            pass

    # ------------------------------------------------------------------
    def _fg_title(self):
        """当前前台窗口的 'hwnd 标题'（诊断用）"""
        try:
            import ctypes
            _h = int(ctypes.windll.user32.GetForegroundWindow() or 0)
            if not _h:
                return "none"
            _n = int(ctypes.windll.user32.GetWindowTextLengthW(_h) or 0)
            _b = ctypes.create_unicode_buffer(_n + 1)
            ctypes.windll.user32.GetWindowTextW(_h, _b, _n + 1)
            return "%d %s" % (_h, _b.value)
        except Exception:
            return "err"

    def _log_fg(self, msg):
        """写进后端 debug.log（不抛异常）"""
        try:
            _fn = getattr(self.rec, "_debug_log", None)
            if callable(_fn):
                _fn(msg)
        except Exception:
            pass

    # ------------------------------------------------------------------
    def _run_backend(self, fn, busy="执行中…"):
        self._ui_mark("面板重活: %s" % busy)     # [F2 观测] 学习/录制/设置等一切面板触发的重活
        try:
            self._status_lb.setText(busy)
        except Exception:
            pass
        # tkinter方法必须在主线程运行，不能用后台线程
        try:
            fn()
            self._sync_running_status()   # ★[2026-10-29 15:45 用户]动作收尾不显示"完成"(那是进度状态),回运行状态
        except Exception as e:
            self._status_lb.setText("错误: %s" % e)
            import traceback
            traceback.print_exc()

    def _on_done(self, _r):
        self._sync_running_status()

    def _refresh_learn_status(self):
        """★[2026-11-16 夜 用户「学习日志放状态栏下面·停机运行都可见·显示累计次数和当前值」]
        读后端 _learn_seen(key→累计判定次数,含拒收) + _learn_last(key→(名,判定,本次值,池数,生效,手动)),
        拼一行常驻副标题。运行/停机都刷(不过 _ulog 运行闸); 文本没变不重复 setText(省重绘)。"""
        try:
            _seen = getattr(self.rec, '_learn_seen', None) or {}
            _last = getattr(self.rec, '_learn_last', None) or {}
            _order = ['_learn_run', '_learn_climb', '_learn_jump_high', '_learn_jump_far']
            _nm = {'_learn_run': '跑', '_learn_climb': '爬梯', '_learn_jump_high': '跳高', '_learn_jump_far': '跳远'}
            if not _seen:
                _txt = "学习: —(尚无判定)"
            else:
                parts = []
                for k in _order:
                    n = int(_seen.get(k, 0))
                    if n <= 0:
                        continue
                    li = _last.get(k)
                    if li:
                        _v = li[2]
                        _eff = li[4]
                        _pool = li[3]
                        parts.append("%s·累%d 本%s 池%d/10 效%.1f" % (
                            _nm[k], n, ('%.1f' % float(_v)) if _v is not None else '-', _pool, float(_eff)))
                    else:
                        parts.append("%s·累%d" % (_nm[k], n))
                _txt = "学习: " + (" | ".join(parts) if parts else "—")
            if _txt != getattr(self, '_learn_status_txt', None):
                self._learn_status_txt = _txt
                self._learn_status_lb.setText(_txt)
        except Exception:
            pass

    def _sync_running_status(self):
        """★[2026-10-29 15:45 用户「这个进度提示，改成状态提示：运行中/待运行 这二个」]
        状态标签永远跟随后端真实运行态:后端 _random_running/_running 任一为真=「运行中」,否则「待运行」。
        (原来一次性动作收尾会写死"完成",把运行状态盖掉。)"""
        try:
            _r = bool(getattr(self.rec, "_random_running", False) or getattr(self.rec, "_running", False))
        except Exception:
            _r = False
        self._set_running_status(_r)

    def _on_err(self, e):
        try:
            self._status_lb.setText("错误: %s" % e)
        except Exception:
            pass

    def _switch_log_tab(self, idx):
        """切换底部运行日志标签（打怪/行为/异常/状态）"""
        self._log_tab_idx = idx
        for i, b in enumerate(self._log_btns):
            b.setChecked(i == idx)
        self._update_log_tab_style()

    def _update_log_tab_style(self):
        """更新日志标签按钮样式：选中=绿色，未选中=灰色"""
        for i, b in enumerate(self._log_btns):
            if b.isChecked():
                b.setStyleSheet("QPushButton{background:#107c10;color:#fff;border:none;border-radius:2px;font-size:10px;padding:0 8px;text-align:center;min-height:12px;max-height:12px;height:12px;line-height:12px;}")
            else:
                b.setStyleSheet("QPushButton{background:#3a3a3a;color:#fff;border:none;border-radius:2px;font-size:10px;padding:0 8px;text-align:center;min-height:12px;max-height:12px;height:12px;line-height:12px;}")

    def _ui_mark(self, what):
        """★★[2026-11-20 F2 观测·用户批准] 面板动作打一条时间戳进 crash.log。
        动机=11-20 02:02 那次闪退 faulthandler 只能看到 Qt 主线程停在 app.exec()(1433),
        "崩前那一下是不是谁在动面板/关窗/重启引擎"完全对不上。这条起, 运行/停止/关窗/
        面板重活都留痕, 下次 dump 直接和崩溃时刻对齐读。
        纪律: ①纯观测——不改状态、不调任何后端行为; ②写盘只走后端已有的那一个
        _crash_fh 句柄(与 faulthandler 同一份, 不另开文件防两份错位); ③后端还没建句柄
        时直接跳过(那一刻还没有需要对齐的现场); ④打点自身失败绝不影响面板, 但要把原因
        喊出来, 不许静默吞。"""
        try:
            _fh = getattr(self.rec, '_crash_fh', None)
            if _fh is None:
                return
            import datetime as _dtm
            _fh.write("===== UI动作 %s %s =====\n" % (
                _dtm.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), what))
            _fh.flush()
        except Exception as _e:
            try:
                _lf = getattr(self.rec, '_debug_log', None)
                if callable(_lf):
                    _lf("[UI动作打点失败·不影响面板] %r" % (_e,))
            except Exception as _e2:
                print("[UI动作打点失败] %r / 兜底也失败 %r" % (_e, _e2))

    def _on_run_clicked(self):
        """运行按钮点击：启动bot + 更新状态显示"""
        self._ui_mark("点[运行]")
        self.rec._start_random()
        self._set_running_status(True)

    def _on_stop_clicked(self):
        """停止按钮点击：停止bot + 更新状态显示"""
        # ★[2026-11-06 用户「停止经常按了没反应会卡住」]先打一行"收到了",再记耗时:
        #   有"收到"无"完成"=后端卡在某一步;两个都没有=点击根本没到回调(窗口焦点/被挡)。
        # ★[2026-11-22 用户拍板] 两行都改 force=True 且已入裁剪豁免白名单(LOG_KEEP_FOREVER_MARKS):
        #   以前只保最近10分钟, 失灵现场回头查时行早被裁光=有表没留底; 现在永久留底。
        _t0 = time.time()
        self._ui_mark("点[停止]")
        _log = getattr(self.rec, "_debug_log", None)
        try:
            if _log:
                _log("[总开关·停止] 点击已收到 → 开始停止", force=True)
        except Exception:
            pass
        # ★★[2026-11-16 用户实锤·Qt面板漏接完整停止出口] 这里原来调 _stop_random() =【不完整停止】:
        #   不关运行层(_stop_runtime_detection: 怪物识别/移动监管/边界守护/平台守护照跑)、不清战斗态
        #   (_combat_active/_combat_locked_target)、不清下跳残留计划(_downjump_relock_at)
        #   = "看着停了, 后台线程还在跑"。11-15 修 cv2 面板时定的唯一完整停止=_stop_by_hotkey
        #   (dt_main.py:19689 注释原话"一个行为只在一处实现"), 当时 Qt 面板这条入口漏改。
        #   现在三个入口(Qt面板/cv2面板/F10+F12)同走 _stop_by_hotkey; 本轮同步已把它缺的
        #   _role_dir.stop() 补上(方向线程), 两边分叉各自缺半的历史一次收清。
        self.rec._stop_by_hotkey()
        _set = "?"
        try:
            _set = getattr(self.rec, "_random_running", None)
        except Exception:
            pass
        _ms = (time.time() - _t0) * 1000.0
        try:
            if _log:
                _log("[总开关·停止] 停止执行完成 耗时%.0fms random_running=%s running=%s"
                     % (_ms, _set, getattr(self.rec, "_running", None)), force=True)
        except Exception:
            pass
        self._set_running_status(False)

    def _set_running_status(self, running):
        """更新底部状态显示（★23:06 用户定稿文字：运行中 / 已结束；实时跟随见 _tick_hint）"""
        for d in self._status_dots:
            if running:
                d.setStyleSheet("background:#107c10;border:none;border-radius:4px;")
            else:
                d.setStyleSheet("background:#9a9a9a;border:none;border-radius:4px;")
        if running:
            self._status_lb.setText("运行中")
        else:
            self._status_lb.setText("已结束")


def _log_lines(height=100, rec=None, tab_getter=None):
    """底部运行日志 —— 按当前标签读后端四套日志实时刷新（最新在上）。
    tab: 0=打怪 rec._runtime_logs / 1=行为 rec._behavior_logs /
         2=异常 rec._exception_logs / 3=状态 rec._state_logs。
    后端每条是 {"t","msg","color"}；rec 未就绪时按空列表处理，绝不抛异常。"""
    f = QFrame()
    f.setObjectName("logbox")
    f.setFixedHeight(height)
    v = V(spacing=0, margins=(0, 0, 0, 0))

    # ★★[2026-10-26 修"日志文字挤成一团/糊成一片"]
    #   改成 QPlainTextEdit：行高固定、不重叠、带滚动条、新日志在上面
    from PyQt6.QtWidgets import QPlainTextEdit
    txt = QPlainTextEdit()
    txt.setReadOnly(True)
    txt.setFrameShape(QFrame.Shape.NoFrame)
    txt.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    txt.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    txt.setStyleSheet(
        "QPlainTextEdit{background:transparent;border:none;font-size:11px;"
        "color:#555555;padding:4px 8px;line-height:16px;}"
        "QScrollBar:vertical{width:6px;background:transparent;margin:2px 0 2px 0;}"
        "QScrollBar::handle:vertical{background:#c8c8c8;border-radius:3px;min-height:16px;}"
        "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}"
        "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}"
    )
    v.addWidget(txt)
    f.setLayout(v)

    _st = {"snap": None}

    def _read_entries():
        _idx = int(tab_getter()) if callable(tab_getter) else 0
        _attr = ("_runtime_logs", "_behavior_logs", "_exception_logs",
                 "_state_logs")[_idx if _idx in (0, 1, 2, 3) else 0]
        try:
            entries = getattr(rec, _attr, None)
            return _idx, list(entries) if entries else []
        except Exception:
            return _idx, []

    def _refresh():
        _idx, entries = _read_entries()
        # 后端 append（新在后），设计稿要新在上 → 倒序，最多300条
        # ★[2026-11-12 用户定稿]「日志栏只能显示最后二十条 → 改成二百条」(后按用户2026-11-12再放宽到三百条)。
        #   数据源 rec._runtime_logs/_behavior_logs/_exception_logs 本来就是
        #   LOG_KEEP_MIN=15 分钟淘汰 + _log_max=1200 上限，这里只放宽 UI 显示条数，
        #   不动后端、不动 dt_main.py、不改 15 分钟口径。
        show = list(reversed(entries))[:300]
        snap = (_idx, tuple((e.get("t"), e.get("msg")) for e in show))
        if snap == _st["snap"]:
            return
        _st["snap"] = snap
        if not show:
            lines = ["等待后端消息…"]
        else:
            lines = []
            for e in show:
                try:
                    lines.append("[%s] %s" % (e.get("t", ""), e.get("msg", "")))
                except Exception:
                    lines.append(str(e))
        txt.setPlainText("\n".join(lines))
        try:
            # 最新在上：有新消息时把视野拉回顶部
            txt.verticalScrollBar().setValue(0)
        except Exception:
            pass

    _refresh()
    _tm = QTimer(f)
    _tm.setInterval(500)
    _tm.timeout.connect(_refresh)
    _tm.start()
    return f


def main():
    # ★★[2026-10-27 用户要求·单实例锁] 同名互斥体已存在=已有实例在跑,直接退出。
    #   背景(2026-10-27实锤):两个实例并存→两份键盘钩子+两份抓屏+同名cv2窗口互相FindWindow
    #   欺骗,排障极难(dt_main.__main__里有锁,这个UI入口一直漏着)。
    #   互斥体名纯ASCII;句柄挂到模块全局,进程活着锁就在,进程退出系统自动释放。
    import ctypes as _ct
    _k32 = _ct.WinDLL("kernel32", use_last_error=True)
    _mtx = _k32.CreateMutexW(None, False, "DeskTools_UI_SingleInstance")
    if _mtx and _ct.get_last_error() == 183:   # ERROR_ALREADY_EXISTS
        try:
            # ★用别名导入,绝不许裸 import QApplication —— 局部导入会把 main() 里的
            #   QApplication 变成局部变量 → 后面 app = QApplication(sys.argv) 直接
            #   UnboundLocalError 启动崩(2026-10-27 实锤)。
            from PyQt6.QtWidgets import QApplication as _QA, QMessageBox as _MB
            _a0 = _QA.instance() or _QA(sys.argv)
            _MB.information(None, "DeskTools",
                            "DeskTools 已经在运行了(任务栏找一下),\n不能重复启动。")
        except Exception:
            print("[DeskTools] already running, exit.")
        return
    try:
        globals()["_SINGLE_INSTANCE_MUTEX"] = _mtx
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)

    # ★[2026-11-16 取证补盲] Qt 自家 C++ 层 qFatal 前必然把消息送进消息处理器:
    #   接住 Critical/Fatal 直接同步落 crash.log——若哪天不是"槽Python异常"而是
    #   Qt 内部自杀(跨线程控件等),这条就是遗言;普通信息不记,防刷盘。
    try:
        from PyQt6.QtCore import qInstallMessageHandler, QtMsgType as _QMT

        def _dt_qmsg(mode, ctx, msg):
            try:
                if mode in (_QMT.QCriticalMsg, _QMT.QFatalMsg):
                    _dt_slot_crash_log("Qt-%s" % mode.name,
                                       "file=%s:%s func=%s\n%s" % (
                                           getattr(ctx, 'file', '?'), getattr(ctx, 'line', '?'),
                                           getattr(ctx, 'function', '?'), msg))
            except Exception:
                pass
        qInstallMessageHandler(_dt_qmsg)
    except Exception:
        pass

    # 先给 UI 一个【安全占位】而不是 None —— 见 RecSlot 注释：
    #   rec=None 时页面槽函数里的 rec.xxx 会抛 AttributeError，
    #   PyQt6 遇到槽里未捕获异常会 qFatal→abort（0xc0000409 / Qt6Core.dll，无任何 Python 栈）。
    slot = RecSlot()
    win = MainWindow(slot)
    win.show()
    # ★★[2026-10-28 用户定稿"那个旧的UI老是跳出来"] 装【框选覆盖窗】轮询：
    #   后端 _interactive_box_select 在新UI模式下只挂 rec._qt_sel，由这里弹 Qt 覆盖窗
    #   → 手动小地图/三模板录制/基点采集…全部不再弹老 cv2 框选窗。
    #   引用必须挂在 win 上（timer 随 holder 走，不能是局部变量）。
    try:
        from ui_common import install_box_select
        win._box_sel_holder = install_box_select(slot)
    except Exception:
        import traceback
        traceback.print_exc()

    # 然后在后台线程里加载后端，避免阻塞UI
    def _load_backend():
        try:
            from dt_main import MinimapRouteRecorder
            _rec = MinimapRouteRecorder()
            # ★★[2026-10-27 实锤·修"按F5后游戏失焦"] 禁止后端建 cv2 提示小窗 "RecHint"。
            #   跨进程实测：前台=MapleStory 时 cv2.namedWindow 建 RecHint → 那一瞬间就把游戏
            #   顶到后台（还没来得及设 WS_EX_NOACTIVATE），用户看到的就是"按F5人物动不了"。
            #   提示文字改由 Qt 置顶浮窗显示（_HintFloat，实测不抢焦点）。
            try:
                _rec._no_cv_hint_win = True
            except Exception:
                pass
            # ★★[2026-10-28 用户定稿] 框选一律走新UI覆盖窗（老 cv2 框选窗会弹到屏幕上=用户说的"旧UI跳出来"）：
            #   置这个开关后 _interactive_box_select 先试 Qt 覆盖窗，Qt 没接手才退回老实现。
            try:
                _rec._qt_overlay = True
            except Exception:
                pass
            # 两件事：①主窗口改用真后端（底部运行/停止按钮直接调真方法）
            #        ②占位槽 attach 真后端 → 6 个页面闭包捕获的 rec 立刻"活"过来（零改动）
            win.rec = _rec
            slot.attach(_rec)
            # 在后台线程里启动旧版cv2主循环（cv2窗口已移到屏幕外）
            import threading

            def _run_backend():
                """★[2026-11-12 用户「面板全部断开了」] 后端主循环线程必须留异常栈:
                原来线程体直接是 _rec.run, 它一抛异常线程就静默死亡(traceback 只到 stderr,
                pythonw/打包启动直接丢失) → 现象就是"面板全部断开、日志一条都没有"。"""
                try:
                    _rec.run()
                except BaseException:
                    import traceback
                    _tb = traceback.format_exc()
                    try:
                        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug.log"),
                                  "a", encoding="utf-8") as _f:
                            _f.write("[%s] [后台主循环] 线程异常退出:\n%s\n"
                                     % (time.strftime("%H:%M:%S"), _tb))
                    except Exception:
                        pass
                    print(_tb)

            t = threading.Thread(target=_run_backend, daemon=True)
            t.start()
        except Exception as e:
            import traceback
            traceback.print_exc()
            # ★[2026-11-12 用户「面板全部断开了」·诊断] 后端加载失败的异常必须落盘:
            #   失败时页面全部停在 RecSlot._NullBackend(全空、不抛), 现象=面板全断开;
            #   而这里原来只 print+弹窗, debug.log 一条都不留 → 事后无法判断断在哪一步。
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug.log"),
                          "a", encoding="utf-8") as _f:
                    _f.write("[%s] [后端加载] 失败(面板会全部断开): %r\n%s\n"
                             % (time.strftime("%H:%M:%S"), e, traceback.format_exc()))
            except Exception:
                pass
            QMessageBox.critical(None, "初始化失败", "后端加载失败: %r" % (e,))

    import threading
    t = threading.Thread(target=_load_backend, daemon=True)
    t.start()

    sys.exit(app.exec())


if __name__ == "__main__":
    # ★[2026-10-30 05:01 用户「设个限,一次只能运行一个」]UI单实例锁(Windows命名互斥体):
    #   起第二个实例直接弹窗退出——两个实例会各装键盘钩子、各抓屏、同名cv2窗互相FindWindow骗到对方
    #   (旧实例卡死时用户又开新的=双实例,祸根之一)。
    import ctypes as _ct
    _k32 = _ct.WinDLL("kernel32", use_last_error=True)
    _mutex = _k32.CreateMutexW(None, False, "Global\\DeskToolsUI_SingleInstance")
    if _ct.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        import sys as _sys
        try:
            from PyQt6.QtWidgets import QApplication, QMessageBox
            _app = QApplication.instance() or QApplication(_sys.argv)
            QMessageBox.warning(None, "已在运行", "DeskTools 已有一个实例在运行,本次启动自动退出。")
        except Exception:
            print("[单实例] 已有一个UI实例在运行,自动退出")
        _sys.exit(0)
    main()
