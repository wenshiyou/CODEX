# -*- coding: utf-8 -*-
"""聊天页（照设计稿 page-chat 还原，PAGE_ORDER=40）

聊天频道（角色附近/私聊/组队 + 关键词 + AI）→ 聊天记录 → 聊天颜色录制 → AI 管理

★2026-10-27 对接（不改 dt_main.py 一行）：
  - 关键词/勾选/频道名 全部永久落盘 data/chat_ui_channels.json（不再是内存）
  - "选择要添加的频道"下拉 + "+ 添加"按钮 → 动态加频道卡片，删除按钮删自定义频道
  - "录颜色"按钮 → 直接调 rec._chat_start_pick_color(后台槽, 0)，样图框实时刷已录 RGB
  - 命中次数：1s 定时器扫 rec._chat_all_messages 实时统计
"""
import os
import json
import time
import threading
from PyQt6.QtWidgets import (QWidget, QLabel, QFrame, QSizePolicy,
                             QDialog, QTextEdit, QPushButton, QApplication,
                             QVBoxLayout, QHBoxLayout, QScrollArea)
from PyQt6.QtCore import Qt, QTimer, QObject
from ui_common import card, inp, combo, combo_menu, button, label, check, hint_text, H, V, G

PAGE_NAME = "聊天"
PAGE_ORDER = 40

# ===== AI 引导/过滤三段文字（用户2026-10-27定：不读 _docs 模板、不套模板；
# 面板三个入口点开多行框，手动输入/粘贴，保存到根目录【一个文件】AI角色定义.md。
# 后端 _get_ai_system_prompt()（dt_main.py:18790）整文件读成 system prompt，
# 用下面三个固定 ## 小节分段回填；dt_main.py 一行不改。=====
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AI_MD_PATH = os.path.join(_ROOT, "AI角色定义.md")
# (按钮名, 分段键, md小节标题, 占位提示)
AI_SECTIONS = [
    ("AI角色背景", "bg", "## 角色背景", "手动输入或粘贴：你是谁、在什么场景下和玩家聊天（可多行）"),
    ("回复风格", "style", "## 回复风格", "手动输入或粘贴：活泼/简洁/礼貌/搞笑等，可多行举例"),
    ("禁止回复", "forbid", "## 禁止回复", "手动输入或粘贴：哪些话题/内容绝对不许回复，一行一条"),
]
AI_KEYS = [s[1] for s in AI_SECTIONS]
AI_TITLE_OF = {s[1]: s[2] for s in AI_SECTIONS}

# ===== UI 层频道/关键词持久化文件（独立于后端 chat_color_config.json）=====
# ★[2026-10-28 修"加的分类重启就不见了"] 打包态不再写包内 _internal/data(换包会被覆盖/回流冲掉),
#   改写【包外】DeskTools_userdata(与后端聊天配置同一目录,换包天然不丢)。
if getattr(__import__('sys'), 'frozen', False):
    _exe_dir = os.path.dirname(__import__('sys').executable)          # ...\DeskTools\DeskTools
    _pkg_dir = os.path.dirname(_exe_dir)                              # ...\DeskTools
    _UI_CFG_PATH = os.path.join(_pkg_dir, "DeskTools_userdata", "chat_ui_channels.json")
    try:
        os.makedirs(os.path.dirname(_UI_CFG_PATH), exist_ok=True)
        # 首次切换:把包内旧档迁过来(有则迁,没有就算了)
        _old = os.path.join(_exe_dir, "_internal", "data", "chat_ui_channels.json")
        if not os.path.exists(_UI_CFG_PATH) and os.path.exists(_old):
            import shutil as _sh
            _sh.copy2(_old, _UI_CFG_PATH)
    except Exception:
        pass
else:
    _UI_CFG_PATH = os.path.join(_ROOT, "data", "chat_ui_channels.json")

# UI 录色行名字 → 后端 _chat_colors 槽位（dt_main.py:3045 固定5 key）
# UI: 普通/私聊/频道/家族/组队  后台: 普通/私聊/同频/系统/泡泡
PICK_MAP = {
    "普通": "普通",
    "私聊": "私聊",
    "频道": "同频",
    "家族": "系统",
    "组队": "泡泡",
}
# 下拉里可选来"添加"的频道名（与录色行同名，添加后复用同一录色槽）
ADDABLE_NAMES = ["普通", "私聊", "频道", "家族", "组队"]

# 内置两个默认频道（首次启动 json 不存在时用）
_DEFAULT_CHANNELS = [
    {"name": "角色附近聊天", "notes": "", "show_range": True,
     "enabled": True, "alarm": True, "kw_alarm": True, "ai": False,
     "custom": False, "keywords": ["", "", ""], "range_x": "40", "range_y": "40"},
    {"name": "私聊", "notes": "聊天窗口出现绿字~私聊", "show_range": False,
     "enabled": True, "alarm": True, "kw_alarm": True, "ai": False,
     "custom": False, "keywords": ["", "", ""], "range_x": "", "range_y": ""},
]


def _ui_cfg_load():
    try:
        with open(_UI_CFG_PATH, "r", encoding="utf-8-sig") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("channels"), list):
            return d
    except Exception:
        pass
    return {"channels": [dict(c) for c in _DEFAULT_CHANNELS]}


def _ui_cfg_save(data):
    try:
        os.makedirs(os.path.dirname(_UI_CFG_PATH), exist_ok=True)
        with open(_UI_CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _ai_read_all():
    """读根目录 AI角色定义.md 的三个固定小节，返回 {key: 正文}；文件不存在/读不到全空。"""
    out = {k: "" for k in AI_KEYS}
    try:
        with open(AI_MD_PATH, "r", encoding="utf-8") as f:
            lines = f.read().split("\n")
    except Exception:
        return out
    cur, buf = None, {}
    for ln in lines:
        if ln.startswith("## "):
            cur = next((k for k in AI_KEYS if ln.strip() == AI_TITLE_OF[k]), None)
            if cur is not None:
                buf[cur] = []
            continue
        if cur is not None:
            buf.setdefault(cur, []).append(ln)
    for k in AI_KEYS:
        b = buf.get(k, [])
        while b and not b[0].strip():
            b.pop(0)
        while b and not b[-1].strip():
            b.pop()
        out[k] = "\n".join(b)
    return out


def _ai_save_part(key, text):
    """更新其中一段后，把三段重写为根目录 AI角色定义.md（一个文件，用户输入为准，
    不套模板）；另外两段的现有内容保留。"""
    data = _ai_read_all()
    data[key] = text.strip()
    parts = []
    for k in AI_KEYS:
        parts.append(AI_TITLE_OF[k])
        if data.get(k, "").strip():
            parts.append(data[k].strip())
        parts.append("")
    with open(AI_MD_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(parts).rstrip("\n") + "\n")


class _AiHistoryDialog(QDialog):
    """点关键词行"AI回复记录"弹出：只显示命中【当前关键词】的对话对。
    后端 rec._chat_history 结构：[('other', 玩家说的), ('me', AI回的), ...]（dt_main.py:19761/19898）。
    这里按时间顺序配对：玩家说的话里包含 kw → 把它和它后面紧跟的 AI 回复一起列出。"""

    def __init__(self, rec, kw, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI回复记录（关键词：%s）" % (kw or "(空)"))
        self.setMinimumSize(560, 420)
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)
        te = QTextEdit()
        te.setReadOnly(True)
        te.setStyleSheet("font-size:13px;")
        hist = getattr(rec, "_chat_history", []) or []
        pairs = []
        if kw:
            # 配对扫描：other 命中 kw → 找后面紧跟的 me 作为回复
            i = 0
            while i < len(hist):
                who, txt = hist[i]
                if who == "other" and kw in str(txt):
                    reply = ""
                    if i + 1 < len(hist) and hist[i + 1][0] == "me":
                        reply = hist[i + 1][1]
                    pairs.append((txt, reply))
                i += 1
        if not pairs:
            te.setPlainText("（暂无命中关键词「%s」的对话记录）" % kw)
        else:
            lines = []
            for q, a in pairs[-30:]:
                lines.append("【玩家】%s" % q)
                if a:
                    lines.append("【我(AI)】%s" % a)
                else:
                    lines.append("【我(AI)】（未回复）")
                lines.append("")
            te.setPlainText("\n".join(lines).rstrip())
        v.addWidget(te, 1)
        close_b = QPushButton("关闭")
        close_b.setMinimumWidth(88)
        close_b.clicked.connect(self.accept)
        r = QHBoxLayout()
        r.addStretch(1)
        r.addWidget(close_b)
        v.addLayout(r)


class _AiPromptDialog(QDialog):
    """点 AI 三按钮弹出的多行文本表单：手动输入/粘贴，保存到根目录 AI角色定义.md。"""

    def __init__(self, btn_name, cfg_key, placeholder, parent=None):
        super().__init__(parent)
        self.setWindowTitle(btn_name)
        self.setMinimumSize(520, 380)
        self._key = cfg_key
        v = V(spacing=8, margins=(14, 14, 14, 14))
        tip = QLabel("【%s】可手动输入或粘贴多段文字，保存后写入根目录 AI角色定义.md，给 AI 大模型作引导/过滤：" % btn_name)
        tip.setWordWrap(True)
        tip.setStyleSheet("font-size:12.5px;color:#555;")
        v.addWidget(tip)
        self.te = QTextEdit()
        self.te.setPlaceholderText(placeholder)
        self.te.setStyleSheet("font-size:13px; padding:6px;")
        # 已存则回填，没存就空白，由用户自己输入/粘贴
        self.te.setPlainText(_ai_read_all().get(cfg_key, "") or "")
        v.addWidget(self.te, 1)
        row = H(spacing=8)
        row.addStretch(1)
        save_b = QPushButton("保存")
        save_b.setObjectName("primary")
        save_b.setMinimumWidth(88)
        save_b.clicked.connect(self._do_save)
        cancel_b = QPushButton("取消")
        cancel_b.setMinimumWidth(88)
        cancel_b.clicked.connect(self.reject)
        row.addWidget(save_b)
        row.addWidget(cancel_b)
        v.addLayout(row)
        self.setLayout(v)

    def _do_save(self):
        try:
            _ai_save_part(self._key, self.te.toPlainText())
        except Exception:
            pass
        self.accept()


class _AiManageDialog(QDialog):
    """AI 管理弹窗：URL/Key/模型名 + 角色背景/回复风格/禁止回复 + 回复语种勾选。
    [2026-10-28 20:35 用户定稿] 全部整理进弹窗,主卡只留按钮;Key 永不导出。"""
    def __init__(self, rec, parent=None):
        super().__init__(parent)
        from PyQt6.QtWidgets import QLineEdit, QTabWidget
        self._rec = rec
        self.setWindowTitle("AI 管理")
        self.setMinimumSize(520, 480)
        v = V(spacing=8, margins=(14, 14, 14, 14))
        self._fe = {}
        for nm, attr, ph in (("URL", "_chat_ai_url", "https://api.example.com/v1"),
                             ("Key", "_chat_ai_key", "API Key"),
                             ("模型名", "_chat_ai_prompt", "deepseek-v4-flash")):
            row = H(spacing=8)
            lb = QLabel(nm); lb.setFixedWidth(64)
            row.addWidget(lb)
            ed = QLineEdit()
            ed.setPlaceholderText(ph)
            ed.setText(str(getattr(rec, attr, "") or ""))
            ed.setStyleSheet("font-size:12.5px;")
            row.addWidget(ed, 1)
            v.addLayout(row)
            self._fe[attr] = ed
        self._tabs = QTabWidget()
        self._tes = {}
        _all = _ai_read_all()
        for _nm, _k, _md, _ph in AI_SECTIONS:   # ★AI_SECTIONS=(中文名,键,md标题,占位)——原来解反了Tab显示bg/style/forbid
            te = QTextEdit()
            te.setPlaceholderText(_ph)
            te.setPlainText(_all.get(_k, "") or "")
            self._tabs.addTab(te, _nm)
            self._tes[_k] = te
        v.addWidget(self._tabs, 1)
        _tip = QLabel("*手动输入/粘贴多段文字并保存，存档在根目录 AI角色定义.md（AI 启动时读取）")
        _tip.setWordWrap(True)
        _tip.setStyleSheet("font-size:11px;color:#888;background:transparent;")
        v.addWidget(_tip)
        row = H(spacing=8)
        row.addStretch(1)
        ok = QPushButton("保存"); ok.setObjectName("primary"); ok.setMinimumWidth(88)
        ca = QPushButton("取消"); ca.setMinimumWidth(72)
        row.addWidget(ok); row.addWidget(ca)
        v.addLayout(row)
        self.setLayout(v)
        ok.clicked.connect(self._do_save)
        ca.clicked.connect(self.reject)

    def _do_save(self):
        try:
            rec = self._rec
            for attr, ed in self._fe.items():
                _v = ed.text().strip()
                if attr == "_chat_ai_url" and not _v:
                    _v = "https://api.deepseek.com"
                setattr(rec, attr, _v)
            for _k, te in self._tes.items():
                _ai_save_part(_k, te.toPlainText())
            rec._save_chat_colors()
        except Exception:
            pass
        self.accept()


def _chk(text, color=None, checked=False):
    c = check(text, checked)
    if color:
        c.setStyleSheet("color:%s;" % color)
    return c


def build(rec, ctx):
    page = QWidget()
    root = V(spacing=5, margins=(20, 0, 20, 5))

    # ===== 载入 UI 层频道配置（关键词/勾选/自定义频道 全部永久落盘）=====
    ui_cfg = _ui_cfg_load()

    # 活动频道卡片引用池：每个元素 = dict(frame, name_e, kw_edits[3], cnt_lbs[3],
    #                                    chks[4], range_x_e, range_y_e, data)
    chan_widgets = []
    # ★[2026-10-28 23:23] 录色标志提前定义(原在文件后段,取色函数先用到 → NameError 被吞=录不了)
    pick_restore = {"pending": False}
    # ★[2026-10-28 17:48]「角色附近聊天」卡片的3个色块(显示在卡片下方,_tick统一刷新)
    chan_nearby_sws = []
    # ★[2026-10-28 23:03 用户定稿] 下面一排=【文字背景色】3个色块,与上面文字色一一对应
    chan_nearby_bg_sws = []

    # ★★[2026-11-15 Stage4 用户定稿] 玩家光点录制(5格)+ 平台/玩家数显示; 复用后端 _chat_start_pick_player_dot, 不改成圆形
    player_dot_sws = []      # 5个 QPushButton 录色框(点一下录第i格)
    player_dot_lbl = []      # 用单元素list装右侧"平台/玩家数" QLabel 引用(供 _tick 刷新)
    # ★[2026-11-17 用户定稿] 角色光点录制(自己·2格), 与玩家光点并排
    role_dot_sws = []        # 2个 QPushButton 录色框(点一下录第i格)

    def _record_player_dot(slot):
        """点玩家光点框=录第 slot 格(与频道取色同款三步走, 后端 _chat_start_pick_player_dot 不变)[2026-11-15 Stage4]"""
        try:
            from PyQt6.QtWidgets import QApplication
            _w = QApplication.activeWindow()
            if _w is not None:
                _w.showMinimized()
            pick_restore["pending"] = True
            pick_restore["t0"] = time.time()
            rec._chat_start_pick_player_dot(slot)
        except Exception as _e:
            try:
                pick_restore["pending"] = False
                rec._add_log("玩家光点取色失败: %r" % (_e,))
            except Exception:
                pass

    def _clear_player_dot(slot):
        """右键玩家光点框=清除第 slot 格(后端 _chat_clear_player_dot 不变)[2026-11-15 Stage4]"""
        try:
            rec._chat_clear_player_dot(slot)
        except Exception:
            pass

    def _record_role_dot(slot):
        """点角色光点框=录第 slot 格(自己·与玩家光点同款三步走)[2026-11-17]"""
        try:
            from PyQt6.QtWidgets import QApplication
            _w = QApplication.activeWindow()
            if _w is not None:
                _w.showMinimized()
            pick_restore["pending"] = True
            pick_restore["t0"] = time.time()
            rec._chat_start_pick_role_dot(slot)
        except Exception as _e:
            try:
                pick_restore["pending"] = False
                rec._add_log("角色光点取色失败: %r" % (_e,))
            except Exception:
                pass

    def _clear_role_dot(slot):
        """右键角色光点框=清除第 slot 格(后端 _chat_clear_role_dot)[2026-11-17]"""
        try:
            rec._chat_clear_role_dot(slot)
        except Exception:
            pass


    def _record_slot(slot, kind="fg"):
        """点色块=录这一格(与"录颜色"按钮同一套取色流程)[2026-10-28 23:09 用户定稿]"""
        try:
            from PyQt6.QtWidgets import QApplication
            _w = QApplication.activeWindow()
            if _w is not None:
                _w.showMinimized()
            pick_restore["pending"] = True
            pick_restore["t0"] = time.time()
            rec._chat_start_pick_color("角色附近聊天", slot, kind)
        except Exception as _e:
            try:
                pick_restore["pending"] = False
                rec._add_log("开始取色失败: %r" % (_e,))
            except Exception:
                pass

    def _clear_nearby_color_slot(slot, kind="fg"):
        """双击色块=清除该格颜色。kind: fg=文字色 / bg=文字背景色[2026-10-28 23:03]"""
        _bk = "角色附近聊天"
        try:
            if kind == "bg":
                _bgd = getattr(rec, "_chat_bg_colors", None)
                if hasattr(_bgd, "get"):
                    _bs = list(_bgd.get(_bk) or [])
                    if 0 <= slot < len(_bs):
                        _bs.pop(slot)
                        _bgd[_bk] = _bs
                        rec._save_chat_colors()
                        try:
                            rec._add_log("聊天颜色:附近聊天背景色第%d个已清除" % (slot + 1))
                        except Exception:
                            pass
                return
            _cc = getattr(rec, "_chat_colors", None)
            if hasattr(_cc, "keys") and _bk in _cc:
                _cs = _cc[_bk]
                if 0 <= slot < len(_cs):
                    _cs.pop(slot)
                    rec._save_chat_colors()
                    try:
                        rec._add_log("聊天颜色:附近聊天第%d个颜色已清除" % (slot + 1))
                    except Exception:
                        pass
        except Exception:
            pass
    # 录色样图框引用池：{ui_name: QFrame}
    swatch_refs = {}
    _nearby_syncs = []      # ★[00:57] 附近聊天块的回填函数(后端挂上后把已存值填回UI),_tick 每秒调

    def _persist():
        """把当前所有频道卡片状态写回 json。"""
        out = []
        for cw in chan_widgets:
            d = dict(cw["data"])
            d["keywords"] = [e.text().strip() for e in cw["kw_edits"]]
            d["enabled"] = cw["chks"][0].isChecked()
            d["alarm"] = cw["chks"][1].isChecked()
            d["kw_alarm"] = cw["chks"][2].isChecked()
            d["ai"] = cw["chks"][3].isChecked()
            if cw.get("name_e") is not None:
                d["name"] = cw["name_e"].text().strip() or d["name"]
            if cw.get("range_x_e") is not None:
                d["range_x"] = cw["range_x_e"].text().strip()
                d["range_y"] = cw["range_y_e"].text().strip()
            out.append(d)
        _ui_cfg_save({"channels": out})
        # ★[2026-10-28 18:46 用户定稿] 关键词/报警/AI=只在当前频道生效:配置推送后端(按频道标签触发)
        try:
            rec._chat_kw_cfg = {
                d2.get("name"): {
                    "keywords": [k.strip() for k in d2.get("keywords", []) if k and k.strip()],
                    "alarm": bool(d2.get("alarm")),
                    "kw_alarm": bool(d2.get("kw_alarm")),
                    "ai": bool(d2.get("ai")),
                }
                for d2 in out if d2.get("name")
            }
        except Exception:
            pass

    # ================= 聊天频道 =================
    c, cv = card("聊天频道", hint="每个频道独立关键词+报警+AI回复", icon_name="chat")
    chan = QFrame()
    chan.setObjectName("featlist")
    chv = V(spacing=0, margins=(8, 6, 8, 6))

    def _build_channel_widget(d):
        """根据一条配置 d 造一个频道卡片 QFrame，并挂回写信号。"""
        f = QFrame()
        f.setStyleSheet("border-bottom:1px solid #e8e8e8;")
        v = V(spacing=4, margins=(0, 6, 0, 8))
        top = H(spacing=10)
        name_e = None
        if d.get("custom"):
            # 自定义频道：名字可改（输入框）
            name_e = inp(d.get("name", ""), width=100, height=27)
            name_e.setStyleSheet("QLineEdit{min-height:25px;max-height:25px;}")
            top.addWidget(name_e)
        else:
            top.addWidget(label(d.get("name", ""), "label"))
            if d.get("notes"):
                top.addWidget(label(d["notes"], "hintTxt"))
        chk_on = _chk("开启", checked=bool(d.get("enabled", True)))
        chk_alarm = _chk("报警", "#e81123", checked=bool(d.get("alarm", True)))
        chk_kw = _chk("关键词报警", "#FF9800", checked=bool(d.get("kw_alarm", False)))
        chk_ai = _chk("AI回复", checked=bool(d.get("ai", False)))
        top.addWidget(chk_on)
        top.addWidget(chk_alarm)
        top.addWidget(chk_kw)
        top.addWidget(chk_ai)
        range_x_e = range_y_e = None
        if d.get("show_range"):
            rw = H(spacing=4)
            rw.addWidget(label("范围X", "hintTxt"))
            range_x_e = inp(d.get("range_x", "40"), width=48, num=True, height=16)
            range_x_e.setStyleSheet("QLineEdit{min-height:16px;max-height:16px;padding:0 3px;}")
            rw.addWidget(range_x_e)
            rw.addWidget(label("Y", "hintTxt"))
            range_y_e = inp(d.get("range_y", "40"), width=48, num=True, height=16)
            range_y_e.setStyleSheet("QLineEdit{min-height:16px;max-height:16px;padding:0 3px;}")
            rw.addWidget(range_y_e)
            top.addLayout(rw)
        top.addStretch(1)
        del_btn = None
        # ★[2026-10-28 17:48 用户定稿]「角色附近聊天」=固定频道:
        #   删除按钮保留但功能=只取消附近聊天(清颜色,卡片留住);原位置加「录颜色」(可录3个,自动填空位)。
        #   其它频道删除=整套删(见_remove_channel),照旧。
        _is_nearby = (d.get("name") == "角色附近聊天")
        _pk = None
        _nearby_add = []   # ★[23:09] 附近聊天专用块(人名设置/颜色设置),第一行后依次插入

        class _NSwatch(QPushButton):
            """★[2026-10-28 23:38 用户『还是录不了色』] QLabel 收不到点击(日志零记录)→
            换成 QPushButton:左键 clicked=录这一格,右键=清除这一格(按钮点击最可靠)。"""
            def __init__(self, slot, kind="fg"):
                super().__init__("✕")
                self._slot = slot
                self._kind = kind
                self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                self.customContextMenuRequested.connect(
                    lambda _p: _clear_nearby_color_slot(self._slot, self._kind))
                self.clicked.connect(lambda: _record_slot(self._slot, self._kind))

        if _is_nearby:
            # ★[2026-10-28 23:09 用户定稿] 附近聊天专用布局(别的频道一行不动):
            #   ①左上角=人名设置+输入框  ②颜色设置=三套(每套上"文字"框、下"背景"框)
            #   ③录色=直接点色块(单击进取色,与原来"录颜色"同一功能),右键点色块=清除该格。
            # ★[2026-10-28 23:34 用户] 加长1/2、高减到3/4
            # ★[2026-10-28 23:47 用户「缩短到3/4,不是减少3/4」] 高度=原显示高度(约45)的3/4≈34
            _nm_e = inp(str(getattr(rec, "_chat_my_name", "") or ""), width=140, height=24)   # ★[23:50 按用户黄框量:140x24]
            try:
                _nm_e.setPlaceholderText("角色名过滤")   # ★[23:37 用户]
                _nm_e.setToolTip("填自己的角色名：以「角色名:」开头的消息=自己发的，自动过滤掉")
                _nm_e.setStyleSheet("QLineEdit{font-size:11.5px;padding:0 4px;"
                                    "min-height:24px;max-height:24px;}")
            except Exception:
                pass

            def _my_name_changed(_e=_nm_e):
                # ★[2026-10-29 00:57 修"角色名一重启就没了"] 页面构建时后端还没挂上,输入框读到空;
                #   editingFinished 在【没改过也会触发】(失焦即发) → 那时会把空值写回磁盘,
                #   把已存的人名冲掉。所以:只有用户真的改过(isModified)才写盘。
                try:
                    if hasattr(_e, "isModified") and not _e.isModified():
                        return
                except Exception:
                    pass
                try:
                    _new = str(_e.text() or "").strip()
                    if _new == str(getattr(rec, "_chat_my_name", "") or "").strip():
                        return
                    rec._chat_my_name = _new
                    rec._save_chat_colors()
                    try:
                        _e.setModified(False)
                    except Exception:
                        pass
                    try:
                        rec._add_log("聊天:自己角色名=%s" % (rec._chat_my_name or "(空→不过滤)"))
                    except Exception:
                        pass
                except Exception:
                    pass

            _nm_e.editingFinished.connect(_my_name_changed)
            _nm_e.returnPressed.connect(_my_name_changed)

            def _my_name_sync():
                """★[00:57] 后端挂上后把已存的人名回填到输入框(用户没动过才填,不抢输入)。
                解决:页面构建早于后端挂载 → 输入框一直空 → 看着像"没存"。"""
                try:
                    if _nm_e.hasFocus() or (hasattr(_nm_e, "isModified") and _nm_e.isModified()):
                        return
                    if (_nm_e.text() or "").strip():
                        return
                    _bn = str(getattr(rec, "_chat_my_name", "") or "").strip()
                    if _bn:
                        _nm_e.setText(_bn)
                        try:
                            _nm_e.setModified(False)
                        except Exception:
                            pass
                except Exception:
                    pass

            _nearby_syncs.append(_my_name_sync)
            # ★★[2026-11-15 Stage4 用户定稿] 玩家光点录制: 标题+5个点录框+右侧平台/玩家数; 放角色名/颜色设置上方
            _pd_row = H(spacing=6)
            _pd_row.addWidget(label("玩家光点录制", "hintTxt"))
            for _pi in range(5):
                _pb = QPushButton("✕")
                _pb.setFixedSize(26, 26)
                _pb.setStyleSheet("QPushButton{background:#ffffff;color:#b0b0b0;border:1px solid #b0b0b0;"
                                  "border-radius:3px;font-size:11px;padding:0;}")
                _pb.setToolTip("点=录第%d个玩家光点颜色；右键=清除" % (_pi + 1))
                _pb.clicked.connect(lambda _=False, _s=_pi: _record_player_dot(_s))
                _pb.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                _pb.customContextMenuRequested.connect(lambda _p, _s=_pi: _clear_player_dot(_s))
                _pd_row.addWidget(_pb, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                player_dot_sws.append(_pb)
            _pd_cnt = label("玩家: 共0", "hintTxt")
            player_dot_lbl.append(_pd_cnt)
            _pd_row.addSpacing(10)
            _pd_row.addWidget(_pd_cnt)
            # ★[2026-11-17] 角色光点录制(自己·2格), 放"玩家光点录制"右侧
            _pd_row.addSpacing(14)
            _pd_row.addWidget(label("角色光点录制", "hintTxt"))
            for _ri in range(2):
                _rb = QPushButton("✕")
                _rb.setFixedSize(26, 26)
                _rb.setStyleSheet("QPushButton{background:#ffffff;color:#b0b0b0;border:1px solid #b0b0b0;"
                                  "border-radius:3px;font-size:11px;padding:0;}")
                _rb.setToolTip("点=录第%d个角色光点颜色；右键=清除" % (_ri + 1))
                _rb.clicked.connect(lambda _=False, _s=_ri: _record_role_dot(_s))
                _rb.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                _rb.customContextMenuRequested.connect(lambda _p, _s=_ri: _clear_role_dot(_s))
                _pd_row.addWidget(_rb, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                role_dot_sws.append(_rb)
            _pd_row.addStretch(1)
            _nearby_add.append(("l", _pd_row))

            def _pd_sync():
                """_tick 每秒: 回填5格已录纯色 + 刷新'平台/玩家数'显示[Stage4]。后端字段没值时当没有玩家。"""
                try:
                    _cols = list(getattr(rec, "_chat_player_dot_colors", []) or [])
                    for _i, _b in enumerate(player_dot_sws):
                        if _i < len(_cols) and _cols[_i] and len(_cols[_i]) >= 3:
                            _b.setStyleSheet("QPushButton{background:rgb(%d,%d,%d);border:1px solid #707070;"
                                             "border-radius:3px;}" % (int(_cols[_i][0]), int(_cols[_i][1]),
                                                                       int(_cols[_i][2])))
                        else:
                            _b.setStyleSheet("QPushButton{background:#ffffff;color:#b0b0b0;border:1px solid #b0b0b0;"
                                             "border-radius:3px;font-size:11px;padding:0;}")
                except Exception:
                    pass
                try:
                    _lc = getattr(rec, "_other_player_layer_count", {}) or {}
                    _tot = len(getattr(rec, "_other_players", []) or [])
                    _txt = "玩家: 共%d" % _tot
                    for _lid, _c in sorted(_lc.items()):
                        _txt += " 台%s×%d" % (_lid, _c)
                    for _lb in player_dot_lbl:
                        _lb.setText(_txt)
                except Exception:
                    pass
            _nearby_syncs.append(_pd_sync)

            def _rd_sync():
                """_tick 每秒: 回填2格角色光点已录纯色[2026-11-17]。后端字段没值时显示✕。"""
                try:
                    _cols = list(getattr(rec, "_chat_role_dot_colors", []) or [])
                    for _i, _b in enumerate(role_dot_sws):
                        if _i < len(_cols) and _cols[_i] and len(_cols[_i]) >= 3:
                            _b.setStyleSheet("QPushButton{background:rgb(%d,%d,%d);border:1px solid #707070;"
                                             "border-radius:3px;}" % (int(_cols[_i][0]), int(_cols[_i][1]),
                                                                       int(_cols[_i][2])))
                        else:
                            _b.setStyleSheet("QPushButton{background:#ffffff;color:#b0b0b0;border:1px solid #b0b0b0;"
                                             "border-radius:3px;font-size:11px;padding:0;}")
                except Exception:
                    pass
            _nearby_syncs.append(_rd_sync)
            # ★[2026-10-28 23:12 用户截图] 人名设置放「颜色设置」文字右边同一行,输入框缩短
            _hdr_row = H(spacing=6)
            _hdr_row.addWidget(label("颜色设置（点色块=录这一格，右键=清除）", "hintTxt"))
            _hdr_row.addStretch(1)
            _nearby_add.append(("l", _hdr_row))
            _row_sets = H(spacing=10)
            for _si in range(3):
                _box = QFrame()
                _box.setFixedWidth(96)   # ★[23:47 用户] 三套等宽,六个格子才齐
                _box.setStyleSheet("QFrame{border:1px solid #d0d0d0;border-radius:5px;"
                                   "background:#fbfbfb;}")
                _bv = V(spacing=3, margins=(7, 5, 7, 5))
                for _kind, _lbl_txt, _pool in (("fg", "文字", chan_nearby_sws),
                                               ("bg", "背景", chan_nearby_bg_sws)):
                    _rr = H(spacing=5)
                    _lb = QLabel(_lbl_txt)
                    _lb.setFixedWidth(28)
                    _lb.setStyleSheet("font-size:10.5px;color:#666;background:transparent;")
                    _rr.addWidget(_lb)
                    _sw = _NSwatch(_si, _kind)
                    _sw.setFixedSize(30, 30)   # ★[23:23 用户] 加大1.5倍
                    _sw.setStyleSheet("QPushButton{background:#ffffff;color:#b0b0b0;"
                                      "border:1px solid #b0b0b0;border-radius:3px;font-size:11px;"
                                      "padding:0;}")
                    _sw.setToolTip("点=录这一格颜色；右键=清除")
                    _rr.addWidget(_sw, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                    _rr.addStretch(1)
                    _bv.addLayout(_rr)
                    _pool.append(_sw)
                _box.setLayout(_bv)
                _row_sets.addWidget(_box)
            # ★[2026-10-28 23:34 用户定稿] 去掉框外"角色名"标签;框右移到上方 300 输入框下方
            # ★[2026-10-28 23:37 用户] 框右边缘对齐上方「Y 300」输入框右边缘:
            #   用 stretch 推到右侧 + 右侧留 28px(与 300 框到卡片右边界同余量),随窗口自适应
            _row_sets.addStretch(1)
            # ★[2026-10-28 23:41 用户] 用竖排垫底把输入框压到该行底部,与三套色框下边严格平齐
            _nm_col = V(spacing=0)
            _nm_col.addStretch(1)
            _nm_col.addWidget(_nm_e)
            _row_sets.addLayout(_nm_col)
            _row_sets.addSpacing(88)   # ★[23:42 用户] 向左移60(右边距 28→88)
            _nearby_add.append(("l", _row_sets))
        else:
            del_btn = QPushButton("删除")
            del_btn.setObjectName("danger")
            del_btn.setFixedWidth(56)
            top.addWidget(del_btn)
        v.addLayout(top)
        # ★[2026-10-28 23:09] 附近聊天专用块:人名设置 → 颜色设置三套(第一行下方,左侧)
        for _k, _obj in _nearby_add:
            if _k == "w":
                v.addWidget(_obj)
            else:
                v.addLayout(_obj)
        if _nearby_add:
            v.addSpacing(10)   # ★[23:23 用户] 关键词设置离上面太挤,往下一点

        hdr = H(spacing=8)
        hdr.addWidget(label("关键词设置（命中次数）", "hintTxt"))
        # ★[2026-10-28 17:48 用户定稿] 右侧重复的「AI回复记录」字样去掉(每行本就有按钮);
        #   后面新添加的频道也不再出现这个重复的字。框内每行的AI回复记录按钮不动。
        hdr.addStretch(1)
        v.addLayout(hdr)

        kw_edits = []
        cnt_lbs = []
        kws = d.get("keywords", ["", "", ""])
        while len(kws) < 3:
            kws.append("")
        for i in range(3):
            rr = H(spacing=6)
            rr.addWidget(label("%d." % (i + 1), "hintTxt"))
            kw = inp(placeholder="关键词", width=135, height=27)
            kw.setStyleSheet("QLineEdit{min-height:25px;max-height:25px;}")
            kw.setText(str(kws[i] or ""))
            kw.editingFinished.connect(_persist)
            rr.addWidget(kw)
            cnt = label("×0次", "hintTxt")
            rr.addWidget(cnt)
            # AI回复记录：只显示命中当前关键词 kw 的对话对（other 含 kw → 配紧跟的 me）
            ai_log_btn = QPushButton("AI回复记录")
            ai_log_btn.setObjectName("sm")
            ai_log_btn.clicked.connect(
                lambda _=False, _ke=kw: _AiHistoryDialog(rec, _ke.text().strip(), page).exec())
            rr.addWidget(ai_log_btn)
            rr.addStretch(1)
            v.addLayout(rr)
            kw_edits.append(kw)
            cnt_lbs.append(cnt)
        f.setLayout(v)

        ref = dict(frame=f, data=d, name_e=name_e,
                   chks=[chk_on, chk_alarm, chk_kw, chk_ai],
                   kw_edits=kw_edits, cnt_lbs=cnt_lbs,
                   range_x_e=range_x_e, range_y_e=range_y_e,
                   del_btn=del_btn, pick_btn=_pk)
        # 勾选/名字改动 → 落盘
        for cw_chk in ref["chks"]:
            cw_chk.toggled.connect(lambda _=False: _persist())
        if name_e is not None:
            name_e.editingFinished.connect(_persist)
        if range_x_e is not None:
            range_x_e.editingFinished.connect(_persist)
            range_y_e.editingFinished.connect(_persist)
        return ref

    def _add_channel_widget(d):
        ref = _build_channel_widget(d)
        chan_widgets.append(ref)
        chv.addWidget(ref["frame"])
        if ref["del_btn"] is not None:
            if ref["data"].get("name") == "角色附近聊天":
                # ★[2026-10-28 17:48 用户定稿] 第一排的删除=只取消附近聊天(清3个颜色,卡片留住)
                ref["del_btn"].clicked.connect(lambda _=False: _clear_nearby_colors())
            else:
                ref["del_btn"].clicked.connect(lambda _=False, r=ref: _remove_channel(r))
        # 「录颜色」按钮:录附近聊天颜色,一次一个,自动填空位(最多3)
        if ref.get("pick_btn") is not None:
            ref["pick_btn"].clicked.connect(lambda _=False: _pick_nearby_color("fg"))
        return ref

    def _pick_nearby_color(kind="fg"):
        """录「附近聊天」颜色:一次一个,自动填该排第一个空位(最多3个)。
        kind: 'fg'=上排文字颜色 / 'bg'=下排文字背景颜色[2026-10-28 23:06]"""
        try:
            from PyQt6.QtWidgets import QApplication, QMessageBox
            _bk = "角色附近聊天"
            _cc = getattr(rec, "_chat_colors", None)
            if not hasattr(_cc, "keys"):
                return
            _cs = [c for c in (_cc.get(_bk) or []) if c]
            _bgd = getattr(rec, "_chat_bg_colors", None)
            _bs = [c for c in ((_bgd or {}).get(_bk) or []) if c] if hasattr(_bgd, "get") else []
            # ★[2026-10-28 23:03 用户定稿] 一次一个自动填空位:先把上排「文字」3个录满,
            #   再录下排「背景」3个(一一对应);两排都满才提示。
            if kind == "bg":
                if len(_bs) >= 3:
                    QMessageBox.information(page, "提示", "背景色已录满3个（双击色块可清除重录）")
                    return
                _kind, _slot = "bg", len(_bs)
            else:
                if len(_cs) >= 3:
                    QMessageBox.information(page, "提示", "文字色已录满3个（双击色块可清除重录）")
                    return
                _kind, _slot = "fg", len(_cs)
            _w = QApplication.activeWindow()
            if _w is not None:
                _w.showMinimized()
            pick_restore["pending"] = True
            pick_restore["t0"] = time.time()
            rec._chat_start_pick_color(_bk, _slot, _kind)
        except Exception:
            try:
                pick_restore["pending"] = False
            except Exception:
                pass

    def _clear_nearby_colors():
        """第一排「删除」=只取消附近聊天(清空它的颜色,卡片与其它内容留住)。"""
        try:
            _cc = getattr(rec, "_chat_colors", None)
            if hasattr(_cc, "keys") and "角色附近聊天" in _cc:
                _cc["角色附近聊天"] = []
                rec._save_chat_colors()
                try:
                    rec._add_log("聊天颜色:附近聊天已取消(颜色已清,可重新录)")
                except Exception:
                    pass
        except Exception:
            pass

    def _remove_channel(ref):
        """删除自定义频道卡片 + 从配置移除。
        ★[2026-10-28 16:42 用户定稿「整个频道名字和色块一起删除」] 原来只删了频道卡片
        (名字/关键词/设置),【颜色键还留在后端_chat_colors】→ 颜色行永远残留=『删不掉,
        旧的一套还在』。现在连颜色键一起删+落盘,颜色行随即消失(两份存储同步)。"""
        try:
            chv.removeWidget(ref["frame"])
            ref["frame"].deleteLater()
        except Exception:
            pass
        try:
            chan_widgets.remove(ref)
        except ValueError:
            pass
        # ★同步删除该频道的颜色键(新旧对接的关键一步)
        try:
            _bk = _cat_key(str(ref["data"].get("name", "")))
            _cc = getattr(rec, "_chat_colors", None)
            if hasattr(_cc, "pop") and _bk in _cc:
                _cc.pop(_bk, None)
                rec._save_chat_colors()
                _rebuild_color_rows(force=True)
                try:
                    rec._add_log("聊天颜色:频道「%s」已整体删除(名字+设置+颜色)" % _bk)
                except Exception:
                    pass
        except Exception as _de:
            try:
                rec._add_log("聊天颜色:删除频道颜色失败(卡片已删) %r" % (_de,))
            except Exception:
                pass
        _persist()

    # 启动：按 json 重建全部频道卡片
    for d in ui_cfg.get("channels", []):
        _add_channel_widget(d)

    chan.setLayout(chv)
    cv.addWidget(chan)

    # 下拉选频道 + "+ 添加"
    # ★[2026-10-28 18:20 用户定稿] 下拉选项=【同步颜色卡的分类】(录了什么才能加什么),
    #   不是写死的一套。菜单在 _rebuild_color_rows 里随分类变化重建。
    chosen = {"name": ADDABLE_NAMES[0]}
    add_combo_holder = {}

    def _on_pick_add(t):
        chosen["name"] = t

    r = H(spacing=6)
    add_combo = combo_menu("选择要添加的频道（从下面颜色录制分类里选）",
                           items=["选择要添加的频道（从下面颜色录制分类里选）"] + ADDABLE_NAMES,
                           on_select=_on_pick_add)
    add_combo_holder["btn"] = add_combo
    r.addWidget(add_combo, 1)

    def _do_add():
        nm = chosen.get("name", "")
        if nm in ("", "选择要添加的频道（从下面颜色录制分类里选）"):
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(page, "提示", "先在下拉里选要添加的频道")
            return
        # 同名已存在就不重复加
        for cw in chan_widgets:
            if cw["data"].get("name") == nm:
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.information(page, "提示", "频道「%s」已存在" % nm)
                return
        _add_channel_widget({
            "name": nm, "notes": "", "show_range": False,
            "enabled": True, "alarm": True, "kw_alarm": False, "ai": False,
            "custom": True, "keywords": ["", "", ""], "range_x": "", "range_y": "",
        })
        _persist()

    add = button("+ 添加", _do_add, ctx, style="accentTxt")
    add.setStyleSheet("color:#0078d4;border-style:dashed;")
    r.addWidget(add)
    cv.addLayout(r)
    root.addWidget(c)

    # ================= 聊天记录（[2026-10-27]对接后端 _chat_history:识别到的聊天+我的回复）=================
    c2, c2v = card("聊天记录", hint="游戏聊天识别到的文字（含AI回复）", icon_name="chat2")
    log = QFrame()
    log.setObjectName("logbox")
    log.setFixedHeight(220)   # [2026-10-27 用户定稿]聊天记录区高度翻倍(看得到更多识别文字)
    # ★[2026-10-28 用户需求「这个加个滚动条」] 记录区外套 QScrollArea：识别文字多了能上下滚，
    #   不再是"只显示16条,超出硬裁"。滚动条按需出现，手动上翻看旧消息不被打断（见 _sync_hist）。
    _hist_scroll = QScrollArea()
    _hist_scroll.setWidgetResizable(True)
    _hist_scroll.setFrameShape(QFrame.Shape.NoFrame)
    _hist_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    _hist_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    _hist_inner = QWidget()
    lv = V(spacing=1, margins=(8, 6, 8, 6))
    _hist_inner.setLayout(lv)
    _hist_scroll.setWidget(_hist_inner)
    _hist_outer = QVBoxLayout(log)
    _hist_outer.setContentsMargins(0, 0, 0, 0)
    _hist_outer.addWidget(_hist_scroll)
    c2v.addWidget(log)
    root.addWidget(c2)

    # ===== 【识别聊天】总开关 =====
    # [2026-10-28 用户报"聊天识别没工作"] 真根因：后端 chat_color_config.json 里
    #   chat_ocr_enabled=false（2026-10-25 封号止血时关的）→ _start_chat_ocr() 直接 return，
    #   OCR 线程从来没起来过（debug.log 里整片"总开关关闭→不启动识别线程"）。而新 UI 聊天页
    #   压根没有这个开关，用户没地方开。这里补上：
    #   - 勾选状态以后端内存态 _chat_ocr_enabled 为准（老面板/新UI同一份，回灌也一致）
    #   - 点击只置请求 _chat_ocr_toggle_req（OCR 线程要抢 self.sct 抓屏，绝不能在 Qt 线程启停）
    _CHAT_CFG = os.path.join(_ROOT, "data", "chat_color_config.json")

    def _ocr_state():
        """后端就绪就内存态；没就绪读配置文件；都拿不到按关。"""
        try:
            v = getattr(rec, "_chat_ocr_enabled", None)
            if isinstance(v, bool):
                return v
        except Exception:
            pass
        try:
            with open(_CHAT_CFG, "r", encoding="utf-8-sig") as f:
                return bool((json.load(f) or {}).get("chat_ocr_enabled", False))
        except Exception:
            return False

    _ocr_cb = check("识别聊天", _ocr_state())
    _ocr_cb.setToolTip("开启后每 0.5 秒截图识别游戏聊天框里的文字（只识别、不发字）。\n"
                       "游戏被挡住/最小化时识别不到，属于正常。")
    _ocr_cb.setStyleSheet("font-size:12px;")
    try:
        c2._title_row.insertWidget(max(0, c2._title_row.count() - 1), _ocr_cb)
    except Exception:
        c2v.insertWidget(0, _ocr_cb)

    _ocr_sync = [None]

    def _ocr_clicked(_checked):
        try:
            rec._chat_ocr_toggle_req = bool(_ocr_cb.isChecked())
            _ocr_sync[0] = bool(_ocr_cb.isChecked())     # 乐观显示，等后端回灌真实态
        except Exception:
            pass

    _ocr_cb.toggled.connect(_ocr_clicked)

    def _ocr_tick():
        """后端实际状态回刷（防止没启起来时勾选态骗人）。"""
        try:
            if _ocr_sync[0] is not None:
                v = getattr(rec, "_chat_ocr_enabled", None)
                if isinstance(v, bool) and v == _ocr_sync[0]:
                    _ocr_sync[0] = None
                else:
                    return
            real = _ocr_state()
            if _ocr_cb.isChecked() != real:
                _ocr_cb.blockSignals(True)
                _ocr_cb.setChecked(real)
                _ocr_cb.blockSignals(False)
        except Exception:
            pass

    _ocr_timer = QTimer(page)
    _ocr_timer.setInterval(1000)
    _ocr_timer.timeout.connect(_ocr_tick)
    _ocr_timer.start()

    # ★[2026-10-28 19:59 用户定稿] 「发送回复」勾选框整个去掉 —— 默认就是发送回复;
    #   唯一的开关是测试行的「测试」勾(默认不勾=发送;勾上=只显示不发送)。
    _hist_sig = [None]

    def _mk_line(tag, wc, msg, bg=None, hit=False):
        # ★[2026-10-28 20:18/20:51] 频道名下垫背景色=已录颜色(名字黑字);
        #   ★[命中]两字独立红色[20:51用户定稿:字用红色],不进背景色块。
        _h = '<b style="color:#c62828;">[命中]</b> ' if hit else ''
        if bg:
            _tag_html = _h + '<b style="color:#1f1f1f;background-color:%s;">&nbsp;%s&nbsp;</b>' % (bg, tag)
        else:
            _tag_html = _h + '<b style="color:%s">%s</b>' % (wc, tag)
        lb = QLabel('%s %s' % (_tag_html, msg))
        lb.setTextFormat(Qt.TextFormat.RichText)
        lb.setWordWrap(False)   # ★[2026-10-28 22:43 用户定稿] 一行一条,强制不换行
        lb.setStyleSheet("font-size:11.5px;background:transparent;")
        return lb

    _CH_COLOR = {"泡泡": "#9C27B0", "私聊": "#2E7D32", "系统": "#EF6C00",
                 "同频": "#1565C0", "普通": "#1f1f1f"}

    def _sync_hist():
        """[2026-10-27用户定稿]总聊天记录实时显示：读后端 _chat_all_messages
        (所有识别消息混排,带频道前缀如"私聊：xxx",后端自留50条)。命中【聊天频道】里
        任一关键词的行标红 [命中] —— 看得到总记录,也看得出哪些被筛选命中。零后端改动。"""
        try:
            _ms = getattr(rec, "_chat_all_messages", None)
            if not isinstance(_ms, list):
                return  # 后端未就绪（RecSlot 空壳）
            _kws = []
            try:
                for cw in chan_widgets:
                    for e in (cw.get("kw_edits") or []):
                        _v = (e.text() or "").strip()
                        if _v:
                            _kws.append(_v)
            except Exception:
                pass
            _show = [str(m) for m in _ms[-50:]]   # ★滚动条版:后端自留50条全显示(原来只取16条硬裁)
            _sig = (tuple(_show), tuple(_kws))
            if _sig == _hist_sig[0]:
                return
            _hist_sig[0] = _sig
            # 自动跟底:本来就在底部附近才滚到底,用户上翻看旧消息时不打断
            try:
                _sb = _hist_scroll.verticalScrollBar()
                _was_at_bottom = _sb.value() >= _sb.maximum() - 40
            except Exception:
                _was_at_bottom = True
            while lv.count():
                _it = lv.takeAt(0)
                _w = _it.widget() if _it is not None else None
                if _w is not None:
                    _w.deleteLater()
            if not _show:
                lv.addWidget(_mk_line("— 等待识别到聊天文字 —", "#8a8a8a", ""))
                lv.addStretch(1)
                return
            # ★[2026-10-28 21:22 用户定稿·纯文本] 每行=人名: 内容,无标签/无背景/无命中标记,
            #   频道用【文字颜色】区分(=该频道录的第一色);未分类/无录色=黑字。
            for _m in _show:
                _lab, _sep, _txt = _m.partition("：")
                # ★[2026-10-28 22:40 用户定稿] 只认【我们自己的频道前缀】(频道名:内容);
                #   不是已知频道名的冒号=游戏文字自带的冒号,绝不切——整行原样显示,人名不会被切掉。
                try:
                    _known = set((getattr(rec, "_chat_colors", {}) or {}).keys())
                except Exception:
                    _known = set()
                if not _sep or _lab not in _known:
                    _lab, _txt = "", _m
                _wc = "#1f1f1f"
                try:
                    _cc = getattr(rec, "_chat_colors", {}) or {}
                    _cs = _cc.get(_lab) or []
                    if _cs and _cs[0] and len(_cs[0]) >= 3:
                        _wc = "rgb(%d,%d,%d)" % (int(_cs[0][0]), int(_cs[0][1]), int(_cs[0][2]))
                    elif _lab in _CH_COLOR:
                        _wc = _CH_COLOR[_lab]
                except Exception:
                    pass
                lv.addWidget(_mk_line("", _wc, _txt))
            lv.addStretch(1)
            if _was_at_bottom:
                try:
                    _sb2 = _hist_scroll.verticalScrollBar()
                    _sb2.setValue(_sb2.maximum())
                except Exception:
                    pass
        except Exception:
            pass

    _hist_timer = QTimer(page)
    _hist_timer.setInterval(500)
    _hist_timer.timeout.connect(_sync_hist)
    _hist_timer.start()
    _sync_hist()

    # ================= 聊天颜色录制 =================
    c3, c3v = card("聊天颜色录制", hint="每类聊天录两个互补色，按颜色过滤", icon_name="chat2")

    # [2026-10-27 用户定]色块右键 → 弹菜单(删除这个颜色/删除整个频道)
    def _sw_menu(widget, nm, slot):
        """色块右键菜单:①删除这个颜色 ②删除整个频道(名字+色块)。
        ★[2026-10-28 16:57] 弃用installEventFilter方案(用户实测右键没反应,原因不明),
        改Qt标准 CustomContextMenu 策略 —— 右键必触发,不受事件过滤时序影响。"""
        try:
            from PyQt6.QtWidgets import QMenu
            _m = QMenu(widget)
            _m.addAction("删除这个颜色", lambda: _color_delete(nm, slot))
            _m.addAction("删除整个频道(名字+色块)", lambda: _delete_channel_full(nm))
            _m.exec(widget.mapToGlobal(widget.rect().center()))
        except Exception as _e:
            try:
                rec._add_log("聊天颜色:右键菜单异常 %r" % (_e,))
            except Exception:
                pass

    def _color_delete(nm, slot):
        """右键色块=删除该槽已录颜色：后端现成数据结构 _chat_colors[频道] 就地删 + 现成落盘,不另写存储。
        ★[2026-10-28修"右键删除色块还是不行"] 原来用 PICK_MAP[nm]——自定义频道(如"世界")不在
        PICK_MAP → KeyError 被 except 静默吞掉 → 右键永远没反应。改 get(nm,nm) 与 _cat_key 同口径。
        ★[2026-10-28 16:42] 每个分支都落日志(以前except全吞=查无此案),删成功立即重建颜色行。"""
        try:
            bk = PICK_MAP.get(nm, nm)
            cs = rec._chat_colors.get(bk) or []
            if slot >= len(cs):
                try:
                    rec._add_log("聊天颜色:「%s」第%d格本来就没录,不用删" % (nm, slot + 1))
                except Exception:
                    pass
                return
            del cs[slot]
            rec._save_chat_colors()
            _rebuild_color_rows(force=True)
            try:
                rec._add_log("聊天颜色:已删除「%s」第%d个颜色(已保存)" % (nm, slot + 1))
            except Exception:
                pass
        except Exception as _e:
            try:
                rec._add_log("聊天颜色:删除「%s」失败 %r" % (nm, _e))
            except Exception:
                pass

    def _delete_channel_full(nm):
        """[2026-10-28 16:48 用户定稿「整个名字也要能删除」] 删除整个频道:
        名字(频道卡片+分类列表) + 设置 + 颜色键,一次全清。有频道卡片走_remove_channel
        (它已含颜色键删除+落盘);没有卡片的纯颜色行直接删颜色键。"""
        try:
            from PyQt6.QtWidgets import QMessageBox
            _r = QMessageBox.question(
                page, "删除频道",
                "删除整个频道「%s」？\n名字、设置、已录颜色全部删除。" % nm,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if _r != QMessageBox.StandardButton.Yes:
                return
            _hit = None
            for cw in chan_widgets:
                if str(cw["data"].get("name", "")) == str(nm):
                    _hit = cw
                    break
            if _hit is not None:
                _remove_channel(_hit)      # 卡片+配置+颜色键(内含)
                return
            # 没有频道卡片的纯颜色行:只删颜色键
            _bk = _cat_key(str(nm))
            _cc = getattr(rec, "_chat_colors", None)
            if hasattr(_cc, "pop") and _bk in _cc:
                _cc.pop(_bk, None)
                rec._save_chat_colors()
            _rebuild_color_rows(force=True)
            try:
                rec._add_log("聊天颜色:频道「%s」已整体删除" % nm)
            except Exception:
                pass
        except Exception as _e:
            try:
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.information(page, "提示", "删除失败：%r" % (_e,))
            except Exception:
                pass

    def _color_swatch():
        """单个色框：20x20。[2026-10-27 用户定]没录时白底+居中灰✕；录了后由 _tick 刷成录到的纯色(✕清掉)。
        右键点色块=删除该槽颜色(见 _SwatchRightClick/_color_delete)。"""
        s = QLabel("✕")
        s.setFixedSize(30, 30)   # 加大1/2[2026-10-28 19:06]
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s.setStyleSheet("QLabel{background:#ffffff;color:#b0b0b0;border:1px solid #b0b0b0;"
                        "border-radius:3px;font-size:8px;}")
        return s


    # [2026-10-27 用户定稿]分类行排成【二竖列】省纵向空间；分类=内置PICK_MAP + 自定义(后端 _chat_colors 里的额外键)
    def _cat_key(nm):
        return PICK_MAP.get(nm, nm)

    col_grid = G(2, 40, 8)   # 两套之间空开;上下排间距加倍[2026-10-28 19:06]
    _built_cats = [None]

    def _mk_color_row(nm):
        # ★[2026-10-28 18:33 用户定稿排布] 名字 -25px- 录颜色(定宽2/3) -8px- 色块1 色块2
        rr = H(spacing=0)
        # ★[2026-10-28 19:06 用户定稿] 名字定宽64(3字名完整+按钮上下对齐;字不必对齐)
        lb = label(nm, "label")
        lb.setFixedWidth(64)
        rr.addWidget(lb)
        rr.addSpacing(20)   # 按钮 x=84 恒定 → 上下排按钮对齐

        def _pick_color_slot(_nm, _slot):
            """点色块=录这一格(与「录颜色」同一套取色流程)[2026-10-28 23:13 用户定稿]"""
            try:
                from PyQt6.QtWidgets import QApplication as _QA
                _bk = _cat_key(_nm)
                _w = _QA.activeWindow()
                if _w is not None:
                    _w.showMinimized()
                pick_restore["pending"] = True
                pick_restore["t0"] = time.time()
                rec._chat_start_pick_color(_bk, _slot)
            except Exception:
                try:
                    pick_restore["pending"] = False
                except Exception:
                    pass

        def _pick_color(_=False, _nm=nm):
            """录颜色：最小化主面板→调后端 _chat_start_pick_color(bk, 槽位)。
            ★[2026-10-28 16:05 用户实锤「第二个位置一直录不上」] 原来永远传0 —— 拆掉旧
            『自动flip到slot1』层后第2格永远填不上。改为【第一个空槽】:
            空两格→录第1格;第1格有→录第2格;两格全满→提示先右键删再录(不盲目盖第一格)。"""
            bk = _cat_key(_nm)
            try:
                _cs = [c for c in ((rec._chat_colors.get(bk) or [])) if c]
                if len(_cs) >= 2:
                    try:
                        rec._af_toast("「%s」两个色格已满：右键点要替换的色块删掉，再点「录颜色」" % _nm)
                    except Exception:
                        pass
                    return
                _slot = len(_cs)          # 0个=槽0, 1个=槽1
                _w = QApplication.activeWindow()
                if _w is not None:
                    _w.showMinimized()
            except Exception:
                _slot = 0
                try:
                    _w = QApplication.activeWindow()
                    if _w is not None:
                        _w.showMinimized()
                except Exception:
                    pass
            pick_restore["pending"] = True
            pick_restore["t0"] = time.time()
            try:
                rec._chat_start_pick_color(bk, _slot)
            except Exception:
                # 调失败立刻恢复，别把面板留在最小化
                pick_restore["pending"] = False

        _btn_pk = button("录颜色", _pick_color, ctx)
        _btn_pk.setFixedWidth(115)   # 原伸缩宽的2/3[2026-10-28 18:33]
        rr.addWidget(_btn_pk)
        rr.addSpacing(8)
        # 两个并排色框：slot0 + slot1；右键=弹菜单;★双击=清除该颜色(所有色块适用)[2026-10-28]
        class _CSwatch(QLabel):
            def __init__(self, nm, slot):
                super().__init__()
                self._nm = nm
                self._slot = slot
                self.setFixedSize(20, 20)
                self.setAlignment(Qt.AlignmentFlag.AlignCenter)

            def mouseDoubleClickEvent(self, ev):
                try:
                    _color_delete(self._nm, self._slot)
                except Exception:
                    pass

        sw0 = _CSwatch(nm, 0)
        sw1 = _CSwatch(nm, 1)
        sw0.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        sw0.customContextMenuRequested.connect(lambda _p, _w=sw0, _n=nm, _s=0: _sw_menu(_w, _n, _s))
        sw1.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        sw1.customContextMenuRequested.connect(lambda _p, _w=sw1, _n=nm, _s=1: _sw_menu(_w, _n, _s))
        swatch_refs[nm] = [sw0, sw1]
        rr.addWidget(sw0)
        rr.addSpacing(8)   # 色块之间拉开[2026-10-28 19:06]
        rr.addWidget(sw1)
        return rr

    def _cat_list():
        """[2026-10-28 18:12 用户定稿] 颜色卡分类行=【用户自己添加的分类】——
        「角色附近聊天」固定在聊天频道卡第一排(那里有它自己的录颜色+色块),
        不在颜色卡里重复出现。"""
        _cats = []
        try:
            _cc = getattr(rec, "_chat_colors", None)
            if hasattr(_cc, "keys"):
                for k in _cc.keys():
                    _ks = str(k)
                    if _ks == "角色附近聊天" or _ks in _cats:
                        continue
                    _cats.append(_ks)
        except Exception:
            pass
        return _cats

    def _rebuild_color_rows(force=False):
        _cats = _cat_list()
        if not force and tuple(_cats) == _built_cats[0]:
            return
        _built_cats[0] = tuple(_cats)
        while col_grid.count():
            _it = col_grid.takeAt(0)
            _lay = _it.layout()
            if _lay is not None:
                while _lay.count():
                    _i2 = _lay.takeAt(0)
                    _w = _i2.widget()
                    if _w is not None:
                        _w.deleteLater()
        swatch_refs.clear()
        for _i, _nm in enumerate(_cats):
            col_grid.addLayout(_mk_color_row(_nm), _i // 2, _i % 2)
        # ★[2026-10-28 18:20] 频道卡下拉同步:选项=当前颜色分类(要先录了频道,这里才能添加)
        try:
            from PyQt6.QtWidgets import QMenu as _QM
            _btn = add_combo_holder.get("btn")
            if _btn is not None:
                _m = _QM(_btn)
                if _cats:
                    for _n in _cats:
                        # ★选中后按钮文字=所选名(可见反馈)[2026-10-28 18:49]
                        _m.addAction(_n, lambda _t=_n: (_on_pick_add(_t), _btn.setText(_t)))
                else:
                    _m.addAction("（还没有分类，先在下面添加分类）", lambda: None)
                _btn.setMenu(_m)
        except Exception:
            pass

    _rebuild_color_rows(force=True)
    c3v.addLayout(col_grid)

    def _do_add_cat():
        """[2026-10-27]「添加分类」接通：往后端现成 _chat_colors 字典里加一个键并落盘,行随即重建。"""
        try:
            from PyQt6.QtWidgets import QMessageBox
            _nm = (cat_e.text() or "").strip()
            if not _nm:
                QMessageBox.information(page, "提示", "请先填自定义分类名")
                return
            if _nm in _cat_list():
                QMessageBox.information(page, "提示", "分类「%s」已存在" % _nm)
                return
            _cc = getattr(rec, "_chat_colors", None)
            if not hasattr(_cc, "keys"):
                QMessageBox.information(page, "提示", "后端未就绪，请稍后再试")
                return
            _cc[_nm] = []                 # 后端现成字典,就地加分类
            rec._save_chat_colors()       # 后端现成落盘
            cat_e.clear()
            _rebuild_color_rows(force=True)
        except Exception as e:
            try:
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.information(page, "提示", "添加失败：%r" % (e,))
            except Exception:
                pass

    cat_e = inp(placeholder="自定义分类名")
    r2 = H(spacing=8)
    r2.addWidget(cat_e, 1)
    r2.addWidget(button("添加分类", _do_add_cat, ctx, style="accentTxt"))
    c3v.addLayout(r2)
    root.addWidget(c3)

    # ================= AI 管理 =================
    c4, c4v = card("AI 管理", hint="点「AI 管理」配置 URL/Key/模型名、三段约束与回复语种", icon_name="feature")
    # ★[2026-10-27] 三框对接后端现成接口（对接优先，不另写存储）：
    #   读 = rec._chat_ai_url / _chat_ai_key(内存明文) / _chat_ai_prompt（dt_main.py:3096~3098）
    #   写 = editingFinished → setattr 回后端 + rec._save_chat_colors() 落盘
    #   （dt_main.py:20306~20308 原生支持三键，key 落盘自动 DPAPI 加密）。
    #   后端异步就绪后由 _tick 补回填；URL 为空时默认填 deepseek 官方地址并写回。
    # ★[2026-10-28 20:35 用户定稿] URL/Key/模型名+角色/风格/禁止+语种 全部收进「AI 管理」弹窗
    _ai_row = H(spacing=8)
    _ai_btn = QPushButton("AI 管理")
    _ai_btn.setMinimumHeight(36)
    _ai_btn.clicked.connect(lambda: _AiManageDialog(rec, page).exec())
    _ai_row.addWidget(_ai_btn, 1)
    # ★[2026-10-28 20:50 用户定稿] 语种勾选放主卡「AI 管理」按钮后面(不在弹窗里)
    _lbl = QLabel("语种:")
    _lbl.setStyleSheet("font-size:12px;color:#555;background:transparent;")
    _ai_row.addWidget(_lbl)
    from PyQt6.QtWidgets import QCheckBox as _QCB
    _langs = getattr(rec, "_chat_reply_langs", None) or {}
    for _k, _nm in (("zh", "简体"), ("en", "英文"), ("tw", "繁體")):
        _cb = _QCB(_nm)
        _cb.setChecked(bool(_langs.get(_k, True)))
        _cb.setStyleSheet("font-size:12px;")
        _ai_row.addWidget(_cb)
        def _lang_clicked(_c, _key=_k):
            try:
                _m = dict(getattr(rec, "_chat_reply_langs", {}) or {})
                _m[_key] = bool(_c)
                rec._chat_reply_langs = _m
                rec._save_chat_colors()
            except Exception:
                pass
        _cb.toggled.connect(_lang_clicked)
    c4v.addLayout(_ai_row)


    tlog = QFrame()
    tlog.setObjectName("logbox")
    tlog.setFixedHeight(220)   # ★[2026-10-28 20:39 用户定稿]拉高二倍
    tv = V(spacing=1, margins=(8, 6, 8, 6))
    # ★[2026-10-28 19:30 用户定稿]「AI 对话测试」标题字去掉(直接显示内容)
    # ★[2026-10-28 19:26 用户定稿] 待回复队列视图:命中关键词的提出来 + 没设关键词的整频道
    #   抄录 —— 进这里的【都是要AI回复的】。后端触发点写入,这里每秒刷新显示。
    _qlb = QLabel('')
    _qlb.setTextFormat(Qt.TextFormat.RichText)
    _qlb.setStyleSheet("font-size:11px;background:transparent;color:#1f1f1f;")
    _qlb.setWordWrap(True)
    _qlb.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    # ★[2026-10-28 20:12 用户实锤「AI聊天窗口没有滚动条」] 包进QScrollArea(固定高160):
    #   内容多了出滚动条;每次刷新自动滚到最底=默认看到最新。
    from PyQt6.QtWidgets import QScrollArea as _QSA
    _qsa = _QSA()
    _qsa.setWidgetResizable(True)
    _qsa.setWidget(_qlb)
    _qsa.setFixedHeight(208)   # ★随tlog(220框)等比:滚全区填满,输入框在下方不遮挡[20:39]
    _qsa.setStyleSheet("QScrollArea{border:1px solid #d0d0d0;background:#ffffff;}")
    tv.addWidget(_qsa)
    tv.addStretch(1)
    tlog.setLayout(tv)
    c4v.addWidget(tlog)

    # [2026-10-27 修"点发送没反应"]发送按钮原来 handler=None(纯摆设)。现对接后端现成
    #   _chat_ai_reply_checked(=生产同款:AI回复+黑名单去重),AI请求是阻塞IO(超时8s,可能重试×2)
    #   → 绝不进Qt线程,走daemon线程,回复经1s _tick上屏(槽里零阻塞零抛异常)。
    test_in = inp(placeholder="输入消息，回车发送测试")
    test_state = {"busy": False, "reply": None, "err": None}

    def _tlog_add(who, wc, msg):
        lb = QLabel('<b style="color:%s">%s</b> %s' % (wc, who, msg))
        lb.setTextFormat(Qt.TextFormat.RichText)
        lb.setWordWrap(True)
        lb.setStyleSheet("font-size:11.5px;background:transparent;")
        tv.insertWidget(tv.count() - 1, lb)   # stretch 前插入
        # ★[2026-10-28 20:19 用户定稿] 手动测试的我/AI行:3秒后自动消失,不一直占位
        def _fade_out(_w=lb):
            try:
                for _i in range(tv.count()):
                    if tv.itemAt(_i) is not None and tv.itemAt(_i).widget() is _w:
                        _it = tv.takeAt(_i)
                        _ww = _it.widget()
                        if _ww is not None:
                            _ww.deleteLater()
                        break
            except Exception:
                pass
        QTimer.singleShot(3000, _fade_out)
        while tv.count() - 1 > 9:             # 最多留9行(含标题),超了删最旧
            _it = tv.takeAt(1)
            _w = _it.widget() if _it is not None else None
            if _w is not None:
                _w.deleteLater()

    def _test_send():
        try:
            txt = (test_in.text() or "").strip()
            if not txt or test_state["busy"]:
                return
            test_in.clear()
            _tlog_add("我：", "#0078d4", txt)
            test_state["busy"] = True

            def _work():
                try:
                    _r = rec._chat_ai_reply_checked(txt, "测试")
                    if _r is None:
                        test_state["err"] = "（AI 未回复：请先在上方填好 URL 和 Key）"
                    else:
                        test_state["reply"] = _r
                except Exception as _e:
                    test_state["err"] = "（请求失败：%s）" % repr(_e)[:60]
                finally:
                    test_state["busy"] = False
            threading.Thread(target=_work, daemon=True, name="chat-test-ai").start()
        except Exception:
            pass
    test_in.returnPressed.connect(_test_send)
    r3 = H(spacing=6)
    r3.addWidget(test_in, 1)
    # ★[2026-10-28 19:55 用户定稿] 「测试」勾选加在输入框与发送之间(输入框让位不重叠):
    #   勾测试=AI回复只显示在这个框里不发送;不勾=按「发送回复」开关走游戏。
    # ★[2026-10-29 01:04 修「测试被自动勾回去→游戏里不打字」]
    #   两处坑:①页面构建早于后端挂载→getattr 取到默认True,框显示"已勾";
    #   ②构造时 setChecked(True) 会触发 toggled → 立刻把 True 写回磁盘,把用户的"不勾"冲掉。
    #   改:构造时先 blockSignals(不写盘),挂上后再由 _tick 把后端真值回填。
    _test_cb = check("测试", False)
    _test_cb.blockSignals(True)
    try:
        _test_cb.setChecked(bool(getattr(rec, "_chat_send_test", True)))
    except Exception:
        pass
    _test_cb.blockSignals(False)
    _test_cb.setToolTip("勾上=AI回复只显示在这个框里(不发送进游戏);\n不勾=按「发送回复」开关直接发送进游戏。")
    r3.addWidget(_test_cb)
    r3.addWidget(button("发送", _test_send, ctx, style="accentTxt", width=60))
    def _test_cb_clicked(_c):
        try:
            rec._chat_send_test = bool(_c)
            rec._save_chat_colors()
            try:
                rec._add_log("聊天:测试模式=%s(%s)" % ("开" if _c else "关",
                                                  "只显示不发送" if _c else "真发进游戏"))
            except Exception:
                pass
        except Exception:
            pass
    _test_cb.toggled.connect(_test_cb_clicked)

    def _test_sync():
        """后端挂上后把 send_test 真值回填到勾选框(只在你没动过它的时候)。"""
        try:
            _b = bool(getattr(rec, "_chat_send_test", True))
            if bool(_test_cb.isChecked()) != _b:
                _test_cb.blockSignals(True)
                _test_cb.setChecked(_b)
                _test_cb.blockSignals(False)
        except Exception:
            pass
    _nearby_syncs.append(_test_sync)
    c4v.addLayout(r3)
    root.addWidget(c4)

    root.addStretch(1)
    page.setLayout(root)

    # ===== 1s 定时器：① 刷录色样图（两格） ② 取色结束恢复面板 ③ 刷关键词命中次数 =====
    def _tick():
        # ⓪ 分类行同步:启动时后端未就绪→分类行缺失(如已录的「世界」不显示,添加别的才冒出来)
        #   每秒核对分类清单,变了就重建(顺带同步频道卡下拉)。
        #   ★[2026-10-28 18:45 用户实锤「世界录好了不显示,再录提示已存在,录别的名字后又出来了」]
        try:
            if tuple(_cat_list()) != _built_cats[0]:
                _rebuild_color_rows(force=True)
        except Exception:
            pass
        # ⓪② 附近聊天块回填(人名等):后端挂上后把已存的值填回输入框
        #    ★[2026-10-29 00:57 修「角色名一重启就没了」]
        # ★[01:02] 用闭包直接取(之前写成 globals().get() → 取的是模块级,
        #   _nearby_syncs 在页面函数里 → 永远取不到 → 回填一次都没跑)
        try:
            _syncs = _nearby_syncs
        except NameError:
            _syncs = []
        for _fn in _syncs:
            try:
                _fn()
            except Exception:
                pass
        # ⑤ 模拟对话:后台线程的AI回复到了就上屏(不留任何用户看不见的静默)
        try:
            _rp = test_state.pop("reply", None)
            _er = test_state.pop("err", None)
            if _rp is not None:
                _tlog_add("AI：", "#107c10", str(_rp))
            elif _er is not None:
                _tlog_add("AI：", "#107c10", _er)
        except Exception:
            pass
        # ① 录色样图：两个色框分别对应 slot0/slot1（未录=白底✕,已录=纯色块）
        try:
            colors = getattr(rec, "_chat_colors", {}) or {}
            for ui_nm, sws in swatch_refs.items():
                # ★[2026-10-28 16:05修] 原用 PICK_MAP.get(ui_nm) —— 自定义频道(世界/11)拿回None
                #   → 色块永远不显示已录颜色/删除后不变回✕(用户看=录不上删不掉)。改 _cat_key 同口径。
                try:
                    bk = _cat_key(ui_nm)
                except Exception:
                    bk = PICK_MAP.get(ui_nm)
                cs = (colors.get(bk) or []) if hasattr(colors, "get") else []
                for si, sw in enumerate(sws):
                    if si < len(cs) and cs[si] and len(cs[si]) >= 3:
                        r, g, b = int(cs[si][0]), int(cs[si][1]), int(cs[si][2])
                        sw.setStyleSheet(
                            "QLabel{background:rgb(%d,%d,%d);border:1px solid #b0b0b0;border-radius:3px;}"
                            % (r, g, b))
                        if sw.text():
                            sw.setText("")          # 已录色:✕清掉,纯色代替
                    else:
                        sw.setStyleSheet(
                            "QLabel{background:#ffffff;color:#b0b0b0;border:1px solid #b0b0b0;"
                            "border-radius:3px;font-size:8px;}")
                        if sw.text() != "✕":
                            sw.setText("✕")         # 未录:显示✕
        except Exception:
            pass
        # ② 频道卡「角色附近聊天」的3个色块刷新(★之前漏接=录了也永远显示✕)
        try:
            _ncolors = getattr(rec, "_chat_colors", {}) or {}
            _nbgd = getattr(rec, "_chat_bg_colors", {}) or {}
            for _pool, _src in ((chan_nearby_sws, _ncolors), (chan_nearby_bg_sws, _nbgd)):
                _ncs = (_src.get("角色附近聊天") or []) if hasattr(_src, "get") else []
                for _nsi, _nsw in enumerate(_pool):
                    if _nsi < len(_ncs) and _ncs[_nsi] and len(_ncs[_nsi]) >= 3:
                        _r, _g, _b = int(_ncs[_nsi][0]), int(_ncs[_nsi][1]), int(_ncs[_nsi][2])
                        _nsw.setStyleSheet(
                            "QPushButton{background:rgb(%d,%d,%d);border:1px solid #b0b0b0;"
                            "border-radius:3px;padding:0;margin:0;}" % (_r, _g, _b))
                        if _nsw.text():
                            _nsw.setText("")      # 已录:✕清掉
                    else:
                        _nsw.setStyleSheet(
                            "QPushButton{background:#ffffff;color:#b0b0b0;border:1px solid #b0b0b0;"
                            "border-radius:3px;font-size:11px;padding:0;margin:0;}")
                        if _nsw.text() != "✕":
                            _nsw.setText("✕")
        except Exception:
            pass
        # ③ 取色结束恢复主面板：_chat_pick_state 归 None = 取完/取消
        try:
            if pick_restore.get("pending"):
                st = getattr(rec, "_chat_pick_state", None)
                _picking = getattr(rec, "_chat_color_picking", None)
                _t0 = float(pick_restore.get("t0") or 0)
                # ★[2026-10-28 23:38 用户「录完色后脚本没有恢复」] 除了 state=None,
                #   取色对象已清(_chat_color_picking is None)也算结束;再兜 8 秒超时强制恢复。
                _done = (st is None) or (_picking is None) or (time.time() - _t0 > 8)
                if _done:
                    pick_restore["pending"] = False
                    try:
                        _w = QApplication.activeWindow()
                        if _w is not None:
                            _w.showNormal()
                            _w.raise_()
                            _w.activateWindow()
                    except Exception:
                        pass
                    try:
                        rec._restore_qt_panel()   # 后端 win32 兜底
                    except Exception:
                        pass
        except Exception:
            pass
        # ③ 关键词命中次数：扫最近聊天记录
        try:
            msgs = getattr(rec, "_chat_all_messages", []) or []
            msgs = [str(m) for m in msgs[-80:]]
            for cw in chan_widgets:
                # ★[2026-10-28 18:36 用户定稿] 命中次数=【当前频道】的消息,不是全体——
                #   只统计带本频道标签前缀(频道名：)的行。附近聊天卡的=头顶气泡(附近聊天：)。
                _chn = str(cw["data"].get("name", "")).strip()
                if _chn == "角色附近聊天":
                    _pref = "附近聊天："
                else:
                    _pref = "%s：" % _cat_key(_chn)
                blob = "\n".join(m for m in msgs if m.startswith(_pref))
                for i, kw_e in enumerate(cw["kw_edits"]):
                    kw = kw_e.text().strip()
                    if kw:
                        # ★[2026-10-28 19:32] 匹配不检测空格;★[21:30 用户定稿] 次数按人名(按条消息):
                        #   一条消息含关键词=计1次(同一句里出现多次不重复计),不是全文出现次数。
                        _kw_ns = kw.replace(' ', '').replace('　', '')
                        n = sum(1 for _ln in blob.split('\n')
                                if _kw_ns in _ln.replace(' ', '').replace('　', ''))
                    else:
                        n = 0
                    lb = cw["cnt_lbs"][i]
                    txt = ("×%d次" % n) if n else "×0次"
                    if lb.text() != txt:
                        lb.setText(txt)
                        lb.setStyleSheet("color:#107c10;" if n > 0 else "color:#9a9a9a;")
        except Exception:
            pass
        # ⑥ 待回复队列视图:进这里的=一定会被AI回复的[2026-10-28 19:26 用户定稿]
        try:
            _vq = getattr(rec, "_chat_ai_queue_view", None) or []
            # ★[2026-10-29 00:28 用户定稿] 不做"5秒自动消失":气泡行照旧一直显示(5秒那条撤回)。
            _html = '<br>'.join(
                # ★[00:26 用户「把AI的回话改成前面的绿色」] AI：行改绿色(#107c10,
                #   与面板前面 AI 提示同一套绿),不再是红色。
                ('<span style="color:#107c10;"><b>%s</b></span>' % _l if _l.startswith('AI：') else _l)
                for _l in _vq[-12:]) if _vq else ''
            _new = _html   # 只显示消息行,不加标题字[2026-10-28 19:30 用户定稿]
            if _qlb.text() != _new:
                _qlb.setText(_new)
                _qsa.verticalScrollBar().setValue(_qsa.verticalScrollBar().maximum())   # 默认最新
        except Exception:
            pass

    t = QTimer(page)
    t.setInterval(1000)
    t.timeout.connect(_tick)
    t.start()
    _tick()

    # ===== AI数据 导出/导入[2026-10-28 20:36 用户定稿] ★导出不含Key =====
    from PyQt6.QtWidgets import QFileDialog, QMessageBox as _QMB
    def _ai_export():
        try:
            _p, _ = QFileDialog.getSaveFileName(page, "导出AI数据", "AI管理_导出.json", "JSON (*.json)")
            if not _p:
                return
            _d = {
                "ai_url": str(getattr(rec, "_chat_ai_url", "") or ""),
                "ai_prompt": str(getattr(rec, "_chat_ai_prompt", "") or ""),
                "reply_langs": dict(getattr(rec, "_chat_reply_langs", {}) or {}),
                "prompts": _ai_read_all(),
                # ★Key 永不导出(用户定稿)
            }
            with open(_p, "w", encoding="utf-8") as _f:
                _f.write(json.dumps(_d, ensure_ascii=False, indent=2))
            try:
                rec._add_log("AI数据已导出(不含Key): %s" % _p)
            except Exception:
                pass
        except Exception:
            pass
    def _ai_import():
        try:
            _p, _ = QFileDialog.getOpenFileName(page, "导入AI数据", "", "JSON (*.json)")
            if not _p:
                return
            _d = json.load(open(_p, encoding="utf-8"))
            if isinstance(_d.get("ai_url"), str) and _d["ai_url"].strip():
                rec._chat_ai_url = _d["ai_url"].strip()
            if isinstance(_d.get("ai_prompt"), str):
                rec._chat_ai_prompt = _d["ai_prompt"].strip()
            if isinstance(_d.get("reply_langs"), dict):
                _rl = _d["reply_langs"]
                rec._chat_reply_langs = {"zh": bool(_rl.get("zh", True)),
                                         "en": bool(_rl.get("en", True)),
                                         "tw": bool(_rl.get("tw", True))}
            _ps = _d.get("prompts") or {}
            for _k in AI_KEYS:
                if isinstance(_ps.get(_k), str):
                    _ai_save_part(_k, _ps[_k])
            rec._save_chat_colors()
            try:
                rec._add_log("AI数据已导入(Key保持本机不变): %s" % _p)
            except Exception:
                pass
        except Exception as e:
            try:
                _QMB.information(page, "导入失败", repr(e)[:90])
            except Exception:
                pass
    _io_row = H(spacing=8)
    _io_row.addWidget(button("AI数据导出", _ai_export, ctx))
    _io_row.addWidget(button("AI数据导入", _ai_import, ctx))
    _io_row.addStretch(1)
    root.addLayout(_io_row)

    return page
