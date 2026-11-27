# -*- coding: utf-8 -*-
"""药品页（照设计稿 page-potion 还原，PAGE_ORDER=30）

药品按键（Hp/Mp/宠物）→ 其他按键 / 冷却（5 行）→ 自动吃药（截图录入对接后端）
★自动吃药六组收进一屏:组内=标签+25px+按钮,组间隔收紧,不用滚动条
"""
from PyQt6.QtWidgets import QWidget, QLineEdit
from PyQt6.QtCore import Qt, QTimer
import os
import time
from ui_common import card, inp, label, warn_text, H, V, G, button, panel_min_then
# 数字框复用回填/写回绑定器；键位框走后端原 _focused_field + _poll_key_capture 机制
from ui_pages.fight import _Binder

PAGE_NAME = "药品"
PAGE_ORDER = 30


class BackendKeyEdit(QLineEdit):
    """键位框（完全沿用旧 cv2 录入机制，后端代码一行不改）：
    点击 → 置 rec._focused_field = 字段id，后端主循环 dt_main.py:40762 会
    用 GetAsyncKeyState 轮询 _poll_key_capture() 自动捕获按键（Delete/End/Home/
    PgUp/PgDn/Ctrl/Alt/F1-F12 等全部支持），写回+落盘后清焦点。
    Backspace 清空、Esc 取消也由后端原逻辑处理。本控件只做聚焦态显示。"""

    ARM_STYLE = ("QLineEdit{border:1px solid #f59e0b; border-radius:3px;"
                 "background:#fff8ec; color:#d97706;}")

    def __init__(self, rec, fid, ph="键", parent=None):
        super().__init__(parent)
        self.rec = rec
        self.fid = fid
        self._ph = ph
        self.setReadOnly(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setProperty("num", "true")
        self.setPlaceholderText(ph)

    def mousePressEvent(self, e):
        try:
            # 与旧 cv2 _handle_input_mouse（dt_main.py:20875）同口径：
            # 聚焦时必须同时刷新 _last_input_change，否则主循环"3秒无输入自动失焦"
            # （dt_main.py:40758）会用旧时间戳立刻把焦点清掉
            self.rec._focused_field = self.fid
            self.rec._last_input_change = time.time() * 1000
            self.rec._prev_key_states = set()
            self.rec._prev_num_states = set()
            self.rec._num_field_replace = True
        except Exception:
            pass
        super().mousePressEvent(e)


def build(rec, ctx):
    page = QWidget()
    root = V(spacing=5, margins=(20, 0, 20, 5))
    binder = _Binder(rec)
    key_edits = {}

    def make_key(fid, ph="键"):
        e = BackendKeyEdit(rec, fid, ph)
        key_edits[fid] = e
        return e

    # ================= 药品按键 =================
    # 字段对应后端 _get_potion_config（dt_main.py:21625）/ POTION_FIELDS（dt_main.py:1611）
    # ★[2026-10-27 用户定稿] 下限值钳制5~98(别的值设不了),默认红60/蓝30(不输入就用默认);
    #   宠物冷却不钳制。
    c, cv = card("药品按键", icon_name="potion")
    for nm, keyf, kph, tail, numf, nph in [
            ("Hp", "hp_key", "Delete", "下限", "hp_value", "60"),
            ("Mp", "mp_key", "End", "下限", "mp_value", "30"),
            ("宠物", "pet_key", "Home", "冷却", "pet_cd", "90000")]:
        r = H(spacing=12)
        la = label(nm, "label"); la.setFixedWidth(48)
        lb = label(tail, "label"); lb.setFixedWidth(40)
        ke = make_key(keyf, kph)
        ne = inp("", num=True, placeholder=nph)
        binder.bind_num(numf, ne)
        if numf in ("hp_value", "mp_value"):
            _dft = 60 if numf == "hp_value" else 30

            def _clamp98(_e=ne, _d=_dft, _fid=numf):
                """下限值钳制5~98:输入超范围自动改写;空=回默认(60/30)。全程try(槽抛异常=qFatal)。"""
                try:
                    try:
                        _v = int(float(_e.text()))
                    except Exception:
                        _v = _d
                    _v = min(max(_v, 5), 98)
                    _e.setText(str(_v))
                    binder._write_num(_fid, _e)   # 钳制后的值回写后端
                except Exception:
                    pass
            ne.editingFinished.connect(_clamp98)
        r.addWidget(la)
        r.addWidget(ke, 1)
        r.addWidget(lb)
        r.addWidget(ne, 1)
        cv.addLayout(r)
    root.addWidget(c)

    # ================= 其他按键 / 冷却 =================
    c2, c2v = card("其他按键 / 冷却", icon_name="up")
    for n in range(1, 6):
        g = G(4, 12, 15)
        la = label("按键", "label"); la.setFixedWidth(48)
        lb = label("冷却", "label"); lb.setFixedWidth(40)
        ke = make_key("pot%d_key" % n, "键")
        ne = inp("", num=True, placeholder="毫秒")
        binder.bind_num("pot%d_cd" % n, ne)
        g.addWidget(la, 0, 0)
        g.addWidget(ke, 0, 1)
        g.addWidget(lb, 0, 2)
        g.addWidget(ne, 0, 3)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        c2v.addLayout(g)

    r = H(spacing=8)
    lb = label("随机时间", "label"); lb.setFixedWidth(64)
    pr_e = inp("", placeholder="5000~10000")
    binder.bind_num("potion_random", pr_e)
    r.addWidget(lb)
    r.addWidget(pr_e, 1)
    r.addWidget(label("毫秒", "unitTxt"))
    c2v.addLayout(r)
    c2v.addWidget(warn_text("*药品冷却单位是毫秒　*按键设置时，直接按压对应键盘即可自动录入"))
    root.addWidget(c2)

    # ================= 自动吃药 =================
    c3, c3v = card("自动吃药", icon_name="potion")

    # 自动开关 + 精确校准按钮
    # ★[2026-10-27 修"精确校准点不进"] 根因=面板挡住游戏→抓屏闸判"非游戏画面"→校准重锁失败。
    #   点按钮先把面板最小化移开;退出校准后端置 _panel_restore_req → Qt 自动还原面板。
    from PyQt6.QtWidgets import QCheckBox
    sw = QCheckBox("启用自动吃药")
    # ★[2026-11-27用户定稿"要勾选了才生效，不勾选不管运行和不运行都不生效"]
    #   总开关:勾了才扫描标志/血条(500ms一次)并按药;没勾=血蓝不吃,药品1-5定时按键也不发键。
    #   默认关 —— 缺省值必须和 dt_main 的 _auto_potion_enabled / potion_gate.json 读盘缺省一致。
    try:
        sw.setChecked(bool(getattr(rec, "_auto_potion_enabled", False)))
    except Exception:
        pass

    def _sw_toggle(_v):
        try:
            rec._auto_potion_enabled = bool(_v)
            import json as _json
            with open("data/potion_gate.json", "w", encoding="utf-8") as _f:
                _json.dump({"auto": bool(_v)}, _f)
            try:
                rec._flash_hint("自动吃药:%s" % ("开(500ms一扫,750~1050ms一加)" if _v else "关(不扫描·血蓝不吃·药品1-5也不按)"), 1800)
            except Exception:
                pass
        except Exception:
            pass
    sw.toggled.connect(_sw_toggle)
    r_sw = H(spacing=20)
    r_sw.addWidget(sw)
    r_sw.addWidget(button("精确校准",
                         lambda: panel_min_then(rec, "_precise_req", True),
                         ctx, style="cyanBtn", width=100))   # ★用户定:高度2/3(27px)+青色
    # ★[2026-10-27 用户定稿"要换的话,全部的按键都要换"] 全局发键方式选择器:
    #   一次切换,所有注入点(移动/战斗/点按/打字)同步换(后端统一走 _inject_key)。
    try:
        from PyQt6.QtWidgets import QComboBox
        _kim = QComboBox()
        _kim.addItems(["keybd(扫描码)", "SendInput扫描码", "SendInput虚拟键", "PostMessage", "硬件HID"])
        _modes = ["keybd", "sendinput_scan", "sendinput_vk", "post", "hid"]
        try:
            _cur = str(getattr(rec, "_key_inject_mode", "keybd") or "keybd")
            _kim.setCurrentIndex(_modes.index(_cur) if _cur in _modes else 0)
        except Exception:
            pass

        # ★[19:24] 用户是否自己动过这个下拉(动过之后就不再用后端值回显,免得抢用户的选择)
        _sel_state = {"touched": False, "tries": 0}

        def _kim_set(_i):
            _sel_state["touched"] = True
            try:
                _m = _modes[_i]
                rec._key_inject_mode = _m
                if _m == "hid":
                    # 确保硬件端口有效（默认 COM5，可在配置里改）
                    rec._hid_port = getattr(rec, "_hid_port", "COM5") or "COM5"
                rec._save_input_config()
                rec._flash_hint("发键方式已切换:%s(全部按键同步生效)" % _m, 2000)
            except Exception:
                pass
        # ★★[2026-11-04 19:19 用户「药品页发键那个,把滚动条选择的功能禁掉,只能点击下拉再选」]
        #   QComboBox 默认滚轮一滚就换项(鼠标划过面板时很容易误改发键方式,而且立刻落盘/全局生效)。
        #   装事件过滤器吃掉 Wheel:主控件不再响应滚轮;点开下拉后用滚轮滚列表仍然正常(那是 popup 的事)。
        try:
            from PyQt6.QtCore import QObject, QEvent

            class _WheelGuard(QObject):
                def eventFilter(self, _o, _ev):
                    if _ev.type() == QEvent.Type.Wheel:
                        return True     # 吃掉:滚轮不换项
                    return False

            _wg = _WheelGuard(_kim)
            _kim.installEventFilter(_wg)
            _kim._wheel_guard = _wg      # 保住引用,否则被 GC 后过滤失效
        except Exception:
            pass
        # [2026-11-04] 下拉框启用，可手动选择发键方式。
        _kim.setEnabled(True)
        _kim.setToolTip("手动切换发键方式；选「硬件HID」走 Arduino，失败会自动回退")
        _kim.currentIndexChanged.connect(_kim_set)
        # ★★[2026-11-04 19:24 用户「发键的没有用,还是第一个」「没有记忆功能」]
        #   光靠"后端就绪"不够:RecSlot attach 之后、_load_input_config 还没跑完的那一小段,
        #   读到的是默认 keybd → 下拉被设成第一项然后停表,看起来就是"没记住"。
        #   所以必须等后端把配置从磁盘读完(_input_cfg_loaded)才回显;
        #   另外定时器必须存引用(局部变量会被 GC,之后再也不响)。
        def _sync_sel_from_backend():
            """返回 True=已同步(可以停表)"""
            try:
                if _sel_state["touched"]:
                    return True           # 用户自己选过了,不许覆盖
                if hasattr(rec, "ready") and not rec.ready():
                    return False          # 后端还没 attach,等下一拍
                if hasattr(rec, "_input_cfg_loaded") and not getattr(rec, "_input_cfg_loaded", False):
                    return False          # 配置还没从磁盘读完,再等
                _m = str(getattr(rec, "_key_inject_mode", "keybd") or "keybd")
                _i = _modes.index(_m) if _m in _modes else 0
                if _kim.currentIndex() != _i:
                    _kim.blockSignals(True)
                    _kim.setCurrentIndex(_i)
                    _kim.blockSignals(False)
                return True
            except Exception:
                return False

        _sel_t = QTimer(_kim)

        def _sel_tick():
            _sel_state["tries"] += 1
            if _sync_sel_from_backend() or _sel_state["tries"] >= 60:   # 最多等 18 秒
                _sel_t.stop()

        _sel_t.timeout.connect(_sel_tick)
        _sel_t.start(300)
        _kim._sel_timer = _sel_t      # ★保住引用,否则被 GC 后轮询就断了
        _sel_tick()
        _lb_k = label("发键", "label")
        _lb_k.setFixedWidth(34)
        r_sw.addWidget(_lb_k)
        r_sw.addWidget(_kim)

        # [2026-11-04] 端口全自动：程序按 Arduino USB VID 自动识别，界面只显示、不可改，避免选错。
        try:
            from core.hid_bridge import find_arduino_port
            rec._hid_port = "auto"
            _auto = find_arduino_port()
            _port_text = "自动(%s)" % _auto if _auto else "自动(未检测到)"
            _lb_p = label("端口", "label")
            _lb_p.setFixedWidth(34)
            _lb_pv = label(_port_text, "label")
            _lb_pv.setToolTip("自动识别 Arduino 端口，无需手动选择；插好板子后重启软件刷新")
            r_sw.addWidget(_lb_p)
            r_sw.addWidget(_lb_pv)
        except Exception:
            pass
    except Exception:
        pass
    # ★[2026-10-27 用户澄清] 界面标志过滤【不是开关,是常驻门槛】:
    #   总开关(启用自动吃药)开着就一直生效——标志图片在就加药,不在就不加。
    #   标志图片用「吃药特征」框选录入;所以这里不放勾选框。
    r_sw.addStretch(1)  # 把按钮拉回左边,不要推到最右边
    c3v.addLayout(r_sw)

    # 截图录入 — 一排三组:吃药特征/HP取样/MP取样(血条长度/蓝条长度/识别范围已并入取样+精确校准)。
    #   ★[2026-10-27 用户要求] 录入成功后按钮上直接显示已录模板的【缩略图】:
    #     吃药特征→mp_label.png / HP取样→hp_bar_tpl.png / MP取样→mp_bar_tpl.png;
    #     800ms 定时器监控文件 mtime,新录一次自动换新图,没录过保持纯文字"截图录入"。
    _LABEL_W = 64
    _BTN_W, _BTN_H = 92, 27   # ★用户定:截图录入按钮加高1/3(20→27),文字居中不变,标签同高保持对齐
    _LAB_BTN_GAP = 14   # ★用户定:同组再离近一点(原25)
    _TPL_DIR = os.path.join("data", "templates")
    _tpl_watch = []     # [button, 文件名, 上次mtime]

    def _lab(t):
        _l = label(t, "label")
        _l.setFixedWidth(_LABEL_W)
        _l.setFixedHeight(_BTN_H)   # 和按钮同高 → 水平绝对持平
        _l.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return _l

    def _refresh_one_thumb(item):
        """把模板图缩略后画到按钮上(没文件/空图返回False,按钮保持纯文字)。"""
        from PyQt6.QtGui import QIcon, QPixmap
        _b, _fn = item[0], item[1]
        _p = os.path.join(_TPL_DIR, _fn)
        if not os.path.exists(_p):
            return False
        _pm = QPixmap(_p)
        if _pm.isNull():
            return False
        _pm2 = _pm.scaledToHeight(max(8, _BTN_H - 9),
                                  Qt.TransformationMode.SmoothTransformation)
        _b.setIcon(QIcon(_pm2))
        _b.setIconSize(_pm2.size())
        return True

    def _refresh_tpl_thumbs():
        """800ms 监控三个模板文件的 mtime,变了就刷新按钮缩略图。全程 try(PyQt6槽抛异常=qFatal)。"""
        try:
            for _it in _tpl_watch:
                _p = os.path.join(_TPL_DIR, _it[1])
                _m = os.path.getmtime(_p) if os.path.exists(_p) else 0.0
                if _m != _it[2]:
                    _it[2] = _m
                    if _m > 0:
                        _refresh_one_thumb(_it)
        except Exception:
            pass

    def _btn(fn, tpl_name=None):
        # ★[2026-10-27 从根上修] ui_common QSS 组件层 #mini 档(和标签同高同中心)。
        #   tpl_name 非 None = 该按钮绑定一个模板图,录入后按钮直接显示缩略图。
        b = button("截图录入", fn, ctx, style="mini", width=_BTN_W)
        if tpl_name:
            _tpl_watch.append([b, tpl_name, 0.0])
            try:
                _refresh_one_thumb(_tpl_watch[-1])
            except Exception:
                pass
        return b

    _thumb_timer = QTimer(page)
    _thumb_timer.setInterval(800)
    _thumb_timer.timeout.connect(_refresh_tpl_thumbs)
    _thumb_timer.start()

    # ★★[2026-10-27 用户定稿] 只保留三组(一排):吃药特征/HP取样/MP取样——
    #   血条长度/蓝条长度/识别范围 三个按钮按用户要求去掉(功能并入取样+精确校准)。
    #   HP取样/MP取样 = 基点式截图取样:抓游戏画面→拖框框住血条/蓝条(满血时框=整槽)→
    #   保存【条样式模板图】(hp_bar_tpl.png/mp_bar_tpl.png)+框定槽(100份基准);
    #   运行时在底部100px识别范围内模板匹配自动定位(界面变化跟随),不用每次重新截图。
    g3 = G(8, 14, 10)   # 组内:标签与按钮相差14px(用户定"再离近一点");组间=14+间隔列16=30
    try:
        g3.setColumnMinimumWidth(2, 16)   # 第1组|第2组 间隔列
        g3.setColumnMinimumWidth(5, 16)   # 第2组|第3组 间隔列
    except Exception:
        pass
    g3.addWidget(_lab("吃药特征"), 0, 0)
    g3.addWidget(_btn(lambda: panel_min_then(rec, "_gate_cap_req", True),
                      tpl_name="mp_label.png"), 0, 1)
    g3.addWidget(_lab("HP取样"), 0, 3)
    g3.addWidget(_btn(lambda: panel_min_then(rec, "_bar_tpl_req", "hp"),
                      tpl_name="hp_bar_tpl.png"), 0, 4)
    g3.addWidget(_lab("MP取样"), 0, 6)
    g3.addWidget(_btn(lambda: panel_min_then(rec, "_bar_tpl_req", "mp"),
                      tpl_name="mp_bar_tpl.png"), 0, 7)
    # ★[2026-10-27 用户定稿] 满血框/满蓝框=【框定满血槽】:底部条带等比放大4倍显示,框住满血时的
    #   整条血/蓝条 → 框的长宽就是100份基准(坐标自动换算回窗口)。
    #   ★与HP取样/MP取样【各管各的,不再同步】:取样=只取色(基准色/缩略图),满血框=只定槽几何。
    g3.addWidget(_lab("满血框"), 1, 0)
    g3.addWidget(_btn(lambda: panel_min_then(rec, "_slot_frame_req", "hp"),
                      tpl_name="hp_slot_prev.png"), 1, 1)
    g3.addWidget(_lab("满蓝框"), 1, 3)
    g3.addWidget(_btn(lambda: panel_min_then(rec, "_slot_frame_req", "mp"),
                      tpl_name="mp_slot_prev.png"), 1, 4)
    c3v.addLayout(g3)

    root.addWidget(c3)

    # ★[2026-10-27 用户定] 不要滚动条——间距收紧后一屏放得下,直接铺
    page.setLayout(root)

    # ===== 后端就绪后回填：rec 是 RecSlot 占位时每 1s 试一次，attach 后立即回填 =====
    def _tick_fill():
        if binder.fill():
            timer.stop()

    timer = QTimer(page)
    timer.setInterval(1000)
    timer.timeout.connect(_tick_fill)
    timer.start()
    _tick_fill()  # 后端已就绪时首帧直接回填

    # ===== 键位框聚焦态/录入结果同步：后端 _poll_key_capture 捕获后写回，
    #       这里只负责把"待录态/最终键名"刷到框上（录入逻辑全在后端，不改后端）=====
    def _sync_key_edits():
        fv = getattr(rec, "_field_values", None)
        if not isinstance(fv, dict):
            return
        foc = getattr(rec, "_focused_field", None)
        # 页面隐藏时若焦点还在本页键位上，释放给后端，避免离开页面仍在轮询
        if not page.isVisible() and foc in key_edits:
            try:
                rec._focused_field = None
            except Exception:
                pass
            return
        for fid, e in key_edits.items():
            if foc == fid:
                e.setStyleSheet(BackendKeyEdit.ARM_STYLE)
                # ★[2026-10-27 用户定稿]待录态【保留当前键名】——原来每40ms setText("")+
                #   "按键盘…"提示语盖上=点开后看不出原来绑的什么键。现在继续显示档案里的键,
                #   只换琥珀色边框提示"正在录";空值才显示提示语。
                _v = str(fv.get(fid, "") or "")
                if e.text() != _v:
                    e.blockSignals(True); e.setText(_v); e.blockSignals(False)
                _ph = "按键盘改绑 / Backspace清空 / Esc取消" if _v else "按键盘…(Esc取消/Backspace清空)"
                if e.placeholderText() != _ph:
                    e.setPlaceholderText(_ph)
            else:
                if e.styleSheet():
                    e.setStyleSheet("")
                v = str(fv.get(fid, "") or "")
                if e.text() != v:
                    e.blockSignals(True); e.setText(v); e.blockSignals(False)
                if e.placeholderText() != e._ph:
                    e.setPlaceholderText(e._ph)

    ktimer = QTimer(page)
    ktimer.setInterval(40)
    ktimer.timeout.connect(_sync_key_edits)
    ktimer.start()

    return page
