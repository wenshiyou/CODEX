# -*- coding: utf-8 -*-
"""首页（照设计稿 page-home 还原，PAGE_ORDER=0）

小地图（左预览 + 右设置）→ 窗口识别 → 路线录制 → 梯子设置 → 动作录制 → 启动设置
"""
from PyQt6.QtWidgets import (QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame, QGridLayout,
                             QSizePolicy, QDialog, QListWidget, QLineEdit, QMessageBox,
                             QPushButton)
from PyQt6.QtCore import Qt, QTimer, QObject, QEvent
from PyQt6.QtGui import QPainter, QPen, QColor, QPixmap, QMouseEvent
import os
import time
import cv2


# ── 自定义小地图预览框：处理鼠标点击/拖动 ──
class MinimapPreviewLabel(QLabel):
    def __init__(self, rec, parent=None):
        super().__init__(parent)
        self.rec = rec
        self._drag_line = None  # None / 'l' / 'r'

    def _get_map_pos(self, event):
        """把鼠标位置转换成小地图坐标

        ★[2026-10-27 修"指定删除一直不生效"根因①] 原来调 self.rec._ui_map_frame() ——
        _ui_map_frame 是 ui_common.py 的【模块级函数】，后端 MinimapRouteRecorder 根本没有这个方法
        (实测 hasattr=False)，AttributeError 被 except 吞掉 → 坐标恒为 None → 点了永远没反应。
        现改为直接调模块级 _ui_map_frame(rec)。

        ★★[2026-10-27 修"打怪区竖线拖不动"] 原来每次点击都依赖 _ui_map_frame(帧龄>1.5s 返回 None)：
          人点面板时游戏常被面板挡住/失焦 → 抓屏闸门关 → _raw_frame 停更 → 帧超龄 →
          坐标恒 None → 点击/拖动/点绿线全部【静默无效】(日志一片干净,探针离线测链路又是通的)。
          但坐标换算只需要【小地图块几何尺寸】= map_area_rect 宽高 —— 预览帧就是按它裁的，
          同尺寸同空间。现在直接用 map_area_rect,不再依赖帧龄;取不到几何才退回 _ui_map_frame。
        """
        try:
            fw = fh = 0
            _r = getattr(self.rec, "map_area_rect", None)
            if _r:
                fw = int(_r.get("width", 0) or 0)
                fh = int(_r.get("height", 0) or 0)
            if fw <= 2 or fh <= 2:
                f = _ui_map_frame(self.rec)
                if f is None:
                    return None
                fh, fw = f.shape[:2]
            tw = self.width()
            th = self.height()
            s = min(tw / float(fw), th / float(fh))
            dw = max(1, int(round(fw * s)))
            dh = max(1, int(round(fh * s)))
            off_x = (tw - dw) // 2
            off_y = (th - dh) // 2
            mx = event.position().x() - off_x
            my = event.position().y() - off_y
            if mx < 0 or my < 0 or mx >= dw or my >= dh:
                return None
            map_x = int(mx / s)
            map_y = int(my / s)
            return map_x, map_y
        except Exception:
            return None

    def mousePressEvent(self, event: QMouseEvent):
        """小地图预览点击。

        ★[2026-10-27 修"指定删除一直不生效"根因②] 原来在 build() 里
        `mm.mousePressEvent = _mm_mouse_press` 实例赋值把本类方法整个覆盖掉了
        （实测实例赋值生效、类方法不可达）→ 类里写的梯删除分支永远走不到。
        现在统一收敛回类内实现，build() 里的实例赋值已删。

        全部走【请求标志】由后端主循环执行（照 _f4_req 老范式）：
        这些动作会改 self.ladders / _bound_* 状态并可能写盘，不直接在 Qt 线程调。
        """
        try:
            pos = self._get_map_pos(event)
            if event.button() == Qt.MouseButton.LeftButton:
                # 指定删除模式：点哪里删哪里（点完保持待选，可连续删；3秒无动作后端自动退出）
                if getattr(self.rec, '_ladder_delete_mode', False):
                    if pos is not None:
                        setattr(self.rec, '_ladder_del_req', pos)
                    return
                # 打怪区编辑模式：按中左右竖线=开始拖动；没按中竖线=点平台绿线暂存（老面板同语义）
                if getattr(self.rec, '_bound_edit', False):
                    if pos is not None:
                        _which = None
                        try:
                            _which = self.rec._bound_hit_line(pos[0], pos[1])  # 只读，Qt线程可调
                        except Exception:
                            _which = None
                        if _which in ('l', 'r'):
                            self._drag_line = _which
                        else:
                            setattr(self.rec, '_bound_pick_req', pos)
                    return
            elif event.button() == Qt.MouseButton.RightButton:
                # 打怪区编辑模式右键：点中某条【已成形】界线=直接清空该条。
                #   老面板是"右键弹清除气泡→左键点清除"，新 UI 没有 cv2 画布气泡 → 简化为右键命中即清。
                if getattr(self.rec, '_bound_edit', False) and pos is not None:
                    setattr(self.rec, '_bound_groupclear_req', pos)
                    return
        except Exception:
            pass
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        try:
            if self._drag_line is not None:
                pos = self._get_map_pos(event)
                if pos is not None:
                    # 拖线只改 x：后端 _bound_drag_update 内含硬钳[0,w-1]+l<r 钳制
                    setattr(self.rec, '_bound_drag_req', (self._drag_line, pos[0]))
        except Exception:
            pass
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        try:
            if self._drag_line is not None:
                self._drag_line = None
                # 松开=停拖并保存到 data/bound_lines.json（由后端主循环写盘）
                setattr(self.rec, '_bound_save_req', True)
        except Exception:
            pass
        super().mouseReleaseEvent(event)
import numpy as np

from ui_common import (card, hintbar, inp, combo, combo_menu, button, label, check, tick_minimap, tri_dialog, H, V, G,
                       plan_dialog, save_plan_dialog, clear_plan_dialog, platform_selector_dialog, perf_dialog, learn_dialog,
                       _ui_map_frame, panel_min_then)
PAGE_NAME = "首页"
PAGE_ORDER = 0


class _MmPreview(QFrame):
    """小地图预览框：深色渐变底 + 淡网格线（照设计稿 .mmpreview::before 14px 网格）"""
    def paintEvent(self, e):
        super().paintEvent(e)  # 先画 QSS 渐变底 + 边框
        p = QPainter(self)
        p.setPen(QPen(QColor(255, 255, 255, 12), 1))
        w, h = self.width(), self.height()
        for x in range(14, w, 14):
            p.drawLine(x, 0, x, h)
        for y in range(14, h, 14):
            p.drawLine(0, y, w, y)
        p.end()


class _AlAccountDialog(QDialog):
    """账号管理窗(方案二·2026-10-27用户定稿):增删/改密/设当前 + 从记事本导入。
    数据源=后端现成 _al_accounts(accounts.json,密码经 _al_encrypt_pwd=DPAPI加密落盘,盘上无明文);
    登录用哪个账号=「设为当前」的那个(_al_cfg.current_account,老tk管理窗同一套规则)。
    纯数据操作+json写盘,Qt线程安全;后端未就绪时操作空壳字典,不炸。"""

    def __init__(self, rec, parent=None):
        super().__init__(parent)
        self.setWindowTitle("账号管理")
        self.setMinimumSize(440, 400)
        self._rec = rec
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)
        tip = QLabel("登录用哪个账号＝选中后点「设为当前」。密码加密存档，盘上无明文。")
        tip.setWordWrap(True)
        tip.setStyleSheet("font-size:12px;color:#555;background:transparent;")
        v.addWidget(tip)
        self.lst = QListWidget()
        v.addWidget(self.lst, 1)
        r1 = QHBoxLayout()
        self.e_name = QLineEdit()
        self.e_name.setPlaceholderText("账号")
        self.e_pwd = QLineEdit()
        self.e_pwd.setPlaceholderText("密码")
        self.e_pwd.setEchoMode(QLineEdit.EchoMode.Password)
        r1.addWidget(self.e_name, 1)
        r1.addWidget(self.e_pwd, 1)
        v.addLayout(r1)
        r2 = QHBoxLayout()
        for txt, fn in (("添加/覆盖", self._add), ("设为当前", self._set_cur),
                        ("删除", self._del), ("从记事本导入", self._import),
                        ("关闭", self.accept)):
            b = QPushButton(txt)
            b.setMinimumHeight(30)
            b.clicked.connect(fn)
            r2.addWidget(b, 1)
        v.addLayout(r2)
        self._rebuild()

    def _accs(self):
        try:
            a = self._rec._al_accounts
            return a if isinstance(a, dict) else {"current_account": "", "accounts": []}
        except Exception:
            return {"current_account": "", "accounts": []}

    def _save(self):
        try:
            self._rec._al_save_accounts()
        except Exception:
            pass

    def _rebuild(self):
        try:
            accs = self._accs()
            cur = str(accs.get("current_account", "") or "")
            self.lst.clear()
            for a in accs.get("accounts", []):
                nm = str(a.get("name", "") or "")
                if nm:
                    self.lst.addItem(("★ " if nm == cur else "    ") + nm)
        except Exception:
            pass

    def _sel_name(self):
        it = self.lst.currentItem()
        return it.text().lstrip("★").strip() if it is not None else ""

    def _add(self):
        try:
            nm = self.e_name.text().strip()
            pw = self.e_pwd.text()
            if not nm:
                QMessageBox.information(self, "提示", "账号名不能为空")
                return
            if len(nm) > 40 or len(pw) > 40:
                QMessageBox.information(self, "提示", "账号/密码长度不能超过40字符")
                return
            accs = self._accs()
            lst = accs.setdefault("accounts", [])
            exist = next((a for a in lst if a.get("name") == nm), None)
            if exist is not None:
                exist["password"] = self._rec._al_encrypt_pwd(pw)
                exist["last_used"] = time.strftime("%Y-%m-%d %H:%M:%S")
            else:
                if len(lst) >= 100:
                    QMessageBox.information(self, "提示", "账号已达上限(100个)")
                    return
                lst.append({"name": nm, "password": self._rec._al_encrypt_pwd(pw),
                            "created": time.strftime("%Y-%m-%d %H:%M:%S"), "last_used": ""})
            accs["current_account"] = nm
            try:
                self._rec._al_cfg["current_account"] = nm
                self._rec._al_save_config()
            except Exception:
                pass
            self._save()
            self.e_name.clear()
            self.e_pwd.clear()
            self._rebuild()
        except Exception:
            pass

    def _set_cur(self):
        try:
            nm = self._sel_name()
            if not nm:
                return
            accs = self._accs()
            accs["current_account"] = nm
            try:
                self._rec._al_cfg["current_account"] = nm
                self._rec._al_save_config()
            except Exception:
                pass
            self._save()
            self._rebuild()
        except Exception:
            pass

    def _del(self):
        try:
            nm = self._sel_name()
            if not nm:
                return
            if QMessageBox.question(self, "删除账号", "确定删除账号 %s？" % nm) != QMessageBox.StandardButton.Yes:
                return
            accs = self._accs()
            accs["accounts"] = [x for x in accs.get("accounts", []) if x.get("name") != nm]
            if accs.get("current_account") == nm:
                accs["current_account"] = ""
                try:
                    self._rec._al_cfg["current_account"] = ""
                    self._rec._al_save_config()
                except Exception:
                    pass
            self._save()
            self._rebuild()
        except Exception:
            pass

    def _import(self):
        """从记事本导入:每行「账号 密码」(空格分隔,#注释跳过);同名覆盖密码,上限100,导入后加密落盘。"""
        try:
            path, _ = QFileDialog.getOpenFileName(self, "选择账号记事本(每行:账号 密码)",
                                                  "", "记事本 (*.txt);;所有文件 (*.*)")
            if not path:
                return
            accs = self._accs()
            lst = accs.setdefault("accounts", [])
            n_add = n_upd = n_skip = 0
            with open(path, "r", encoding="utf-8-sig") as f:
                for ln in f:
                    ln = ln.strip()
                    if not ln or ln.startswith("#"):
                        continue
                    parts = ln.split(None, 1)
                    if len(parts) != 2 or not parts[0] or not parts[1] or len(parts[0]) > 40 or len(parts[1]) > 40:
                        n_skip += 1
                        continue
                    nm, pw = parts[0], parts[1]
                    exist = next((a for a in lst if a.get("name") == nm), None)
                    if exist is not None:
                        exist["password"] = self._rec._al_encrypt_pwd(pw)
                        exist["last_used"] = time.strftime("%Y-%m-%d %H:%M:%S")
                        n_upd += 1
                    else:
                        if len(lst) >= 100:
                            n_skip += 1
                            continue
                        lst.append({"name": nm, "password": self._rec._al_encrypt_pwd(pw),
                                    "created": time.strftime("%Y-%m-%d %H:%M:%S"), "last_used": ""})
                        n_add += 1
            self._save()
            self._rebuild()
            QMessageBox.information(self, "导入完成", "新增 %d 条，更新 %d 条，跳过 %d 行" % (n_add, n_upd, n_skip))
        except Exception as e:
            try:
                QMessageBox.information(self, "导入失败", repr(e)[:80])
            except Exception:
                pass


def build(rec, ctx):
    page = QWidget()
    root = V(spacing=5, margins=(20, 0, 20, 5))

    # [后端未加载时的坑] rec 是 RecSlot 占位时，setattr 的请求标志只存在槽上、**不会回灌**给真后端
    #   （RecSlot.__setattr__ 注释写明"加载完不自动回灌"）→ 用户在这个窗口期点按钮会丢请求。
    #   所以这里统一走 _req_when_ready：后端就绪后再置标志；没就绪就每 300ms 重试，最多 20 秒。
    def _req_when_ready(attr, value, _try=0):
        try:
            _r = rec
            _p = getattr(_r, "ready", None)
            _rdy = True
            if callable(_p):
                _rdy = bool(_p())
            if not _rdy:
                if _try < 66:      # 66 * 300ms ≈ 20s
                    QTimer.singleShot(300, lambda: _req_when_ready(attr, value, _try + 1))
                return
            setattr(_r, attr, value)
        except Exception:
            pass

    # ================= 小地图（冻结在顶部） =================
    # [2026-10-27 用户定] ①去掉"左边实时预览 · 右边设置 · 边调边看"那句
    #                    ②"当前方案…"从【卡片右上角】移到【左上角、紧跟"小地图"标题后面】，
    #                      字号放大 1.5 倍(10.5px → 16px)，方案名/模式名用【蓝色】显示。
    #                    ③内容改成两件事分开显示（用户澄清：方案与模式互相独立）：
    #                       当前方案为：XX名；当前模式为：YOLO 模式/直打模式
    c, cv = card("小地图", hint=None, icon_name="map")

    # 自建状态标签（不用 card 的右上 hint），插到标题"小地图"后面
    _plan_lb = QLabel()
    _plan_lb.setObjectName("planStatus")
    _plan_lb.setTextFormat(Qt.TextFormat.RichText)
    _plan_lb.setStyleSheet("font-size:16px;color:#1f1f1f;")
    _plan_lb.setContentsMargins(2, 0, 0, 0)
    try:
        _tr = getattr(c, "_title_row", None)
        if _tr is not None:
            _idx = _tr.count()
            for _i in range(_tr.count()):
                _w = _tr.itemAt(_i).widget()
                if _w is not None and _w.objectName() == "cardTitle":
                    _idx = _i + 1
                    break
            _tr.insertWidget(_idx, _plan_lb)
    except Exception:
        pass

    # 模式下拉按钮（后面创建；这里先占位，供 _sync_plan_hint 同步显示用）
    _mode_btn = None

    def _sync_plan_hint():
        """左上角状态字：**当前方案为：XX名；当前模式为：YOLO 模式**。

        ★[2026-10-27 用户定·概念澄清] 方案 与 模式 是【两件独立的事】：
            · 方案 = 一套地图+梯子数据（存在 plans.json 的 map/plan 里），【与模式无关】，
              切模式不影响方案数据；保存也【一律以当前方案为准】(后端 _save() → _save_to_route(current_id))。
            · 直打已物理删除, 模式统一为 YOLO(后端 route_mode 手动/随机)。YOLO 下选不选台子自动决定打法:
              选台=只在勾选台打(不出界)、不选=全图自由打;同一方案下的地图和梯子完全一样。
          所以这里两行信息必须分开显示、互不替换。

        ★铁律: QTimer 回调里绝不能抛异常(PyQt6 槽抛异常=qFatal→abort, crash.log 无痕迹) → 全程 try。
        """
        try:
            if _plan_lb is None:
                return
            # ① 当前方案名（永远取当前选中的方案，跟模式无关）
            _pname = "未选择"
            try:
                _d = getattr(rec, "plans_data", None)
                if isinstance(_d, dict):
                    _cid = _d.get("current_id", "")
                    for _m in (_d.get("maps", []) or []):
                        for _p in (_m.get("plans", []) or []):
                            if _p.get("id") == _cid:
                                _pname = _p.get("name", "") or "未命名"
                                break
                        if _pname != "未选择":
                            break
            except Exception:
                pass
            # ② 当前模式: 直打已删除, 统一显示 YOLO 模式(手动/随机, 含旧配置)
            _mode = "YOLO 模式"

            def _esc(_s):
                return str(_s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

            _txt = ('当前方案为：<span style="color:#0078d4;font-weight:600;">%s</span>'
                    '；当前模式为：<span style="color:#0078d4;font-weight:600;">%s</span>'
                    % (_esc(_pname), _esc(_mode)))
            if _plan_lb.text() != _txt:
                _plan_lb.setText(_txt)
            # 模式下拉固定显示 YOLO(直打已删除)
            try:
                if _mode_btn is not None and _mode_btn.text() != "模式：YOLO":
                    _mode_btn.setText("模式：YOLO")
            except Exception:
                pass
        except Exception:
            pass

    _sync_plan_hint()
    try:
        _ph_t = QTimer(page)
        _ph_t.timeout.connect(_sync_plan_hint)
        _ph_t.start(500)
    except Exception:
        pass

    body = H(spacing=14)

    # 左：预览
    prev = QFrame()
    prev.setObjectName("mmpreview")
    prev.setMinimumHeight(150)
    pv = QGridLayout(prev)
    pv.setContentsMargins(0, 0, 0, 0)
    mm = MinimapPreviewLabel(rec)
    mm.setAlignment(Qt.AlignmentFlag.AlignCenter)
    # ★★[2026-10-27 用户定"左右定死,不能放宽"] QLabel 默认最小宽=当前贴图宽(预览约430px),
    #   右列任何一行较宽的控件一显示,整页最小宽就超过固定窗宽720 → 内容被裁(看起来像"放大/变宽")。
    #   改成 Ignored 策略:预览框【永远精确占布局给它的62%宽】,贴图由 tick_minimap 按框现算
    #   (每100ms重画,视觉完全不变),但最小宽=0 → 任何情况下都不再把页面撑宽。小地图显示定住。
    mm.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
    pv.addWidget(mm, 0, 0)

    # ── 打怪区边界竖线拖动 ──
    # ★[2026-10-27 修根因②] 原来这里用 _mm_mouse_press/_move/_release 三个闭包 +
    #   `mm.mousePressEvent = _mm_mouse_press` 实例赋值——实例属性覆盖了 MinimapPreviewLabel
    #   类内的梯删除/打怪区分支（Qt 里给实例赋虚方法=直接替换类实现）→"指定删除一直不生效"。
    #   现全部收敛到类内实现（见上方 MinimapPreviewLabel），这里只保留鼠标追踪。
    mm.setMouseTracking(True)

    # ── 打怪区边界控件 ──
    # ★★[2026-10-27 用户定稿] "所有的这个控件都不要了" —— 左/右边界输入框、应用、
    #   合成界线、提示标签【全部删除】。打怪区编辑只保留图上直接操作：
    #   拖左右竖线(松手自动存盘) + 点平台绿线暂存 + 右键清那条界线(后端请求消费不动)。
    #   (这批控件此前还引发过"页面撑宽超720/预览被挤小"——删掉后彻底根除。)
    # [2026-10-26 对接] 原来这里有个"固定居中"的黄点占位(帧一到就 hide),纯装饰、不反映真实位置。
    #   现在光点由 tick_minimap 按老面板同一套画法(红十字+红实心点)画进预览图上,数据源=后端 _player_map_pos。
    # ★[2026-10-27 用户定"小地图不要变,定住"] 预览框宽高【全部钉死】(415×200,≈原62%设计尺寸)：
    #   宽——右列控件显示/隐藏不会再挤占；高——编辑态两行边界控件显示会把卡片顶高、
    #   预览跟着变高(用户实锤"上下变大"),钉死后预览恒定不变。贴图由 tick_minimap 按框现算。
    prev.setFixedSize(415, 200)

    # ★★[2026-11-23 批7c 用户「没有看到」→ 查出批7b 的落点是错的, 本笔纯纠布局]
    #   错在哪(实证): ui_common.py:237 H() 就是 QHBoxLayout, 而 body(L444)=H(spacing=14) 是【横向】
    #   布局 —— 我把 lab_atk addWidget 在 prev 之后, 等于摆到预览框【右边】, 被右列设置面板挤掉,
    #   所以你看不到; 而且在 body 里插第三个直接子项还要抢宽度, 正是 10-27「左右定死不能放宽」
    #   (见上面 L454-458 定稿注释)栽过的那个"页面撑宽/内容被裁"坑。
    #   改法: 预览框 + 这行字合进一个【垂直】左列容器 left_col, 再把它作为 body 的第 1 个直接子项
    #     (右列 right 仍是第 2 个) → body 直接子项数恢复成 2, 宽度分配结构与 10-27 定稿一致。
    #     字落在 prev 的下一格 = 由布局管位置: 小地图将来若变高, 它必然被顶下去,
    #     结构上压不到小地图 —— 正是你「放大也跟着下移、不要重叠」那句(不用 setGeometry/叠放)。
    #   lab_atk 水平策略 Ignored: 与同页 mm 同一定法(L458) —— QLabel 默认最小宽=文本宽,
    #     留着会把左列撑过 415 去挤右列; Ignored 后左列宽仍由 prev 的 415 定死, 文字超宽自动换行,
    #     既不裁字也不缩控件(用户 11-12 铁律)、不撑宽页面。
    #   内容/刷新/字段来源本笔一字未动: 仍是 logger_hub 现成攻击结算面板文案(11-13 定稿精简行,
    #     自带 方位/向一致或相反/对象(怪·血条·伤害)/似0.90) + 一个次数列, 0.5 秒挂在首页既有
    #     100ms 节拍上刷; 没结算过就一直占位 "-", 不猜不编。
    lab_atk = label(u"攻击结算 -", "label")
    lab_atk.setWordWrap(True)          # 放不下就换行, 绝不缩控件(用户 11-12 铁律)
    lab_atk.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    left_col = QWidget()
    lv = V(spacing=6)
    lv.addWidget(prev, 0, Qt.AlignmentFlag.AlignTop)   # 预览贴顶, 不跟着拉伸(10-27 定稿口径不变)
    lv.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)
    left_col.setLayout(lv)
    body.addWidget(left_col, 0, Qt.AlignmentFlag.AlignTop)
    # 0.5 秒一刷的时间戳, 只给这行显示用。build 是模块级函数(本文件 L334), _tick 里没有 self,
    # 所以放闭包列表 —— 不挂到后端实例、不挂到 loghub, 免得给别人对象添字段。
    _line_t = [0.0]

    # 右：设置
    right = QWidget()
    rv = V(spacing=8)
    rv.addWidget(button("刷新", lambda: (rec._relocate_now(), rec._detect_minimap()), ctx, icon_name="refresh"))

    g = G(2, 6, 6)
    g.addWidget(button("平台选择",
                       lambda: platform_selector_dialog(rec, ctx), ctx), 0, 0)
    g.addWidget(button("性能档", lambda: perf_dialog(rec, ctx), ctx), 0, 1)
    # [2026-10-27 对接修复] 指定删除/打怪区 改为【请求标志】式：
    #   原来直接 setattr(rec,"_ladder_delete_mode",...) 裸改状态——进删除态没设
    #   _ladder_delete_until → 3秒自动退出失效；打怪区直接在 Qt 线程调 _bound_toggle_edit()
    #   （改状态+写盘，跨线程）。现在都由后端主循环消费请求执行，按钮选中态由
    #   _sync_bound_ui 每500ms跟后端真实状态对齐（含后端自动退出后的回弹）。
    # [2026-10-27 用户定] "指定删除"字改黑色(原 pinkTxt 浅粉看不清)
    b_del = button("指定删除", lambda: setattr(rec, "_ladder_delmode_req", True),
                   ctx, style="blackTxt", checkable=True)
    g.addWidget(b_del, 1, 0)
    b_bnd = button("打怪区", lambda: setattr(rec, "_bound_edit_req", True), ctx, checkable=True)
    g.addWidget(b_bnd, 1, 1)
    g.addWidget(button("手动学习", lambda: learn_dialog(rec, ctx), ctx), 2, 0)
    # [2026-10-26 保险] 和键盘 F4 走【同一条路】:这里只置标志,由后端主线程执行。
    #   原来直接在 Qt 线程调 _toggle_debug_overlay() → _f4_calibrate() 里的 cv2.moveWindow/
    #   imshow 属于跨线程操作(HighGUI 窗口只能在"建窗+waitKey"的那个线程上动),
    #   症状是"面板不刷新/数值不同步/窗口跑位"。
    # [2026-10-27] F4校准同样"先最小化面板再校准"(面板挡游戏→抓屏闸关→重锁失败),退出自动还原
    g.addWidget(button("F4校准",
                       lambda: panel_min_then(rec, "_f4_req",
                                              'save' if getattr(rec, "_f4_calib", None) is not None else 'enter'),
                       ctx), 2, 1)
    rv.addLayout(g)

    def _sync_bound_ui():
        """每500ms把「指定删除/打怪区」按钮选中态跟后端真实状态对齐
        （含 3 秒无动作自动退出后的按钮回弹）。
        必须全程 try（PyQt6 槽抛异常=qFatal 闪退且 crash.log 无痕迹）。"""
        try:
            _be = bool(getattr(rec, '_bound_edit', False))
            if b_bnd.isChecked() != _be:
                b_bnd.setChecked(_be)
            _ld = bool(getattr(rec, '_ladder_delete_mode', False))
            if b_del.isChecked() != _ld:
                b_del.setChecked(_ld)
        except Exception:
            pass

    _btn_sync_timer = QTimer(page)
    _btn_sync_timer.setInterval(500)
    _btn_sync_timer.timeout.connect(_sync_bound_ui)
    _btn_sync_timer.start()
    _sync_bound_ui()

    # 手动截取 / 自动识别 两个子框
    subs = G(2, 8, 8)
    sb1 = QFrame(); sb1.setObjectName("subbox")
    sb1v = V(spacing=6, margins=(10, 10, 10, 10))
    sb1v.addWidget(label("手动截取", "cardHint"))
    # [2026-10-26 同源加固] 和"三模板录制"一样：只置请求，由后端主循环执行。
    #   manual_select_region 里用 self.sct 抓图 + 开 cv2 框选窗，从 Qt 线程直接调会跨线程
    #   抢 mss/HighGUI → 实测 Windows fatal exception: access violation 闪退。
    sb1v.addWidget(button("手动小地图", lambda: setattr(rec, "_selmap_req", True), ctx))
    sb1.setLayout(sb1v)
    sb2 = QFrame(); sb2.setObjectName("subbox")
    sb2v = V(spacing=6, margins=(10, 10, 10, 10))
    sb2v.addWidget(label("自动识别", "cardHint"))
    # [2026-10-26 对接] 老面板的 _tri_open_dialog() 只是把弹窗画在 cv2 画布上,新 UI 下画布在屏幕外
    #   → 点了看不见。改走 Qt 版 tri_dialog(同一套后端接口 _tri_offsets / _tri_sync_offsets_from_fields)。
    sb2v.addWidget(button("自动小地图", lambda: tri_dialog(rec, ctx), ctx))
    sb2.setLayout(sb2v)
    subs.addWidget(sb1, 0, 0)
    subs.addWidget(sb2, 0, 1)
    rv.addLayout(subs)

    right.setLayout(rv)
    body.addWidget(right, 38)
    cv.addLayout(body)

    # 小地图卡片冻结在顶部，不随滚动条滚动
    root.addWidget(c, 0)

    # ================= 下面可滚动部分 =================
    scroll_content = QWidget()
    scroll_layout = V(spacing=5)

    # ================= 窗口识别 =================
    c2, c2v = card("窗口识别", hint="检测游戏窗口在线 / 掉线", icon_name="window")
    # ★[2026-10-30 20:57 用户「你不看图片的吗」——截图红框画在"窗口识别"标题右边]
    #   「实时视野」放【标题行右侧】(标题之后、右侧提示文字之前),85x30 小按钮。
    _vis_holder = []

    def _open_vision():
        try:
            from ui_pages.fight import _VisionWindow   # 延迟导入,避免页面互相 import
            _w = _vis_holder[0] if _vis_holder else None
            if _w is not None and _w.isVisible():
                # ★[2026-11-01 22:58] 视野窗改无边框(没有X钮)→按钮变开关:开着时再点=关闭
                _w.close()
                _vis_holder.clear()
                return
            _w = _VisionWindow(rec)   # 独立窗(面板最小化不影响它)
            _vis_holder.clear(); _vis_holder.append(_w); _w.show()
            # ★[21:02]关面板(=Close事件)时把这个窗一起关掉;最小化只是状态变化,不受影响。
            try:
                from PyQt6.QtCore import QEvent, QObject

                class _HostCloseWatch(QObject):
                    def eventFilter(self, obj, ev):
                        try:
                            if ev.type() == QEvent.Type.Close:
                                _w.close()
                        except Exception:
                            pass
                        return False

                _w._host_watch = _HostCloseWatch()      # 挂在窗口上防 GC
                _host_w = page.window() if page is not None else None
                if _host_w is not None:
                    _host_w.installEventFilter(_w._host_watch)
            except Exception as _he:
                print("[实时视野] 关闭联动安装失败: %r" % (_he,))
        except Exception as _ve:
            print("[实时视野] 打开异常: %r" % (_ve,))

    try:
        _vis_btn = button("实时视野", lambda: _open_vision(), ctx)
        _vis_btn.setStyleSheet("min-height:30px;max-height:30px;padding:0px 4px;")
        _vis_btn.setFixedSize(85, 30)
        # 标题行 children = [分节条, 图标, 标题, 弹簧, 右侧提示] → 插在弹簧(索引3)之前
        c2._title_row.insertWidget(3, _vis_btn)
    except Exception as _ve2:
        print("[实时视野] 放置失败: %r" % (_ve2,))

    # ★[2026-11-05] 「原地打怪」入口：紧挨「实时视野」右边(用户红框位置),同款85x30小按钮。
    #   只开设置窗(ui_pages/inplace.py),设置数据落盘json;启动/停止走首页现有启动/停止按钮(后端纯分流)。
    def _open_inplace():
        try:
            from ui_pages.inplace import open_inplace_window   # 延迟导入,避免页面互相 import
            open_inplace_window(rec, ctx)
        except Exception as _ie:
            print("[原地打怪] 打开异常: %r" % (_ie,))

    try:
        _ip_btn = button("原地打怪", lambda: _open_inplace(), ctx)
        _ip_btn.setStyleSheet("min-height:30px;max-height:30px;padding:0px 4px;")
        _ip_btn.setFixedSize(85, 30)
        c2._title_row.insertWidget(4, _ip_btn)   # 索引4=实时视野右边
    except Exception as _ie2:
        print("[原地打怪] 放置失败: %r" % (_ie2,))

    hb = hintbar("先把游戏窗口设为 1280 × 720，再采基点和图标。")
    hb.setContentsMargins(0, 0, 0, 12)
    c2v.addWidget(hb)
    r1 = H(spacing=10)
    # [2026-10-26] 采集/测分都只置请求，由后端主循环执行
    #   （_capture_role_anchor 里用 self.sct 全屏抓图 + 开框选窗，Qt 线程直接调会 access violation）
    # ★★[2026-10-26 用户定稿] 采集与测分【一律全屏识别】，且【只有人点了才识别一次】：
    #   · 「基点采集」「图标采集」= 采集动作本身就是全屏抓图做底图（后端 _grab 全屏）
    #   · 「测」= 全屏截一次 + 基点/图标两个模板各匹配一次（约30ms），出分
    #   · 不点「测」→ 面板只显示"已采(待测)"，后台【不主动识别、不抓屏】
    #
    # 基点/图标模板缩略图（左边小框显示采的模板长啥样）
    tpl_base_lb = QLabel()
    tpl_base_lb.setFixedSize(40, 30)
    tpl_base_lb.setStyleSheet("background:#f0f0f0;border:1px solid #ccc;")
    tpl_base_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
    # ★★[2026-10-27 双基点] 基点二自己的缩略图(录完即时刷新,见 _tick_anchor 的 mtime 检查)
    tpl_base2_lb = QLabel()
    tpl_base2_lb.setFixedSize(40, 30)
    tpl_base2_lb.setStyleSheet("background:#f0f0f0;border:1px solid #ccc;")
    tpl_base2_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
    tpl_icon_lb = QLabel()
    tpl_icon_lb.setFixedSize(40, 30)
    tpl_icon_lb.setStyleSheet("background:#f0f0f0;border:1px solid #ccc;")
    tpl_icon_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)

    b_base = button("基点一", lambda: _req_when_ready("_anchor_cap_req", "base1"),
                    ctx, style="accentTxt", icon_name="search")
    # ★★[2026-10-27 用户定稿·双基点] 基点二(录在另一侧,互补):定位时两个都试取最高分,
    #   双双<0.60持续5秒→停止脚本。各自独立存档(anchor/anchor2),录哪个都Win32直读窗口几何。
    b_base2 = button("基点二", lambda: _req_when_ready("_anchor_cap_req", "base2"),
                     ctx, style="accentTxt", icon_name="search")
    b_icon = button("图标采集", lambda: _req_when_ready("_anchor_cap_req", "icon"),
                    ctx, style="accentTxt", icon_name="window")
    b_test = button("测", lambda: _req_when_ready("_anchor_score_req", True),
                    ctx, style="primary", width=80)
    r1.addWidget(tpl_base_lb, 0)
    r1.addWidget(b_base, 1)
    r1.addWidget(tpl_base2_lb, 0)   # ★双基点:基点二缩略图
    r1.addWidget(b_base2, 1)   # ★双基点:基点二(另一侧互补)
    r1.addWidget(tpl_icon_lb, 0)
    r1.addWidget(b_icon, 1)
    r1.addWidget(b_test, 0)
    # ★[2026-10-30 20:55 用户「放在窗口识别右侧」「85*30PX 的按键」]
    #   「实时视野」放在【窗口识别】这一行的最右侧(测 的右边):开一个小窗实时映射打怪范围
    #   (人物居中,0.5 倍显示),用来核实它看见了什么、锁的是谁。按钮 85x30。
    _vis_holder = []

    def _open_vision():
        try:
            from ui_pages.fight import _VisionWindow   # 延迟导入,避免页面互相 import
            _w = _vis_holder[0] if _vis_holder else None
            if _w is not None and _w.isVisible():
                _w.raise_(); _w.activateWindow(); return
            _w = _VisionWindow(rec)
            _vis_holder.clear(); _vis_holder.append(_w); _w.show()
        except Exception as _ve:
            print("[实时视野] 打开异常: %r" % (_ve,))


    c2v.addLayout(r1)
    r2 = H(spacing=8)
    r2.addWidget(label("基点分", "label"))
    # [2026-10-26 对接] 原来这里是写死的 label("0.00") / label("未采") —— 永远不变，
    #   所以"录了也说没录"。现在每 500ms 从后端 _ui_anchor_scores / 档案读真实状态。
    v_base = label("未测", "unitTxt")
    r2.addWidget(v_base)
    r2.addSpacing(18)
    # ★★[2026-10-27 双基点] 基点二独立分数(后端 _anchor_score_check 同屏各自出分)
    r2.addWidget(label("基点二分", "label"))
    v_base2 = label("未采", "unitTxt")
    r2.addWidget(v_base2)
    r2.addSpacing(18)
    r2.addWidget(label("图标分", "label"))
    v_icon = label("未采", "unitTxt")
    r2.addWidget(v_icon)
    r2.addStretch(1)
    c2v.addLayout(r2)

    def _tick_anchor():
        try:
            _sr = getattr(rec, "_screen_region_cache", None) or {}
            _has_base = bool(_sr.get("anchor"))
            _has_base2 = bool(_sr.get("anchor2"))
            _has_icon = bool(_sr.get("icon"))
            _sc = getattr(rec, "_ui_anchor_scores", None) or {}
            # [2026-10-26] 优先用后端给的文字状态（"0.93 √" / "未采" / "无模板" / "待测"），
            #   比 UI 自己猜准（原来"无模板"也会被显示成"已采(待测)"）。
            if _sc.get("base_text"):
                v_base.setText(_sc["base_text"])
            elif _sc.get("base") is not None:
                v_base.setText("%.2f%s" % (_sc["base"], " √" if _sc.get("base_ok") else " ×"))
            else:
                v_base.setText("已采(待测)" if _has_base else "未采")
            # ★★[2026-10-27 双基点] 基点二独立分数(后端 _anchor_score_check 测完全屏发布 base2_* 槽)
            if _sc.get("base2_text"):
                v_base2.setText(_sc["base2_text"])
            elif _sc.get("base2") is not None:
                v_base2.setText("%.2f%s" % (_sc["base2"], " √" if _sc.get("base2_ok") else " ×"))
            else:
                v_base2.setText("已采(待测)" if _has_base2 else "未采")
            if _sc.get("icon_text"):
                v_icon.setText(_sc["icon_text"])
            elif _sc.get("icon") is not None:
                v_icon.setText("%.2f%s" % (_sc["icon"], " √" if _sc.get("icon_ok") else " ×"))
            else:
                v_icon.setText("待测" if _has_icon else "未采")
        except Exception:
            pass
        # ★★[2026-10-27 修"基点二录了没缩略图"] 缩略图原来只在启动时读一次 ——
        #   录完基点二(或重录基点一)后不重启就永远看不到新图。现在按文件 mtime 检查,
        #   变了才重读 QPixmap(stat 每500ms一次,零开销)。
        for _lb, _pth in ((tpl_base_lb, base_tpl_path), (tpl_base2_lb, base2_tpl_path)):
            try:
                if not os.path.exists(_pth):
                    continue
                _mt = os.path.getmtime(_pth)
                if _mt == _lb._tpl_mtime:
                    continue
                _pix = QPixmap(_pth)
                if _pix.isNull():
                    continue
                _lb._tpl_mtime = _mt
                _lb.setPixmap(_pix.scaled(
                    _lb.width(), _lb.height(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation))
            except Exception:
                pass

    # 模板缩略图启动时先读一次；之后 _tick_anchor 里按 mtime 增量刷新(录完即见,不用重启)
    data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    base_tpl_path = os.path.join(data_dir, "anchor_base.png")
    # ★[2026-10-27 双基点] 基点二模板图(后端录 base2 时存 data/anchor_base2.png)
    base2_tpl_path = os.path.join(data_dir, "anchor_base2.png")
    tpl_base_lb._tpl_mtime = None
    tpl_base2_lb._tpl_mtime = None
    for _lb0, _p0 in ((tpl_base_lb, base_tpl_path), (tpl_base2_lb, base2_tpl_path)):
        if os.path.exists(_p0):
            _px0 = QPixmap(_p0)
            if not _px0.isNull():
                _lb0._tpl_mtime = os.path.getmtime(_p0)
                _lb0.setPixmap(_px0.scaled(
                    _lb0.width(), _lb0.height(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation))
        else:
            _lb0.setText("无")
    icon_tpl_path = os.path.join(data_dir, "icon_base.png")
    if os.path.exists(icon_tpl_path):
        pix = QPixmap(icon_tpl_path)
        if not pix.isNull():
            tpl_icon_lb.setPixmap(pix.scaled(
                tpl_icon_lb.width(), tpl_icon_lb.height(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
    else:
        tpl_icon_lb.setText("无")

    _ta = QTimer(page)
    _ta.setInterval(500)
    _ta.timeout.connect(_tick_anchor)
    _ta.start()
    # ★★[2026-10-26 用户定稿] 进页面【不自动测分】——"点了测才识别一次，不点不主动识别"。
    #   原来这里 QTimer.singleShot(1000, _req_anchor_score) 一进"窗口识别"页就自动
    #   全屏抓一张 + 跑两个模板匹配，等于"用户什么都没点，后台已经在抓屏识别"。
    #   现在整段去掉：只有用户点右边的「测」按钮才会置 _anchor_score_req，后端做一次全屏识别。
    #   （_tick_anchor 只读后端已算好的文字状态，不抓屏、不识别，保留。）
    _tick_anchor()
    scroll_layout.addWidget(c2)

    # ================= 路线录制 =================
    c3, c3v = card("路线录制", hint="平台 3 · 梯子 2", icon_name="route")
    # ★[2026-11-05 用户"不能对齐吗"]两排按钮必须【同一个列网格】才不会错位:
    #   原来是两个独立 QHBoxLayout(spacing 6/10 不同、各按钮最小宽度不同)→ 列宽各算各的,
    #   第3列(跳跃/清除跳跃)左右边永远差几像素。改成两行五列的 QGridLayout,列宽共享。
    _g3 = QGridLayout()
    _g3.setContentsMargins(0, 0, 0, 0)
    _g3.setHorizontalSpacing(8)
    _g3.setVerticalSpacing(8)
    _g3.addWidget(button("平台", lambda: rec._handle_hotkey(0x74), ctx, icon_name="layer", checkable=True), 0, 0)
    _g3.addWidget(button("梯子", lambda: rec._handle_hotkey(0x75), ctx, icon_name="ladder", checkable=True), 0, 1)
    # ★[2026-11-05 用户定稿]「跳跃/清除跳跃」加在梯子右边,原有四按钮各自缩窄让位。
    #   跳跃窗口:左跳/右跳/直跳/下跳 → 按一下就把人物【当前光点】记成一个标记点;
    #   触发口径:左跳必须从右往左经过、右跳从左往右经过;上/下经过就执行;
    #   直跳到点松左右键停200ms起跳;同一位置5秒只触发一次。
    _JUMP_KINDS = [("左跳", "left", "人物从右往左经过标记点才跳"),
                   ("右跳", "right", "人物从左往右经过标记点才跳"),
                   ("直跳", "straight", "到达点位→松开左右键→停200ms→起跳"),
                   ("下跳", "down", "经过标记点就跳（先↓100ms再按跳）")]

    def _jump_record(kind):
        try:
            setattr(rec, "_jump_add_req", {"kind": kind})
            try:
                rec._flash_hint("已请求记录跳跃点（用当前光点位置）", 1500)
            except Exception:
                pass
        except Exception:
            pass

    def _clear_jumps():
        try:
            _n = len(getattr(rec, "_jump_marks", None) or [])
            setattr(rec, "_jump_clear_req", True)
            try:
                rec._flash_hint("已清空跳跃标记 %d 个" % _n, 2000)
                rec._rlog("清空跳跃标记 %d 个" % _n, log="behavior")
            except Exception:
                pass
        except Exception:
            pass

    def _open_jump():
        """跳跃标记窗口:四个按钮,点一下用人物当前光点位置记点。"""
        try:
            _d = QDialog(page)
            _d.setWindowTitle("跳跃标记 · 点一下记在人物当前位置")
            _d.setMinimumWidth(320)
            _v = QVBoxLayout(_d)
            _v.setContentsMargins(16, 14, 16, 14)
            _v.setSpacing(8)
            _tip_lb = QLabel("先用人物站到要跳的位置，再点对应按钮记录。")
            _tip_lb.setStyleSheet("color:#666;")
            _v.addWidget(_tip_lb)
            for _t, _k, _tip in _JUMP_KINDS:
                _b = QPushButton(_t)
                _b.setToolTip(_tip)
                _b.setMinimumHeight(34)
                _b.clicked.connect(lambda _=False, k=_k: (_jump_record(k), _d.accept()))
                _v.addWidget(_b)
            _close = QPushButton("关闭")
            _close.clicked.connect(_d.reject)
            _v.addWidget(_close)
            _d.exec()
        except Exception:
            pass

    # ★[2026-11-05 用户定稿]照「平台/清除平台」「梯子/清除梯子」的现成摆法:
    #   上排第3格=跳跃,下排第3格=清除跳跃,上下对齐成一对。上排其余按钮各自缩窄让位。
    _g3.addWidget(button("跳跃", _open_jump, ctx, icon_name="action"), 0, 2)
    # [2026-10-27 对接] 保存/方案/清除方案 三个按钮原来调的是后端【tkinter 弹窗】
    #   (_save_current_confirm → tk messagebox; _open_plan_window/_open_clear_window → tk Toplevel)。
    #   新 UI 模式下 tk 面板根本不建 → 点了没反应。这里改调 ui_common 里的 Qt 版弹窗,
    #   后端业务方法(判定/保存/切换/改名/删除)一个没动, 只是把"弹窗"换成 Qt 的。
    _g3.addWidget(button("保存", lambda: save_plan_dialog(rec, ctx), ctx, style="primary", icon_name="save"), 0, 3)
    _g3.addWidget(button("方案", lambda: plan_dialog(rec, ctx), ctx, icon_name="grid"), 0, 4)
    # 第二排(清除平台/清除梯子/清除跳跃/模式/清除方案)全部进同一个 _g3 网格,见下方 addWidget(1, c)
    # [2026-10-27 对接·用户报"清除平台/清除梯子没有生效"]
    #   原来调 rec._pop_platform() / _pop_ladder() —— 这两个后端方法的语义是
    #   【只删最后一段】(dt_main 5004~5018), 而且删完【只有 print() 到 stdout】,
    #   打包版根本看不到 → 点一次只少一条线、又没有任何提示 = "没有生效"。
    #   现改为: 清空该类型【全部】+ 走后端现成的反馈通道(_flash_hint 已接新 UI
    #   提示条/屏幕置顶浮窗, _rlog 已接底部日志), 让用户看得见效果。
    #   ★只清内存(platforms/ladders + 录制点), 不写盘 —— 没点保存就不会动方案文件。
    def _clear_platforms():
        try:
            _n = len(getattr(rec, "platforms", None) or [])
            _req_when_ready("platforms", [])
            _req_when_ready("platform_points", [])
            try:
                rec._flash_hint("已清空平台 %d 条" % _n, 2000)
                rec._rlog("清空平台 %d 条（未保存，仅内存）" % _n, log="behavior")
            except Exception:
                pass
        except Exception:
            pass

    def _clear_ladders():
        try:
            _n = len(getattr(rec, "ladders", None) or [])
            _req_when_ready("ladders", [])
            _req_when_ready("ladder_points", [])
            try:
                rec._flash_hint("已清空梯子 %d 条" % _n, 2000)
                rec._rlog("清空梯子 %d 条（未保存，仅内存）" % _n, log="behavior")
            except Exception:
                pass
        except Exception:
            pass

    _g3.addWidget(button("清除平台", _clear_platforms, ctx, style="greenTxt"), 1, 0)
    _g3.addWidget(button("清除梯子", _clear_ladders, ctx, style="blueTxt2"), 1, 1)
    # ★[2026-11-05 用户"移到跳跃正下面、对齐"]第4列? 不:第3列 = 跳跃正下方,同一网格列宽共享
    _g3.addWidget(button("清除跳跃", _clear_jumps, ctx, style="danger"), 1, 2)
    # [2026-11-10 直打已物理删除] 模式下拉只剩 YOLO 一档(平台/自由打法由选不选台自动收口);
    #   后端 route_mode 仅 手动/随机, 旧配置(含直打)加载后统一按 YOLO 处理, 零迁移。
    _MODE_ITEMS = ["模式：YOLO"]

    def _on_mode(t):
        try:
            rec._handle_dropdown_item("mode", 0)
        except Exception:
            pass
    _mode_btn = combo_menu(_MODE_ITEMS[0], items=_MODE_ITEMS, on_select=_on_mode)
    _g3.addWidget(_mode_btn, 1, 3)
    _g3.addWidget(button("清除方案", lambda: clear_plan_dialog(rec, ctx), ctx, style="danger"), 1, 4)
    for _c in range(5):
        _g3.setColumnStretch(_c, 1)     # 五列等宽:上下两排严格对齐
    c3v.addLayout(_g3)
    scroll_layout.addWidget(c3)

    # ================= 梯子设置 =================
    c4, c4v = card("梯子设置", hint="上梯起跳定位 · 小地图单位 · 随方案保存", icon_name="ladder")
    # ★[2026-10-27 对接后台·后端零改动] 四个输入框接后端现成的 rec._ladder_jump_cfg：
    #   rj_l/rj_r=跑跳左右(默认6,钳3~20)、vl_l/vl_r=直跳左右(默认1,钳0~5)。
    #   改完(回车/焦点离开) → rec._clamp_ladder_jump_cfg 钳制 → rec._save_ladder_templates
    #   随当前方案落盘(route_XXX_ladder_tpl.json 的 "jump" 字段,和老面板"梯子设置"窗同一份)。
    #   500ms 回显后端真实值(后端晚加载/切方案自动跟上),正输入时不打扰。
    _lj_keys = ["rj_l", "rj_r", "vl_l", "vl_r"]
    _lj_defs = {"rj_l": "6", "rj_r": "6", "vl_l": "1", "vl_r": "1"}

    def _lj_val(_k):
        try:
            return str(int(getattr(rec, "_ladder_jump_cfg", {}).get(_k, _lj_defs[_k])))
        except Exception:
            return _lj_defs[_k]

    g4 = G(5, 12, 15)
    g4.addWidget(QLabel(""), 0, 0)
    for j, t in enumerate(["跑跳 左", "跑跳 右", "直跳 左", "直跳 右"]):
        g4.addWidget(label(t, "label"), 0, j + 1)
    # [2026-10-27 用户定] "距离"改成"小地图距离"分两行
    lab_dist = label("小地图\n距离", "label")
    lab_dist.setFixedWidth(56)
    lab_dist.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    g4.addWidget(lab_dist, 1, 0)
    _lj_edits = {}

    def _lj_apply():
        """任一框改完(回车/焦点离开) → 后端现成接口:钳制+写内存+随当前方案落盘。"""
        try:
            _c = rec._clamp_ladder_jump_cfg({k: _lj_edits[k].text() for k in _lj_keys})
            rec._ladder_jump_cfg = _c
            rec._save_ladder_templates()
            try:
                rec._flash_hint("梯子起跳定位已保存(跑跳左%d/右%d 直跳左%d/右%d)"
                                % (_c["rj_l"], _c["rj_r"], _c["vl_l"], _c["vl_r"]), 1800)
                rec._add_log("梯子设置已保存:跑跳左%d/右%d 直跳左%d/右%d(随方案落盘)"
                             % (_c["rj_l"], _c["rj_r"], _c["vl_l"], _c["vl_r"]))
            except Exception:
                pass
        except Exception:
            pass

    for j, _k in enumerate(_lj_keys):
        _e = inp(_lj_val(_k), num=True)
        _e.editingFinished.connect(_lj_apply)
        _lj_edits[_k] = _e
        g4.addWidget(_e, 1, j + 1)
    for j in range(1, 5):
        g4.setColumnStretch(j, 1)
    c4v.addLayout(g4)

    def _lj_refresh():
        try:
            _c = getattr(rec, "_ladder_jump_cfg", None)
            if not isinstance(_c, dict):
                return
            for _k in _lj_keys:
                _e = _lj_edits[_k]
                if _e.hasFocus():
                    continue
                _t = str(int(_c.get(_k, 0)))
                if _e.text() != _t:
                    _e.setText(_t)
        except Exception:
            pass

    _lj_timer = QTimer(page)
    _lj_timer.setInterval(500)
    _lj_timer.timeout.connect(_lj_refresh)
    _lj_timer.start()
    scroll_layout.addWidget(c4)

    # ================= 动作录制 =================
    c5, c5v = card("动作录制", hint="3 个动作位 · 供定时休息/插件调用", icon_name="action")
    # ★[2026-10-27 对接后台·后端零改动] 走后端现成的动作录制系统（af_record.SimpleRecorder
    #   + action_flow.ActionFlowStore，和老面板同一套）：
    #     点输入框=选中该段(老面板同语义) · 「录制/停止」=rec._rec.toggle()
    #     「播放/停止」=rec._af_play_selected()(播放中再点=真停止) · 「删除」=delete_segment+save
    #     录制结束的起名窗走后端自己的 _af_ask_text(自建tk root,主循环 _rec.tick 收尾,不受新UI影响)
    _af_rows = []

    def _af_select(_i):
        try:
            rec._af_sel = _i + 1
            _seg = rec._af_store.get_segment(_i + 1)
            if _seg is None:
                rec._af_toast("已选中第 %d 段（空的）——点「录制 / 停止」去录一段" % (_i + 1))
            else:
                rec._af_toast("已选中第 %d 段「%s」(%d个动作)"
                              % (_i + 1, rec._af_store.segment_name(_i + 1) or "",
                                 len(_seg.get("actions") or [])))
        except Exception:
            pass

    def _af_delete(_i):
        try:
            _seg = rec._af_store.get_segment(_i + 1)
            if _seg is None:
                rec._af_toast("第 %d 段是空的，没有可删的" % (_i + 1))
                return
            _nm = _seg.get("name") or ""
            rec._af_store.delete_segment(_i + 1)
            rec._af_store.save()
            rec._af_toast("已删除第 %d 段「%s」，后面的段自动补位" % (_i + 1, _nm))
        except Exception:
            pass

    class _AfRowClick(QObject):
        """输入框点击 → 选中该段（readonly 框不吃焦点编辑，只当选择器用）"""
        def __init__(self, fn):
            super().__init__()
            self._fn = fn

        def eventFilter(self, obj, ev):
            try:
                if ev.type() == QEvent.Type.MouseButtonPress:
                    self._fn()
            except Exception:
                pass
            return False

    for _i, _nm0 in enumerate(["录制一", "录制二", "录制三"]):
        rr = H(spacing=8)
        rr.addWidget(label(_nm0, "label"))
        _e = inp("", placeholder="未录制")
        _e.setReadOnly(True)
        _e.setToolTip("点一下选中这套动作")
        _f = _AfRowClick(lambda _i=_i: _af_select(_i))
        _e.installEventFilter(_f)
        _e._af_filter = _f            # 持引用防GC
        rr.addWidget(_e, 1)
        _st = label("未录制", "unitTxt")
        rr.addWidget(_st)
        rr.addWidget(button("删除", lambda _i=_i: _af_delete(_i), ctx, style="danger", width=56))
        c5v.addLayout(rr)
        _af_rows.append((_e, _st))

    r5 = H(spacing=10)
    # [2026-10-27] 录制/播放都不带 style(全局QSS的深底/彩字样式会和 checkable 淡绿底打架):
    #   播放键只带 accentTxt(纯字色,与淡绿底兼容)
    b_af_rec = button("录制 / 停止", lambda: rec._rec.toggle(), ctx, checkable=True)
    r5.addWidget(b_af_rec, 1)
    b_af_play = button("播放 / 停止", lambda: rec._af_play_selected(),
                       ctx, style="accentTxt", icon_name="play", checkable=True)
    r5.addWidget(b_af_play, 1)
    r5.addWidget(button("动作管理", lambda: rec._af_open_manage(), ctx, icon_name="grid"), 1)
    c5v.addLayout(r5)

    def _af_tick():
        """500ms:回显段名/已录动作数/选中蓝框 + 录制中/播放中按钮态。全程 try（槽抛异常=闪退）。"""
        try:
            for _i, (_e, _st) in enumerate(_af_rows):
                _seg = None
                _nm = ""
                try:
                    _seg = rec._af_store.get_segment(_i + 1)
                    _nm = str(rec._af_store.segment_name(_i + 1) or "")
                except Exception:
                    pass
                if _e.text() != _nm:
                    _e.setText(_nm)
                _n = len((_seg or {}).get("actions") or [])
                _t = ("已录%d动作" % _n) if (_seg is not None and _n) else "未录制"
                if _st.text() != _t:
                    _st.setText(_t)
                _sel = (getattr(rec, "_af_sel", None) == _i + 1)
                try:
                    # [2026-10-27 用户定]选中段加淡绿激活背景(#c8e6c9=全局checkable选中同款淡绿),一眼看出选中
                    _e.setStyleSheet("QLineEdit{border:1px solid %s;background-color:%s;}"
                                     % ("#0078d4" if _sel else "#b0b0b0",
                                        "#c8e6c9" if _sel else "#ffffff"))
                except Exception:
                    pass
            _recing = False
            try:
                _recing = bool(rec._rec.active)
            except Exception:
                pass
            if b_af_rec.isChecked() != _recing:
                b_af_rec.setChecked(_recing)
            _playing = (bool(getattr(rec, "_af_playing", False))
                        or time.time() < float(getattr(rec, "_af_stop_shown_until", 0) or 0))
            if b_af_play.isChecked() != _playing:
                b_af_play.setChecked(_playing)
        except Exception:
            pass

    _af_timer = QTimer(page)
    _af_timer.setInterval(500)
    _af_timer.timeout.connect(_af_tick)
    _af_timer.start()
    _af_tick()
    scroll_layout.addWidget(c5)

    # ================= 启动设置 =================
    c6, c6v = card("启动设置", icon_name="shield")
    # [2026-10-27 用户定]自动登录行右侧加「导入步骤/导出步骤」：
    #   导出=把当前登录步骤方案(录制步骤+定位模板图)存成json发给别人,不含账号密码数据;
    #   导入=选json自动入库(重名自动加后缀)。tk文件对话框走请求式(同本卡其它框)。
    def _al_req(flag):
        try:
            setattr(rec, flag, True)
        except Exception:
            pass

    r_al = H(spacing=8)
    # ★[2026-10-30 10:14 用户]「自动登录」勾选框接后端(此前是摆设:check()返回值没保存,
    #   勾了不写_al_enabled→后端自动登录开关永远关着;后端只有旧cv2画布AUTO_LOGIN_ENABLE_CLICK
    #   在调_al_set_enabled)。
    #   走请求式(与本卡其它按钮同款):UI只置 _al_enable_on_req/_al_enable_off_req,
    #   后端主循环消费→_al_set_enabled(启停掉线检测线程+存配置)。两标志都在RecSlot白名单里。
    #   状态回显:1s轮询读后端 _al_cfg["enabled"] 同步勾选状态(用blockSignals防回环)。
    _al_chk = check("自动登录")
    _al_chk.setToolTip("勾选=开启掉线自动检测与自动重登回放(状态会保存,重启保持)")

    def _al_set_req(on):
        try:
            setattr(rec, "_al_enable_on_req" if on else "_al_enable_off_req", True)
        except Exception:
            pass

    def _al_chk_clicked(on):
        try:
            _al_set_req(bool(on))
        except Exception:
            pass

    _al_chk.toggled.connect(_al_chk_clicked)
    r_al.addWidget(_al_chk)
    # ★[2026-10-30 10:15 用户「导出入的框加长一点,字没有显示出来」]按钮是 setFixedWidth,
    #   宽度不够文字被截断(截图里"导出配置包"显示不全)→ 四个按钮统一加宽到 100。
    # ★[2026-10-30 10:20 用户「移到右边,弄成一行就行,名字改成导入全局配置/导出全局配置」]
    #   原「配置迁移」是独立第二行 → 删掉这一行,两个全局配置按钮并入上面「自动登录」那一行的右端。
    #   改名:导出配置包→导出全局配置 / 导入配置包→导入全局配置。
    #   宽度预算:内容区≈453px(720主窗-226左栏-1分隔-40页边距);QSS默认padding 0 14px时
    #   「导出全局配置」需102px→一行共需464px超11px(且横向滚动条是关的,超了会被裁)。
    #   修=这四个按钮单独压padding到6px(步骤钮70/全局钮98,一行共440px余量13px),
    #   只给这四个加行内样式,不动全局QSS。
    _b_bexp = button("导出全局配置", lambda: _al_req("_cfg_backup_export_req"), ctx, style="accentTxt", width=98)
    _b_bexp.setToolTip("一包导出:台子梯子方案+角色属性+AI聊天资料+自动登录步骤(不含账号密码),发给别人免重配")
    _b_bexp.setStyleSheet("QPushButton{padding:0 6px;color:#0078d4;}")
    _b_bimp = button("导入全局配置", lambda: _al_req("_cfg_backup_import_req"), ctx, style="accentTxt", width=98)
    _b_bimp.setToolTip("选配置包json,文件按相对路径还原到本机对应位置;导入后重启生效")
    _b_bimp.setStyleSheet("QPushButton{padding:0 6px;color:#0078d4;}")
    _b_imp = button("导入步骤", lambda: _al_req("_al_recipe_import_req"), ctx, style="accentTxt", width=70)
    _b_imp.setToolTip("从json文件导入别人录好的登录步骤(不含账号密码)")
    _b_imp.setStyleSheet("QPushButton{padding:0 6px;color:#0078d4;}")
    r_al.addWidget(_b_imp)
    _b_exp = button("导出步骤", lambda: _al_req("_al_recipe_export_req"), ctx, style="accentTxt", width=70)
    _b_exp.setToolTip("把当前登录步骤方案导出成json发给别人(只含步骤+定位模板图,不含账号密码)")
    _b_exp.setStyleSheet("QPushButton{padding:0 6px;color:#0078d4;}")
    r_al.addWidget(_b_exp)
    r_al.addStretch(1)          # 弹性空隙:把右边两个全局配置按钮顶到卡片右端
    # ★[2026-10-30 10:43 用户「这里加4个字,一键懒人,用红色,字体和自动登录一样大,
    #   不用加勾选框了」]→ 纯文字标注(不是可勾选项),放在「导出全局配置」左侧(截图红框位置)。
    #   字号:13px = 「自动登录」勾选框的字号(QSS 里 QCheckBox 继承 QWidget font-size:13px),
    #        实测两者 4 个汉字都是 48px 宽 → 视觉完全一致。
    #   颜色:#e81123 = 设计令牌红(与 QLabel#redTxt 同色)。
    #   宽度 68 = 文字 48 + 右侧 20 留白(截图里红框右缘距「导出全局配置」约 30px)。
    _lazy_lb = QLabel("一键懒人")
    _lazy_lb.setFixedWidth(68)
    _lazy_lb.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    _lazy_lb.setStyleSheet("color:#e81123; font-size:13px; background:transparent;")
    _lazy_lb.setToolTip("懒人模式:不用一个一个录,直接用「导入全局配置」把整套配置搬过来")
    r_al.addWidget(_lazy_lb)
    r_al.addWidget(_b_bexp)
    r_al.addWidget(_b_bimp)
    c6v.addLayout(r_al)
    # [2026-10-27 用户定]登录步骤行(游戏路径上方,同款方框同款同步)：
    #   点框=打开「自动登录录制」窗(后端现成 _al_open_rec_window,录制登录过程)。
    #   录制窗是tk窗、整个tk活在后端主循环线程(每帧dooneevent泵) → Qt线程直调=跨线程Tcl崩溃
    #   → 照 _al_alive_popup_req 同款请求式:这里只置 _al_open_rec_req,后端主循环消费建窗。
    #   框内容=当前登录步骤方案名(_al_cfg["current_recipe"]),1s同步,和下面框同款只读回显。
    ral = H(spacing=8)
    ral.addWidget(label("登录步骤", "label"))
    al_e = inp(placeholder="未录制登录步骤（点这里录制/编辑）")
    al_e.setReadOnly(True)
    al_e.setToolTip("点一下打开自动登录录制窗口（录制/编辑登录步骤）")

    # ★[2026-10-30 10:24 用户「这里固定写几个灰色的字 请点击进入步骤录制 用50的灰
    #   字体和C服二个字一样大 位置看我标记的红框」]
    #   → 在「登录步骤」输入框【右侧内部】固定叠一行灰字提示(常显,不随内容消失)。
    #   颜色=#9a9a9a(与跳跃行随机时间框内"毫秒"提示字同一个灰),字号=14px
    #   (QLineEdit 的 font-size:14px,与框内"C服"两个字的字号一致;实测"C服"=24px/2字=12px/字)。
    #   做法=QLabel 作为 al_e 的子控件(同 _overlay_two_line_hint 范式),贴右对齐 + 留右内边距,
    #   WA_TransparentForMouseEvents 保证鼠标点击能穿透到输入框(输入框点了会开录制窗)。
    _al_tip = QLabel("请点击进入步骤录制", al_e)
    _al_tip.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    _al_tip.setStyleSheet("color:#9a9a9a; font-size:14px; background:transparent;")
    _al_tip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    class _AlTipFit(QObject):
        """输入框尺寸变化时,把提示字重新贴到右侧(高度跟随输入框)。"""
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Type.Resize:
                _w = _al_tip.sizeHint().width()
                _al_tip.setGeometry(max(0, obj.width() - _w - 12), 0, _w, obj.height())
            return False

    _al_tip_fit = _AlTipFit(al_e)
    al_e.installEventFilter(_al_tip_fit)
    _al_tip.setGeometry(max(0, al_e.width() - _al_tip.sizeHint().width() - 12), 0,
                        _al_tip.sizeHint().width(), al_e.height())

    def _al_open_req():
        try:                       # 槽全程try（PyQt槽抛异常=闪退铁律）
            rec._al_open_rec_req = True
        except Exception:
            pass

    _al_f = _AfRowClick(_al_open_req)
    al_e.installEventFilter(_al_f)
    al_e._al_filter = _al_f        # 持引用防GC
    ral.addWidget(al_e, 1)
    c6v.addLayout(ral)

    def _al_sync():
        try:
            _cfg = getattr(rec, "_al_cfg", None)
            _nm = str(_cfg.get("current_recipe", "") or "") if isinstance(_cfg, dict) else ""
            if _nm:
                if al_e.text() != _nm:
                    al_e.setText(_nm)
            elif al_e.text():
                al_e.clear()       # 空=让placeholder显示"未录制登录步骤"
        except Exception:
            pass

    _al_timer = QTimer(page)
    _al_timer.setInterval(1000)
    _al_timer.timeout.connect(_al_sync)
    _al_timer.start()
    _al_sync()

    # [2026-10-27 用户定稿]游戏路径/账号保存 两框接通：
    #   游戏路径=点框弹文件选择(后端现成 _al_pick_game_path)；账号保存=点框选/新建记事本txt
    #   (新后端 _al_pick_account_file,格式=每行「账号 密码」空格分隔,登录时读第一行填登录窗)。
    #   文件对话框是tk→必须后端主循环线程→照「登录步骤」同款请求式:点框只置标志,1s同步回显。
    gp_e = inp(placeholder="选择游戏客户端 .exe（点这里选择）")
    gp_e.setReadOnly(True)
    gp_e.setToolTip("点一下选择游戏启动程序")

    def _gp_req():
        try:
            rec._al_pick_game_req = True
        except Exception:
            pass

    _gp_f = _AfRowClick(_gp_req)
    gp_e.installEventFilter(_gp_f)
    gp_e._al_filter = _gp_f
    rg = H(spacing=8)
    rg.addWidget(label("游戏路径", "label"))
    rg.addWidget(gp_e, 1)
    c6v.addLayout(rg)

    af_e = inp(placeholder="点这里管理账号（增删/改密/导入记事本）")
    af_e.setReadOnly(True)
    af_e.setToolTip("点一下打开账号管理窗；登录用「设为当前」的那个账号")

    def _af_open():
        try:                       # 槽全程try（PyQt槽抛异常=闪退铁律）
            _AlAccountDialog(rec, page).exec()
        except Exception:
            pass

    _af_f = _AfRowClick(_af_open)
    af_e.installEventFilter(_af_f)
    af_e._al_filter = _af_f
    ra = H(spacing=8)
    ra.addWidget(label("账号保存", "label"))
    ra.addWidget(af_e, 1)
    c6v.addLayout(ra)

    def _al_sync2():
        # 1s同步三框回显:登录步骤方案名/游戏路径/当前账号名,空=让placeholder显示
        try:
            _cfg = getattr(rec, "_al_cfg", None)
            # [2026-10-30]勾选框状态回显:以后端 _al_cfg["enabled"] 为准
            #   (blockSignals防回环——否则回显会再触发toggled→重复置请求标志)
            if isinstance(_cfg, dict):
                _on = bool(_cfg.get("enabled", False))
                if bool(_al_chk.isChecked()) != _on:
                    _al_chk.blockSignals(True)
                    _al_chk.setChecked(_on)
                    _al_chk.blockSignals(False)
            _pairs = ()
            if isinstance(_cfg, dict):
                _pairs = ((al_e, "current_recipe"), (gp_e, "game_path"), (af_e, "current_account"))
            for _ed, _k in _pairs:
                _v = str(_cfg.get(_k, "") or "")
                if _v:
                    if _ed.text() != _v:
                        _ed.setText(_v)
                elif _ed.text():
                    _ed.clear()
        except Exception:
            pass

    _al_timer2 = QTimer(page)
    _al_timer2.setInterval(1000)
    _al_timer2.timeout.connect(_al_sync2)
    _al_timer2.start()
    _al_sync2()
    scroll_layout.addWidget(c6)

    scroll_layout.addStretch(1)
    scroll_content.setLayout(scroll_layout)

    # 把可滚动部分放在QScrollArea里
    from PyQt6.QtWidgets import QScrollArea
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    sa.setWidget(scroll_content)
    root.addWidget(sa, 1)

    # T2 小地图刷新
    def _tick():
        # 光点已由 tick_minimap 按老面板画法(红十字+红实心点)画进预览图,数据源=后端 _player_map_pos
        tick_minimap(mm, rec)
        # ★[2026-11-23 批10 首页"攻击结算"一行·全读后端现成值·首页零判据]
        #   出口: 后端每 0.5s 的结算窗 logger_hub._atk_win —— 一检出出手就在/空打命中都在里面/停手归 None.
        #   作废前几批"从日志栏捞文案 + 连续空打窗数 + 含血条旧列名"的旧读法; 注释与判据同步(旧实现看 git 历史).
        #   刷新: 挂现成 100ms _tick 做 0.5s 时间门(ATK_WIN_MS=500 同尺), 不新建第二个 QTimer(机制唯一).
        #   全程 try: PyQt 槽抛异常=qFatal 闪退不留痕(本页 _sync_bound_ui 同一教训).
        #   字段(全读 _atk_win 现成键, 零新增计数/判据/方向计算):
        #     对象 = drive(_drv 仅 怪物/血条/伤害, 取空兜底"无"); 伤害 = hit(本窗见血帧数, 用户口径 18 是对的);
        #     空打 = n(本窗出手帧数, 仅 hit==0 时显); 八方向 = dir(_combat_dir_word short 纯字词, 前拼"向");
        #     一致/相反 = _dir_rel(dir, align)(后端唯一比较出口, align=role_direction.value_cn, 零换算;
        #       纯上下无左右分量→返回''→显"比不了", 不硬造第三种词); 相似度 = sim(怪物有值/血条伤害为"无").
        try:
            _now7 = time.time()
            if _now7 - _line_t[0] >= 0.5:
                _line_t[0] = _now7
                _lh7 = getattr(rec, '_loghub', None)
                _aw7 = getattr(_lh7, '_atk_win', None)
                if isinstance(_aw7, dict) and getattr(_lh7, '_run', False):
                    from logger_hub import _dir_rel
                    _obj7 = str(_aw7.get('drive') or '').strip() or u"无"
                    _hit7 = int(_aw7.get('hit', 0) or 0)
                    _n7 = int(_aw7.get('n', 0) or 0)
                    _cnt7 = (u"伤害 %d 次" % _hit7) if _hit7 > 0 else (u"空打 %d 次" % _n7)
                    _dw7 = str(_aw7.get('dir') or '').strip()
                    _rel7 = _dir_rel(_dw7, str(_aw7.get('align') or ''))
                    _seg = [
                        _obj7,
                        _cnt7,
                        (u"向" + _dw7) if _dw7 else u"向无",
                        (u"人怪方向" + _rel7) if _rel7 else u"人怪方向比不了",
                        u"相似度" + (str(_aw7.get('sim') or '').strip() or u"无"),
                    ]
                    lab_atk.setText(u"攻击结算  " + u"  ".join(_seg))
                else:
                    # 没在攻击(未出手/已停手/后端未run) → 只留占位(「不攻击就不用显示」).
                    lab_atk.setText(u"攻击结算 -")
        except Exception:
            pass
    t = QTimer(page)
    t.setInterval(100)
    t.timeout.connect(_tick)
    t.start()
    page.setLayout(root)
    return page
