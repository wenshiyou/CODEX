# -*- coding: utf-8 -*-
"""测谎页（照设计稿 page-lie 还原，PAGE_ORDER=50）

对接范围（只对接，不增不减，不改 dt_main.py）：
  地图报警：[2026-11-25用户新增，本卡=页面第一位；11-26修订口径] 截图1张+识别范围(框外扩10px)自动设好；
    后端 _mchk_*（dt_main.py 地图报警块）主线运行中每500ms比对，连续2次找不到→报警音+横幅+
    异常日志+面板日志+停打怪/锁怪/巡路/巡游/越线拉回(B锁+帧首_mchk_stop闸,不停运行、聊天照常)；
    图找回自动恢复；未跑主线不比对不报警。
    判据与测谎报警相反：测谎=出现报，本卡=丢失报。
    配置 data/map_check.json + 永久存档 data/map_check/map.png；页内只置标志/字段，逻辑全在后端。
  测谎报警：启用开关 + 图片路径选择/清空 —— 后端有完整实现（dt_main.py:14619
    起 _lie_alarm_*；配置 data/lie_alarm.json；图片永久副本 data/lie_alarm_img.png；
    开关启动强制关、路径跨重启记忆）。本页只做 Qt 显示与调用，逻辑全在后端。
  插件对接（URL/Key/类型/其他 + 四个勾选）：后端无对应功能，按"没有的不对接"
    保持静态占位，不写任何数据、不接任何槽。
"""
from PyQt6.QtWidgets import (QWidget, QLabel, QListWidget, QListWidgetItem, QLineEdit,
                             QRadioButton, QButtonGroup)
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtCore import Qt, QTimer, QSize
from ui_common import card, inp, button, label, check, hint_text, H, V, G

PAGE_NAME = "测谎"
PAGE_ORDER = 50


class _ClickLine(QLineEdit):
    """只读路径框；点一下=回调（用来进文件选择）。"""

    def __init__(self, fn, ph=""):
        super().__init__()
        self._fn = fn
        self.setReadOnly(True)
        self.setPlaceholderText(ph)

    def mousePressEvent(self, e):
        try:
            self._fn()
        except Exception:
            pass
        super().mousePressEvent(e)


class _ClickLabel(QLabel):
    """可点标签（【报警音】三个字点开就进选择）。"""

    def __init__(self, text, fn):
        super().__init__(text)
        self._fn = fn
        self.setStyleSheet("font-size:12.5px;color:#1f1f1f;background:transparent;")

    def mousePressEvent(self, e):
        try:
            self._fn()
        except Exception:
            pass
        super().mousePressEvent(e)


def build(rec, ctx):
    page = QWidget()
    root = V(spacing=5, margins=(20, 0, 20, 5))

    # ================= 地图报警（2026-11-25用户新增·本卡排页面第一位） =================
    # 判据与「测谎报警」相反：测谎=图【出现】即报，本卡=截图在画面里【找不到】即报。
    # UI 只置字段/请求标志（_mchk_enabled/_mchk_shot_req/_mchk_clear_req），
    # 框选/比对/报警/停主线全在后端 dt_main.py _mchk_*（框选走公共 _interactive_box_select=新UI Qt覆盖窗；
    # 口径2(11-26)：每500ms比对一次，连续2次找不到→报警(音+横幅+异常&面板日志)+停主线动作链，【不停运行】；
    # 未跑主线不比对不报警；丢失=停打怪/锁怪/巡路/巡游/越线拉回(不停运行、聊天/吃药/公主照常)；图找回→自动解除并恢复
    #   ——2026-11-26修订三条定稿，详见后端 _mchk_tick/_mchk_trigger/_mchk_release）。
    c0, c0v = card("地图报警", hint="截图一张：主线运行中丢失该图→报警+停打怪/巡路/巡游/拉回(不停运行,聊天照常)；图找回→自动恢复", icon_name="map")
    chk0 = check("启用地图报警", False)

    def _on_mchk_toggle(v):
        # 与测谎开关同款口径：置值+即时落盘(跨重启记忆)；取消勾选=报警作废——走后端统一解除体
        # _mchk_release(静音+销横幅+留痕)，不在UI里各写各的；正常在跑时 tick 首行也会兜底同一路径
        try:
            rec._mchk_enabled = bool(v)
            rec._mchk_save()
        except Exception:
            pass
        if not v:
            try:
                if getattr(rec, '_mchk_watch', False):
                    rec._mchk_release(float(getattr(rec, '_mchk_last_score', 0.0)), "勾选已关闭")
                else:
                    rec._stop_alert()      # 没在报警守卫中：只按老规矩静音一下，无副作用
            except Exception:
                pass
    chk0.toggled.connect(_on_mchk_toggle)
    c0v.addWidget(chk0)

    mchk_thumb = QLabel()
    mchk_thumb.setFixedSize(96, 64)
    mchk_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
    mchk_thumb.setStyleSheet("border:1px solid #d0d0d0;background:#fafafa;font-size:11px;color:#9a9a9a;")
    mchk_thumb.setText("未截图")
    mchk_thumb.setToolTip("当前设置的检测图(识别范围=截图框自动外扩)")
    c0v.addWidget(mchk_thumb)

    mchk_st = label("状态：未设置", "hintTxt")
    c0v.addWidget(mchk_st)

    def _mchk_shot():
        # 后端主循环开框选窗(拖框松开=确认,Esc=取消)；重截=整张替换旧图
        try:
            rec._mchk_shot_req = True
        except Exception:
            pass

    def _mchk_clear():
        try:
            rec._mchk_clear_req = True
        except Exception:
            pass

    brow0 = H(spacing=6)
    _mb1 = button("截图", _mchk_shot, ctx)
    _mb1.setToolTip("在游戏画面拖框圈住地图区域(松开即确认)；识别范围自动=该框外扩10px")
    _mb2 = button("清空", _mchk_clear, ctx, style="danger")
    _mb2.setToolTip("清掉检测图与识别范围(重启不会自己回来)")
    brow0.addWidget(_mb1, 1)
    brow0.addWidget(_mb2, 1)
    c0v.addLayout(brow0)

    _mchk_inited = [False]
    _mchk_sig = [None]

    def _mchk_sync():
        # 1秒同步缩略图+状态行；缩略图按 路径+修改时间 缓存,变了才重读盘；后端未就绪直接返回
        try:
            _p = getattr(rec, "_mchk_path", None)
            if not isinstance(_p, str):
                return  # 后端未就绪（RecSlot 空壳）
            if not _mchk_inited[0]:
                _mchk_inited[0] = True
                chk0.blockSignals(True)
                chk0.setChecked(bool(getattr(rec, "_mchk_enabled", False)))
                chk0.blockSignals(False)
            try:
                import os as _os
                _sig = (_p, int(_os.path.getmtime(_p)) if _p else 0)
            except Exception:
                _sig = (_p, 0)
            if _sig != _mchk_sig[0]:
                _mchk_sig[0] = _sig
                _pm = QPixmap(_p) if _p else None
                if _pm is not None and _pm.isNull():
                    _pm = None
                if _pm is not None:
                    _pm = _pm.scaled(94, 62, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
                    mchk_thumb.setPixmap(_pm)
                else:
                    mchk_thumb.clear()
                    mchk_thumb.setText("未截图")
            _roi = getattr(rec, "_mchk_roi", None)
            if not _roi:
                mchk_st.setText("状态：未设置——点「截图」拖出地图区域")
                return
            _en = bool(getattr(rec, "_mchk_enabled", False))
            # ★口径同后端 _mchk_tick(2026-11-26修订)：闸=主线运行(两旗)且非原地；未跑主线→不比对不报警；
            #   守卫态=已报警、主线打怪/巡路/巡游/拉回全停，找回自动恢复(不停运行)
            _run = ((bool(getattr(rec, "_running", False)) or bool(getattr(rec, "_random_running", False)))
                    and not bool(getattr(rec, "_inplace_running", False)))
            _watch = bool(getattr(rec, "_mchk_watch", False))
            try:
                _sc = float(getattr(rec, "_mchk_last_score", -1.0))
            except Exception:
                _sc = -1.0
            try:
                _miss = int(getattr(rec, "_mchk_miss", 0) or 0)
            except Exception:
                _miss = 0
            _tail = ("上次比对分%.2f·连丢%d次" % (_sc, _miss)) if _sc >= 0 else "还没比对过"
            if not _en:
                _hd = "已关闭(不比对)"
            elif _watch:
                _hd = "报警中·打怪/巡路/巡游/拉回已停·等图找回(不停运行,找回自动恢复)"
            elif not _run:
                _hd = "已开启·未跑主线(不比对不报警)"
            else:
                _hd = "已开启(运行中,500ms一次,连丢2次→报警+停主线)"
            mchk_st.setText("状态：%s · %s" % (_hd, _tail))
        except Exception:
            pass

    _mchk_timer = QTimer(page)
    _mchk_timer.setInterval(1000)
    _mchk_timer.timeout.connect(_mchk_sync)
    _mchk_timer.start()
    _mchk_sync()

    c0v.addWidget(hint_text("*识别范围自动含截图框外扩容差；游戏最小化/抓不到画面不判「丢失」，不误报；未跑主线不比对不报警；丢失=停打怪/锁怪/巡路/巡游/越线拉回，不停运行、聊天照常，图找回自动恢复；重截图=整张替换旧图"))
    root.addWidget(c0)

    # ================= 测谎报警（后端有，对接；[2026-10-27多图版]） =================
    c, cv = card("测谎报警", hint="出现任意一张图即报警并停止（可放多张）", icon_name="lie")
    # 设计稿标题是红色的，覆盖默认样式
    title_lb = c.findChild(QLabel, "cardTitle")
    if title_lb:
        title_lb.setStyleSheet("font-size:14.5px;font-weight:600;color:#e81123;")

    chk = check("启用测谎报警", False)

    def _on_toggle(v):
        # 与旧 cv2 勾选热区（dt_main.py:13992）一致：翻转后立即 _lie_alarm_save
        try:
            rec._lie_alarm_enabled = bool(v)
            rec._lie_alarm_save()
        except Exception:
            pass
        # ★[2026-10-29 23:37 用户「正在报警时,关闭开关立马停」] 关闭瞬间立即静音
        if not v:
            try:
                rec._stop_alert()
            except Exception:
                pass
    chk.toggled.connect(_on_toggle)
    cv.addWidget(chk)

    # [2026-10-27 多图版]图片列表 + 添加/移除/清空。文件对话框是tk→必须后端主循环线程,
    # 全部走请求式(_lie_alarm_pick_req/_lie_alarm_rm_req(索引)/_lie_alarm_clear_req)。
    # [2026-10-27用户定稿]缩略图宫格：直接显示小图片,每行5~6张,多了自动换行成第二排
    _thumb_cache = {}
    _thumbs_sig = [None]
    img_lst = QListWidget()
    img_lst.setViewMode(QListWidget.ViewMode.IconMode)
    img_lst.setMovement(QListWidget.Movement.Static)
    img_lst.setResizeMode(QListWidget.ResizeMode.Adjust)
    img_lst.setWrapping(True)
    img_lst.setSpacing(6)
    img_lst.setUniformItemSizes(True)
    img_lst.setIconSize(QSize(90, 60))
    img_lst.setGridSize(QSize(100, 84))
    img_lst.setMinimumHeight(96)
    img_lst.setMaximumHeight(200)
    img_lst.setToolTip("画面出现其中【任意一张】就报警并停止运行；点一下选中，方便移除")
    cv.addWidget(img_lst)

    def _pick():
        try:
            rec._lie_alarm_pick_req = True
        except Exception:
            pass

    def _rm_sel():
        try:
            it = img_lst.currentItem()
            if it is not None:
                rec._lie_alarm_rm_req = img_lst.row(it)
        except Exception:
            pass

    def _clear_all():
        try:
            rec._lie_alarm_clear_req = True
        except Exception:
            pass

    def _shot_add():
        # [2026-10-27用户定稿]「截图」:拖一个方框截取游戏画面(松开即确认),可反复多张累积
        try:
            rec._lie_alarm_shot_req = True
        except Exception:
            pass

    def _poly_add():
        # [2026-10-27用户定稿]「描点」：与人物/人名采集同一套多点描点(点中心→放大框逐点描边→闭合)
        try:
            rec._lie_alarm_poly_req = True
        except Exception:
            pass

    brow = H(spacing=6)
    _b1 = button("截图", _shot_add, ctx)
    _b1.setToolTip("拖一个方框截取游戏画面(松开即确认)")
    _b2 = button("描点", _poly_add, ctx)
    _b2.setToolTip("多点描边采集(点中心→放大框内逐点→4点自动闭合),比方框更准")
    _b3 = button("选图", _pick, ctx)
    _b3.setToolTip("从电脑里选已有图片(可多选)")
    _b4 = button("移除", _rm_sel, ctx)
    _b4.setToolTip("移除列表里选中的那一张")
    _b5 = button("清空", _clear_all, ctx, style="danger")
    _b5.setToolTip("清空全部报警图片")
    for _b in (_b1, _b2, _b3, _b4, _b5):
        brow.addWidget(_b, 1)
    cv.addLayout(brow)

    def _sync_list():
        try:
            _paths = getattr(rec, "_lie_alarm_paths", None)
            if not isinstance(_paths, list):
                return  # 后端未就绪（RecSlot 空壳）
            import os as _os
            # 签名=(路径,修改时间)：路径/内容变了才重建(缩略图按此缓存,不每秒重读盘)
            _want = []
            for i, p in enumerate(_paths):
                try:
                    _mt = int(_os.path.getmtime(str(p)))
                except Exception:
                    _mt = 0
                _want.append((str(p), _mt))
            if _want == _thumbs_sig[0]:
                return
            _thumbs_sig[0] = list(_want)
            img_lst.blockSignals(True)
            img_lst.clear()
            for i, (p, _mt) in enumerate(_want):
                _it = QListWidgetItem()
                _pm = _thumb_for(p, _mt)
                if _pm is not None:
                    _it.setIcon(QIcon(_pm))
                _nm = _os.path.basename(p)
                _it.setText("%d" % (i + 1))
                _it.setToolTip("%d. %s" % (i + 1, _nm))
                _it.setSizeHint(QSize(100, 84))
                img_lst.addItem(_it)
            img_lst.blockSignals(False)
        except Exception:
            pass

    def _thumb_for(p, mt):
        """缩略图(按 路径+修改时间 缓存)：原图读不到就返回None(只显示序号)。"""
        _k = (p, mt)
        if _k in _thumb_cache:
            return _thumb_cache[_k]
        try:
            _pm = QPixmap(p)
            if _pm.isNull():
                return None
            _pm = _pm.scaled(90, 60, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        except Exception:
            return None
        if len(_thumb_cache) > 60:
            _thumb_cache.clear()
        _thumb_cache[_k] = _pm
        return _pm

    _lst_timer = QTimer(page)
    _lst_timer.setInterval(1000)
    _lst_timer.timeout.connect(_sync_list)
    _lst_timer.start()
    _sync_list()
    # [2026-10-27用户定稿]【报警音】：点"报警音"三个字或路径框 → 选声音文件(对所有报警生效)
    def _pick_sound():
        try:
            rec._lie_alarm_snd_req = True
        except Exception:
            pass

    snd_e = _ClickLine(_pick_sound, "默认 提示音.mp3")
    snd_e.setToolTip("点一下选择报警音文件(wav/mp3)；不选就用默认 data/提示音.mp3")
    snd_lb = _ClickLabel("报警音", _pick_sound)
    snd_lb.setFixedWidth(56)
    snd_lb.setToolTip("点一下选择报警音文件")
    rs = H(spacing=8)
    rs.addWidget(snd_lb)
    rs.addWidget(snd_e, 1)
    rs.addWidget(button("选择", _pick_sound, ctx, width=64))
    cv.addLayout(rs)

    def _sync_sound():
        try:
            _p = getattr(rec, "_lie_alarm_sound", None)
            if not isinstance(_p, str):
                return  # 后端未就绪（RecSlot 空壳）
            if snd_e.text() != _p:
                snd_e.blockSignals(True)
                snd_e.setText(_p)
                snd_e.blockSignals(False)
        except Exception:
            pass

    _snd_timer = QTimer(page)
    _snd_timer.setInterval(1000)
    _snd_timer.timeout.connect(_sync_sound)
    _snd_timer.start()
    _sync_sound()

    cv.addWidget(hint_text("*画面出现以上【任意一张】即报警并停止运行；截图=拖方框，描点=多点描边(更准)；上限8张"))
    root.addWidget(c)

    # ============ 蘑菇公主·CW测谎小游戏自动处理（独立模块 lie_princess.py，2026-10-28） ============
    # 三档:0关/1只识别(报答案不点击)/2自动点击。UI 只置 rec._lp_mode_req,
    # 检测/跟踪/点击全在 lie_princess.py 与后端主循环里跑(抓屏点击必须主循环线程)。
    c3, c3v = card("蘑菇公主·测谎小游戏", hint="经典世界CW·4轮·盯化妆蘑菇点号码", icon_name="lie")
    _lp_grp = QButtonGroup(page)
    _lp_row = H(spacing=14)
    _lp_rb = [QRadioButton("关闭"), QRadioButton("只识别"), QRadioButton("自动点击")]
    _lp_rb[1].setToolTip("识别+跟踪,把答案报在状态栏但不点击,人工处理(先跑这档验证准确率)")
    _lp_rb[2].setToolTip("自动跟踪真身并点号码按钮;任何不确定只报警绝不盲点")
    for i, b in enumerate(_lp_rb):
        _lp_grp.addButton(b, i)
        _lp_row.addWidget(b)
    _lp_rb[0].setChecked(True)
    _lp_row.addStretch(1)
    c3v.addLayout(_lp_row)

    def _lp_set_mode(i):
        try:
            rec._lp_mode_req = int(i)
        except Exception:
            pass
    _lp_grp.idClicked.connect(_lp_set_mode)

    _lp_st_lb = label("状态：-", "unitTxt")
    _lp_stat_lb = label("统计：-", "hintTxt")
    c3v.addWidget(_lp_st_lb)
    c3v.addWidget(_lp_stat_lb)
    c3v.addWidget(hint_text("*建议先跑「只识别」≥5局,核对状态栏答案与实机一致后,再开「自动点击」"))
    root.addWidget(c3)

    _lp_inited = [False]

    def _lp_sync():
        try:
            lp = getattr(rec, "_lp", None)
            if lp is None:
                return
            st = getattr(lp, "status", None)
            if isinstance(st, str):
                _lp_st_lb.setText("状态：%s" % st)
            stats = getattr(lp, "stats", None)
            if isinstance(stats, dict):
                _lp_stat_lb.setText("统计：触发%d次 · 答对%d轮 · 需人工%d次"
                                    % (stats.get("triggers", 0), stats.get("rounds_ok", 0),
                                       stats.get("lowconf", 0)))
            md = getattr(lp, "mode", None)
            if isinstance(md, int) and not _lp_inited[0]:
                _lp_inited[0] = True
                if 0 <= md <= 2 and not _lp_rb[md].isChecked():
                    _lp_rb[md].setChecked(True)
        except Exception:
            pass

    _lp_timer = QTimer(page)
    _lp_timer.setInterval(1000)
    _lp_timer.timeout.connect(_lp_sync)
    _lp_timer.start()
    _lp_sync()

    # ================= 插件对接（后端无此功能，保持静态占位，不绑定） =================
    c2, c2v = card("插件对接", icon_name="plug")
    c2v.addWidget(check("启用插件对接"))
    for nm, ph in [("URL", "插件接口地址"), ("Key", "接口密钥"),
                   ("类型", "识别类型"), ("其他", "附加参数")]:
        rr = H(spacing=8)
        lb = label(nm, "label"); lb.setFixedWidth(64)
        rr.addWidget(lb)
        rr.addWidget(inp(placeholder=ph), 1)
        c2v.addLayout(rr)

    g = G(2, 8, 8)
    g.addWidget(check("识别字符-输入"), 0, 0)
    g.addWidget(check("解除符文"), 0, 1)
    g.addWidget(check("识别字符-点击"), 1, 0)
    g.addWidget(check("滑鼠 / 点击"), 1, 1)
    c2v.addLayout(g)
    root.addWidget(c2)

    root.addStretch(1)
    page.setLayout(root)

    # ===== 后端就绪后初始化：开关以后端为准（启动强制 False），路径跨重启记忆 =====
    inited = {"v": False}

    def _tick():
        try:
            fv = getattr(rec, "_field_values", None)
            if not isinstance(fv, dict):
                return  # 后端未就绪
            if not inited["v"]:
                inited["v"] = True
                chk.blockSignals(True)
                chk.setChecked(bool(getattr(rec, "_lie_alarm_enabled", False)))
                chk.blockSignals(False)
            _sync_path()
        except Exception:
            pass

    timer = QTimer(page)
    timer.setInterval(500)
    timer.timeout.connect(_tick)
    timer.start()
    _tick()

    return page
