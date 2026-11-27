# -*- coding: utf-8 -*-
"""dt_indep_engine.py —— 【完全独立】打怪 / 回位 / 捡物 引擎

★★ 用户 2026-11-11 定稿纪律（这一次必须守住）:
  1) 「上一版做完后正式模式就坏了 …… 把开关弄在上面，正式的就打不了怪了」
     → 本文件【绝不修改、绝不 import、绝不反向影响】dt_main.py / ui_pages/* / inplace_mode.py /
       role_direction.py / 任何现有业务模块。正式模式怎么跑，和本文件毫无关系。
  2) 「除了 YOLO 源和 OpenCV 源，你去引用过来，别的你自己弄一套」
     → 怪物检测【只引用】dt_indep_monster（它自己只读面板的模板/模型配置）。
       除这两个源以外的一切（抓屏、窗口、基点、人物、发键、打怪、回位、捡物）全部本文件自己实现。
       要用到面板的算法就【复制一份】，不 import 它们。
  3) 「完全独立，相互不影响，开关你也自己做一个」
     → 三块各自独立：打怪 / 回位 / 捡物，各有一份参数、各自独立判定，改一块不影响另外两块。
       写盘只落在自己的 data/dt_indep_engine.json，绝不碰 inplace_settings.json / input_config.json。

★ 只读的数据（一个字节都不写）:
    data/screen_region.json   —— 抓屏区域 rect + 窗口类名 win_class（面板采集的，我们只读）
    data/anchor_base.png      —— 基点模板（面板的；读不到就用自带的兜底判定）
    data/char_templates/*.png —— 人物模板（面板的；读不到就不打怪，绝不盲打）

★ 防测谎纪律（复刻自用户定稿纪律，永久生效）:
    - 看不清自己（人物点丢失）时【绝不继续按攻击/方向键】，必须停手松键；
    - 所有节拍/时长【随机】，绝不固定间隔；
    - 方向键不做高频翻转（贴身死区保留 ≥3px）。

对外接口:
    E = Engine()                 建引擎（不抓屏、不发键、不起线程）
    E.start('fight') / ('back') / ('pickup') / ('all')
    E.stop('all')
    E.is_running('fight')
    E.which_running()
    E.status()                   三块状态快照（面板显示用）
    E.run_blocking()             前台阻塞跑（命令行调试用）

命令行（真机调试用，会真的抓屏发键）:
    python dt_indep_engine.py status
    python dt_indep_engine.py start fight
    python dt_indep_engine.py stop all
"""
import os
import sys
import json
import time
import random
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

# ── 自己的盘（唯一写入目标）──────────────────────────────────
SELF_FILE = os.path.join(DATA, "dt_indep_engine.json")
LOG_FILE = os.path.join(DATA, "dt_indep_engine.log")

# ── 只读的面板数据（绝不写入）────────────────────────────────
REGION_FILE = os.path.join(DATA, "screen_region.json")   # rect + win_class
ANCHOR_TPL = os.path.join(DATA, "anchor_base.png")       # 基点模板
CHAR_TPL_DIR = os.path.join(DATA, "char_templates")      # 人物模板
FIGHT_CFG_FILE = os.path.join(DATA, "fight_potion_config.json")  # ★只读键位：
#   atk1_key=攻击键 / pickup_key=捡物键 / jump_key=跳跃键 / atk1_distance=横向范围
#   [2026-11-11 用户定稿「捡物的键和攻击的键引用面板上的键，只引用不要去改」]

BLOCKS = ("fight", "back", "pickup")
_CN = {"fight": "打怪", "back": "回位", "pickup": "捡物"}

# ── 自己的默认参数（与面板参数无关，独立一份）──────────────
_DEFAULT = {
    "_v": 1,
    "_note": "完全独立引擎自己的参数。与 inplace_settings.json / input_config.json 无关。",
    "grab": {
        "fps_fast_hz": 20.0,      # 打怪时抓屏频率
        "fps_slow_hz": 8.0,       # 空闲时抓屏频率
        "anchor_sim": 0.80,       # 基点匹配阈值（低于它=画面没锁定，不发键）
        "char_sim": 0.55,         # 人物模板匹配阈值（低于它=看不清自己，绝不盲打）
    },
    "fight": {
        "range_x": 350,           # X 射程(px)
        "range_y_up": 70,         # 上行带(px)
        "range_y_down": 70,       # 下行带(px)
        "atk_key": "x",           # 攻击键
        "atk_hold_ms": [80, 100], # 单次按压时长区间(ms)
        "cast_gap_s": [0.5, 1.2], # 两次出手间隔区间(s) —— 随机，绝不固定
        "turn_hold_ms": [60, 70], # 转身按键时长区间(ms)：最小按，人几乎不动
        "dead_zone_px": 12,       # 贴身死区：|dx|小于它不转身（防高频翻转）
        "face_flip_gap_s": [0.4, 0.9],  # 换边宽限(s)
    },
    "back": {
        "tol_px": 14,             # 偏离容差(px)：超过才算走偏
        "step_min_ms": [90, 130], # 走回一步的按压时长(ms)
        "gap_s": [1.0, 2.0],      # 多久检查一次回位(s)
        "max_steps": 4,           # 一次回位最多走几步（防跑过头）
        "stand_hold_s": [0.5, 0.9],  # 每步之间停顿(s)
    },
    "pickup": {
        "key": "z",               # 捡物键
        "every_s": [3.0, 6.0],    # ★多久捡一次(s)：随机取，绝不固定
        "press_n": [1, 3],        # 一次捡物按几下
        "press_gap_ms": [90, 160],# 按几下之间的间隔(ms)
    },
}

# ── VK 表（自己一份，不引用面板）─────────────────────────────
VK = {
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "space": 0x20, "enter": 0x0D, "esc": 0x1B, "tab": 0x09,
    "shift": 0x10, "ctrl": 0x11, "alt": 0x12, "backspace": 0x08,
    "pgup": 0x21, "pgdn": 0x22, "end": 0x23, "home": 0x24,
    "insert": 0x2D, "delete": 0x2E,
}
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK[_c] = ord(_c.upper())
for _d in "0123456789":
    VK[_d] = ord(_d)


def _vk_of(key_name, dft=None):
    """键名 → VK 码。查不到回 dft（通常 None，调用方就当没配）。"""
    k = str(key_name or "").strip().lower()
    if not k:
        return dft
    if k in VK:
        return VK[k]
    if len(k) == 1 and (k.isalnum()):
        return ord(k.upper())
    return dft


# ──────────────────────────────────────────────────────────────
# 延迟导入（本机 py3.13 没这些库也要能 import 本文件看文档）
# ──────────────────────────────────────────────────────────────
_LIB = {}
_LIB_ERR = {}


def _lib(name):
    """取库；没有就返 None（不抛异常）。"""
    if name in _LIB:
        return _LIB[name]
    try:
        _LIB[name] = __import__(name)
    except Exception as _e:
        _LIB[name] = None
        _LIB_ERR[name] = repr(_e)
    return _LIB[name]


def _cv2():
    return _lib("cv2")


def _np():
    return _lib("numpy")


# ── user32 句柄安全封装（自己一份）──────────────────────────
# ★HWND / 返回值都是 64 位指针，必须 restype=c_void_p + argtypes，
#   否则 64 位系统上高 32 位被截断 → 拿到错误句柄（本项目热键钩子曾踩过同一坑）。
ctypes = __import__("ctypes")
_U32 = [None, False]


def _u32():
    """取 user32（已设好 argtypes/restype）；没有 ctypes 返 None。"""
    if _U32[1]:
        return _U32[0]
    _U32[1] = True
    try:
        u = ctypes.windll.user32
        u.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        u.FindWindowW.restype = ctypes.c_void_p
        u.GetForegroundWindow.argtypes = []
        u.GetForegroundWindow.restype = ctypes.c_void_p
        u.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte,
                                  ctypes.c_uint, ctypes.c_void_p]
        u.keybd_event.restype = None
        u.MapVirtualKeyW.argtypes = [ctypes.c_uint, ctypes.c_uint]
        u.MapVirtualKeyW.restype = ctypes.c_uint
        _U32[0] = u
    except Exception as _e:
        _U32[0] = None
        _LIB_ERR["user32"] = repr(_e)
    return _U32[0]


# ──────────────────────────────────────────────────────────────
# 小工具
# ──────────────────────────────────────────────────────────────
def _fnum(v, dft=0.0):
    try:
        return float(v)
    except Exception:
        return float(dft)


def _inum(v, dft=0):
    try:
        return int(float(v))
    except Exception:
        return int(dft)


def _span(v, dft):
    """取 [min,max] 区间并消毒：坏掉/倒置 → 回默认。"""
    lo = hi = None
    try:
        lo = float(v[0])
        hi = float(v[1])
    except Exception:
        lo = float(dft[0])
        hi = float(dft[1])
    if lo > hi:
        lo, hi = hi, lo
    return (lo, hi)


def _read_json(path, dft=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return dft


def _deep_merge(base, over):
    """白名单深合并：只认 base 已有的键，over 里多出来的丢。"""
    import copy
    out = copy.deepcopy(base)
    if not isinstance(over, dict):
        return out
    for k, v in over.items():
        if k not in out:
            continue
        if isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        elif isinstance(out[k], dict):
            continue
        else:
            out[k] = v
    return out


# ──────────────────────────────────────────────────────────────
# 引擎
# ──────────────────────────────────────────────────────────────
class Engine(object):
    """打怪 / 回位 / 捡物 —— 完全独立引擎。

    ★ 只做三件事：抓屏 → 定位 → 按三块各自的规则发键。
    ★ 不 import 任何现有业务模块；不写任何面板数据。
    """

    def __init__(self, verbose=True):
        self._v = bool(verbose)
        self._cfg = self._load_cfg()

        self._running = set()          # 本次进程内真正跑着的块
        self._thread = None
        self._stop_ev = threading.Event()
        self._lock = threading.RLock()

        # 窗口 / 抓屏
        self._hwnd = None
        self._sct = None
        self._region = None            # {'left','top','width','height'}
        self._win_class = ""
        self._sct_bad = 0

        # 模板
        self._anchor_tpl = None
        self._char_tpls = []
        self._tpl_tried = False

        # 定位结果
        self._locked = False           # 画面是否锁定（基点命中）
        self._anchor_pos = None        # 基点左上角(帧内)
        self._char_pos = None          # 人物中心(帧内)
        self._char_sim = 0.0
        self._home_pos = None          # 回位基准(帧内人物中心)

        # 检测缓存
        self._dets = []
        self._last_det_t = 0.0

        # 三块各自的定时
        self._next_cast_t = 0.0
        self._next_pick_t = 0.0
        self._next_back_t = 0.0
        self._face_side = 0            # 当前朝向：-1左 +1右 0未知
        self._side_switch_t = 0.0

        # 捡物状态机（2026-11-11 用户定稿的压键走法）
        #   idle → go(压移动+压捡物向打怪范围走) → back(松开重按往回走)
        #   → 到人物平台前1px：松捡物→按跳跃上台 → idle（边界拉回交给回位块）
        self._pick_state = "idle"
        self._pick_dir = 0             # 去程方向：-1左 +1右
        self._pick_go_x = 0.0          # 去程最前端的目标 X（屏上）

        # 面板键位缓存（只读 fight_potion_config.json，绝不写它）
        self._pkeys = None
        self._pkeys_t = 0.0

        # 统计
        self._st = {"frames": 0, "locked": 0, "dets": 0, "casts": 0,
                    "picks": 0, "backs": 0, "noface_stop": 0, "t0": time.time()}
        self._last_err = ""

        # 手上按着的键（停止/异常时必须松开，绝不残留）
        self._keys_down = set()

    # ── 盘 ──────────────────────────────────────────────
    def _load_cfg(self):
        doc = _read_json(SELF_FILE, None)
        return _deep_merge(_DEFAULT, doc if isinstance(doc, dict) else {})

    def _save_cfg(self):
        """★先 dumps 成功再 write（仓库铁律：防 dump 中途炸截断文件）。"""
        try:
            d = os.path.dirname(SELF_FILE)
            if d and not os.path.isdir(d):
                os.makedirs(d, exist_ok=True)
            txt = json.dumps(self._cfg, ensure_ascii=False, indent=2)
        except Exception as _e:
            self._log("保存失败(序列化): %r" % (_e,))
            return False
        try:
            with open(SELF_FILE, "w", encoding="utf-8") as f:
                f.write(txt)
            return True
        except Exception as _e:
            self._log("保存失败(写盘): %r" % (_e,))
            return False

    def params(self, block):
        b = block if block in BLOCKS else None
        if not b:
            return {}
        import copy
        return copy.deepcopy(self._cfg.get(b) or {})

    def set_params(self, block, patch):
        """只改自己盘里的参数（白名单）。"""
        b = block if block in BLOCKS else None
        if not b or not isinstance(patch, dict):
            return self.params(block)
        cur = self._cfg.setdefault(b, {})
        for k, v in patch.items():
            if k in cur:
                cur[k] = v
        self._save_cfg()
        return self.params(b)

    # ── 日志 ────────────────────────────────────────────
    def _log(self, msg):
        line = "[%s] [独立引擎] %s" % (time.strftime("%H:%M:%S"), msg)
        self._last_err = msg
        if self._v:
            try:
                print(line)
            except Exception:
                pass
        try:
            if os.path.getsize(LOG_FILE) > 2 * 1024 * 1024:
                pass
        except Exception:
            pass
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    # ── 窗口 / 区域（只读面板的 screen_region.json）──────
    def _load_region(self):
        doc = _read_json(REGION_FILE, None)
        if not isinstance(doc, dict):
            self._log("读不到 screen_region.json（面板没采集过基点？）")
            return False
        r = doc.get("rect") or {}
        try:
            self._region = {"left": int(r.get("left")),
                            "top": int(r.get("top")),
                            "width": int(r.get("width")),
                            "height": int(r.get("height"))}
        except Exception:
            self._log("screen_region.json 的 rect 不完整")
            return False
        if self._region["width"] <= 0 or self._region["height"] <= 0:
            self._log("screen_region.json rect 尺寸无效: %r" % (self._region,))
            return False
        self._win_class = str(doc.get("win_class") or "")
        return True

    def _find_hwnd(self):
        """按窗口类名找游戏窗口（只读配置，不枚举、不操纵窗口）。

        ★用 ctypes 而不是 win32gui.FindWindowW：pywin32 的 win32gui 根本没有
          FindWindowW 这个名字（实测 AttributeError），而且 HWND 是 64 位指针，
          必须设 restype=c_void_p，否则高 32 位被截断成错误句柄。
        """
        cls = self._win_class
        if not cls:
            self._log("screen_region.json 没配 win_class")
            return None
        u = _u32()
        if u is None:
            self._log("没有 ctypes.windll.user32，找不到窗口")
            return None
        try:
            h = u.FindWindowW(ctypes.c_wchar_p(cls), None)
            if h:
                return int(h)
        except Exception as _e:
            self._log("FindWindowW 异常: %r" % (_e,))
        return None

    def _is_foreground(self):
        """游戏必须在前台才发键（不在前台发键＝发到别人窗口里）。"""
        u = _u32()
        if u is None or not self._hwnd:
            return False
        try:
            return int(u.GetForegroundWindow()) == int(self._hwnd)
        except Exception:
            return False

    # ── 抓屏（自己一份 mss，坏了自己换）──────────────────
    def _grab(self):
        mss = _lib("mss")
        np = _np()
        if mss is None or np is None:
            return None
        if not self._region:
            return None
        r = dict(self._region)
        for _try in range(2):
            try:
                if self._sct is None or self._sct_bad >= 2:
                    try:
                        if self._sct is not None:
                            try:
                                self._sct.close()
                            except Exception:
                                pass
                        self._sct = mss.mss()
                        self._sct_bad = 0
                    except Exception as _e:
                        self._log("建 mss 失败: %r" % (_e,))
                        return None
                shot = self._sct.grab(r)
                return np.array(shot)[:, :, :3]
            except Exception as _e:
                self._sct_bad += 1
                self._log("抓屏失败(第%d次): %r" % (_try + 1, _e))
                try:
                    self._sct = None
                except Exception:
                    pass
        return None

    # ── 模板 ────────────────────────────────────────────
    def _load_tpls(self):
        if self._tpl_tried:
            return
        self._tpl_tried = True
        cv2 = _cv2()
        np = _np()
        if cv2 is None or np is None:
            self._log("没有 cv2/numpy，模板全不可用")
            return
        try:
            if os.path.isfile(ANCHOR_TPL):
                self._anchor_tpl = cv2.imdecode(
                    np.fromfile(ANCHOR_TPL, dtype=np.uint8), cv2.IMREAD_COLOR)
        except Exception as _e:
            self._log("读基点模板失败: %r" % (_e,))
        try:
            if os.path.isdir(CHAR_TPL_DIR):
                for fn in sorted(os.listdir(CHAR_TPL_DIR)):
                    if not (fn.startswith("char_") and fn.lower().endswith(".png")):
                        continue
                    _p = os.path.join(CHAR_TPL_DIR, fn)
                    _im = cv2.imdecode(np.fromfile(_p, dtype=np.uint8), cv2.IMREAD_COLOR)
                    if _im is not None:
                        self._char_tpls.append(_im)
        except Exception as _e:
            self._log("读人物模板失败: %r" % (_e,))
        self._log("模板: 基点=%s 人物=%d 张" % (
            "有" if self._anchor_tpl is not None else "无", len(self._char_tpls)))

    # ── 定位（基点=画面锁定；人物=打怪基准）──────────────
    def _locate(self, frame):
        cv2 = _cv2()
        np = _np()
        if cv2 is None or np is None or frame is None:
            return
        g = self._cfg.get("grab") or {}

        # ① 基点：判"画面是否锁定"（锁定才允许发键，防发到错窗口）
        if self._anchor_tpl is not None:
            try:
                res = cv2.matchTemplate(frame, self._anchor_tpl, cv2.TM_CCOEFF_NORMED)
                _, mx, _, mxl = cv2.minMaxLoc(res)
                thr = _fnum(g.get("anchor_sim"), 0.80)
                if mx >= thr:
                    self._locked = True
                    self._anchor_pos = (int(mxl[0]), int(mxl[1]))
                    self._st["locked"] += 1
                else:
                    self._locked = False
                    self._anchor_pos = None
            except Exception as _e:
                self._locked = False
                self._log("基点匹配异常: %r" % (_e,))
        else:
            # 没基点模板 → 不敢说锁定；仍可试人物（但发键会被锁门挡住）
            self._locked = False

        # ② 人物：打怪的基准点。看不清＝绝不盲打。
        # ★★人物只在「基点已锁定」时才被采信：
        #   实测过——画面被资源管理器盖住时，char_0.png 在文件夹缩略图里
        #   也能误匹配到 0.666，一旦采信就会把 _home_pos（回位基准）当场污染成
        #   别处的坐标，之后回位永远往错的地方走。所以未锁定 → 一律丢弃。
        best = None
        best_sim = 0.0
        cthr = _fnum(g.get("char_sim"), 0.55)
        if not self._locked:
            self._char_pos = None
            self._char_sim = 0.0
            return
        for tpl in self._char_tpls:
            try:
                res = cv2.matchTemplate(frame, tpl, cv2.TM_CCOEFF_NORMED)
                _, mx, _, mxl = cv2.minMaxLoc(res)
                if mx > best_sim:
                    best_sim = float(mx)
                    best = (int(mxl[0]) + tpl.shape[1] // 2,
                            int(mxl[1]) + tpl.shape[0])
            except Exception:
                continue
        if best is not None and best_sim >= cthr:
            self._char_pos = best
            self._char_sim = best_sim
            if self._home_pos is None:
                self._home_pos = best          # 首次锁定 = 回位基准
        else:
            self._char_pos = None
            self._char_sim = best_sim

    # ── 检测（只引用 dt_indep_monster 的两条源）──────────
    def _detect(self, frame, now):
        g = self._cfg.get("grab") or {}
        f = self._cfg.get("fight") or {}
        _locked_in = self._char_pos is not None
        gap = 1.0 / max(1.0, _fnum(g.get("fps_fast_hz") if _locked_in
                                   else g.get("fps_slow_hz"), 20.0))
        if now - self._last_det_t < gap:
            return self._dets
        self._last_det_t = now
        try:
            import dt_indep_monster as _M     # ★只引用怪物源，别的一概不动
            crop = None
            if self._char_pos is not None:
                # 只裁人物周围（面板同口径：射程外不看）
                _rx = _inum(f.get("range_x"), 350)
                _yu = abs(_inum(f.get("range_y_up"), 70))
                _yd = abs(_inum(f.get("range_y_down"), 70))
                cx, cy = self._char_pos
                h, w = frame.shape[:2]
                x0 = max(0, int(cx - _rx - 60))
                x1 = min(w, int(cx + _rx + 60))
                y0 = max(0, int(cy - _yu - 120))
                y1 = min(h, int(cy + _yd + 60))
                if x1 > x0 + 8 and y1 > y0 + 8:
                    crop = (x0, y0, x1 - x0, y1 - y0)
            self._dets = _M.detect(frame, crop) or []
            self._st["dets"] = len(self._dets)
        except Exception as _e:
            self._dets = []
            self._log("怪物源异常: %r" % (_e,))
        return self._dets

    # ── 发键（自己一份；扫描码 keybd_event）──────────────
    def _key(self, name, duration_ms=None):
        """点按一个键。返回 True/False。★所有发键都必须过 _send_ok 闸。"""
        vk = VK.get(str(name or "").strip().lower())
        if vk is None:
            self._log("按键未知: %r" % (name,))
            return False
        if not self._send_ok():
            return False
        if duration_ms is None:
            duration_ms = random.randint(80, 100)
        try:
            self._kbd(vk, False)
            self._keys_down.add(vk)
            time.sleep(max(1, int(duration_ms)) / 1000.0)
            self._kbd(vk, True)
            self._keys_down.discard(vk)
            return True
        except Exception as _e:
            self._log("发键异常(%s): %r" % (name, _e))
            try:
                self._kbd(vk, True)
                self._keys_down.discard(vk)
            except Exception:
                pass
            return False

    def _kbd(self, vk, up):
        """keybd_event 扫描码注入（游戏实测吃这个）。"""
        u = _u32()
        if u is None:
            return
        scan = int(u.MapVirtualKeyW(int(vk), 0))
        u.keybd_event(int(vk), int(scan), 2 if up else 0, None)

    def _send_ok(self):
        """发键总闸：必须「在跑 + 画面锁定 + 游戏在前台」。"""
        if not self._running:
            return False
        if not self._locked:
            return False
        if not self._is_foreground():
            return False
        return True

    def _release_all(self):
        """松开手上所有键（停止/异常必走）。"""
        for vk in list(self._keys_down):
            try:
                self._kbd(vk, True)
            except Exception:
                pass
        self._keys_down.clear()

    # ── 面板键位（只引用，绝不改）────────────────────────
    def _panel_keys(self):
        """只读面板 fight_potion_config.json 的键位与横向范围，5 秒缓存。

        ★用户定稿：捡物键/攻击键/跳跃键全部引用面板的键，只引用不要去改。
          读不到/写坏了 → 用保守默认，绝不写回面板文件。
        """
        now = time.time()
        if self._pkeys is not None and now - self._pkeys_t < 5.0:
            return self._pkeys
        doc = _read_json(FIGHT_CFG_FILE, {}) or {}
        if not isinstance(doc, dict):
            doc = {}

        def _k(name, dft):
            v = str(doc.get(name) or "").strip().lower()
            return v if v else dft

        try:
            dist = float(doc.get("atk1_distance") or 350.0)
        except Exception:
            dist = 350.0
        dist = max(30.0, min(2000.0, dist))
        self._pkeys = {
            "atk": _k("atk1_key", "x"),       # 攻击键（打怪出手用）
            "pickup": _k("pickup_key", "z"),  # 捡物键（压键走用）
            "jump": _k("jump_key", "c"),      # 跳跃键（平台前上台用）
            "range_x": dist,                  # 横向打怪范围 = 去程走多远
        }
        self._pkeys_t = now
        return self._pkeys

    def _hold_key(self, vk):
        """压住不抬（捡物压键走）。必须过 _send_ok 总闸。成功返回 vk，失败 None。"""
        if vk is None or not self._send_ok():
            return None
        try:
            self._kbd(int(vk), False)         # down，不抬
            self._keys_down.add(int(vk))
            return int(vk)
        except Exception:
            return None

    def _drop_key(self, vk):
        """松开一个压住的键。"""
        if vk is None:
            return
        try:
            self._kbd(int(vk), True)
        except Exception:
            pass
        try:
            self._keys_down.discard(int(vk))
        except Exception:
            pass

    # ── 三块：打怪 ──────────────────────────────────────
    def _fight_tick(self, frame, now):
        f = self._cfg.get("fight") or {}
        # ★捡物正在压键走（去程/回程）→ 打怪先不出手：
        #   物理上一只手压着方向键走、另一边再按方向键转身＝两个方向键打架
        if self._pick_state != "idle":
            return
        if self._char_pos is None:
            # ★看不清自己 → 停手松键，绝不盲打（防测谎纪律）
            self._release_all()
            self._st["noface_stop"] += 1
            return
        px, py = float(self._char_pos[0]), float(self._char_pos[1])
        rng_x = abs(_inum(f.get("range_x"), 350))
        yu = abs(_inum(f.get("range_y_up"), 70))
        yd = abs(_inum(f.get("range_y_down"), 70))
        dead = abs(_inum(f.get("dead_zone_px"), 12))
        if dead < 3:
            dead = 3                      # ★贴身死区 ≥3px（防高频翻转）

        cands = []
        for b in (self._dets or []):
            try:
                x1, y1, x2, y2 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
            except Exception:
                continue
            cx = (x1 + x2) / 2.0
            dx = cx - px
            dy = y2 - py                    # 怪脚底 - 人物脚底（负=怪在上）
            if abs(dx) < dead or abs(dx) > rng_x:
                continue
            if not (-yu <= dy <= yd):
                continue
            cands.append((abs(dx), cx, y2, 1 if dx > 0 else -1))
        if not cands:
            return

        cands.sort(key=lambda t: t[0])
        d, cx, cy, side = cands[0]

        # 转身：朝向不符才转（带换边宽限，防高频翻转）
        flip = _span(f.get("face_flip_gap_s"), (0.4, 0.9))
        if self._face_side and side != self._face_side:
            if now < self._side_switch_t:
                return                      # 宽限期内先不换边
            self._side_switch_t = now + random.uniform(flip[0], flip[1])

        if side != self._face_side:
            th = _span(f.get("turn_hold_ms"), (60, 70))
            _k = "right" if side > 0 else "left"
            if self._key(_k, random.randint(int(th[0]), int(th[1]))):
                self._face_side = side
                # 转身后静默一小下（像人在对准，不是机器连按）
                time.sleep(random.uniform(0.10, 0.18))

        if now < self._next_cast_t:
            return
        # ★攻击键引用面板 atk1_key（用户定稿「只引用不要去改」），读不到才用自己的
        atk = self._panel_keys().get("atk") or str(f.get("atk_key") or "x")
        ah = _span(f.get("atk_hold_ms"), (80, 100))
        if self._key(atk, random.randint(int(ah[0]), int(ah[1]))):
            self._st["casts"] += 1
            cg = _span(f.get("cast_gap_s"), (0.5, 1.2))
            self._next_cast_t = now + random.uniform(cg[0], cg[1])

    # ── 三块：回位 ──────────────────────────────────────
    def _back_tick(self, frame, now):
        b = self._cfg.get("back") or {}
        # ★捡物正在压键走 → 回位先不动（方向键冲突）；捡物跳上台后会自然交回
        if self._pick_state != "idle":
            return
        if self._char_pos is None or self._home_pos is None:
            return
        if now < self._next_back_t:
            return
        gap = _span(b.get("gap_s"), (1.0, 2.0))
        self._next_back_t = now + random.uniform(gap[0], gap[1])

        px = float(self._char_pos[0])
        hx = float(self._home_pos[0])
        tol = abs(_inum(b.get("tol_px"), 14))
        dx = hx - px                        # >0 = 家在右边
        if abs(dx) <= tol:
            return                          # 没走偏
        steps = max(1, min(8, _inum(b.get("max_steps"), 4)))
        st_ms = _span(b.get("step_min_ms"), (90, 130))
        pause = _span(b.get("stand_hold_s"), (0.5, 0.9))
        _k = "right" if dx > 0 else "left"
        for _i in range(steps):
            if abs(dx) <= tol:
                break
            if not self._key(_k, random.randint(int(st_ms[0]), int(st_ms[1]))):
                break
            self._st["backs"] += 1
            time.sleep(random.uniform(pause[0], pause[1]))
            # 走完一步重新取人物位置（自己再定位一次，不瞎猜）
            _fr = self._grab()
            if _fr is not None:
                self._locate(_fr)
                if self._char_pos is None:
                    break                   # 丢了就不走了
                px = float(self._char_pos[0])
                dx = hx - px

    # ── 三块：捡物（压键走法，2026-11-11 用户定稿）───────
    #
    #   开始捡物：★先压移动键、再压捡物键（顺序铁律，不许错）
    #             两个键一直压着，向打怪范围最前端走；
    #   走到最前要返回时：松开两个键 → 重新按（顺序不变：先移动、后捡物）往回走；
    #   走到人物平台前 1px：捡物松开、按跳跃键上去；
    #   之后边界拉回（回位块）照常接管，归位逻辑不变。
    #
    def _pickup_tick(self, frame, now):
        p = self._cfg.get("pickup") or {}
        pk = self._panel_keys()
        pk_vk = _vk_of(str(p.get("key") or "").strip().lower() or pk["pickup"])
        if pk_vk is None:
            return

        # ★任何一步看不清自己/画面没锁定 → 全松+回 idle，绝不压着键乱走（防测谎）
        if not self._locked or self._char_pos is None:
            if self._pick_state != "idle":
                self._release_all()
                self._pick_state = "idle"
                self._st["pick_aborts"] = self._st.get("pick_aborts", 0) + 1
                self._log("捡物[中断] 画面丢失，全部松开")
            if self._next_pick_t < now:
                every = _span(p.get("every_s"), (3.0, 6.0))
                self._next_pick_t = now + random.uniform(every[0], every[1])
            return

        px = float(self._char_pos[0])
        hx = float(self._home_pos[0]) if self._home_pos else px
        st = self._pick_state

        # ── idle：到点了才开始（多久捡一次，随机）──
        if st == "idle":
            if now < self._next_pick_t:
                return
            every = _span(p.get("every_s"), (3.0, 6.0))
            self._next_pick_t = now + random.uniform(every[0], every[1])
            # 去程方向随机（防固定方向特征）；最前端 = 出发点 ± 打怪范围
            d = random.choice((-1, 1))
            self._pick_dir = d
            self._pick_go_x = px + d * float(pk["range_x"])
            mv_vk = VK["right"] if d > 0 else VK["left"]
            # ★顺序铁律：先压移动，再压捡物
            ok_mv = self._hold_key(mv_vk)
            ok_pk = self._hold_key(pk_vk) if ok_mv is not None else None
            if ok_mv is not None and ok_pk is not None:
                self._pick_state = "go"
                self._log("捡物[去程] 先压移动(%s)→再压捡物(%s)，一直压着向最前端走"
                          % (("right" if d > 0 else "left"), pk["pickup"]))
            else:
                self._release_all()
                self._log("捡物[去程] 压键失败(闸门/发键异常)，已全松")
            return

        # ── go：压着两个键向最前端走；到了 → 松开两键，重新按（顺序不变）──
        if st == "go":
            if (px - self._pick_go_x) * self._pick_dir >= 0:
                mv_vk = VK["right"] if self._pick_dir > 0 else VK["left"]
                # 松开二个键（先捡物后移动=按下顺序的逆序）
                self._drop_key(pk_vk)
                self._drop_key(mv_vk)
                time.sleep(random.uniform(0.08, 0.16))   # 随机小停顿，像人在换方向
                d = -self._pick_dir                       # 反向
                self._pick_dir = d
                mv_vk2 = VK["right"] if d > 0 else VK["left"]
                # ★重按顺序不变：先压移动，再压捡物
                ok_mv = self._hold_key(mv_vk2)
                ok_pk = self._hold_key(pk_vk) if ok_mv is not None else None
                if ok_mv is not None and ok_pk is not None:
                    self._pick_state = "back"
                    self._log("捡物[回程] 松开两键→重按(先移动%s→后捡物%s)，往平台走"
                              % (("right" if d > 0 else "left"), pk["pickup"]))
                else:
                    self._release_all()
                    self._pick_state = "idle"
                    self._log("捡物[回程] 重按失败，已全松回 idle")
            return

        # ── back：压着两个键往人物平台走；到平台前 1px → 松捡物、按跳 ──
        if st == "back":
            dir_back = -self._pick_dir if self._pick_dir else 1
            reached = (abs(px - hx) <= 1.0) or ((px - hx) * dir_back >= 0)
            if reached:
                mv_vk = VK["right"] if (-dir_back) > 0 else VK["left"]
                # 捡物先松，移动再松
                self._drop_key(pk_vk)
                self._drop_key(mv_vk)
                self._pick_state = "idle"
                self._st["picks"] += 1
                # 按跳跃键上去（单击，时长随机）
                jh = random.randint(60, 110)
                if self._key(pk["jump"], jh):
                    self._log("捡物[完成] 平台前1px 松捡物→按跳(%s)上台；边界拉回交给回位块"
                              % pk["jump"])
                else:
                    self._log("捡物[完成] 已到平台前但跳跃键没发出去（闸门）")
                # 边界拉回：回位块(back)自己的开关照常接管，这里不越权开
            return

    # ── 主 tick ─────────────────────────────────────────
    def tick(self, frame=None):
        """跑一轮。frame=None 时自己抓屏（命令行/线程用）。"""
        now = time.time()
        if not self._region and not self._load_region():
            return False
        if self._hwnd is None:
            self._hwnd = self._find_hwnd()
            if self._hwnd:
                self._log("找到游戏窗口 hwnd=%s 类=%s" % (self._hwnd, self._win_class))
        if self._hwnd is None:
            return False
        self._load_tpls()

        if frame is None:
            frame = self._grab()
        if frame is None:
            return False
        self._st["frames"] += 1

        self._locate(frame)
        if self._running and (("fight" in self._running) or ("back" in self._running)):
            self._detect(frame, now)

        if "pickup" in self._running:
            self._pickup_tick(frame, now)
        if "back" in self._running:
            self._back_tick(frame, now)
        if "fight" in self._running:
            self._fight_tick(frame, now)
        return True

    # ── 线程 ────────────────────────────────────────────
    def _loop(self):
        self._log("线程启动 块=%s" % (",".join(sorted(self._running)),))
        while not self._stop_ev.is_set():
            t0 = time.time()
            try:
                self.tick()
            except Exception as _e:
                self._log("tick 异常: %r" % (_e,))
            # 节拍：打怪时快，空闲慢；都带随机抖动（防固定节奏）
            g = self._cfg.get("grab") or {}
            _fast = ("fight" in self._running) and (self._char_pos is not None)
            hz = _fnum(g.get("fps_fast_hz") if _fast else g.get("fps_slow_hz"), 20.0)
            hz = max(2.0, min(60.0, hz))
            dt = 1.0 / hz
            dt = dt * random.uniform(0.92, 1.08)
            sleep_s = dt - (time.time() - t0)
            if sleep_s > 0:
                self._stop_ev.wait(sleep_s)
        self._release_all()
        self._pick_state = "idle"          # 退出前状态机复位，绝不残留压键状态
        self._pick_dir = 0
        self._log("线程退出")

    # ── 对外 ────────────────────────────────────────────
    def _targets(self, block):
        b = str(block or "").strip().lower()
        if b == "all":
            return list(BLOCKS)
        return [b] if b in BLOCKS else []

    def start(self, block="all"):
        ts = self._targets(block)
        if not ts:
            return []
        with self._lock:
            for b in ts:
                self._running.add(b)
            if not self._region:
                self._load_region()
            if self._hwnd is None:
                self._hwnd = self._find_hwnd()
            self._load_tpls()
            now = time.time()
            if "fight" in self._running:
                # 首次：立刻可出手，但带随机，不卡死
                self._next_cast_t = now + random.uniform(0.3, 0.8)
            if "back" in self._running:
                self._next_back_t = now + random.uniform(0.5, 1.5)
            if "pickup" in self._running:
                p = self._cfg.get("pickup") or {}
                ev = _span(p.get("every_s"), (3.0, 6.0))
                self._next_pick_t = now + random.uniform(ev[0], ev[1])
            if self._thread is None or not self._thread.is_alive():
                self._stop_ev.clear()
                self._thread = threading.Thread(target=self._loop,
                                                name="dt_indep_engine", daemon=True)
                self._thread.start()
        self._log("启动 → %s" % "、".join(_CN[b] for b in ts))
        return [b for b in ts if b in self._running]

    def stop(self, block="all"):
        ts = self._targets(block)
        if not ts:
            return []
        with self._lock:
            for b in ts:
                self._running.discard(b)
            if not self._running:
                self._stop_ev.set()
                th = self._thread
                self._thread = None
            else:
                th = None
        if th is not None:
            try:
                th.join(timeout=2.0)
            except Exception:
                pass
        self._release_all()
        # ★捡物压键走法：停了必须把状态机复位回 idle（手上没键+状态干净）
        if "pickup" in ts:
            self._pick_state = "idle"
            self._pick_dir = 0
        self._log("停止 → %s" % "、".join(_CN.get(b, b) for b in ts))
        return ts

    def is_running(self, block):
        return str(block or "").strip().lower() in self._running

    def which_running(self):
        return [b for b in BLOCKS if b in self._running]

    def status(self):
        # status 只做「看一眼」，顺手把只读配置补上（不建抓屏、不找窗口句柄以外的动作）
        if not self._region:
            self._load_region()
        if not self._hwnd and self._win_class:
            self._hwnd = self._find_hwnd()
        up = time.time() - self._st.get("t0", time.time())
        return {
            "running": self.which_running(),
            "locked": bool(self._locked),
            "foreground": bool(self._is_foreground()) if self._hwnd else False,
            "hwnd": self._hwnd,
            "win_class": self._win_class,
            "region": dict(self._region or {}),
            "char_pos": self._char_pos,
            "char_sim": round(float(self._char_sim or 0.0), 3),
            "anchor_pos": self._anchor_pos,
            "home_pos": self._home_pos,
            "dets": len(self._dets or []),
            "face": self._face_side,
            "stats": dict(self._st),
            "uptime_s": round(up, 1),
            "params": {b: self.params(b) for b in BLOCKS},
            "last": self._last_err,
        }

    def show(self):
        s = self.status()
        print("=" * 70)
        print("打怪 / 回位 / 捡物 —— 完全独立引擎")
        print("  自己的盘 : %s" % SELF_FILE)
        print("  只读面板 : screen_region.json / anchor_base.png / char_templates/")
        print("  怪物源   : dt_indep_monster（YOLO / OpenCV 二选一）")
        print("  不 import: dt_main / ui_pages / inplace_mode / role_direction")
        print("=" * 70)
        print("窗口类名   : %s" % (s["win_class"] or "(未读到)"))
        print("hwnd       : %s" % s["hwnd"])
        print("抓屏区域   : %s" % (s["region"] or "(未读到)"))
        print("画面锁定   : %s" % ("是 ●" if s["locked"] else "否 ○"))
        print("游戏前台   : %s" % ("是 ●" if s["foreground"] else "否 ○"))
        print("人物位置   : %s  相似度 %.2f" % (s["char_pos"], s["char_sim"]))
        print("回位基准   : %s" % (s["home_pos"],))
        print("当前朝向   : %s" % ({1: "右", -1: "左"}.get(s["face"], "未知"),))
        print("检出怪物   : %d 个" % s["dets"])
        print("-" * 70)
        for b in BLOCKS:
            on = b in s["running"]
            print("[%s] %s  %s" % (b, _CN[b], "运行中 ●" if on else "未启动 ○"))
            for k, v in (s["params"].get(b) or {}).items():
                print("      %-16s = %r" % (k, v))
        st = s["stats"]
        print("-" * 70)
        print("帧=%d 锁定=%d 检出=%d 出手=%d 捡物=%d 回位=%d 丢脸停手=%d"
              % (st.get("frames", 0), st.get("locked", 0), st.get("dets", 0),
                 st.get("casts", 0), st.get("picks", 0), st.get("backs", 0),
                 st.get("noface_stop", 0)))
        print("=" * 70)


# ──────────────────────────────────────────────────────────────
# 命令行
# ──────────────────────────────────────────────────────────────
def _main(argv):
    E = Engine()
    if not argv or argv[0] == "status":
        E.show()
        return 0
    act = argv[0].strip().lower()
    tgt = argv[1].strip().lower() if len(argv) > 1 else "all"
    if act == "start":
        got = E.start(tgt)
        print("启动 → %s" % ("、".join(_CN[b] for b in got) if got else "（无有效目标）"))
        E.show()
    elif act == "stop":
        E.stop(tgt)
        print("已停止 → %s" % tgt)
        E.show()
    else:
        print("用法: python dt_indep_engine.py [status|start|stop] [fight|back|pickup|all]")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
