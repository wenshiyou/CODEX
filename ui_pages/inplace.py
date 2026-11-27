# -*- coding: utf-8 -*-
"""原地打怪设置窗（2026-11-05 新增·通用独立功能，不占模式档）

铁律遵守：
- 后端只【引用】现成能力（选台/goto送人/捡物状态机/发键），本窗不改它们；
- 本窗只做三件事：①编辑设置数据 ②落盘 data/inplace_settings.json（先 dumps 再 write）
  ③best-effort 热更新 rec._inplace_cfg / rec._inplace_enabled —— 绝不碰 self.sct/cv2/截图；
- 平台单选弹窗仿 ui_common.platform_selector_dialog 的样式（单选版，不复制其多选逻辑）；
- 【开始原地打怪】/【结束原地打怪】是本窗独立按钮，直调后端 _start_inplace/_stop_inplace，
  与面板【运行】无关；按钮两态只读后端 _inplace_running（第7项）。旧「独占启动开关」已删除。
"""
import json
import os

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDialogButtonBox,
                             QFrame, QHBoxLayout, QLabel, QPushButton,
                             QRadioButton, QSpinBox, QVBoxLayout, QWidget)

from ui_common import icon as _ui_icon

# 设计令牌（与 ui_common 一致）：灰底/白卡/蓝主色/红删除/绿选中
_BG = "#f0f0f0"
_BLUE = "#0078d4"
_RED = "#e81123"
_GREEN = "#107c10"   # 已选台子的格子底色（用户 02:11 定稿：选了标绿，好分辨）

_WIN_REF = []   # 单例引用防GC


def _default_cfg():
    return {"enabled": False, "groups": [],
            "pickup_min_s": 100, "pickup_max_s": 150,
            "fall_return": True, "move_min_s": 80, "move_max_s": 92,
            # ★[2026-11-11 18:32]怪物源二选一：yolo / opencv（默认 YOLO，与面板现状一致）
            "monster_src": "yolo"}


def _settings_file():
    return os.path.join("data", "inplace_settings.json")


def _load_json_rel(name):
    """只读 data/ 下某个 json（读不到返回 None）。★纯文件读取，绝不碰后端/抓屏。"""
    try:
        with open(os.path.join("data", name), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _load_cfg():
    """读设置（文件是唯一持久层；后端启动时也读同一份）。"""
    cfg = _default_cfg()
    try:
        with open(_settings_file(), "r", encoding="utf-8") as f:
            doc = json.load(f)
        if isinstance(doc, dict):
            cfg.update(doc)
    except Exception:
        pass
    if not isinstance(cfg.get("groups"), list):
        cfg["groups"] = []
    return cfg


def _save_cfg(cfg):
    """★先 dumps 成功再 write（铁律：防 json.dump 中途炸截断清空文件）。"""
    try:
        txt = json.dumps(cfg, ensure_ascii=False, indent=2)
        with open(_settings_file(), "w", encoding="utf-8") as f:
            f.write(txt)
    except Exception as e:
        print("[原地打怪] 设置保存失败: %r" % (e,))


def open_inplace_window(rec, ctx=None):
    """首页入口：打开（或置顶）原地打怪设置窗。非阻塞 show，不抢运行逻辑。"""
    try:
        _w = _WIN_REF[0] if _WIN_REF else None
        if _w is not None and _w.isVisible():
            _w.raise_()
            _w.activateWindow()
            return
    except Exception:
        pass
    _w = InplaceWindow(rec)
    _WIN_REF.clear()
    _WIN_REF.append(_w)
    _w.show()


class _PlatformPickDialog(QDialog):
    """平台单选弹窗（仿 ui_common.platform_selector_dialog 样式，单选版）。"""

    def __init__(self, platforms, current, allow_none, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(300)
        self.setMinimumHeight(360)
        self.choice = None                      # int 显示编号 或 None
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 10)
        v.setSpacing(8)
        hint = QLabel("单选一个台子（编号=录制平台编号）" if not allow_none
                      else "单选一个台子；选【不设】=该侧不配")
        hint.setStyleSheet("color:#666; font-size:9pt;")
        v.addWidget(hint)
        self._radios = []
        for pf in (platforms or []):
            try:
                num = int(pf.get("id", 0)) + 1
            except Exception:
                continue
            rb = QRadioButton("平台 %d" % num)
            rb.setChecked(num == current)
            v.addWidget(rb)
            self._radios.append((num, rb))
        if allow_none:
            rb = QRadioButton("不设（该侧不配）")
            rb.setChecked(current in (None, 0))
            v.addWidget(rb)
            self._radios.append((None, rb))
        v.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                              | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        v.addWidget(bb)
        bb.accepted.connect(self._apply)
        bb.rejected.connect(self.reject)

    def _apply(self):
        for num, rb in self._radios:
            if rb.isChecked():
                self.choice = num
                break
        self.accept()


class InplaceWindow(QWidget):
    """原地打怪设置窗（无 parent 独立顶层，非阻塞 show）。"""

    def __init__(self, rec):
        super().__init__(None)                  # ★无parent独立顶层（弹窗纪律）
        self.rec = rec
        self.cfg = _load_cfg()
        self._ready = False                     # ★装载完成前禁止落盘(02:18修:构建期
        self.setWindowTitle("原地打怪设置")     #   valueChanged误写垃圾值进磁盘的根因)
        # ★[2026-11-11 18:21 用户「宽做成和脚本一样宽」]与主面板同宽 720,
        #   长句不再挤成一坨;里面长文字统一两段显示(wordWrap 自动折行)。
        self.setFixedWidth(720)
        # ★★[2026-11-11 19:20 实锤·按钮白底真因] 窗口级 QSS 必须用【ID 选择器】收窄:
        #   原来写 "QWidget{background:%s}" —— 窗口级样式表会作用到【全部子控件】,
        #   而 QPushButton 本身就是 QWidget 子类 → 大按钮 #run 的绿底被这条压成灰白底,
        #   实测截图就是白底扁平按钮,跟面板【运行】完全不像(用户 19:11 指出的就是这里)。
        #   改成 #inplaceWin 只作用于窗口自身背景,按钮照常吃 ui_common 全局 QSS(#run 绿/#stop 深灰)。
        self.setObjectName("inplaceWin")
        self.setStyleSheet("#inplaceWin{background:%s;}" % _BG)
        self._build()
        self._refresh_groups()
        self._load_values()
        self._ready = True

    # ---------- 构建 ----------
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        # ★[2026-11-11 18:21 用户「里面的字长段的, 字分成二段显示」]长说明一律分成两段,
        #   不再挤成一整行。tip 改成描述下面那个独立按钮(共用启动开关那一排已按用户要求删除)。
        tip = QLabel("点【开始原地打怪】＝启动原地打怪，点【结束原地打怪】＝停止；"
                     "运行中其他功能全部挂起，只跑原地打怪。<br>"
                     "这个按钮只属于原地打怪，跟面板上的【运行】没有一点关系。")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#444; font-size:9pt;")
        root.addWidget(tip)

        # ── 分组区 ──
        self.grp_box = QFrame()
        self.grp_box.setObjectName("card")
        self.grp_box.setStyleSheet("#card{background:white;border:1px solid #ddd;border-radius:6px;}")
        self.grp_v = QVBoxLayout(self.grp_box)
        self.grp_v.setContentsMargins(10, 10, 10, 10)
        self.grp_v.setSpacing(6)
        gh = QHBoxLayout()
        gt = QLabel("分组（1 人物台 + 左/右怪台；最多 3 组）")
        gt.setStyleSheet("font-weight:bold; color:#333;")
        gh.addWidget(gt)
        gh.addStretch(1)
        self.b_add = QPushButton("+ 加组")
        self.b_add.setStyleSheet(
            "QPushButton{background:%s;color:white;border:none;border-radius:4px;"
            "padding:4px 12px;}" % _BLUE)
        self.b_add.clicked.connect(self._add_group)
        gh.addWidget(self.b_add)
        self.grp_v.addLayout(gh)
        self.rows_v = QVBoxLayout()
        self.rows_v.setSpacing(6)
        self.grp_v.addLayout(self.rows_v)
        root.addWidget(self.grp_box)

        # ── 参数区 ──
        par = QFrame()
        par.setObjectName("card")
        par.setStyleSheet("#card{background:white;border:1px solid #ddd;border-radius:6px;}")
        pv = QVBoxLayout(par)
        pv.setContentsMargins(10, 10, 10, 10)
        pv.setSpacing(6)

        # 02:12 用户定稿:去掉"远程技能键"输入——直接用打怪页的攻击键,不另外加
        # ★[2026-11-11 18:11 用户「把上面捡物的那一排删除掉」]整排删除（控件/装载/写盘一并清）
        # ★[2026-11-11 18:16 用户「填了捡物时间就是要捡物,没有填就不捡」]
        #   捡物时间重新加回来:两个框都填>0=按这个范围随机捡;任一为0/空=不捡物。
        hp = QHBoxLayout()
        hp.addWidget(QLabel("捡物时间（秒）"))
        self.sp_pk_lo = QSpinBox(); self.sp_pk_lo.setRange(0, 100000); self.sp_pk_lo.setSpecialValueText("不捡")
        self.sp_pk_hi = QSpinBox(); self.sp_pk_hi.setRange(0, 100000); self.sp_pk_hi.setSpecialValueText("不捡")
        self.sp_pk_lo.setFixedWidth(80); self.sp_pk_hi.setFixedWidth(80)
        hp.addWidget(self.sp_pk_lo); hp.addWidget(QLabel("～")); hp.addWidget(self.sp_pk_hi)
        hp.addStretch(1)
        pv.addLayout(hp)
        # ★[2026-11-11 18:40 用户「字长段的分二段显示」]说明独占整行、与下面挪动说明同口径,
        #   不再被两个输入框挤成窄条折 5 行。
        _pk_tip = QLabel("填了才捡：两个框都填＝按这个秒数范围随机去捡一段；<br>"
                         "填 0 或留空＝不捡物，只打怪。")
        _pk_tip.setWordWrap(True)
        _pk_tip.setStyleSheet("color:#666; font-size:9pt;")
        pv.addWidget(_pk_tip)

        h3 = QHBoxLayout()
        h3.addWidget(QLabel("随机小范围移动（秒）"))
        self.sp_mv_lo = QSpinBox(); self.sp_mv_lo.setRange(1, 100000)
        self.sp_mv_hi = QSpinBox(); self.sp_mv_hi.setRange(1, 100000)
        self.sp_mv_lo.setFixedWidth(80); self.sp_mv_hi.setFixedWidth(80)
        h3.addWidget(self.sp_mv_lo); h3.addWidget(QLabel("～")); h3.addWidget(self.sp_mv_hi)
        h3.addStretch(1)
        pv.addLayout(h3)
        # ★[2026-11-11 18:21 用户「字分成二段显示」]原来一整行 60 多字挤在一起,拆两段
        _mv_tip = QLabel("默认 80～92 秒挪一次；到点两步挪动：随机向后 70~100ms → 停 1~2 秒 → 原路跟回。<br>"
                        "另外每 15~25 秒随机停 1~2 秒（纯停不发键）。")
        _mv_tip.setWordWrap(True)
        _mv_tip.setStyleSheet("color:#666; font-size:9pt;")
        pv.addWidget(_mv_tip)

        self.ck_fall = QCheckBox("掉台回归（勾了掉了自动回人物台，不勾不回）")
        self.ck_fall.toggled.connect(self._persist)
        pv.addWidget(self.ck_fall)
        root.addWidget(par)

        # ── 怪物源（二选一）★[2026-11-11 18:32 用户「加上双源的对接，和刚才弄的一样，
        #   复制出来，装在掉台回归下面」]
        #   照独立版那块原样复制：两个勾选框、互斥、勾哪个就接面板的哪个源。
        #   只读面板数据（yolo_config.json / monster_templates），不写面板一个字节。
        src_box = QFrame()
        src_box.setObjectName("card")
        src_box.setStyleSheet("#card{background:white;border:1px solid #ddd;border-radius:6px;}")
        sv = QVBoxLayout(src_box)
        sv.setContentsMargins(10, 8, 10, 8)
        sv.setSpacing(4)
        st = QLabel("怪物源（二选一，勾哪个就接面板的哪个）")
        st.setStyleSheet("font-weight:bold; color:#333;")
        sv.addWidget(st)
        self.ck_src_yolo = QCheckBox("YOLO（面板 yolo_config.json 的模型）")
        self.ck_src_cv = QCheckBox("OPENCV（面板 monster_templates 以图识别）〔待恢复〕")
        # QButtonGroup 独占模式：两个勾选框互斥，点一个另一个自动取消（永远有一个选中的）
        self.grp_src = QButtonGroup(self)
        self.grp_src.setExclusive(True)
        self.grp_src.addButton(self.ck_src_yolo, 0)
        self.grp_src.addButton(self.ck_src_cv, 1)
        sv.addWidget(self.ck_src_yolo)
        self.lb_src_yolo = QLabel("")
        self.lb_src_yolo.setStyleSheet("color:#666; font-size:9pt;")
        self.lb_src_yolo.setWordWrap(True)
        sv.addWidget(self.lb_src_yolo)
        sv.addWidget(self.ck_src_cv)
        self.lb_src_cv = QLabel("")
        self.lb_src_cv.setStyleSheet("color:#666; font-size:9pt;")
        self.lb_src_cv.setWordWrap(True)
        sv.addWidget(self.lb_src_cv)
        self.grp_src.buttonClicked.connect(self._on_src_pick)
        root.addWidget(src_box)
        self._refresh_src_labels()

        # ── 独立启动按钮（★[2026-11-11 18:19 用户截图定稿]）──
        #   原「共用【启动】按钮」勾选框整排删除，改成和面板【运行】同款同大的大按钮：
        #   点【开始原地打怪】＝启动原地打怪；按钮变【结束原地打怪】，再点是停止。
        #   ★这个按钮只归原地打怪，跟面板上的【运行】没有一点关系（用户 18:20 定稿）。
        #   ★★[2026-11-11 19:11 用户「开始原地打怪这个，弄得和面板上的运行一样的」]
        #     完全照面板【运行】的规格做（dt_ui_pyqt.py:679 `button("运行", ..., style="run",
        #     icon_name="play")` + setMinimumHeight(38)）：
        #       ① objectName="run" → 吃 ui_common 全局 QSS(绿 #107c10 / hover #1b9c1b / 白字 600 14px)
        #       ② 左侧 play 图标 15px（白色，与绿底一致；面板那枚是 #444，绿底上会发灰）
        #       ③ setMinimumHeight(38) 同高 ④ 图标尺寸 15x15 同规格
        self.btn_ind_run = QPushButton("开始原地打怪")
        self.btn_ind_run.setObjectName("run")          # 直接吃 ui_common 全局 QSS（绿 #107c10）
        self.btn_ind_run.setMinimumHeight(38)          # 与面板【运行】同高
        self.btn_ind_run.setIconSize(QSize(15, 15))    # 与面板【运行】同规格
        self.btn_ind_run.clicked.connect(self._on_ind_run_btn)
        root.addWidget(self.btn_ind_run)
        self._apply_run_icon()                         # 装 play / stopbox 图标（白描边）
        # 按钮结果提示行:直接显示后端【真实】状态,不信自己刚写的值
        self.lb_sync = QLabel("")
        self.lb_sync.setWordWrap(True)
        self.lb_sync.setStyleSheet("QLabel{color:#666;font-size:12px;}")
        root.addWidget(self.lb_sync)

        root.addStretch(1)
        hb = QHBoxLayout()
        hb.addStretch(1)
        b_close = QPushButton("关闭")
        b_close.clicked.connect(self.close)
        hb.addWidget(b_close)
        root.addLayout(hb)

        for w in (self.sp_mv_lo, self.sp_mv_hi, self.sp_pk_lo, self.sp_pk_hi):
            w.valueChanged.connect(self._persist)

    # ---------- 分组行 ----------
    def _refresh_groups(self):
        while self.rows_v.count():
            it = self.rows_v.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        groups = self.cfg.get("groups") or []
        for i, g in enumerate(groups):
            self.rows_v.addWidget(self._group_row(i, g))
        self.b_add.setEnabled(len(groups) < 3)

    def _group_row(self, idx, g):
        frm = QFrame()
        frm.setStyleSheet("QFrame{background:#fafafa;border:1px solid #e3e3e3;border-radius:4px;}")
        h = QHBoxLayout(frm)
        h.setContentsMargins(8, 6, 8, 6)
        h.setSpacing(6)
        lab = QLabel("组%d" % (idx + 1))
        lab.setStyleSheet("font-weight:bold; color:#333; min-width:28px;")
        h.addWidget(lab)
        for key, name in (("char_pf", "人物台"), ("left_pf", "左怪台"), ("right_pf", "右怪台")):
            sel = bool(g.get(key))              # 选了台子=绿底白字；未选=白底灰字（02:11 定稿）
            b = QPushButton(self._pf_txt(g.get(key), name))
            if sel:
                b.setStyleSheet(
                    "QPushButton{background:%s;color:white;border:1px solid %s;"
                    "border-radius:4px;padding:3px 8px;font-weight:bold;}"
                    "QPushButton:hover{background:#0b5e0b;border-color:#0b5e0b;}"
                    % (_GREEN, _GREEN))
            else:
                b.setStyleSheet(
                    "QPushButton{background:white;color:#999;border:1px solid #ccc;"
                    "border-radius:4px;padding:3px 8px;}"
                    "QPushButton:hover{border-color:%s;color:%s;}" % (_BLUE, _BLUE))
            b.clicked.connect(lambda _=False, i=idx, k=key, n=name: self._pick(i, k, n))
            h.addWidget(b)
        h.addStretch(1)
        b_del = QPushButton("删除")
        b_del.setStyleSheet(
            "QPushButton{background:white;color:%s;border:1px solid %s;"
            "border-radius:4px;padding:3px 10px;}" % (_RED, _RED))
        b_del.clicked.connect(lambda _=False, i=idx: self._del_group(i))
        h.addWidget(b_del)
        return frm

    @staticmethod
    def _pf_txt(num, name):
        return "%s：%d" % (name, num) if num else "%s：未选" % name

    def _add_group(self):
        if len(self.cfg.get("groups") or []) >= 3:
            return
        self.cfg.setdefault("groups", []).append(
            {"char_pf": None, "left_pf": None, "right_pf": None})
        self._persist()
        self._refresh_groups()

    def _del_group(self, idx):
        try:
            del self.cfg["groups"][idx]
        except Exception:
            pass
        self._persist()
        self._refresh_groups()

    def _pick(self, gi, key, name):
        try:
            platforms = list(getattr(self.rec, "platforms", None) or [])
        except Exception:
            platforms = []
        if not platforms:
            try:
                self.rec._add_log("原地打怪：当前方案没有录制的台子，先去录制平台")
            except Exception:
                pass
            return
        dlg = _PlatformPickDialog(platforms, self.cfg["groups"][gi].get(key),
                                  allow_none=(key != "char_pf"),
                                  title="选择%s（组%d）" % (name, gi + 1),
                                  parent=self)
        dlg.exec()
        if dlg.choice is None and key == "char_pf":
            return                              # 人物台不允许清空
        self.cfg["groups"][gi][key] = dlg.choice
        self._persist()
        self._refresh_groups()

    # ---------- 怪物源二选一 ----------
    def _src_now(self):
        """当前选中的源：'yolo' / 'opencv'（永远有一个，不存在都不选）。"""
        try:
            if self.ck_src_cv.isChecked() and not self.ck_src_yolo.isChecked():
                return "opencv"
        except Exception:
            pass
        return "yolo"

    def _on_src_pick(self, btn):
        """点任一勾选框：独占组已互斥，这里只做落盘 + 刷新说明。
        ★全程 try 包裹（Qt 槽抛异常会崩进程）；★不碰任何抓屏/cv2，只读文件头。"""
        try:
            self.cfg["monster_src"] = self._src_now()
            self._refresh_src_labels()
            self._persist()
            _w = "YOLO 源" if self.cfg["monster_src"] == "yolo" else "OPENCV 源"
            if self.cfg["monster_src"] == "opencv":
                _w += "（已记录；识别待恢复，本阶段出怪仍走 YOLO）"
            self._show_sync("怪物源已切到 %s" % _w, True)
        except Exception as _e:
            try:
                self._show_sync("切换怪物源失败：%r" % (_e,), False)
            except Exception:
                pass

    def _refresh_src_labels(self):
        """两行小字：各自当前真实数据（YOLO 模型名 / OpenCV 模板张数）。
        ★纯文件读取，绝不调后端抓屏函数；读不到就照实说，不编。"""
        # ① YOLO：优先后端已加载的模型路径，读不到再读 data/yolo_config.json
        _ytxt = "未配置模型"
        try:
            _p = getattr(self.rec, "_yolo_model_path", None)
            if not _p:
                _doc = _load_json_rel("yolo_config.json")
                if isinstance(_doc, dict):
                    _p = _doc.get("model_path") or _doc.get("model") or ""
            if _p:
                _ytxt = "模型：%s" % os.path.basename(str(_p))
        except Exception:
            _ytxt = "读取失败"
        try:
            self.lb_src_yolo.setText(_ytxt)
        except Exception:
            pass
        # ② OpenCV：数 data/monster_templates 里 monster_*.png 张数（只数，不加载图）
        _ctxt = "模板：0 张"
        try:
            _d = os.path.join("data", "monster_templates")
            _n = 0
            if os.path.isdir(_d):
                for _fn in os.listdir(_d):
                    if _fn.startswith("monster_") and _fn.endswith(".png"):
                        _n += 1
            if _n <= 0:
                _ctxt = ("〔待恢复·识别未接线〕模板：0 张 —— 面板 monster_templates 里没有图，"
                         "录好模板图才认得出；本阶段勾选只记来源，出怪仍走 YOLO")
            else:
                _ctxt = ("〔待恢复·识别未接线〕模板：%d 张 —— 模板有了，识别体等恢复后再接"
                         % _n)
        except Exception:
            _ctxt = "模板：读取失败"
        try:
            self.lb_src_cv.setText(_ctxt)
        except Exception:
            pass

    # ---------- 数值装填/持久化 ----------
    def _load_values(self):
        c = self.cfg
        # ★消毒(02:18):磁盘上被写坏的离谱值(<10秒)一律回默认,不再"忠实装载"垃圾
        def _v(key, dft):
            try:
                n = int(c.get(key) or 0)
            except Exception:
                n = 0
            return n if 10 <= n <= 100000 else dft
        # ★[2026-11-11 18:16 用户「填了捡物时间就是要捡物,没有填就不捡」]
        #   捡物两个框允许 0/空(=不捡物),所以这里【不消毒、不填默认】:
        #   盘里没这两个键=0=不捡;盘里是 100/150 就照实显示。
        def _pv(key):
            try:
                n = int(c.get(key) or 0)
            except Exception:
                n = 0
            return n if 0 <= n <= 100000 else 0
        self.sp_pk_lo.setValue(_pv("pickup_min_s"))
        self.sp_pk_hi.setValue(_pv("pickup_max_s"))
        self.sp_mv_lo.setValue(_v("move_min_s", 80))
        self.sp_mv_hi.setValue(_v("move_max_s", 92))
        self.ck_fall.setChecked(bool(c.get("fall_return", True)))
        # ★怪物源二选一装载：只认 'yolo'/'opencv'，其它一律回落 YOLO（与面板现状一致）
        _src = str(c.get("monster_src") or "yolo").lower()
        if _src not in ("yolo", "opencv"):
            _src = "yolo"
        self.ck_src_yolo.setChecked(_src == "yolo")
        self.ck_src_cv.setChecked(_src == "opencv")
        self._refresh_src_labels()
        # 按钮两态:以后端【当下】是否在跑原地打怪为准,不从盘里继承(否则重启后按钮状态是假的)
        self._refresh_run_face()

    def _persist(self):
        """每次改动：落盘 + best-effort 热更新后端（后端每 tick 读 _inplace_cfg，即时生效）。
        ★装载完成前(_ready=False)一律不落盘——构建期控件信号误触发会把垃圾值写进磁盘。"""
        if not getattr(self, "_ready", False):
            return
        self.cfg["move_min_s"] = int(self.sp_mv_lo.value())
        self.cfg["move_max_s"] = int(self.sp_mv_hi.value())
        # ★[2026-11-11 18:16]捡物时间:填了才捡(两个都>0),0/空=不捡物
        self.cfg["pickup_min_s"] = int(self.sp_pk_lo.value())
        self.cfg["pickup_max_s"] = int(self.sp_pk_hi.value())
        self.cfg["fall_return"] = bool(self.ck_fall.isChecked())
        # ★[2026-11-11 18:32]怪物源二选一：只存 yolo / opencv 两个合法值
        self.cfg["monster_src"] = self._src_now()
        _save_cfg(self.cfg)
        try:                                    # 热更新真后端（占位壳失败也无妨,启动时会读文件）
            self.rec._inplace_cfg = {k: (list(v) if k == "groups" else v)
                                     for k, v in self.cfg.items() if k != "enabled"}
        except Exception:
            pass

    # ---------- 独立启动按钮：开始 / 结束 两态 ----------
    def _ind_running(self):
        """★★[2026-11-11 定点打怪·第7项]按钮两态只认后端 _inplace_running。
        旧代码先试 rec.is_running("fight") —— 那是 18:11 已移进 _dev/_indep_removed_1811/
        的独立引擎接口,真后端 dt_main 根本没有这个方法;后端未加载时 RecSlot.__getattr__
        返回 _NullBackend,它的 __call__ 返回 None 但 callable 为真 → 这里直接 return False,
        永远不会回退到 _inplace_running ⇒ 启动几秒内点按钮显示「启动失败」、再点会重复启动。
        现在只读后端这一个运行标志(纯数据读取,不改主线任何函数)。"""
        try:
            return bool(getattr(self.rec, "_inplace_running", False))
        except Exception:
            return False

    def _apply_run_icon(self):
        """★[2026-11-11 19:11 用户「弄得和面板上的运行一样的」]图标与面板【运行】同规格：
        停=play(三角) / 跑=stopbox(方块)，15x15、白色描边(绿底/深底上都清楚)。
        ★全程 try —— Qt 槽／构建期抛异常会崩进程；图标取不到就空图标，不影响按钮功能。"""
        try:
            _run = self._ind_running()
            _name = "stopbox" if _run else "play"
            _ico = _ui_icon(_name, "#ffffff", 15)
            if not _ico.isNull() or self.btn_ind_run.icon().isNull():
                self.btn_ind_run.setIcon(_ico)
                self.btn_ind_run.setIconSize(QSize(15, 15))
        except Exception:
            pass

    def _refresh_run_face(self):
        """按钮两态换脸:跑=【结束原地打怪】(深灰 #stop),停=【开始原地打怪】(绿 #run)。
        直接切 objectName 吃 ui_common 全局 QSS,再 unpolish/polish 让样式立刻生效。
        ★图标同步换:play ↔ stopbox(与面板【运行】/【停止】同一对图标)。"""
        try:
            _run = self._ind_running()
            _txt = "结束原地打怪" if _run else "开始原地打怪"
            _obj = "stop" if _run else "run"
            if self.btn_ind_run.text() != _txt:
                self.btn_ind_run.setText(_txt)
            if self.btn_ind_run.objectName() != _obj:
                self.btn_ind_run.setObjectName(_obj)
                self.btn_ind_run.style().unpolish(self.btn_ind_run)
                self.btn_ind_run.style().polish(self.btn_ind_run)
                self.btn_ind_run.update()
            self._apply_run_icon()
        except Exception:
            pass

    def _on_ind_run_btn(self):
        """★[2026-11-11 18:19 用户截图定稿]点一下开始、再点一下结束。
        只调后端现成的 _start_inplace/_stop_inplace(已核实:两者全程不碰 self.sct / cv2 窗口),
        不自己写引擎、不改后端任何函数体。全程 try 包裹 —— Qt 槽里抛异常会直接崩进程。"""
        try:
            if not getattr(self, "_ready", False):
                return
            # 点按钮前先把页面参数落盘,后端启动即按最新参数跑
            self._persist()
            rec = self.rec
            if self._ind_running():
                _fn = getattr(rec, "_stop_inplace", None)
                if callable(_fn):
                    _fn()
                    _msg, _ok = "原地打怪已结束", True
                else:
                    _msg, _ok = "结束失败：后端没有停止入口", False
            else:
                _fn = getattr(rec, "_start_inplace", None)
                if callable(_fn):
                    _fn()
                    _msg = "原地打怪已启动" if self._ind_running() else "启动失败：后端没有真正开起来"
                    _ok = bool(self._ind_running())
                else:
                    _msg, _ok = "启动失败：后端没有启动入口", False
            self._refresh_run_face()
            self._show_sync(_msg, _ok)
            try:
                rec._add_log(_msg)
            except Exception:
                pass
        except Exception as _e:
            try:
                self._show_sync("操作失败：%r" % (_e,), False)
            except Exception:
                pass

    # ---------- 旧共用勾选框入口（已随那排删除,保留空壳防老调用点报错） ----------
    def _on_enable_toggled(self, checked):
        return

    def _sync_enable_state(self, want):
        want = bool(want)
        action = "勾选" if want else "取消"
        rec = self.rec
        # 1) 后端是否已挂载(占位槽未 attach 时 setattr 只落槽上,不能算成功)
        ready = True
        try:
            _rf = getattr(rec, "ready", None)
            if callable(_rf):
                ready = bool(_rf())
        except Exception:
            ready = False
        # 2) 走后端唯一写入口,再回读真实状态(不是信自己刚写的值)
        got = None
        if ready:
            try:
                _fn = getattr(rec, "_set_inplace_enabled", None)
                if callable(_fn):
                    got = bool(_fn(want, "设置窗"))
                else:
                    setattr(rec, "_inplace_enabled", want)
                    got = bool(getattr(rec, "_inplace_enabled", False))
            except Exception as _e:
                got = None
                print("[原地打怪] 同步后端开关异常: %r" % (_e,))
        else:
            try:                                # 后端未就绪:先落占位槽,attach 时按白名单回灌
                rec._inplace_enabled = want
            except Exception:
                pass
        # 3) 按真实结果提示(三种:成功/失败/后端未就绪暂存)
        if got == want:
            text, ok = "%s成功：后端已%s" % (action, "开启原地打怪" if want else "关闭原地打怪"), True
        elif not ready:
            text, ok = "%s已保存，后端未就绪（加载完自动同步）" % action, False
        else:
            text, ok = "%s不成功：后端仍是%s" % (action, "开启" if got else "关闭"), False
        self._show_sync(text, ok)
        try:                                    # 屏上大字(与运行提示同通道)
            rec._flash_hint(text, 3000, fail=not ok)
        except Exception:
            pass
        try:                                    # 运行日志留证
            rec._add_log(text)
        except Exception:
            pass

    def _show_sync(self, text, ok):
        """窗口内小提示行:4秒后自动清空;用序号防止旧定时器清掉新提示。"""
        try:
            self._sync_seq = int(getattr(self, "_sync_seq", 0)) + 1
            _seq = self._sync_seq
            self.lb_sync.setText(text)
            self.lb_sync.setStyleSheet(
                "QLabel{color:%s;font-size:12px;font-weight:bold;}" % (_GREEN if ok else _RED))
            QTimer.singleShot(4000, lambda: self._clear_sync(_seq))
        except Exception:
            pass

    def _clear_sync(self, seq):
        try:
            if int(getattr(self, "_sync_seq", 0)) == seq:
                self.lb_sync.setText("")
                self.lb_sync.setStyleSheet("QLabel{color:#666;font-size:12px;}")
        except Exception:
            pass
