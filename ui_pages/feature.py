# -*- coding: utf-8 -*-
"""特征录制页（照设计稿 page-feature 还原，PAGE_ORDER=10）

人物特征·角色识别（角色选择 + 8 行特征列表 + 白框跟踪参数）
怪物特征（左右特征列表 + 添加/清除）
血条/伤害数字模板 / 黑名单区域

[2026-10-27 对接后台] 只对接、不新增功能、不改 dt_main.py 一行：
  · 角色套下拉/新建/改名/删除 → _role_rec["characters"] + _role_new/select/rename/delete_character
  · 8 行锚点采集 → _anchor_cap_req 请求标志（主循环执行 _capture_role_anchor，同首页基点采集；
    _capture_role_anchor 用 self.sct 抓图+开 cv2 框选窗，Qt 线程直接调会 access violation）
  · 锚点行状态/实时识别率 → _role_has_anchor + _role_rec["anchors"] 元数据 + _role_last_scores
  · 实时锚点横幅 → _role_last_scores（只读检测线程现成分数，不自己抓帧；不运行时显示未识别）
  · 白框跟踪参数 9 框 → _role_rec["params"][k] + _save_role_recognize（值类型 int/float 与
    后端 ROLE_TRACK_DEFAULT 同口径，空值回落默认）
  · 跟手帧率 → params["move_fps"]（三档 33/20/16ms，与后端 MOVE_FPS_LEVELS/MOVE_FPS_CN 同值）
  · 怪物数据下拉 → 显示 _yolo_model_path 当前值；「选择模型文件…」→ _select_yolo_model()
  · 怪物特征列表 → _monster_templates 真实数据；X/Y 偏移写回 + _save_monster_meta；
    单个删 → _delete_monster_template；缩略图取自模板 img（内存数组，无 IO）
  · 相似度 → _match_sim["monster"] + _save_match_sim
  · 血伤相似 → _vital_tpl_sim + _save_vital_templates（0.3~0.99 才收，同旧弹窗校验）
  · 血条/伤害「清除」→ 弹列表逐个删（后端只有 _delete_vital_template，没有清全部方法）
  · 黑名单清空全部 → _role_rec["blocklist"]=[] + _save_role_recognize（同旧 _clear_blk）
  · 黑名单两勾选 → _role_rec["blocklist_monster"/"blocklist_hp_dmg"] + _save_role_recognize
    （原来 setattr(rec,...) 接错属性，真身在 _role_rec 字典里）
"""
import os
import time

from PyQt6.QtWidgets import (QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame,
                             QInputDialog, QMessageBox, QDialog, QDialogButtonBox,
                             QPushButton, QScrollArea, QWidget)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QImage, QPixmap
from ui_common import (card, hintbar, inp, combo_menu, combo_search, button, label, section,
                       hint_text, check, H, V, G, _ui_err)

PAGE_NAME = "特征录制"
PAGE_ORDER = 10


def _dbg(msg):
    """★[2026-11-17 诊断插桩·临时] 面板弹窗轨迹写 debug.log(UI/后端同进程), 定位"确定键失效"用, 定位后撤。
    ★force=True: 非运行态也必须落盘(面板点击大多发生在 bot 停着时, 不豁免就永远观测不到)。"""
    try:
        import dt_main as _dm
        _dm._debug_log("[面板弹窗] " + msg, force=True)
    except Exception:
        pass

# ===== 后端常量镜像（只读不导入 dt_main；值与 ROLE_ANCHORS/ROLE_TRACK_DEFAULT/MOVE_FPS_* 完全一致） =====
# (key, 页面显示名, 未采提示) —— 顺序=面板显示顺序
ANCHOR_ROWS = [
    ("name",   "角色名（主模板）", "未采"),
    ("face_r", "面部 · 朝右",     "未采"),
    ("back",   "后脑",            "未采"),
    ("skill1", "技能特效1",       "未采 · 人名被特效挡住时冗余"),
    ("skill2", "技能特效2",       "未采 · 需先采特效1"),
    ("pet1",   "宠物名1",         "未采"),
    ("pet2",   "宠物名2",         "未采 · 需先采宠物1"),
    ("pet3",   "宠物名3",         "未采 · 需先采宠物2"),
]
# 按顺序解锁（同旧面板 locked 逻辑）
ANCHOR_LOCKED_BY = {"pet2": "pet1", "pet3": "pet2", "skill2": "skill1"}

# (key, 中文标签, 是否小数, 默认值) —— 与后端 ROLE_TRACK_FIELDS/ROLE_TRACK_DEFAULT 同口径
# ★2026-11-23 口径归一(用户「普通不放大时,以白框上的值来定范围」「以后这种不统一的,全部弄成统一」):
#   第4项是【面板那一格被清空时,保存会写进档案的那个数】(见本文件 _do_save 里 params[key]=dv),
#   不是纯显示占位, 所以必须逐键等于 dt_main.ROLE_TRACK_DEFAULT, 不许页面自己留一套.
#   本表原 rx=180 与标准表 100 分叉(用户清空白框宽那格就会把框打回180), 现按标准表改 100;
#   其余 8 键实测与标准表一致; 放大档 fpx_wide_x/y 按用户口径不动(档案现值 400/200 仍以档案为准).
TRACK_FIELDS = [
    ("rx", "白框宽", False, 100), ("ry", "白框高", False, 120),
    ("fpx_wide_x", "超时放宽X", False, 150), ("fpx_wide_y", "超时放宽Y", False, 150),
    ("faststep", "白框搜索秒", True, 1.5), ("search_range_sec", "寻怪范围秒", True, 2.0),
    ("research", "搜索频率ms", False, 200),
    ("thr", "匹配阈值", True, 0.62), ("maxmove", "最大跳变", False, 48),
]
# 跟手帧率三档（后端 MOVE_FPS_LEVELS=[16,20,25] / MOVE_FPS_CN；默认 20）★[D·S5]只调人物坐标
MOVE_FPS_LEVELS = [(16, "快16ms(约60帧)"), (20, "中20ms(50帧)"), (25, "慢25ms(40帧)")]
MOVE_FPS_DEFAULT = 20

# ★[2026-11-03 11:00 用户「背景就是反向,怪物就是正向,且不用分左右」]
#   原来这里是"左/右"方向标签,现在改成正向/反向:monster=怪(找怪用) / bg=背(反向,压制假怪用)
_MON_DIR_COLOR = {"monster": "#2196F3", "bg": "#009688", "left": "#FF9800", "right": "#2196F3"}
_MON_DIR_TEXT = {"monster": "怪", "bg": "背", "left": "怪", "right": "怪"}

# 角色选择框（按钮样式，仿 combo_menu 外观：白底圆角+右侧箭头）
_CHAR_BTN_STYLE = ("QPushButton{background:#ffffff;border:1px solid #b0b0b0;border-radius:3px;"
                   "min-height:38px;padding:0 12px;font-size:14px;color:#1f1f1f;text-align:left;}"
                   "QPushButton:hover{border-color:#7a7a7a;}")

# 角色锚点模板图目录（=后端 ROLE_REC_DIR 同值: data/role_recognize）
_ROLE_DIR = os.path.join("data", "role_recognize")


def _kv(txt, val, lw=72):
    """标签+数字框行；返回 (容器, 输入框) 供绑定写回。"""
    w = QWidget()
    h = H(spacing=6)
    lb = label(txt, "label")
    lb.setFixedWidth(lw)
    e = inp(val, num=True)
    h.addWidget(lb)
    h.addWidget(e, 1)
    w.setLayout(h)
    return w, e


def _smbtn(text, fn):
    """行内小按钮（采集/移除/删）。ui_common.button 在 fn 有值而 ctx 为空时会弹
    "功能对接中"占位框而不是执行 fn，行内按钮自带逻辑不走 ctx，这里直接用 QPushButton
    + 同款 objectName="sm" 样式。"""
    b = QPushButton(text)
    b.setObjectName("sm")
    b.clicked.connect(lambda _=False: fn())
    return b


def _rebuild_combo_menu(btn, texts, current_text, on_pick):
    """combo_menu 的菜单项是构建时写死的，这里清空重建（角色套列表/当前项会变）。
    on_pick(text) 选中回调；texts 为空时放一个不可点的占位项。"""
    menu = btn.menu()
    if menu is None:
        return
    for act in list(menu.actions()):
        menu.removeAction(act)
    if not texts:
        act = QAction("暂无选项", btn)
        act.setEnabled(False)
        menu.addAction(act)
        return
    for t in texts:
        act = QAction(str(t), btn)
        def _h(_t=t):
            btn.setText(str(_t))
            if on_pick:
                on_pick(str(_t))
        act.triggered.connect(_h)
        menu.addAction(act)
    if current_text:
        btn.setText(str(current_text))


def _np_to_pixmap(arr, tw, th):
    """BGR numpy 数组 → 缩略 QPixmap（怪物/血伤模板行内小图，纯内存无 IO）。"""
    try:
        import numpy as _np
        import cv2 as _cv2
        h, w = arr.shape[:2]
        if h <= 0 or w <= 0:
            return None
        s = min(tw / float(w), th / float(h))
        dw, dh = max(1, int(w * s)), max(1, int(h * s))
        disp = _cv2.resize(arr, (dw, dh), interpolation=_cv2.INTER_AREA)
        rgb = _cv2.cvtColor(disp, _cv2.COLOR_BGR2RGB)
        img = QImage(rgb.data, dw, dh, rgb.strides[0], QImage.Format.Format_RGB888)
        return QPixmap.fromImage(img.copy())
    except Exception:
        return None


def _req_when_ready_factory(rec):
    """home.py 同款：后端未就绪时 300ms 重试（约 20s），就绪后 setattr 请求标志。
    采集类动作（_capture_role_anchor 用 sct 抓图+cv2 框选窗）只能由后端主循环执行。"""
    def _req_when_ready(attr, value, _try=0):
        try:
            _p = getattr(rec, "ready", None)
            _rdy = True
            if callable(_p):
                _rdy = bool(_p())
            if not _rdy:
                if _try < 66:
                    QTimer.singleShot(300, lambda: _req_when_ready(attr, value, _try + 1))
                return
            setattr(rec, attr, value)
        except Exception:
            pass
    return _req_when_ready


def build(rec, ctx):
    page = QWidget()
    root = V(spacing=5, margins=(20, 0, 20, 5))
    _req_anchor = _req_when_ready_factory(rec)

    def _ready():
        try:
            _p = getattr(rec, "ready", None)
            return bool(_p()) if callable(_p) else True
        except Exception:
            return False

    def _rrec():
        """当前角色识别数据 dict（后端就绪后必有；未就绪/占位壳返回 None）"""
        rr = getattr(rec, "_role_rec", None)
        return rr if isinstance(rr, dict) else None

    def _save_rrec():
        try:
            rec._save_role_recognize()
        except Exception:
            pass

    # ================= 人物特征 · 角色识别 =================
    c, cv = card("人物特征 · 角色识别", hint="小锚点多冗余 · 局部半径跟踪", icon_name="feature")
    r = H(spacing=8)
    r.addWidget(label("当前角色", "label"))
    # [2026-10-27 用户定稿] 点角色框弹出选择窗(窗内=名字·改名·删除,点名字=选择并自动关窗);
    # 不再用下拉菜单。外面四按钮=加载/新建/保存/删除。
    char_btn = QPushButton("加载中…")
    char_btn.setStyleSheet(_CHAR_BTN_STYLE)
    char_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    r.addWidget(char_btn, 2)
    r.addStretch(1)
    # [2026-10-27 用户定稿] 已选目标(弹窗里点的名字,只是名字层面,未加载数据):
    # 保存=把当前套数据复制给它;加载=真正切到它。空套(没采过锚点)也能选。
    _pending = {"cid": None}

    def _cur_cid():
        rr = _rrec()
        if rr is None:
            return None
        return rr.get("active")

    def _pick_char_by_name(name):
        # 按名字找套（自动命名不重名；用户改名重名取第一个）
        rr = _rrec()
        if rr is None:
            return None
        for ch in rr.get("characters", []):
            if ch.get("name") == name:
                return ch
        return None

    def _do_new():
        """[2026-10-27 用户定稿] 新建=只造一个空名字:后端 _role_new_character 会自动
        切到新空套,这里立刻切回原套——页面数据不动,用户随后在弹窗里选中新名字,
        点「保存」即把当前套数据整份复制给它(一套数据可复制给无数个角色)。"""
        rr = _rrec()
        prev = (rr or {}).get("active")
        try:
            rec._role_new_character()
            _now = (_rrec() or {}).get("active")
            if prev and _now and prev != _now:
                rec._role_select_character(prev)   # 切回原套,页面显示的数据不变
        except Exception:
            pass
        _refresh_all()

    def _char_pick_dialog():
        """[2026-10-27 用户定稿] 点角色框弹选择窗:每套一行=名字·改名·删除;
        点名字=选为当前(调现成 _role_select_character)并自动关窗;点改名=改该套名;
        点删除=删该套(现成 _role_delete_character,至少保留一套)。"""
        rr = _rrec()
        if rr is None:
            return
        dlg = QDialog(page.window())
        dlg.setWindowTitle("选择角色")
        dlg.setMinimumWidth(420)
        dlg.setMinimumHeight(240)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(14, 12, 14, 10)
        v.setSpacing(6)
        v.addWidget(label("点名字=选为当前 · 点改名=改名字 · 点删除=删该套", "hintTxt"))
        # [2026-10-27 用户要求] 列表区套滚动条:角色套多时(最多10套)可滚动,
        # 固定最大高度(约10行),超出出竖向滚动条
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        list_host = QWidget()
        lv = QVBoxLayout(list_host)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(4)
        scroll.setWidget(list_host)
        v.addWidget(scroll, 1)

        def _rebuild():
            while lv.count():
                _it = lv.takeAt(0)
                _w = _it.widget()
                if _w is not None:
                    _w.deleteLater()
            chars = (rr.get("characters", []))
            aid = rr.get("active")
            for ch in chars:
                is_cur = (ch.get("id") == aid)
                is_sel = (ch.get("id") == _pending.get("cid"))
                row = H(spacing=10, margins=(2, 3, 2, 3))
                wrap = QFrame()
                wrap.setObjectName("featrow")
                if is_cur:  # 当前套(页面正在用的数据)高亮淡绿
                    wrap.setStyleSheet("QFrame{background:#c8e6c9;border-radius:3px;}")
                elif is_sel:  # 已选中(保存目标)淡蓝
                    wrap.setStyleSheet("QFrame{background:#e3f2fd;border-radius:3px;}")
                nm_btn = QPushButton("%s%s" % (ch.get("name", "角色"),
                                               "（当前）" if is_cur else ("（已选）" if is_sel else "")))
                nm_btn.setStyleSheet(("QPushButton{background:%s;border:none;font-size:13px;"
                                      "padding:6px 10px;text-align:left;color:#1f1f1f;}"
                                      "QPushButton:hover{background:#e5f1fb;}")
                                     % ("#c8e6c9" if is_cur else "transparent"))
                nm_btn.setCursor(Qt.CursorShape.PointingHandCursor)

                def _pick(_cid=ch.get("id"), _d=dlg):
                    # [2026-10-27 用户定稿] 点名字=只选中(保存目标),不切套、不换数据、
                    # 不判锚点多少(空套照样能选);要真正换数据点外面「加载」。
                    _pending["cid"] = _cid
                    _refresh_chars()
                    _d.accept()

                nm_btn.clicked.connect(lambda _=False, _c=ch: _pick(_c.get("id"), dlg))

                def _rename_in(_cid=ch.get("id"), _nm=ch.get("name", "")):
                    nm, ok = QInputDialog.getText(dlg, "改名", "角色套名称：", text=_nm)
                    if ok and nm.strip():
                        try:
                            rec._role_rename_character(_cid, nm.strip())
                        except Exception:
                            pass
                        _rebuild()
                        _refresh_all()

                def _del_in(_cid=ch.get("id"), _nm=ch.get("name", "")):
                    chars_live = rr.get("characters", [])
                    if len(chars_live) <= 1:
                        QMessageBox.information(dlg, "提示", "至少保留一套，不能删除最后一套")
                        return
                    if QMessageBox.question(dlg, "删除整套",
                                            "确定删除「%s」？该套全部锚点图都会删除" % _nm) \
                            != QMessageBox.StandardButton.Yes:
                        return
                    try:
                        rec._role_delete_character(_cid)   # 删当前套自动切剩余最新套
                    except Exception:
                        pass
                    if _pending.get("cid") == _cid:
                        _pending["cid"] = None             # 删的就是已选目标,清掉
                    _rebuild()
                    _refresh_all()

                rn_btn = _smbtn("改名", _rename_in)
                rm_btn = _smbtn("删除", _del_in)
                rm_btn.setStyleSheet("color:#e81123;")
                row.addWidget(nm_btn, 1)
                row.addWidget(rn_btn)
                row.addWidget(rm_btn)
                wrap.setLayout(row)
                lv.addWidget(wrap)
            lv.addStretch(1)
            # 窗口高度:行少=贴合内容;行多=封顶360px(约6行),超出出竖向滚动条
            dlg.setFixedHeight(min(90 + len(chars) * 44, 360))
            bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            bb.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
            bb.rejected.connect(dlg.reject)
            bb.accepted.connect(dlg.accept)
            v.addWidget(bb)

        _rebuild()
        dlg.exec()

    char_btn.clicked.connect(lambda _=False: _char_pick_dialog())

    def _do_load():
        """[2026-10-27 用户定稿] 加载=真正切到已选的那套:调现成 _role_select_character
        重挂顶层anchors/清模板缓存/灌该套学习值,然后整页刷新。没选过=重载当前套。"""
        rr = _rrec()
        if rr is None:
            return
        cid = _pending.get("cid") or rr.get("active")
        if not cid:
            return
        try:
            rec._role_select_character(cid)
        except Exception:
            pass
        _pending["cid"] = None
        _refresh_all()

    def _do_del():
        rr = _rrec()
        if rr is None:
            return
        chars = rr.get("characters", [])
        cid = _cur_cid()
        cur = next((ch for ch in chars if ch.get("id") == cid), None)
        if cur is None:
            return
        if len(chars) <= 1:
            QMessageBox.information(page.window(), "提示", "至少保留一套，不能删除最后一套")
            return
        if QMessageBox.question(page.window(), "删除整套",
                                "确定删除「%s」？该套全部锚点图都会删除" % cur.get("name")) \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            rec._role_delete_character(cid)   # delete 内部自动切到剩余最新套
        except Exception:
            pass
        _refresh_all()

    # ===== [2026-10-27 用户要求] 导出/导入:整页数据打包一个 json 文件 =====
    def _do_export():
        """导出=这一页全部数据打包成一个 json:角色套(每套锚点模板图 base64)+白框参数+
        黑名单+怪物特征(图+偏移+方向)+血条/伤害模板+相似度。YOLO模型二进制不打包
        (体积大),只记文件名供对照。全部走后端现成存储结构,导入端可整页还原。"""
        import json as _json
        import base64 as _b64
        import copy as _copy
        import cv2 as _cv2
        from PyQt6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getSaveFileName(page.window(), "导出特征数据",
                                              "特征录制数据.json", "特征数据 (*.json)")
        if not path:
            return
        try:
            data = {"_fmt": "desktools_feature_export", "_ver": 1}
            rr = _rrec()
            if rr is not None:
                # 角色套数据(顶层anchors=当前套引用,不重复导;锚点图单独打包)
                rr_out = _copy.deepcopy({k: v for k, v in rr.items() if k != "anchors"})
                anchor_imgs = {}
                for ch in rr_out.get("characters", []):
                    cid_ = ch.get("id")
                    imgs = {}
                    for k in (ch.get("anchors") or {}):
                        try:
                            p = os.path.join(rec._role_char_dir(cid_), "%s.png" % k)
                            if os.path.exists(p):
                                with open(p, "rb") as fp:
                                    imgs[k] = _b64.b64encode(fp.read()).decode("utf-8")
                        except Exception:
                            pass
                    if imgs:
                        anchor_imgs[str(cid_)] = imgs
                data["role_recognize"] = rr_out
                data["anchor_imgs"] = anchor_imgs
            mons = getattr(rec, "_monster_templates", None)
            if isinstance(mons, list):
                mon_out = []
                for t in mons:
                    try:
                        _ok, _buf = _cv2.imencode(".png", t["img"])
                        if not _ok:
                            continue
                        mon_out.append({"id": t.get("id", 0),
                                        "direction": t.get("direction", "right"),
                                        "offset_x": t.get("offset_x", 0),
                                        "offset_y": t.get("offset_y", 0),
                                        "sim": float(t.get("sim", 0) or 0),
                                        "created_at": t.get("created_at", ""),
                                        "img_b64": _b64.b64encode(_buf).decode("utf-8")})
                    except Exception:
                        pass
                data["monster_templates"] = mon_out
            data["vital"] = {"hp": rec._vital_export_items(rec._vital_list("hp")),
                             "dmg": rec._vital_export_items(rec._vital_list("dmg")),
                             "sim": float(getattr(rec, "_vital_tpl_sim", 0.8) or 0.8)}
            data["match_sim"] = dict(getattr(rec, "_match_sim", None) or {})
            _mp = getattr(rec, "_yolo_model_path", None)
            if _mp:
                data["yolo_model_name"] = os.path.basename(_mp)
            with open(path, "w", encoding="utf-8") as fp:
                _json.dump(data, fp, ensure_ascii=False)
            QMessageBox.information(page.window(), "导出完成",
                                    "已导出到:\n%s\n(共%d套角色)" % (path, len(rr_out.get("characters", []))
                                                                     if rr is not None else 0))
        except Exception as _e:
            QMessageBox.warning(page.window(), "导出失败", "导出失败: %s" % _e)

    def _do_import():
        """导入=选导出的 json 整页还原:锚点模板图写回各角色目录、角色套数据替换并重选
        当前套(现成 _role_select_character 会重挂顶层anchors/清模板缓存/落盘),
        怪物特征/血伤模板走现成 _vital_decode_items 解码+各自落盘,相似度落盘。"""
        import json as _json
        import base64 as _b64
        import numpy as _np
        import cv2 as _cv2
        from PyQt6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(page.window(), "导入特征数据", "",
                                              "特征数据 (*.json);;所有文件 (*)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as fp:
                data = _json.load(fp)
        except Exception as _e:
            QMessageBox.warning(page.window(), "导入失败", "文件读取失败: %s" % _e)
            return
        if not isinstance(data, dict) or data.get("_fmt") != "desktools_feature_export":
            QMessageBox.warning(page.window(), "导入失败", "不是 DeskTools 特征数据文件")
            return
        try:
            # ① 角色套:锚点图先写回各套目录,再替换数据+重选当前套
            rr_in = data.get("role_recognize")
            if isinstance(rr_in, dict) and rr_in.get("characters"):
                for cid_s, imgs in (data.get("anchor_imgs") or {}).items():
                    d = rec._role_char_dir(cid_s)
                    for k, b64s in imgs.items():
                        try:
                            with open(os.path.join(d, "%s.png" % k), "wb") as fp:
                                fp.write(_b64.b64decode(b64s))
                        except Exception:
                            pass
                rr_in.setdefault("params", {})
                rr_in.setdefault("blocklist", [])
                rr_in.setdefault("blocklist_monster", False)
                rr_in.setdefault("blocklist_hp_dmg", False)
                rr_in.setdefault("_seq", 0)
                rec._role_rec = rr_in
                _cid = rr_in.get("active") or rr_in["characters"][-1].get("id")
                rec._role_select_character(_cid)   # 内部:重挂顶层anchors/清缓存/落盘
            # ② 怪物特征
            mons_in = data.get("monster_templates")
            if isinstance(mons_in, list):
                mons = []
                for it in mons_in:
                    try:
                        buf = _np.frombuffer(_b64.b64decode(it["img_b64"]), dtype=_np.uint8)
                        img = _cv2.imdecode(buf, _cv2.IMREAD_COLOR)
                        if img is not None:
                            h, w = img.shape[:2]
                            mons.append({"id": it.get("id", 0), "img": img, "width": w, "height": h,
                                         "offset_x": it.get("offset_x", 0),
                                         "offset_y": it.get("offset_y", 0),
                                         "sim": float(it.get("sim", 0) or 0),
                                         "direction": it.get("direction", "right"),
                                         "created_at": it.get("created_at", "")})
                    except Exception:
                        pass
                rec._monster_templates = mons
                rec._monster_feature_matches = []
                rec._monsters = []
                rec._save_monster_meta()
            # ③ 血条/伤害模板
            vit = data.get("vital")
            if isinstance(vit, dict):
                rec._hpbar_templates = rec._vital_decode_items(vit.get("hp") or [])
                rec._dmg_templates = rec._vital_decode_items(vit.get("dmg") or [])
                try:
                    _sv = float(vit.get("sim", 0.8))
                    if 0.3 < _sv < 0.99:
                        rec._vital_tpl_sim = _sv
                except Exception:
                    pass
                rec._save_vital_templates()
            # ④ 相似度
            ms_in = data.get("match_sim")
            if isinstance(ms_in, dict):
                ms = getattr(rec, "_match_sim", None)
                if isinstance(ms, dict):
                    ms.update(ms_in)
                    rec._save_match_sim()
            # 整页刷新(参数/相似度/勾选回填 + 各列表重建)
            _filled[0] = False
            _tick()
            _rebuild_monster_list(force=True)
            _rebuild_vital_list(force=True)
            _rebuild_blocklist(force=True)
            QMessageBox.information(page.window(), "导入完成", "特征数据已导入:\n%s" % path)
        except Exception as _e:
            QMessageBox.warning(page.window(), "导入失败", "导入失败: %s" % _e)

    def _do_save():
        """[2026-10-27 用户定稿] 保存=把这一页全部数据存到【选中的角色】:
        ①弹窗里选了别的名字(哪怕空套)=把当前套锚点整份复制给它(元数据+模板图,
          覆盖式复制,可复制给无数个角色);没选=存当前套。
        ②白框9参数+跟手帧率+黑名单勾选写回落盘(全局共用),相似度/血伤相似/怪物偏移落盘。
        参数口径同旧面板「保存并关闭」的 _apply_params(dt_main.py:7592)。"""
        import copy as _copy
        import shutil as _shutil
        rr = _rrec()
        if rr is None:
            return
        tgt = _pending.get("cid")
        if tgt and tgt != rr.get("active"):
            try:
                src = next((c for c in rr.get("characters", [])
                            if c.get("id") == rr.get("active")), None)
                dst = next((c for c in rr.get("characters", [])
                            if c.get("id") == tgt), None)
                if src is not None and dst is not None:
                    src_dir = rec._role_char_dir(src.get("id"))
                    dst_dir = rec._role_char_dir(dst.get("id"))
                    dst["anchors"] = _copy.deepcopy(src.get("anchors") or {})  # 整份覆盖复制
                    for k in (dst["anchors"] or {}):
                        p_src = os.path.join(src_dir, "%s.png" % k)
                        if os.path.exists(p_src):
                            os.makedirs(dst_dir, exist_ok=True)
                            _shutil.copyfile(p_src, os.path.join(dst_dir, "%s.png" % k))
            except Exception:
                pass
        try:
            params = rr.setdefault("params", {})
            for key, _cn, isf, dv in TRACK_FIELDS:      # 同旧 _apply_params:空值回落默认
                edit = param_edits.get(key)
                if edit is None:
                    continue
                v = edit.text().strip()
                params[key] = dv if v == "" else (float(v) if isf else int(float(v)))
            for val, cn in MOVE_FPS_LEVELS:             # 跟手帧率
                if mf_combo.text() == cn:
                    params["move_fps"] = val
            rr["blocklist_monster"] = bool(cb1.isChecked())   # 黑名单勾选
            rr["blocklist_hp_dmg"] = bool(cb2.isChecked())
            _save_rrec()
        except Exception:
            pass
        try:
            ms = getattr(rec, "_match_sim", None)       # 相似度
            if isinstance(ms, dict):
                ms["monster"] = sim_e.text().strip() or "0.85"
                rec._save_match_sim()
        except Exception:
            pass
        try:
            _fv = float(vsim_e.text().strip())          # 血伤相似(同旧弹窗校验范围)
            if 0.3 < _fv < 0.99:
                rec._vital_tpl_sim = _fv
            rec._save_vital_templates()                 # 血伤模板存储兜底再落一遍
        except Exception:
            pass
        try:
            rec._save_monster_meta()                    # 怪物特征偏移兜底再落一遍
        except Exception:
            pass
        try:
            # ★[2026-10-30 02:16] 整体相似度改了 → 重建列表,让"留空=用整体"的占位提示
            #   立刻显示新值(否则还显示上一次的旧数,用户会以为没保存)。
            _rebuild_monster_list(force=True)
        except Exception:
            pass
        try:
            b_save.setText("已保存✓")
            QTimer.singleShot(1500, lambda: b_save.setText("保存"))
        except Exception:
            pass
        try:
            # [2026-10-27 用户要求] 屏上显示"保存成功"提示2秒(不用确认):
            # 走后端现成 _flash_hint,新UI置顶浮窗(_HintFloat)会自动显示并按时消失
            rec._flash_hint("保存成功", 2000)
        except Exception:
            pass

    r.addWidget(button("加载", _do_load, ctx, width=64))
    r.addWidget(button("新建", _do_new, ctx, width=64))
    b_save = button("保存", _do_save, ctx, width=64)
    r.addWidget(b_save)
    r.addWidget(button("删除", _do_del, ctx, style="danger", width=64))
    # [2026-10-27 用户要求] 导出/导入:整页数据打包 json / 选文件整页还原
    r.addWidget(button("导出", _do_export, ctx, width=64))
    r.addWidget(button("导入", _do_import, ctx, width=64))
    cv.addLayout(r)

    cv.addWidget(hintbar("优先顺序：角色名 → 宠物名1/2/3 → 面部/后脑。面部只采朝右一张，朝左自动镜像。"))
    # 实时锚点 banner（只读检测线程 _role_last_scores，不自己抓帧）
    b = QFrame()
    b.setStyleSheet("background:#E3F2FD;border:1px solid #90CAF9;border-radius:4px;")
    bv = QVBoxLayout(b)
    bv.setContentsMargins(10, 6, 10, 6)
    bl = QLabel("实时锚点：（采好锚点、游戏画面可见角色时，这里显示坐标 / 识别率 / 朝向）")
    bl.setStyleSheet("color:#1565C0;font-size:11px;background:transparent;")
    bv.addWidget(bl)
    cv.addWidget(b)

    # 特征列表：8 行固定骨架，状态/使能由 500ms 刷新回填真实数据
    fl = QFrame()
    fl.setObjectName("featlist")
    flv = V(spacing=0, margins=(10, 6, 10, 6))
    anchor_ui = {}   # key -> {"cap":按钮, "rm":按钮, "st":状态label, "last":上次状态签名}

    def _featrow(key, name, hint):
        f = QFrame()
        f.setObjectName("featrow")
        h = H(spacing=8, margins=(2, 7, 2, 7))
        b1 = _smbtn("采集", lambda k=key: _req_anchor("_anchor_cap_req", k))
        b2 = _smbtn("移除", lambda k=key: _rm_anchor(k))
        b2.setStyleSheet("color:#e81123;")
        h.addWidget(b1)
        h.addWidget(b2)
        nm = label(name, "label")
        nm.setFixedWidth(84)
        h.addWidget(nm)
        st = label(hint, "unitTxt")
        h.addWidget(st)
        # ★★[19:29用户要求]面部这一行显示【当前朝向:左/右】,一眼看出脸识别到底报什么
        _face_live = None
        if key == "face_r":
            _face_live = label("当前朝向：—", "unitTxt")
            _face_live.setStyleSheet("color:#0078d4;font-weight:600;background:transparent;")
            h.addWidget(_face_live)
        h.addStretch(1)
        # 锚点缩略图（同旧面板：已采行右侧显示模板图，读 _role_anchor_path 现成 png）
        th = QLabel()
        th.setFixedSize(48, 34)
        th.setAlignment(Qt.AlignmentFlag.AlignCenter)
        th.setStyleSheet("background:#f0f0f0;border:1px solid #ccc;")
        h.addWidget(th)
        f.setLayout(h)
        anchor_ui[key] = {"cap": b1, "rm": b2, "st": st, "last": None, "th": th, "thsig": None,
                          "face": _face_live}
        return f

    def _rm_anchor(key):
        try:
            rec._role_remove_anchor(key)   # 纯数据操作：删图+删元数据+落盘
        except Exception:
            pass
        _refresh_anchors(force=True)

    for key, name, hint in ANCHOR_ROWS:
        flv.addWidget(_featrow(key, name, hint))
    fl.setLayout(flv)
    cv.addWidget(fl)

    # 白框跟踪参数（写回 _role_rec["params"] + 落盘；空值回落默认，同旧 _apply_params）
    cv.addWidget(section("白框跟踪参数（融合预测 · 光点影子版）"))
    param_edits = {}

    def _bind_param(key, edit, is_float, default):
        param_edits[key] = edit

        def _save():
            rr = _rrec()
            if rr is None:
                return
            v = edit.text().strip()
            try:
                params = rr.setdefault("params", {})
                if v == "":
                    params[key] = default
                else:
                    params[key] = float(v) if is_float else int(float(v))
                _save_rrec()
            except Exception:
                pass
        edit.editingFinished.connect(_save)

    cv.addWidget(label("【框尺寸】", "hintTxt"))
    g1 = G(2, 16, 6)
    _grid_pairs = [TRACK_FIELDS[0:2], TRACK_FIELDS[2:4]]
    for gi, pair in enumerate(_grid_pairs):
        for ci, (key, cn, isf, dv) in enumerate(pair):
            w, e = _kv(cn, dv)
            _bind_param(key, e, isf, dv)
            g1.addWidget(w, gi, ci)
    cv.addLayout(g1)

    cv.addWidget(label("【时间节奏】", "hintTxt"))
    g2 = G(2, 16, 6)
    _t_fields = TRACK_FIELDS[4:7]
    for ci, (key, cn, isf, dv) in enumerate(_t_fields):
        w, e = _kv(cn, dv)
        _bind_param(key, e, isf, dv)
        g2.addWidget(w, ci // 2, ci % 2)
    cv.addLayout(g2)

    cv.addWidget(label("【判定阈值】", "hintTxt"))
    g3 = G(2, 16, 6)
    for ci, (key, cn, isf, dv) in enumerate(TRACK_FIELDS[7:9]):
        w, e = _kv(cn, dv)
        _bind_param(key, e, isf, dv)
        g3.addWidget(w, 0, ci)
    cv.addLayout(g3)

    cv.addWidget(label("【其他】", "hintTxt"))
    def _pick_move_fps(text):
        rr = _rrec()
        if rr is None:
            return
        for val, cn in MOVE_FPS_LEVELS:
            if cn == text:
                try:
                    rr.setdefault("params", {})["move_fps"] = val
                    _save_rrec()
                except Exception:
                    pass
                return

    ro = H(spacing=8)
    lb = label("跟手帧率", "label"); lb.setFixedWidth(72)
    ro.addWidget(lb)
    mf_combo = combo_menu("标准20ms(50帧)", items=[t for _, t in MOVE_FPS_LEVELS],
                          on_select=_pick_move_fps)
    ro.addWidget(mf_combo, 1)
    cv.addLayout(ro)
    cv.addWidget(hint_text("走路/上梯时按跟手帧率跑，静止自动省电到 100ms"))
    root.addWidget(c)

    # ================= 怪物特征 =================
    c2, c2v = card("怪物特征", hint="每个特征独立偏移到怪物中心", icon_name="monster")
    rm = H(spacing=8)

    # ★★[2026-11-11 用户定稿] YOLO 模型下拉改成「可搜索 + 文件夹批量加载」:
    #   「改成下拉菜单，到时候会有上百个的名字要展现出来，并且要弄个搜索名字的功能」
    #   「平常就显示15个最多，当要搜索时再显示别的」
    #   「YOLO怪物可以直接文件夹，把里面所有的 YOLO 文件一次加载出来，放在下拉菜单中，用来选取」
    #   「前面的15个位置可以记忆最近用过的15个，没用过到15个时按顺序填充满作下的名额」
    _YOLO_PICK_FILE = "__pick_yolo_file__"     # 特殊项: 弹单文件对话框
    _yolo_name_cache = {}                       # 绝对路径 → 菜单显示名(带层级)
    _yolo_root_cache = [None]                   # ★选文件夹后显式根目录,扫描直通不依赖间接取值
    # ★页面可能【先于后端就绪】构建(那时扫不到模型, 菜单是空的) → 就绪后由 _tick 补建一次
    _yolo_menu_ready = [False]

    def _yolo_scan():
        """递归扫模型目录(.onnx) → [(显示名, 绝对路径)]; 任何异常返回 []。后端只列文件名不加载模型。"""
        try:
            _r = list(rec._yolo_scan_models(_yolo_root_cache[0]) or [])
        except Exception as _eSc:
            _ui_err("[YOLO-UI] 扫描异常(列表空真因): %r" % (_eSc,))
            _r = []
        for _n, _p in _r:
            try:
                _yolo_name_cache[_p] = _n
            except Exception:
                pass
        return _r

    def _yolo_display():
        """当前模型显示名: 优先用扫描列表里的(带层级, 和下拉同一口径), 否则退回 目录\\文件名.ONNX。"""
        try:
            p = getattr(rec, "_yolo_model_path", None)
            if p:
                _n = _yolo_name_cache.get(p)
                if _n:
                    return _n
                folder = os.path.basename(os.path.dirname(p)) or ""
                fname = os.path.basename(p)
                if fname.lower().endswith(".onnx"):
                    fname = fname[:-5].upper() + ".ONNX"
                return ("%s\\%s" % (folder, fname)) if folder else fname
        except Exception:
            pass
        return "未选择模型"

    def _yolo_menu_data():
        """→ (快捷项, 全量项)。
        快捷位(用户定稿): 前 15 个 = 最近用过的(最近在前) + 不满 15 时按扫描顺序补满。"""
        allm = _yolo_scan()
        try:
            recent = [p for p in (getattr(rec, "_yolo_recent", []) or []) if p]
        except Exception:
            recent = []
        name_of = {}
        for _n, _p in allm:
            name_of[_p] = _n
        quick_p = []
        for p in recent:
            if p in name_of and p not in quick_p:
                quick_p.append(p)
        for _n, _p in allm:
            if len(quick_p) >= 15:
                break
            if _p not in quick_p:
                quick_p.append(_p)
        if allm:
            # ★[2026-11-20用户] 删"选择单个模型文件…"末项:多余,直接点列表中的模型即可。
            quick = [(name_of[p], p) for p in quick_p[:15]]
            everything = list(allm)
        else:
            # 没扫到模型: 只留一个提示项(不可选, data=None)
            quick = [("（未找到模型，点右侧「YOLO怪物」选文件夹）", None)]
            everything = list(quick)
        return quick, everything

    # ★[2026-11-19] 自绘QFrame弹层在真机不渲染(点下拉没反应)→改原生QComboBox(点击必弹)+独立搜索框过滤。
    from PyQt6.QtWidgets import QComboBox, QLineEdit
    from PyQt6.QtWidgets import QSizePolicy as _QSP
    _yolo_quick_cache = [[]]
    _yolo_all_cache = [[]]
    yolo_combo = QComboBox()
    yolo_combo.setEditable(False)
    yolo_combo.setMaxVisibleItems(15)
    yolo_combo.setSizePolicy(_QSP.Policy.Expanding, _QSP.Policy.Fixed)
    yolo_combo.setStyleSheet("QComboBox{background:#fff;border:1px solid #b0b0b0;border-radius:3px;"
                             "min-height:38px;padding:0 8px;font-size:14px;color:#1f1f1f;}"
                             "QComboBox QAbstractItemView{background:#fff;color:#1f1f1f;font-size:13px;}")
    yolo_search = QLineEdit()
    yolo_search.setPlaceholderText("搜索模型名…")
    yolo_search.setFixedWidth(120)

    def _fill_combo(items):
        try:
            yolo_combo.blockSignals(True)
            yolo_combo.clear()
            for _n, _d in items:
                yolo_combo.addItem(str(_n), _d)
            yolo_combo.blockSignals(False)
        except Exception as _eFc:
            _ui_err("[YOLO-UI] _fill_combo异常: %r" % (_eFc,))

    def _on_yolo_search(t):
        try:
            _q = str(t or "").strip().lower()
            if not _q:
                _fill_combo(_yolo_quick_cache[0])
                return
            _hits = [(_n, _d) for _n, _d in _yolo_all_cache[0] if _q in str(_n).lower()]
            _fill_combo(_hits[:200])
        except Exception as _eSe:
            _ui_err("[YOLO-UI] 搜索异常: %r" % (_eSe,))

    def _refresh_yolo_text():
        try:
            _disp = _yolo_display()
            _idx = yolo_combo.findText(_disp)
            if _idx < 0:
                yolo_combo.addItem(_disp, None)
                _idx = yolo_combo.count() - 1
            yolo_combo.blockSignals(True)
            yolo_combo.setCurrentIndex(_idx)
            yolo_combo.blockSignals(False)
        except Exception as _eRt:
            _ui_err("[YOLO-UI] 回显异常: %r" % (_eRt,))

    # ★[2026-11-19] 选模型卡=UI线程同步加载38MB模型→挪后台线程,信号queued回主线程回显。
    import threading as _thr
    from PyQt6.QtCore import QObject as _QObject, pyqtSignal as _pyqtSignal

    class _YSig(_QObject):
        done = _pyqtSignal()
    _ysig = _YSig()
    _ysig.done.connect(_refresh_yolo_text)

    def _load_bg(_p):
        try:
            rec._apply_yolo_model(_p)
        except Exception as _eLb:
            _ui_err("[YOLO-UI] 后台加载异常: %r" % (_eLb,))
        finally:
            _ysig.done.emit()

    def _on_yolo_pick(_name, data):
        """下拉选中: 切模型(后台加载不卡UI) / 弹单文件对话框。"""
        try:
            if data == _YOLO_PICK_FILE:
                rec._select_yolo_model()
                _refresh_yolo_text()
            elif data:
                _thr.Thread(target=_load_bg, args=(str(data),), daemon=True).start()
        except Exception as _ePk:
            _ui_err("[YOLO-UI] 选中异常: %r" % (_ePk,))

    def _on_combo_idx(i):
        if i < 0:
            return
        _on_yolo_pick(yolo_combo.itemText(i), yolo_combo.itemData(i))

    def _rebuild_yolo_menu():
        """选完文件夹/切完模型后重建: 重扫目录 → 换快捷15 + 搜索全量。"""
        try:
            q, a = _yolo_menu_data()
            _yolo_quick_cache[0] = q
            _yolo_all_cache[0] = a
            _fill_combo(q)
        except Exception as _eRb:
            _ui_err("[YOLO-UI] 重建菜单异常(选文件夹后不填真因): %r" % (_eRb,))
        _refresh_yolo_text()

    def _pick_yolo_dir(*_):
        """「YOLO怪物」= 选文件夹 → 递归扫里面全部 .onnx → 一次填进下拉(记目录, 下次启动自动扫)。"""
        try:
            _d = rec._win32_pick_dir("选择 YOLO 模型文件夹（递归扫描 .onnx）")
        except Exception:
            _d = None
        if not _d:
            return
        try:
            rec._set_yolo_model_dir(_d)
        except Exception as _eSd:
            _ui_err("[YOLO-UI] 记目录异常: %r" % (_eSd,))
        _yolo_root_cache[0] = _d      # ★显式根目录直通扫描,保证选文件夹后填列表
        _rebuild_yolo_menu()

    yolo_combo.currentIndexChanged.connect(_on_combo_idx)
    yolo_search.textChanged.connect(_on_yolo_search)
    _rebuild_yolo_menu()
    rm.addWidget(yolo_search)
    rm.addWidget(yolo_combo, 1)
    # ★★[2026-11-11 用户定稿] 「YOLO怪物」= 直接选文件夹, 一次把里面的模型全加载进下拉
    rm.addWidget(button("YOLO怪物", _pick_yolo_dir, ctx))
    c2v.addLayout(rm)

    # 特征列表：真实 _monster_templates 数据（X/Y 偏移写回 + 单个删）
    lb_box = QFrame()
    lb_box.setObjectName("featlist")
    lbv = V(spacing=0, margins=(10, 6, 10, 6))
    lb_box.setLayout(lbv)
    # ★[2026-10-30 02:20 用户「特征只能录十套吗」→ 上限改 20]
    #   20 行 × 35px = 714px,页面装不下 → 包一层滚动区。
    # ★[2026-10-30 02:38 用户「怪物特征现在只显示一个,要滚动了,最少要显示十个」]
    #   只设 maximumHeight(352) 没用:QScrollArea 在 VBox 里会被上面的控件挤扁,
    #   无头实测 20 行时【滚动区实际只有 58px】(内容 714px) → 屏幕上一行半都看不到。
    #   所以必须同时设 minimumHeight,把"最少 10 行"这个下限钉死。
    #   行高 35px / 容器上下留白 12px 是 _dev/_measure_featrow.py 无头实测值(不是估算)。
    _MON_ROW_H = 35
    _MON_LIST_PAD = 12
    _MON_LIST_MIN_ROWS = 10     # 用户:最少显示十行,多出来的滚动
    _lb_scroll = QScrollArea()
    _lb_scroll.setWidgetResizable(True)
    _lb_scroll.setFrameShape(QFrame.Shape.NoFrame)
    _lb_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    _lb_scroll.setWidget(lb_box)

    def _fit_list_height(n_rows):
        """可视高度 = 行数(最多10行)×行高 + 留白;行少时贴合内容,不留空白。"""
        _n = max(1, min(int(n_rows), _MON_LIST_MIN_ROWS))
        _h = _n * _MON_ROW_H + _MON_LIST_PAD
        _lb_scroll.setMinimumHeight(_h)
        _lb_scroll.setMaximumHeight(_h)

    _fit_list_height(1)

    # ★[2026-11-03 11:30 用户「如果模板满了，你弄个提示文字出来」]
    #   常驻计数条: 随时能看到还剩几套,满了变红;顺带显示背景库套数。
    #   ★[2026-11-03] 改成两个可点标签:点怪物显示怪物列表,点背景显示背景列表
    _tpl_view_mode = ["monster"]   # "monster" or "bg"
    _mon_tab = QPushButton("怪物 0/30")
    _bg_tab = QPushButton("背景 0/30")
    for _btn in (_mon_tab, _bg_tab):
        _btn.setFixedHeight(22)
        _btn.setCursor(Qt.CursorShape.PointingHandCursor)
        _btn.setStyleSheet("font-size:11px;padding:1px 8px;border:1px solid #ccc;border-radius:3px;")
    _tab_row = H(spacing=4, margins=(0, 0, 0, 0))
    _tab_row.addWidget(_mon_tab)
    _tab_row.addWidget(_bg_tab)
    _tab_row.addStretch(1)

    def _refresh_mon_count():
        try:
            _m = getattr(rec, "_monster_templates", None)
            _b = getattr(rec, "_bg_templates", None)
            _mn = len(_m) if isinstance(_m, list) else 0
            _bn = len(_b) if isinstance(_b, list) else 0
            _mmax = getattr(rec, "MONSTER_MAX_TEMPLATES", 30)
            _bmax = getattr(rec, "MONSTER_MAX_BG_TEMPLATES", 30)
            try:
                import dt_main as _dm
                _mmax = getattr(_dm, "MONSTER_MAX_TEMPLATES", _mmax)
                _bmax = getattr(_dm, "MONSTER_MAX_BG_TEMPLATES", _bmax)
            except Exception:
                pass
            _mon_tab.setText("怪物 %d/%d" % (_mn, _mmax))
            _bg_tab.setText("背景 %d/%d" % (_bn, _bmax))
            # 高亮当前选中标签
            _mon_on = (_tpl_view_mode[0] == "monster")
            _bg_on = (_tpl_view_mode[0] == "bg")
            _mon_tab.setStyleSheet(
                "font-size:11px;padding:1px 8px;border:1px solid #2196F3;border-radius:3px;"
                "background:#2196F3;color:#fff;font-weight:bold;" if _mon_on else
                "font-size:11px;padding:1px 8px;border:1px solid #ccc;border-radius:3px;background:#f0f0f0;color:#333;")
            _bg_tab.setStyleSheet(
                "font-size:11px;padding:1px 8px;border:1px solid #4CAF50;border-radius:3px;"
                "background:#4CAF50;color:#fff;font-weight:bold;" if _bg_on else
                "font-size:11px;padding:1px 8px;border:1px solid #ccc;border-radius:3px;background:#f0f0f0;color:#333;")
        except Exception:
            pass

    def _switch_mon_tab():
        _tpl_view_mode[0] = "monster"
        _mon_sig[0] = None   # 强制重建
        _refresh_mon_count()
        _rebuild_monster_list(force=True)
    def _switch_bg_tab():
        _tpl_view_mode[0] = "bg"
        _mon_sig[0] = None
        _refresh_mon_count()
        _rebuild_monster_list(force=True)
    _mon_tab.clicked.connect(_switch_mon_tab)
    _bg_tab.clicked.connect(_switch_bg_tab)

    c2v.addLayout(_tab_row)
    c2v.addWidget(_lb_scroll)
    _mon_sig = [None]   # 上次列表签名（id串），变了才重建，避免打字时被重建打断

    def _write_mon_offset(tid, ex, ey):
        tpls = getattr(rec, "_monster_templates", None)
        if not isinstance(tpls, list):
            return
        try:
            ox = int(ex.text().strip() or "0")
            oy = int(ey.text().strip() or "0")
        except ValueError:
            return
        for t in tpls:
            if t.get("id") == tid:
                t["offset_x"] = ox
                t["offset_y"] = oy
                break
        try:
            rec._save_monster_meta()
        except Exception:
            pass

    def _write_mon_sim(tid, e):
        """★[2026-10-30 02:16 用户「帮我弄个相似度的值调节的,单条调节,下面的0.75是整体调节,
        单个调节设了的,就不会再生效整体调节的」]
        单条相似度:填了值(0.05~0.99)→ 存进 tpl["sim"],这套用自己的;
        清空      → sim=0,回落到整体相似度(面板上那个大框)。
        语义与「一键X/Y偏移 vs 单项偏移」完全一致(单项有值用单项,没设用整体)。"""
        tpls = getattr(rec, "_monster_templates", None)
        if not isinstance(tpls, list):
            return
        _txt = e.text().strip()
        _v = 0.0
        if _txt:
            try:
                _v = float(_txt)
            except ValueError:
                e.setText("")
                return
            _v = max(0.05, min(0.99, _v))
        for t in tpls:
            if t.get("id") == tid:
                t["sim"] = _v
                break
        try:
            rec._save_monster_meta()
        except Exception:
            pass
        e.setText(("%g" % _v) if _v > 0 else "")     # 0 → 留空(空=用整体)

    def _rebuild_monster_list(force=False):
        _is_bg = (_tpl_view_mode[0] == "bg")
        tpls = getattr(rec, "_bg_templates", None) if _is_bg else getattr(rec, "_monster_templates", None)
        if not isinstance(tpls, list):
            tpls = []
        _refresh_mon_count()      # ★[11:30] 计数条每次都刷,不受下面 sig 短路影响
        sig = ("bg:" if _is_bg else "mon:") + ",".join(str(t.get("id")) for t in tpls)
        if not force and sig == _mon_sig[0]:
            return
        _mon_sig[0] = sig
        while lbv.count():
            _it = lbv.takeAt(0)
            _w = _it.widget()
            if _w is not None:
                _w.deleteLater()
        if not tpls:
            emp = label("暂无背景模板，右键画面上的点选「这是背景」录入" if _is_bg
                        else "暂无怪物特征，点下方按钮添加", "unitTxt")
            emp.setStyleSheet("padding:6px;")
            lbv.addWidget(emp)
            _fit_list_height(1)
            return
        # ★背景模式:只显示 #id + 尺寸 + 缩略图 + 删除(不要偏移/相似度)
        if _is_bg:
            for tpl in tpls:
                bv_row = H(spacing=8, margins=(2, 2, 2, 2))
                bv_row.setObjectName("featrow")
                idx = label("#%s" % str(tpl.get("id", "?")), "label"); idx.setFixedWidth(36)
                bv_row.addWidget(idx)
                bv_row.addWidget(label("%d×%d" % (tpl.get("width", 0), tpl.get("height", 0)), "hintTxt"))
                pm = _np_to_pixmap(tpl.get("img"), 24, 24)
                if pm is not None:
                    th_lb = QLabel()
                    th_lb.setPixmap(pm)
                    th_lb.setStyleSheet("border:1px solid #4CAF50;background:#E8F5E9;")
                    bv_row.addWidget(th_lb)
                bv_row.addStretch(1)
                _tid = tpl.get("id", 0)
                def _del_bg(_tid=_tid):
                    tpls_live = getattr(rec, "_bg_templates", None)
                    if not isinstance(tpls_live, list):
                        return
                    for i, t in enumerate(tpls_live):
                        if t.get("id") == _tid:
                            if QMessageBox.question(page.window(), "确认",
                                                    "删除背景模板#%s？" % str(_tid)) \
                                    != QMessageBox.StandardButton.Yes:
                                return
                            try:
                                tpls_live.pop(i)
                                import os as _os
                                _p = _os.path.join(_os.path.dirname(
                                    getattr(rec, "_monster_meta_path", "")),
                                    "bg_%s.png" % str(_tid))
                                if _os.path.exists(_p):
                                    try: _os.remove(_p)
                                    except Exception: pass
                                rec._save_monster_meta()
                            except Exception:
                                pass
                            _rebuild_monster_list(force=True)
                            return
                bd = _smbtn("删", _del_bg)
                bd.setStyleSheet("background:#FF6666;color:#fff;border:1px solid #FF6666;")
                bv_row.addWidget(bd)
                wrap = QFrame()
                wrap.setObjectName("featrow")
                wrap.setLayout(bv_row)
                lbv.addWidget(wrap)
            _fit_list_height(len(tpls))
            return
        # ★怪物模式:原有渲染(#id + 方向 + X/Y + 相似度 + 尺寸 + 缩略图 + 删除)
        for tpl in tpls:
            bv_row = H(spacing=8, margins=(2, 2, 2, 2))   # 上下收窄(2026-10-29 行高减到3/4)
            bv_row.setObjectName("featrow")
            idx = label("#%d" % tpl.get("id", 0), "label"); idx.setFixedWidth(24)
            bv_row.addWidget(idx)
            direction = tpl.get("kind") or tpl.get("direction", "monster")
            tg = QLabel(_MON_DIR_TEXT.get(direction, "怪"))
            tg.setStyleSheet("background:%s;color:#fff;font-size:10px;padding:1px 5px;border-radius:2px;"
                             % _MON_DIR_COLOR.get(direction, "#2196F3"))
            tg.setFixedWidth(26)
            tg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bv_row.addWidget(tg)
            bv_row.addWidget(label("X:", "hintTxt"))
            inp_x = inp(str(tpl.get("offset_x", 0)), num=True, height=26)
            # ★[2026-10-29 18:08 用户「框太高了,下面一截不显示,高减低1/4」] 全局QSS的
            #   QLineEdit min-height:38px 会盖过 setFixedHeight(26)(与按钮38px同一个坑)，
            #   num=true 又是18px大字 → 每行实际~50px,列表底部被截。行内样式表优先级更高，
            #   压到28px(≈38的3/4)+13px字,行高整体降到3/4。
            _row_inp_qss = "min-height:28px;max-height:28px;padding:0 6px;font-size:13px;font-weight:600;"
            inp_x.setStyleSheet(_row_inp_qss)
            bv_row.addWidget(inp_x, 1)
            bv_row.addWidget(label("Y:", "hintTxt"))
            inp_y = inp(str(tpl.get("offset_y", 0)), num=True, height=26)
            inp_y.setStyleSheet(_row_inp_qss)
            bv_row.addWidget(inp_y, 1)
            # ★[2026-10-30 02:16 单条相似度框] 放在 Y 偏移框右边、尺寸文字左边(用户截图红框位置)。
            #   留空 = 跟随整体相似度(灰字提示那个值);填了 = 这套特征用它自己的。
            try:
                _gsim = str(getattr(rec, "_match_sim", {}).get("monster", "0.85") or "0.85")
            except Exception:
                _gsim = "0.85"
            try:
                _sv = float(tpl.get("sim", 0) or 0)
            except (TypeError, ValueError):
                _sv = 0.0
            inp_s = inp(("%g" % _sv) if _sv > 0 else "", width=46, num=True,
                        placeholder=_gsim, height=26)
            inp_s.setStyleSheet(_row_inp_qss + "text-align:center;")
            inp_s.setToolTip("这套特征单独用的相似度(0.05~0.99)\n"
                             "留空 = 用整体相似度 %s(上面那个大框)" % _gsim)
            bv_row.addWidget(inp_s)
            bv_row.addSpacing(12)
            bv_row.addWidget(label("%d×%d" % (tpl.get("width", 0), tpl.get("height", 0)), "hintTxt"))
            pm = _np_to_pixmap(tpl.get("img"), 24, 24)
            if pm is not None:
                th_lb = QLabel()
                th_lb.setPixmap(pm)
                th_lb.setStyleSheet("border:1px solid #ccc;background:#fff;")
                bv_row.addWidget(th_lb)
            _tid = tpl.get("id", 0)
            inp_x.editingFinished.connect(lambda ex=inp_x, ey=inp_y, t=_tid: _write_mon_offset(t, ex, ey))
            inp_y.editingFinished.connect(lambda ex=inp_x, ey=inp_y, t=_tid: _write_mon_offset(t, ex, ey))
            inp_s.editingFinished.connect(lambda e=inp_s, t=_tid: _write_mon_sim(t, e))

            def _del_mon(_idx=None, _tid=None):
                tpls_live = getattr(rec, "_monster_templates", None)
                if not isinstance(tpls_live, list):
                    return
                for i, t in enumerate(tpls_live):
                    if t.get("id") == _tid:
                        if QMessageBox.question(page.window(), "确认",
                                                "删除怪物特征#%d？" % _tid) \
                                != QMessageBox.StandardButton.Yes:
                            return
                        try:
                            rec._delete_monster_template(i)
                        except Exception:
                            pass
                        _rebuild_monster_list(force=True)
                        return

            bd = _smbtn("删", lambda _i=None, t=_tid: _del_mon(None, t))
            bd.setStyleSheet("background:#FF6666;color:#fff;border:1px solid #FF6666;")
            bv_row.addWidget(bd)
            wrap = QFrame()
            wrap.setObjectName("featrow")
            wrap.setLayout(bv_row)
            lbv.addWidget(wrap)
        # ★[2026-10-30 02:38 用户「最少要显示十个」] 行数决定可视高度:
        #   ≤10 行贴合内容(不留空白), >10 行固定 10 行高、多出来的滚动。
        _fit_list_height(len(tpls))

    def _add_mon(kind):
        """截图:kind="monster"=正向找怪 / "bg"=反向背景。
        ★[2026-11-03 11:56 用户定稿·禁忌] 已删除镜像匹配:怪朝哪个方向就录哪个方向,
          左右不一样的怪必须各录一块(只有人物脸部仍保留镜像)。"""
        rec._capture_monster_feature(kind=kind)
        _rebuild_monster_list(force=True)

    # ★[2026-10-30 14:14 用户「特征去重没有实际减掉」]快速添加窗里的去重/删除发生在【后端】,
    #   本页列表是构建时画的一次,后端删了本页不知道 → 看起来"没减掉"。
    #   修=1s轮询列表签名(id串),变了自动重建(与捡物弹窗同款机制)。
    def _mon_poll():
        try:
            _tpls = getattr(rec, "_monster_templates", None)
            _sig = ",".join(str(t.get("id")) for t in _tpls) if isinstance(_tpls, list) else ""
            if _sig != _mon_sig[0]:
                _rebuild_monster_list()
        except Exception:
            pass
    _mon_timer = QTimer(page)
    _mon_timer.setInterval(1000)
    _mon_timer.timeout.connect(_mon_poll)
    _mon_timer.start()

    # ★[2026-11-01 18:23 用户「一行5个按钮,每个缩短点挤空间,间距压一压不出框」]spacing 10→6
    radd = H(spacing=6)
    # ★[2026-11-03 11:00 用户「UI上的向左/向右改成怪物截图/背景截图,不用分左右」]
    #   怪物截图=正向(找怪用);背景截图=反向(录背景块,像怪又像背景时谁分高算谁)
    bl2 = button("怪物截图", lambda: _add_mon("monster"), ctx)
    bl2.setStyleSheet("background:#E3F2FD;border:1px solid #64B5F6;color:#1565C0;")
    br2 = button("背景截图", lambda: _add_mon("bg"), ctx)
    br2.setStyleSheet("background:#E0F2F1;border:1px solid #4DB6AC;color:#00695C;")

    def _quick_add():
        """★[2026-10-29 用户「快速添加」] 截一张图 → 图上标出现有特征的编号+分数 →
        一次框多个怪(每拖完自动落框/Z撤销) → 低分特征被覆盖(编号不变)、没认到的加新特征。
        ★[2026-10-29 01:47 用户「不用热键，直接用鼠标点刚才的键位」「第一次进入画面，第二次保存退出」]
          这个按钮自己就是开关:第 1 次点=进入画面(截图+多框窗);窗开着时第 2 次点=保存退出。
          (窗开着时后端 _quick_add_busy=True;这里只置保存请求,绝不再开一个窗口)"""
        if getattr(rec, "_quick_add_busy", False):
            rec._quick_add_save_req = True
            return
        rec._monster_quick_add()
        _rebuild_monster_list(force=True)
        try:                                    # 收工立刻把文字切回「快速添加」(不必等 500ms 的 _tick)
            bqa.setText("预览")
            bqa.setStyleSheet("background:#E8F5E9;border:1px solid #66BB6A;color:#1B5E20;")
        except Exception:
            pass

    bqa = button("预览", _quick_add, ctx)
    bqa.setStyleSheet("background:#E8F5E9;border:1px solid #66BB6A;color:#1B5E20;")
    bqa.setToolTip("截一张有怪的图 → 标出现有特征的编号和分数(红字=分数低)\n"
                   "左键一次框选多个怪(每拖完一个自动落框,Z=撤销上一个)\n"
                   "人物和怪重合、怪身体看不到时:框它的【血条】或【伤害数字】当特征也能锁怪\n"
                   "删掉标红的特征:单击那个红字/红点;或点窗右下角「删除模式」再拖框批量删\n"
                   "拖完再点一次左边这个「快速添加」= 保存退出(第1次点进入画面,第2次点保存)")
    # ★[2026-10-29 15:45 用户「把快速添加放到左边第一位，现在是第三个」]
    radd.addWidget(bqa, 1)
    radd.addWidget(bl2, 1)
    radd.addWidget(br2, 1)

    # ★[2026-11-01 用户「去重一直没用,改成失帧」]去重功能废弃,按钮改成"失帧":
    #   点击弹输入框,设失帧清怪次数(2-30,默认2),连续N帧怪表找不到就删坐标换目标。
    #   ★[2026-11-04 19:17 用户「上限改成20」→ 紧接着「改成30」] 范围 2~5 → **2~30**(后端读盘 clamp 同步)。
    #   0.5秒自动存盘,新值覆盖旧值。
    def _set_flat_miss():
        """弹出自定义对话框改失帧清怪次数(2-30),居中到脚本主窗口,不记忆位置"""
        from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                      QSpinBox, QPushButton)
        from PyQt6.QtGui import QFont
        cur = int(getattr(rec, "_flat_lock_miss_max", 2) or 2)
        _dbg("打开 失帧清怪 cur=%d" % cur)

        dlg = QDialog(page.window())   # ★[2026-11-17 修] 原来QDialog(None)无父级:模态激活态易丢,客户区点击(确定/取消/数字框)落不进,X走系统消息才"能用";与页内两个正常弹窗(253/1625有父级)同款
        dlg.setWindowTitle("失帧清怪【此项慎改】")
        dlg.setFixedWidth(320)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(10)

        warn = QLabel("⚠ 此项慎改")
        warn.setStyleSheet("color:#D32F2F;font-size:15px;font-weight:700;")
        warn.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(warn)

        tip = QLabel("连续几帧怪表找不到当前怪就删坐标换目标？\n范围2-30，不改就是2")
        tip.setStyleSheet("font-size:12px;color:#555;")
        tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tip)

        row = QHBoxLayout()
        row.addStretch(1)
        sp = QSpinBox()
        sp.setRange(2, 30)      # ★[19:17 用户「改成30」]
        sp.setValue(cur)
        sp.setFixedWidth(70)
        sp.setStyleSheet("font-size:14px;font-weight:600;")
        row.addWidget(sp)
        row.addStretch(1)
        lay.addLayout(row)

        btns = QHBoxLayout()
        btns.addStretch(1)
        bok = QPushButton("确定")
        bok.setStyleSheet("padding:4px 20px;")
        bcancel = QPushButton("取消")
        bcancel.setStyleSheet("padding:4px 20px;")
        btns.addWidget(bok)
        btns.addWidget(bcancel)
        lay.addLayout(btns)

        bok.clicked.connect(lambda *_: _dbg("确定点击 v=%d" % sp.value()))   # ★[诊断插桩·临时]
        bok.clicked.connect(dlg.accept)
        bcancel.clicked.connect(dlg.reject)

        # 居中到脚本主窗口(不是屏幕),不记忆位置
        _main_win = None
        try:
            from PyQt6.QtWidgets import QApplication
            _main_win = QApplication.activeWindow()
        except Exception:
            pass
        if _main_win is None:
            try:
                _main_win = rec._root if hasattr(rec, '_root') else None
            except Exception:
                pass

        dlg.adjustSize()
        if _main_win is not None:
            _geo = _main_win.frameGeometry()
            dlg.move(_geo.center().x() - dlg.width() // 2,
                     _geo.center().y() - dlg.height() // 2)
        else:
            from PyQt6.QtGui import QGuiApplication
            _scr = QGuiApplication.primaryScreen().availableGeometry()
            dlg.move(_scr.center().x() - dlg.width() // 2,
                     _scr.center().y() - dlg.height() // 2)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            _dbg("关闭 失帧清怪 accepted=1 v=%d" % sp.value())
            v = sp.value()
            rec._flat_lock_miss_max = v
            try: rec._save_flat_miss_max()
            except Exception: pass
            try: rec._add_log("失帧清怪=%d 已保存" % v)
            except Exception: pass
        _rebuild_monster_list(force=True)

    bdd = button("失帧清怪", _set_flat_miss, ctx)
    bdd.setStyleSheet("background:#D32F2F;border:1px solid #B71C1C;color:#fff;font-weight:600;")
    bdd.setToolTip("连续N帧怪表找不到当前怪坐标就删除换目标\n2-30可调,默认2,自动存盘")
    radd.addWidget(bdd, 1)

    # ★[2026-11-01 18:23 用户「关联窗UI放失帧后面」]怪物池条目关联窗弹窗(20-300,默认100):
    #   新一轮检测框落在旧条目上次位置这个半径内=同一只怪(更新位置/失帧清零),窗外=失帧+1。
    #   弹窗与失帧清怪同款(320宽/居中主窗/红字慎改),只换标题和提示文字。
    def _set_mon_pool_win():
        """弹出自定义对话框改怪物池关联窗(20-300),居中到脚本主窗口,不记忆位置"""
        from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                      QSpinBox, QPushButton)
        cur = int(getattr(rec, "_mon_pool_win", 100) or 100)
        _dbg("打开 怪物关联窗 cur=%d" % cur)
        dlg = QDialog(page.window())   # ★[2026-11-17 修] 原来QDialog(None)无父级:模态激活态易丢,客户区点击(确定/取消/数字框)落不进,X走系统消息才"能用";与页内两个正常弹窗(253/1625有父级)同款
        dlg.setWindowTitle("怪物关联窗【此项慎改】")
        dlg.setFixedWidth(320)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(10)
        warn = QLabel("⚠ 此项慎改")
        warn.setStyleSheet("color:#D32F2F;font-size:15px;font-weight:700;")
        warn.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(warn)
        tip = QLabel("怪物特征两轮之间挪多远还算同一只怪？\n"
                     "太小=怪跑快了被误判换怪\n范围20-300，不改就是100")
        tip.setStyleSheet("font-size:12px;color:#555;")
        tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tip)
        row = QHBoxLayout()
        row.addStretch(1)
        sp = QSpinBox()
        sp.setRange(20, 300)
        sp.setValue(cur)
        sp.setFixedWidth(70)
        sp.setStyleSheet("font-size:14px;font-weight:600;")
        row.addWidget(sp)
        row.addStretch(1)
        lay.addLayout(row)
        btns = QHBoxLayout()
        btns.addStretch(1)
        bok = QPushButton("确定")
        bok.setStyleSheet("padding:4px 20px;")
        bcancel = QPushButton("取消")
        bcancel.setStyleSheet("padding:4px 20px;")
        btns.addWidget(bok)
        btns.addWidget(bcancel)
        lay.addLayout(btns)
        bok.clicked.connect(lambda *_: _dbg("确定点击 v=%d" % sp.value()))   # ★[诊断插桩·临时]
        bok.clicked.connect(dlg.accept)
        bcancel.clicked.connect(dlg.reject)
        _main_win = None
        try:
            from PyQt6.QtWidgets import QApplication
            _main_win = QApplication.activeWindow()
        except Exception:
            pass
        if _main_win is None:
            try:
                _main_win = rec._root if hasattr(rec, '_root') else None
            except Exception:
                pass
        dlg.adjustSize()
        if _main_win is not None:
            _geo = _main_win.frameGeometry()
            dlg.move(_geo.center().x() - dlg.width() // 2,
                     _geo.center().y() - dlg.height() // 2)
        else:
            from PyQt6.QtGui import QGuiApplication
            _scr = QGuiApplication.primaryScreen().availableGeometry()
            dlg.move(_scr.center().x() - dlg.width() // 2,
                     _scr.center().y() - dlg.height() // 2)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            _dbg("关闭 怪物关联窗 accepted=1 v=%d" % sp.value())
            v = sp.value()
            rec._mon_pool_win = v
            try: rec._save_mon_pool_win()
            except Exception: pass
            try: rec._add_log("怪物关联窗=%d 已保存" % v)
            except Exception: pass
        _rebuild_monster_list(force=True)

    # ★[2026-11-02 09:58 用户「把怪的关联窗关了,血的留着」]按钮曾移除;
    # ★[2026-11-04 15:46 用户「面板上有个怪物的关联窗,多少范围内的点合并成一个怪,
    #   不让他有拖影」「这个被我取消了,你重新帮我弄上去」「以前有装过的,看快照恢复」]
    #   → 按 b5ff5f1 删除前原样恢复(位置仍在“失帧清怪”后面)。
    # 名字用「怪物关联窗」:页面下方血伤池还有一个同名「关联窗」(bvitwin),不改就分不清点错
    bmonwin = button("怪物关联窗", _set_mon_pool_win, ctx)
    bmonwin.setStyleSheet("background:#D32F2F;border:1px solid #B71C1C;color:#fff;font-weight:600;")
    bmonwin.setToolTip("多少范围内的点合并成同一只怪(防拖影)\n20-300可调,默认100,自动存盘")
    radd.addWidget(bmonwin, 1)
    c2v.addLayout(radd)
    # [2026-10-27 用户要求] 相似度移到这里(清除全部怪物特征上方)
    # ★[2026-10-29 18:10 用户「相似度框左右太长了,向左缩;右边加一键X/Y偏移+框」]:
    #   相似度框收短成固定小宽;提示文字改悬停;右侧加两组「按钮+框」,
    #   框里填数(可正可负)点按钮=所有怪物特征的 offset_x/y 整体加这个数,自动落盘+刷新。
    rr = H(spacing=8)
    lb = label("相似度", "label"); lb.setFixedWidth(60)
    rr.addWidget(lb)
    # ★[2026-11-01 23:48 修「相似度莫名其妙回到0.7」]根因:输入框初值写死0.70、从不读后端,
    #   面板一重开就显示0.70,之后任何保存都把0.70写回配置。现在初值=后端已存值(缺省0.85)。
    _sim0 = str(getattr(rec, "_match_sim", {}).get("monster", "0.85") or "0.85")
    sim_e = inp(_sim0, num=True, height=28)
    sim_e.setFixedWidth(90)
    sim_e.setStyleSheet("min-height:28px;max-height:28px;padding:0 6px;font-size:13px;font-weight:600;")
    sim_e.setToolTip("输入后按回车即生效")
    rr.addWidget(sim_e)
    rr.addWidget(label("输入后按回车即生效", "hintTxt"))
    rr.addSpacing(16)
    _off_qss = "min-height:28px;max-height:28px;padding:0 6px;font-size:13px;font-weight:600;"

    # ★[2026-10-29 22:19 用户定稿·偏移分层] 一键偏移=【全局值】:框里填多少点按钮就存多少,
    #   匹配时单项偏移没设(=0)的特征用它;单项有自己的值就用单项的。落盘 meta.json。
    def _mon_batch_offset(axis, box):
        """一键偏移：把框里的值存为该轴的一键偏移全局值(可负)，
        ★[2026-11-01 用户「回车生效并把数值填到每一项中」]同时把每只特征的
        单项 offset 也改成这个值,然后刷新列表让每行输入框显示新值。"""
        try:
            v = int(box.text().strip() or "0")
        except ValueError:
            return
        if axis == "x":
            rec._mon_off_x = v
        else:
            rec._mon_off_y = v
        # 把每只特征的单项偏移也改成这个值
        for _t in (getattr(rec, "_monster_templates", None) or []):
            try:
                if axis == "x":
                    _t["offset_x"] = v
                else:
                    _t["offset_y"] = v
            except Exception:
                pass
        try:
            rec._save_mon_off()
        except Exception:
            pass
        try:
            rec._save_monster_meta()
        except Exception:
            pass
        try:
            rec._add_log("一键%s偏移=%d 已填到每一项特征" % ("X" if axis == "x" else "Y", v))
        except Exception:
            pass
        _rebuild_monster_list(force=True)

    _offx_btn = _smbtn("一键X偏移", lambda: _mon_batch_offset("x", _offx_box))
    _offx_btn.setToolTip("填值点一下=存为一键X偏移全局值\n"
                         "单项偏移为0(没设)的特征匹配时用它;单项有自己的值就用单项")
    _offx_box = inp(str(getattr(rec, "_mon_off_x", 0) or 0), num=True, height=28)
    _offx_box.setFixedWidth(64)
    _offx_box.setStyleSheet(_off_qss)
    rr.addWidget(_offx_btn)
    rr.addWidget(_offx_box)
    _offy_btn = _smbtn("一键Y偏移", lambda: _mon_batch_offset("y", _offy_box))
    _offy_btn.setToolTip("填值点一下=存为一键Y偏移全局值\n"
                         "单项偏移为0(没设)的特征匹配时用它;单项有自己的值就用单项")
    _offy_box = inp(str(getattr(rec, "_mon_off_y", 0) or 0), num=True, height=28)
    _offy_box.setFixedWidth(64)
    _offy_box.setStyleSheet(_off_qss)
    rr.addWidget(_offy_btn)
    rr.addWidget(_offy_box)
    # ★[2026-10-30 00:32 用户「一键偏移 重开后没有保存记录」] 除了点按钮,回车/点开空白处
    #   也直接保存(不用记着必须点按钮);这样两种操作都落盘,重开一定读得回来。
    _offx_box.editingFinished.connect(lambda: _mon_batch_offset("x", _offx_box))
    _offy_box.editingFinished.connect(lambda: _mon_batch_offset("y", _offy_box))
    rr.addStretch(1)
    c2v.addLayout(rr)

    def _save_mon_sim():
        ms = getattr(rec, "_match_sim", None)
        if not isinstance(ms, dict):
            return
        v = sim_e.text().strip() or "0.85"
        try:
            fv = float(v)
            if not (0.30 <= fv <= 0.99):
                return          # 非法/打字中间态(如"0.")不提交,保留上一个有效值
        except Exception:
            return
        try:
            ms["monster"] = v
            rec._save_match_sim()
            rec._add_log("怪物相似度=%s 已生效" % v)
        except Exception:
            pass
        # ★★[2026-11-11 用户「面板上怪物的相似度输入口对接到YOLO上,我自己手动调」]
        #   这个框从此是 YOLO 置信度阈值的唯一来源:同一帧 NMS/score 过滤就用它(score<该值=假怪不进怪表),
        #   同时仍是特征模板 NCC 的门槛(一个值管两路,不再两套口径)。
        try:
            rec._yolo_conf = fv
            rec._save_yolo_config()      # 顺手落盘模型路径等字段(conf 已不再写文件)
            rec._add_log("YOLO置信度=%s 已生效(假怪多调高,漏怪调低)" % v)
        except Exception:
            pass
    # ★[2026-10-30 15:46 用户「面板上的阈值根本就没生效,挡不住」]原 editingFinished=要点别处才提交,
    #   改完直接去点别的按钮=战斗侧还在用旧阈值(15:42日志实证:改完后50秒里还在跑0.70,0.66的点照样进怪表)。
    #   改 textChanged+500ms 防抖:打完0.5秒自动提交生效,和手动学习弹窗"打字即存"同一套。
    _sim_deb = QTimer()
    _sim_deb.setSingleShot(True)
    _sim_deb.setInterval(500)
    _sim_deb.timeout.connect(_save_mon_sim)
    sim_e.textChanged.connect(lambda _n: _sim_deb.start())
    sim_e.editingFinished.connect(_save_mon_sim)
    # ★[2026-11-02 09:58 用户「怪物的相似度,按回车不生效」]
    #   回车双保险(returnPressed立即应用); 保存后若有带单条相似度的套,
    #   提示整体值对它们不生效(单条有值用单条,清空单条=跟随整体)。
    def _sim_apply_now():
        _sim_deb.stop()
        _save_mon_sim()
        try:
            _n_s = sum(1 for _t in (getattr(rec, "_monster_templates", None) or [])
                       if float(_t.get("sim", 0) or 0) > 0)
            if _n_s:
                rec._add_log("注意: %d套特征带单条相似度,整体值对它们不生效(清空单条=跟随整体)" % _n_s)
        except Exception:
            pass
    sim_e.returnPressed.connect(_sim_apply_now)

    def _clear_mon_all():
        tpls = getattr(rec, "_monster_templates", None)
        if not isinstance(tpls, list) or not tpls:
            return
        rec._clear_monster_features()
        _rebuild_monster_list(force=True)

    def _clear_bg_all():
        # ★[2026-11-03 11:35 用户「清除全部要分开」] 只清背景(反向)库
        # ★[2026-11-04] 异常不再静默吞掉,写进后端日志,防止"点了没反应"无线索
        try:
            rec._clear_bg_templates()
        except Exception as _e:
            try:
                rec._add_log("清除背景模板异常: %s" % str(_e))
            except Exception:
                pass
        _rebuild_monster_list(force=True)

    rclr = H(spacing=8)
    # ★[2026-11-03 11:35] 两类模板分开清:怪物(正向) / 背景(反向)
    rclr.addWidget(button("清除怪物模板", _clear_mon_all, ctx, style="danger"), 1)
    rclr.addWidget(button("清除背景模板", _clear_bg_all, ctx, style="danger"), 1)
    c2v.addLayout(rclr)
    root.addWidget(c2)

    # ================= 血条 / 伤害数字模板 =================
    c3, c3v = card("血条 / 伤害数字模板", hint="全局一套 · 一个游戏一份", icon_name="wave")
    rv = H(spacing=10)
    # ★★[2026-10-30 01:01 用户「录血条和伤害数字,好久才出来截图,这不是秒出的吗」]
    #   原来这两个按钮在【UI 线程直接调】_capture_vital_feature —— 里面要 self.sct 抓图 +
    #   cv2.namedWindow/waitKey 开框选窗，两样都不能在 UI 线程做(铁律十)：
    #   实测表现就是"点了之后面板卡好几秒，截图窗才慢慢出来"。
    #   ⇒ 改成请求式(和框取小地图/三模板录制同款)：这里只置 _vital_cap_req，后端主循环执行。
    #   列表由页面 500ms 定时器(_tick→_rebuild_vital_list)自动刷新，不用在这里手动刷。
    def _req_vital(kind):
        try:
            rec._add_log("正在打开%s框选窗口…(拖框圈住目标，回车确认 / ESC取消)"
                         % ("怪物血条" if kind == "hp" else "伤害数字"))
        except Exception:
            pass
        _req_anchor("_vital_cap_req", kind)

    bhp = button("录血条", lambda: _req_vital("hp"), ctx)
    bhp.setStyleSheet("background:#FFEBEE;border:1px solid #EF9A9A;color:#C62828;")
    bdm = button("录伤害数字", lambda: _req_vital("dmg"), ctx)
    bdm.setStyleSheet("background:#F3E5F5;border:1px solid #CE93D8;color:#6A1B9A;")

    def _vital_clear_dialog():
        """血条/伤害模板「清除」：弹列表逐个删（后端只有 _delete_vital_template 逐个删，
        没有清全部方法——用户 2026-10-27 定稿走列表逐删）。"""
        dlg = QDialog(page.window())
        dlg.setWindowTitle("清除血条 / 伤害数字模板")
        dlg.setMinimumWidth(380)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(14, 12, 14, 10)
        v.setSpacing(6)

        def _kind_name(k):
            return "怪物血条" if k == "hp" else "伤害数字"

        def _rebuild():
            for i in reversed(range(v.count())):
                _it = v.itemAt(i)
                _w = _it.widget()
                if _w is not None:
                    _w.deleteLater()
                else:
                    v.removeItem(_it)
            total = 0
            for kind in ("hp", "dmg"):
                tpls = rec._vital_list(kind)
                if not isinstance(tpls, list):
                    continue
                ttl = label("— %s模板（全局一套）—" % _kind_name(kind), "hintTxt")
                v.addWidget(ttl)
                if not tpls:
                    emp = label("  暂无", "unitTxt")
                    v.addWidget(emp)
                for vi, vt in enumerate(tpls):
                    vrow = H(spacing=8, margins=(2, 2, 2, 2))
                    nm = label("%s#%d" % ("血" if kind == "hp" else "伤", vt.get("id", 0)), "label")
                    nm.setFixedWidth(48)
                    vrow.addWidget(nm)
                    vrow.addWidget(label("%d×%d" % (vt.get("width", 0), vt.get("height", 0)), "hintTxt"))
                    pm = _np_to_pixmap(vt.get("img"), 26, 26)
                    if pm is not None:
                        th = QLabel()
                        th.setPixmap(pm)
                        th.setStyleSheet("border:1px solid #ccc;background:#fff;")
                        vrow.addWidget(th)
                    vrow.addStretch(1)

                    def _del(k=kind, i=vi):
                        tpls_live = rec._vital_list(k)
                        if isinstance(tpls_live, list) and 0 <= i < len(tpls_live):
                            if QMessageBox.question(dlg, "确认",
                                                    "删除%s模板#%d？" % (_kind_name(k), tpls_live[i].get("id", 0))) \
                                    != QMessageBox.StandardButton.Yes:
                                return
                            try:
                                rec._delete_vital_template(k, i)
                            except Exception:
                                pass
                        _rebuild()
                        _refresh_vital_btns()

                    vrow.addWidget(_smbtn("删", _del))
                    wrap = QFrame()
                    wrap.setObjectName("featrow")
                    wrap.setLayout(vrow)
                    v.addWidget(wrap)
                    total += 1
            if total == 0:
                v.addWidget(label("（血条和伤害数字都还没有模板）", "unitTxt"))
            bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            bb.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
            bb.rejected.connect(dlg.reject)
            bb.accepted.connect(dlg.accept)
            v.addWidget(bb)

        _rebuild()
        dlg.exec()

    def _refresh_vital_btns():
        """录完/删完刷新按钮可用性：模板满(VITAL_TPL_MAX)后端自动替换最早一套，这里只管刷新显示。"""
        try:
            hp = rec._vital_list("hp")
            dm = rec._vital_list("dmg")
            bhp.setText("录血条" + ("（%d套）" % len(hp) if isinstance(hp, list) and hp else ""))
            bdm.setText("录伤害数字" + ("（%d套）" % len(dm) if isinstance(dm, list) and dm else ""))
        except Exception:
            pass

    rv.addWidget(bhp, 1)
    rv.addWidget(bdm, 1)
    rv.addWidget(button("清除", _vital_clear_dialog, ctx, style="danger"), 1)
    c3v.addLayout(rv)

    # [2026-10-27 用户要求] 血条/伤害模板录好的也列出清单,每条带删除
    # (数据=后端内存 _vital_list,删走现成 _delete_vital_template,不新增后端)
    vit_box = QFrame()
    vit_box.setObjectName("featlist")
    vitv_box = V(spacing=0, margins=(10, 6, 10, 6))
    vit_box.setLayout(vitv_box)
    c3v.addWidget(vit_box)
    _vit_sig = [None]
    _VIT_SECTIONS = (("hp", "— 怪物血条模板 —", "血"), ("dmg", "— 伤害数字模板 —", "伤"))

    def _del_vital_inline(kind, idx):
        tpls = rec._vital_list(kind)
        if isinstance(tpls, list) and 0 <= idx < len(tpls):
            try:
                rec._delete_vital_template(kind, idx)
            except Exception:
                pass
        _rebuild_vital_list(force=True)

    def _rebuild_vital_list(force=False):
        _ids = []
        for kind, _t, _g in _VIT_SECTIONS:
            tpls = rec._vital_list(kind)
            if isinstance(tpls, list):
                _ids.extend("%s%d" % (kind, t.get("id", 0)) for t in tpls)
        sig = ",".join(_ids)
        if not force and sig == _vit_sig[0]:
            return
        _vit_sig[0] = sig
        while vitv_box.count():
            _it = vitv_box.takeAt(0)
            _w = _it.widget()
            if _w is not None:
                _w.deleteLater()
        _any = False
        for kind, title, tag in _VIT_SECTIONS:
            tpls = rec._vital_list(kind)
            if not isinstance(tpls, list) or not tpls:
                continue
            _any = True
            vitv_box.addWidget(label(title, "hintTxt"))
            for vi, vt in enumerate(tpls):
                vrow = H(spacing=8, margins=(2, 3, 2, 3))
                nm = label("%s#%d" % (tag, vt.get("id", 0)), "label")
                nm.setFixedWidth(48)
                vrow.addWidget(nm)
                vrow.addWidget(label("%d×%d" % (vt.get("width", 0), vt.get("height", 0)), "hintTxt"))
                pm = _np_to_pixmap(vt.get("img"), 26, 26)
                if pm is not None:
                    th = QLabel()
                    th.setPixmap(pm)
                    th.setStyleSheet("border:1px solid #ccc;background:#fff;")
                    vrow.addWidget(th)
                vrow.addStretch(1)
                vrow.addWidget(_smbtn("删", lambda k=kind, i=vi: _del_vital_inline(k, i)))
                wrap = QFrame()
                wrap.setObjectName("featrow")
                wrap.setLayout(vrow)
                vitv_box.addWidget(wrap)
        if not _any:
            emp = label("（暂无·点上方「录血条 / 录伤害数字」添加）", "unitTxt")
            emp.setStyleSheet("padding:4px;")
            vitv_box.addWidget(emp)

    # 血伤相似
    rr2 = H(spacing=8)
    lb = label("血伤相似", "label"); lb.setFixedWidth(60)
    rr2.addWidget(lb)
    # ★[2026-11-02 01:23 用户「血伤相似默认改成0.95」] 初值读后端实际值(不再写死),
    #   缺省 0.95 —— 同怪物相似度的教训:写死初值会让面板重开后把旧默认值又存回去。
    try:
        _vs0 = "%g" % float(getattr(rec, "_vital_tpl_sim", 0.95) or 0.95)
    except Exception:
        _vs0 = "0.95"
    vsim_e = inp(_vs0, num=True)
    # ★[2026-11-01 18:23 用户「血伤相似弄小一半长,给关联窗腾位置」]拉伸改固定210(原约420)
    vsim_e.setFixedWidth(210)
    rr2.addWidget(vsim_e)
    rr2.addStretch(1)   # 空隙吃在输入框和按钮之间,两个按钮靠右对齐
    # ★[2026-11-01 用户「失帧换怪改成弹窗,红底白字重要键」]连续N次检测不到血条就放弃当前怪重新锁
    def _set_vital_miss():
        """弹出自定义对话框改失帧换怪次数(2-20),居中到脚本主窗口,不记忆位置"""
        from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                      QSpinBox, QPushButton)
        cur = int(getattr(rec, "_vital_miss_max", 5) or 5)
        _dbg("打开 失帧换怪 cur=%d" % cur)
        dlg = QDialog(page.window())   # ★[2026-11-17 修] 原来QDialog(None)无父级:模态激活态易丢,客户区点击(确定/取消/数字框)落不进,X走系统消息才"能用";与页内两个正常弹窗(253/1625有父级)同款
        dlg.setWindowTitle("失帧换怪【此项慎改】")
        dlg.setFixedWidth(320)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(10)
        warn = QLabel("⚠ 此项慎改")
        warn.setStyleSheet("color:#D32F2F;font-size:15px;font-weight:700;")
        warn.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(warn)
        tip = QLabel("正在打的怪连续几次检测不到血条\n就放弃当前怪重新锁定？\n范围2-20，不改就是5")
        tip.setStyleSheet("font-size:12px;color:#555;")
        tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tip)
        row = QHBoxLayout()
        row.addStretch(1)
        sp = QSpinBox()
        sp.setRange(2, 20)
        sp.setValue(cur)
        sp.setFixedWidth(70)
        sp.setStyleSheet("font-size:14px;font-weight:600;")
        row.addWidget(sp)
        row.addStretch(1)
        lay.addLayout(row)
        btns = QHBoxLayout()
        btns.addStretch(1)
        bok = QPushButton("确定")
        bok.setStyleSheet("padding:4px 20px;")
        bcancel = QPushButton("取消")
        bcancel.setStyleSheet("padding:4px 20px;")
        btns.addWidget(bok)
        btns.addWidget(bcancel)
        lay.addLayout(btns)
        bok.clicked.connect(lambda *_: _dbg("确定点击 v=%d" % sp.value()))   # ★[诊断插桩·临时]
        bok.clicked.connect(dlg.accept)
        bcancel.clicked.connect(dlg.reject)
        _main_win = None
        try:
            from PyQt6.QtWidgets import QApplication
            _main_win = QApplication.activeWindow()
        except Exception:
            pass
        dlg.adjustSize()
        if _main_win is not None:
            _geo = _main_win.frameGeometry()
            dlg.move(_geo.center().x() - dlg.width() // 2,
                     _geo.center().y() - dlg.height() // 2)
        else:
            from PyQt6.QtGui import QGuiApplication
            _scr = QGuiApplication.primaryScreen().availableGeometry()
            dlg.move(_scr.center().x() - dlg.width() // 2,
                     _scr.center().y() - dlg.height() // 2)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            _dbg("关闭 失帧换怪 accepted=1 v=%d" % sp.value())
            v = sp.value()
            rec._vital_miss_max = v
            # ★[2026-11-03 22:02 定稿§三] 面板值必须落盘(重启保留),不是只改内存
            try: rec._save_vital_miss_max()
            except Exception: pass
            try: rec._add_log("失帧换怪=%d 已保存(血伤池失帧X已生效)" % v)
            except Exception: pass

    bvmiss = button("失帧换怪", _set_vital_miss, ctx)
    bvmiss.setStyleSheet("background:#D32F2F;border:1px solid #B71C1C;color:#fff;font-weight:600;")
    bvmiss.setToolTip("正在打的怪连续N次检测不到血条\n就放弃当前怪重新锁定(范围2-20)")
    # ★[2026-11-01 18:23 用户「血伤相似弄小一半,失帧和关联窗做成一样长统一」]
    bvmiss.setFixedWidth(120)
    rr2.addWidget(bvmiss)

    # ★[2026-11-01 18:23 用户「关联窗UI放失帧后面,和失帧一样长」]血伤池条目关联窗弹窗(20-200,默认50)
    def _set_vital_pool_win():
        """弹出对话框改血伤【归一窗】(0-500;0/留空=不启用归一),居中到脚本主窗口,不记忆位置
        ★[2026-11-13 用户定稿] 原写"0=不限范围"是误导:它是归一窗,0 是不启用,不是放到最大。"""
        from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                      QSpinBox, QPushButton)
        # ★[2026-11-04/13] 0 是合法值(=不启用归一),不能 `or 50` 吃掉
        try:
            cur = int(getattr(rec, "_vital_pool_win", 0) or 0)
        except Exception:
            cur = 0
        _dbg("打开 血伤关联窗 cur=%d" % cur)
        dlg = QDialog(page.window())   # ★[2026-11-17 修] 原来QDialog(None)无父级:模态激活态易丢,客户区点击(确定/取消/数字框)落不进,X走系统消息才"能用";与页内两个正常弹窗(253/1625有父级)同款
        dlg.setWindowTitle("关联窗【此项慎改】")
        dlg.setFixedWidth(320)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(10)
        warn = QLabel("⚠ 此项慎改")
        warn.setStyleSheet("color:#D32F2F;font-size:15px;font-weight:700;")
        warn.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(warn)
        tip = QLabel("血伤【归一窗】：窗内的血条/伤害当成同一个怪的\n"
                     "0 / 留空 = 不启用归一（各归各的，只认怪自己身上的血伤）\n"
                     "★与识别范围无关：识别仍是 技能左右各+100、Y 上150/下按面板，未变")
        tip.setStyleSheet("font-size:12px;color:#555;")
        tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tip)
        row = QHBoxLayout()
        row.addStretch(1)
        sp = QSpinBox()
        sp.setRange(0, 500)
        sp.setValue(cur)
        # ★[2026-11-13 用户定稿] 0 显示成"不启用(留空)"——QSpinBox 无法真空,用最小值文案代替留空
        sp.setSpecialValueText("不启用(留空=0)")
        sp.setFixedWidth(70)
        sp.setStyleSheet("font-size:14px;font-weight:600;")
        row.addWidget(sp)
        row.addStretch(1)
        lay.addLayout(row)
        btns = QHBoxLayout()
        btns.addStretch(1)
        bok = QPushButton("确定")
        bok.setStyleSheet("padding:4px 20px;")
        bcancel = QPushButton("取消")
        bcancel.setStyleSheet("padding:4px 20px;")
        btns.addWidget(bok)
        btns.addWidget(bcancel)
        lay.addLayout(btns)
        bok.clicked.connect(lambda *_: _dbg("确定点击 v=%d" % sp.value()))   # ★[诊断插桩·临时]
        bok.clicked.connect(dlg.accept)
        bcancel.clicked.connect(dlg.reject)
        _main_win = None
        try:
            from PyQt6.QtWidgets import QApplication
            _main_win = QApplication.activeWindow()
        except Exception:
            pass
        dlg.adjustSize()
        if _main_win is not None:
            _geo = _main_win.frameGeometry()
            dlg.move(_geo.center().x() - dlg.width() // 2,
                     _geo.center().y() - dlg.height() // 2)
        else:
            from PyQt6.QtGui import QGuiApplication
            _scr = QGuiApplication.primaryScreen().availableGeometry()
            dlg.move(_scr.center().x() - dlg.width() // 2,
                     _scr.center().y() - dlg.height() // 2)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            _dbg("关闭 血伤关联窗 accepted=1 v=%d" % sp.value())
            v = sp.value()
            rec._vital_pool_win = v
            try: rec._save_vital_pool_win()
            except Exception: pass
            try: rec._add_log("关联窗=%s 已保存" % ("不限范围(0)" if v <= 0 else v))
            except Exception: pass

    bvitwin = button("关联窗", _set_vital_pool_win, ctx)
    bvitwin.setStyleSheet("background:#D32F2F;border:1px solid #B71C1C;color:#fff;font-weight:600;")
    bvitwin.setToolTip("锁定/命中挪多远还算同一只\n0=不限范围(默认)，0-500可调，自动存盘")
    bvitwin.setFixedWidth(120)
    rr2.addWidget(bvitwin)
    c3v.addLayout(rr2)

    def _save_vital_sim():
        v = vsim_e.text().strip()
        if not v:
            return
        try:
            fv = float(v)
            if 0.3 < fv < 0.99:            # 同旧弹窗校验范围
                rec._vital_tpl_sim = fv
                rec._save_vital_templates()
                rec._add_log("血伤相似度=%.2f 已生效" % fv)
        except Exception:
            pass
    vsim_e.editingFinished.connect(_save_vital_sim)
    vsim_e.returnPressed.connect(_save_vital_sim)   # ★[2026-11-02 09:58 回车立即生效]

    root.addWidget(c3)

    # ================= 黑名单区域 =================
    c4, c4v = card("黑名单区域", hint="框选要屏蔽的区域", icon_name="ban")
    rb = H(spacing=10)
    rb.addWidget(button("在画面框选添加", lambda: rec._role_pick_blocklist_region(), ctx), 1)

    def _clear_blocklist():
        rr_ = _rrec()
        if rr_ is None:
            return
        try:
            rr_["blocklist"] = []           # 同旧面板 _clear_blk
            _save_rrec()
        except Exception:
            pass

    rb.addWidget(button("清空全部", _clear_blocklist, ctx, style="danger"), 1)
    c4v.addLayout(rb)

    # 已录区域列表（同旧面板 _rebuild_blocklist：录完立刻看得见，逐条可删）
    blk_box = QFrame()
    blk_box.setObjectName("featlist")
    blkv = V(spacing=0, margins=(10, 6, 10, 6))
    blk_box.setLayout(blkv)
    c4v.addWidget(blk_box)
    _blk_sig = [None]

    def _del_blocklist(idx):
        rr_ = _rrec()
        if rr_ is None:
            return
        bl = rr_.get("blocklist")
        if not isinstance(bl, list) or not (0 <= idx < len(bl)):
            return
        try:
            bl.pop(idx)                    # 同旧面板 do_del：pop + 落盘
            _save_rrec()
        except Exception:
            pass
        _rebuild_blocklist(force=True)

    def _rebuild_blocklist(force=False):
        rr_ = _rrec()
        bl = rr_.get("blocklist") if rr_ is not None else None
        bl = bl if isinstance(bl, list) else []
        sig = str(bl)
        if not force and sig == _blk_sig[0]:
            return
        _blk_sig[0] = sig
        while blkv.count():
            _it = blkv.takeAt(0)
            _w = _it.widget()
            if _w is not None:
                _w.deleteLater()
        if not bl:
            emp = label("（暂无·点上方在游戏画面框选要屏蔽的区域）", "unitTxt")
            emp.setStyleSheet("padding:4px;")
            blkv.addWidget(emp)
            return
        for i, rr4 in enumerate(bl):
            brow = H(spacing=8, margins=(2, 3, 2, 3))
            brow.addWidget(label("#%d  x%d y%d %d×%d"
                                 % (i + 1, rr4[0], rr4[1], rr4[2], rr4[3]), "label"))
            brow.addStretch(1)
            brow.addWidget(_smbtn("删除", lambda _i=i: _del_blocklist(_i)))
            wrap = QFrame()
            wrap.setObjectName("featrow")
            wrap.setLayout(brow)
            blkv.addWidget(wrap)

    rc = H(spacing=14)
    cb1 = check("对怪物也生效")
    cb2 = check("对血条/伤害数字也生效")

    def _toggle_blk_mon(v):
        rr_ = _rrec()
        if rr_ is None:
            return
        try:
            rr_["blocklist_monster"] = bool(v)   # 真身在 _role_rec 字典(原 setattr(rec,...) 接错属性)
            _save_rrec()
        except Exception:
            pass

    def _toggle_blk_hp(v):
        rr_ = _rrec()
        if rr_ is None:
            return
        try:
            rr_["blocklist_hp_dmg"] = bool(v)
            _save_rrec()
        except Exception:
            pass

    cb1.toggled.connect(_toggle_blk_mon)
    cb2.toggled.connect(_toggle_blk_hp)
    rc.addWidget(cb1)
    rc.addWidget(cb2)
    rc.addStretch(1)
    c4v.addLayout(rc)
    root.addWidget(c4)

    root.addStretch(1)
    page.setLayout(root)

    # ================= 刷新逻辑 =================
    # 一次性回填（参数/相似度/勾选/跟手帧率）：只填一次，之后归用户编辑；
    # 持续刷新（角色套/锚点行/横幅/怪物列表/模型显示）：500ms 轻量轮询，只读现成数据。
    _filled = [False]
    _ANCHOR_CN = {k: n for k, n, _ in ANCHOR_ROWS}

    def _fill_once():
        rr = _rrec()
        if rr is None:
            return
        try:
            params = rr.get("params", {}) or {}
            for key, edit in param_edits.items():
                isf, dv = next((f[2], f[3]) for f in TRACK_FIELDS if f[0] == key)
                val = params.get(key, dv)
                edit.blockSignals(True)
                edit.setText(("%g" % val) if isinstance(val, float) else str(val))
                edit.blockSignals(False)
            try:
                cur_mf = int(params.get("move_fps", MOVE_FPS_DEFAULT))
            except (TypeError, ValueError):
                cur_mf = MOVE_FPS_DEFAULT
            _cn = dict(MOVE_FPS_LEVELS).get(cur_mf, "标准20ms(50帧)")
            mf_combo.setText(_cn)
            ms = getattr(rec, "_match_sim", None)
            if isinstance(ms, dict):
                sim_e.blockSignals(True)
                sim_e.setText(str(ms.get("monster", "0.85") or "0.85"))
                sim_e.blockSignals(False)
            vsim_e.blockSignals(True)
            vsim_e.setText("%g" % float(getattr(rec, "_vital_tpl_sim", 0.95) or 0.95))
            vsim_e.blockSignals(False)
            cb1.blockSignals(True)
            cb1.setChecked(bool(rr.get("blocklist_monster", False)))
            cb1.blockSignals(False)
            cb2.blockSignals(True)
            cb2.setChecked(bool(rr.get("blocklist_hp_dmg", False)))
            cb2.blockSignals(False)
            # ★★[2026-10-30 01:13 用户「偏移值还是没有保存,一打开就是空的」]
            #   两个偏移输入框是【页面构建时一次性赋值】的(getattr(rec,'_mon_off_y',0)),
            #   而页面构建往往早于后端 attach / 早于 _load_mon_off 读完盘 → 那时读到 0(空壳),
            #   之后就再没人更新它们 = 界面永远显示 0,看着就像"没保存"(盘里其实有值)。
            #   ⇒ 在这里(后端已就绪、只执行一次)补填真实值。
            try:
                _ox = int(getattr(rec, "_mon_off_x", 0) or 0)
                _oy = int(getattr(rec, "_mon_off_y", 0) or 0)
                _offx_box.blockSignals(True); _offx_box.setText(str(_ox)); _offx_box.blockSignals(False)
                _offy_box.blockSignals(True); _offy_box.setText(str(_oy)); _offy_box.blockSignals(False)
                rec._add_log("一键偏移已载入: X=%d Y=%d" % (_ox, _oy))
            except Exception:
                pass
            _filled[0] = True
        except Exception:
            pass

    def _refresh_chars():
        rr = _rrec()
        if rr is None:
            return
        chars = rr.get("characters", [])
        # [2026-10-27 用户定稿] 框里显示的是"已选目标"(弹窗里点的名字);
        # 没选过/选的套被删了 → 显示当前正在用数据的那套(active)。
        show = None
        if _pending.get("cid"):
            show = next((c for c in chars if c.get("id") == _pending["cid"]), None)
        if show is None:
            show = next((c for c in chars if c.get("id") == rr.get("active")), None)
        cur_name = (show or {}).get("name") or (chars[0].get("name") if chars else "暂无")
        char_btn.setText(cur_name + " ▾")

    def _refresh_all():
        """角色套变化(切换/加载/新建/改名/删除)后的立即整页刷新,不等 500ms 轮询。"""
        for ui in anchor_ui.values():      # 强制锚点行/缩略图重填(切套=换数据源)
            ui["last"] = None
            ui["thsig"] = None
        _refresh_chars()
        _refresh_anchors(force=True)
        _refresh_banner()

    def _refresh_anchors(force=False):
        rr = _rrec()
        if rr is None:
            return
        try:
            # ★2026-11-23 口径归一提醒: 此兜底值必须等于 dt_main.ROLE_TRACK_DEFAULT["thr"](标准表现值0.62);
            #   ui_pages 反向引用 dt_main 易生循环导入, 故仍写字面数, 改标准表须同步这里(已记入问题清单待统一).
            thr = float((rr.get("params", {}) or {}).get("thr", 0.62))
        except (TypeError, ValueError):
            thr = 0.62
        scores = getattr(rec, "_role_last_scores", None)
        scores = scores if isinstance(scores, dict) else {}
        # [2026-10-27 修"明明采了提示未采"] 元数据直接读【当前套】的 anchors,
        # 不读顶层 rr["anchors"]——顶层引用只在后端 _role_select_character 切套时重挂,
        # 通过其他路径变 active(如后端刚启动/外部改档案)时顶层会与当前套脱节,
        # 页面就会拿旧套(或空壳)判"未采",而缩略图按 active 路径又读得到图,自相矛盾。
        _cur = next((c for c in rr.get("characters", [])
                     if c.get("id") == rr.get("active")), None)
        _cur_anchors = (_cur or {}).get("anchors") or {}
        for key, ui in anchor_ui.items():
            has = False
            try:
                has = bool(rec._role_has_anchor(key))
            except Exception:
                pass
            locked_key = ANCHOR_LOCKED_BY.get(key)
            locked = False
            if locked_key:
                try:
                    locked = not bool(rec._role_has_anchor(locked_key))
                except Exception:
                    locked = False
            meta = {}
            if has:
                meta = _cur_anchors.get(key) or {}
            # 缩略图：按【当前套目录】读模板 png，(路径,mtime) 变了才重读
            # （切套=换目录,路径必变,旧图自动清空,不会残留上一套的缩略图）
            _th_sig = None
            if has:
                try:
                    _p = os.path.join(_ROLE_DIR, str(rr.get("active")), "%s.png" % key)
                    if os.path.exists(_p):
                        _th_sig = (_p, os.path.getmtime(_p))
                except Exception:
                    _th_sig = None
            if _th_sig != ui["thsig"]:
                ui["thsig"] = _th_sig
                _pm = QPixmap(_th_sig[0]) if (_th_sig and _th_sig[1] >= 0) else QPixmap()
                if (not _pm.isNull()) and _th_sig:
                    ui["th"].setPixmap(_pm.scaled(48, 34, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation))
                else:
                    ui["th"].setPixmap(QPixmap())
            _t = scores.get(key)
            if _t is not None:
                try:
                    _ss = float(_t[0])
                    score_txt = "%d%%" % int(_ss * 100)
                    score_col = "#2E7D32" if _ss >= thr else "#E65100"
                except Exception:
                    score_txt, score_col = "--%", "#888888"
            else:
                score_txt, score_col = "--%", "#888888"
            if has:
                st_txt = "已采 %dx%d · %s" % (meta.get("w", 0), meta.get("h", 0), score_txt)
            else:
                hint = next(h for k, _, h in ANCHOR_ROWS if k == key)
                st_txt = hint
            sig = (has, locked, st_txt)
            if not force and sig == ui["last"]:
                continue
            ui["last"] = sig
            ui["st"].setText(st_txt)
            ui["st"].setStyleSheet("color:%s;" % (score_col if has else "#8a8a8a"))
            ui["cap"].setEnabled(not locked)
            ui["rm"].setEnabled(has)

    def _refresh_banner():
        rr = _rrec()
        if rr is None:
            return
        try:
            # ★2026-11-23 口径归一提醒: 此兜底值必须等于 dt_main.ROLE_TRACK_DEFAULT["thr"](标准表现值0.62);
            #   ui_pages 反向引用 dt_main 易生循环导入, 故仍写字面数, 改标准表须同步这里(已记入问题清单待统一).
            thr = float((rr.get("params", {}) or {}).get("thr", 0.62))
        except (TypeError, ValueError):
            thr = 0.62
        scores = getattr(rec, "_role_last_scores", None)
        scores = scores if isinstance(scores, dict) else {}
        cand = [(v[0], k, v) for k, v in scores.items()
                if isinstance(v, (tuple, list)) and len(v) >= 3]
        if cand:
            bs, bk, _t = max(cand, key=lambda z: z[0])
            try:
                bx, by = _t[1][0], _t[1][1]
                face = _t[2]
            except Exception:
                return
            fa = "朝右" if face == "R" else ("朝左" if face == "L" else "")
            bl.setText("实时锚点：X%d / Y%d · %d%% · %s %s"
                       % (bx, by, int(bs * 100), _ANCHOR_CN.get(bk, bk), fa))
            bl.setStyleSheet("color:%s;background:transparent;font-size:11px;"
                             % ("#2E7D32" if bs >= thr else "#E65100"))
            b.setStyleSheet("background:%s;border:1px solid %s;border-radius:4px;"
                            % ("#E8F5E9" if bs >= thr else "#FFF3E0",
                               "#A5D6A7" if bs >= thr else "#FFE0B2"))
        else:
            bl.setText("实时锚点：当前画面未识别到已采锚点")
            bl.setStyleSheet("color:#9E9E9E;background:transparent;font-size:11px;")
            b.setStyleSheet("background:#F5F5F5;border:1px solid #E0E0E0;border-radius:4px;")

    def _sync_off_boxes():
        """★[2026-10-30 01:13] 让两个「一键偏移」框始终显示后端的真实值。
        为什么需要:它们构建时一次性赋值,后端 attach/读完盘之前读到的都是 0;
        且用户可能从别处(导入/旧面板)改了值,界面要跟得上。
        规则:正在输入(有焦点)的一律不碰,免得把用户打了一半的字冲掉。"""
        for _box, _attr in ((_offx_box, "_mon_off_x"), (_offy_box, "_mon_off_y")):
            try:
                if _box.hasFocus():
                    continue
                _v = str(int(getattr(rec, _attr, 0) or 0))
                if _box.text().strip() != _v:
                    _box.blockSignals(True)
                    _box.setText(_v)
                    _box.blockSignals(False)
            except Exception:
                continue

    def _tick():
        # ★[19:29用户要求]面部行实时朝向:脸报左还是右,一眼可见(只读后端数值)
        try:
            _fw = (anchor_ui.get("face_r") or {}).get("face")
            if _fw is not None:
                _fw.setText(_face_live_text(rec))
        except Exception:
            pass
        # ★[2026-10-29 01:49 用户「快速添加按了后，变成保存特征 二个切换，明白不」]
        #   同一个按钮两个状态,文字跟着后端真值走:
        #   多框窗开着(_quick_add_busy) → 「保存特征」(再点一下=保存退出);平时 → 「快速添加」。
        try:
            if getattr(rec, "_quick_add_busy", False):
                if bqa.text() != "保存":
                    bqa.setText("保存")
                    bqa.setStyleSheet("background:#FFF3E0;border:1px solid #FB8C00;color:#BF360C;")
            elif bqa.text() != "预览":
                bqa.setText("预览")
                bqa.setStyleSheet("background:#E8F5E9;border:1px solid #66BB6A;color:#1B5E20;")
        except Exception:
            pass
        if not _ready():
            return
        if not _filled[0]:
            _fill_once()
        _refresh_chars()
        _refresh_anchors()
        _refresh_banner()
        _rebuild_monster_list()
        _rebuild_blocklist()
        _rebuild_vital_list()
        _sync_off_boxes()
        # ★[2026-11-11] 菜单首次可用时补建一次(页面先于后端构建时, 构建那一刻扫不到模型)
        if not _yolo_menu_ready[0]:
            try:
                _qq, _aa = _yolo_menu_data()
                if any(_d and _d != _YOLO_PICK_FILE for _n, _d in _qq):
                    _yolo_menu_ready[0] = True
                    _rebuild_yolo_menu()
                    return
            except Exception:
                pass
        _refresh_yolo_text()   # ★[2026-11-11] 用户正在搜索输入时不覆盖文本


    timer = QTimer(page)
    timer.setInterval(500)
    timer.timeout.connect(_tick)
    timer.start()
    _tick()

    return page


def _face_live_text(rec):
    """★[2026-11-07]面部行实时朝向文本。与程序同口径:只读角色方向模块的 value/source
    (脸=当帧真认出的朝向;方向键/记忆=兜底来源),不抓帧、不碰 sct。"""
    try:
        _rd = getattr(rec, "_role_dir", None)
        _v = int(getattr(_rd, "value", 0) or 0)
        if not _v:
            return "当前朝向：—（未识别）"
        _side = "右" if _v > 0 else "左"
        _src = str(getattr(_rd, "source", "") or "")
        return "当前朝向：%s（来源:%s）" % (_side, _src) if _src else "当前朝向：%s" % _side
    except Exception:
        return "当前朝向：—"
