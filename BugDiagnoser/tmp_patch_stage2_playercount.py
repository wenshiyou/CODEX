# -*- coding: utf-8 -*-
"""Stage2: 其它玩家光点检测(计数+分层), 用户2026-11-15定稿.

口径:
  · 自发光点(上梯用)保持 _minimap_loop 100fps/10ms 快准【不动】;
  · 别的玩家光点【不需快】→ 复用本线程已抓好的同一帧 _frame, 500ms 跑一次, 不另开线程不另截图;
  · 只按【已录玩家光点色】_chat_player_dot_colors 识别(后端截图/取色逻辑不动, 不另造);
  · 识别不到/没录色 → 当没有玩家(空), 与"没勾的台不去"一致;
  · 分层复用唯一现成口径 _pf_of_dot(同条绿线=同层)。

纯新增: 两个方法 + _minimap_loop 一处 500ms 节流调用 + 两个新字段。
现有流程无人读 self._other_players → 本刀不改变任何既有行为(低风险)。带断言, 不符整体中止。
"""
import io
PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()

# ── 改1: 新增两方法(插在 _chat_find_nearby_player_dot 之后、_chat_cancel_pick_color 之前) ──
ANCHOR1 = "    def _chat_cancel_pick_color(self):\n"
NEW_FN = (
    "    def _detect_other_player_dots(self, map_bgr, self_dot):\n"
    "        \"\"\"[2026-11-15 用户定稿] 整张【小地图】按已录玩家光点色(_chat_player_dot_colors)找其它玩家光点团。\n"
    "        与 _chat_find_nearby_player_dot 同口径(录色存RGB/帧BGR/通道各±CHAT_COLOR_DIST/连通域), 区别: 扫全图、\n"
    "        返回每个团中心(计数用), 不是只判 40×40 内有没有。排除自己: 团中心落在 self_dot ±_SELF_DOT_EXCL_PX 内不算。\n"
    "        没录色/空图 → [](用户: 识别不到玩家光点就当没有玩家)。坐标=小地图块像素(与 _player_map_pos 同空间)。\"\"\"\n"
    "        _out = []\n"
    "        try:\n"
    "            if map_bgr is None or getattr(map_bgr, 'size', 0) == 0:\n"
    "                return _out\n"
    "            _pdots = [c for c in getattr(self, '_chat_player_dot_colors', []) if c and len(c) >= 3]\n"
    "            if not _pdots:\n"
    "                return _out\n"
    "            _h, _w = map_bgr.shape[:2]\n"
    "            _mask = np.zeros((_h, _w), dtype=np.uint8)\n"
    "            for _c in _pdots:\n"
    "                _r, _g, _b = int(_c[0]), int(_c[1]), int(_c[2])\n"
    "                _lo = np.array([max(0, _b - CHAT_COLOR_DIST), max(0, _g - CHAT_COLOR_DIST), max(0, _r - CHAT_COLOR_DIST)], dtype=np.uint8)\n"
    "                _hi = np.array([min(255, _b + CHAT_COLOR_DIST), min(255, _g + CHAT_COLOR_DIST), min(255, _r + CHAT_COLOR_DIST)], dtype=np.uint8)\n"
    "                _mask = cv2.bitwise_or(_mask, cv2.inRange(map_bgr, _lo, _hi))\n"
    "            _n, _lab, _st, _ce = cv2.connectedComponentsWithStats(_mask, 8)\n"
    "            _excl = float(getattr(self, '_SELF_DOT_EXCL_PX', 4))\n"
    "            for _k in range(1, _n):\n"
    "                if int(_st[_k, cv2.CC_STAT_AREA]) < CHAT_DOT_GATE_MIN_PX:\n"
    "                    continue\n"
    "                _cx, _cy = float(_ce[_k][0]), float(_ce[_k][1])\n"
    "                if self_dot is not None and abs(_cx - float(self_dot[0])) <= _excl and abs(_cy - float(self_dot[1])) <= _excl:\n"
    "                    continue\n"
    "                _out.append((_cx, _cy))\n"
    "        except Exception:\n"
    "            return _out\n"
    "        return _out\n"
    "\n"
    "    def _update_other_players(self, map_bgr, self_dot):\n"
    "        \"\"\"[由 _minimap_loop 500ms 触发; 玩家光点不需快, 正常检测即可] 计数 + 分层。\n"
    "        写 self._other_players=[{'x','y','layer'(台id或None)}...] 与 self._other_player_layer_count={层台id:人数}。\n"
    "        分层唯一口径 _pf_of_dot。没检到 → 空(当没有玩家)。\"\"\"\n"
    "        try:\n"
    "            _dots = self._detect_other_player_dots(map_bgr, self_dot)\n"
    "            _lst, _cnt = [], {}\n"
    "            for (x, y) in _dots:\n"
    "                _pf = self._pf_of_dot((x, y))\n"
    "                _lid = _pf.get('id') if isinstance(_pf, dict) else None\n"
    "                _lst.append({'x': x, 'y': y, 'layer': _lid})\n"
    "                if _lid is not None:\n"
    "                    _cnt[_lid] = _cnt.get(_lid, 0) + 1\n"
    "            self._other_players = _lst\n"
    "            self._other_player_layer_count = _cnt\n"
    "        except Exception:\n"
    "            self._other_players = []\n"
    "            self._other_player_layer_count = {}\n"
    "\n"
)
assert src.count(ANCHOR1) == 1, "锚点①(_chat_cancel_pick_color)命中%d次" % src.count(ANCHOR1)
src = src.replace(ANCHOR1, NEW_FN + ANCHOR1, 1)

# ── 改2: _minimap_loop 内 500ms 节流调用(复用已抓的 _frame, 自发光点检测后) ──
ANCHOR2 = (
    "                    _frame = np.array(_sct.grab(_mon))[:, :, :3]\n"
    "                    _pdot = self.find_player_dot(_frame)\n"
    "                    _now_kf = int(time.time() * 1000)\n"
)
NEW_CALL = (
    "                    _frame = np.array(_sct.grab(_mon))[:, :, :3]\n"
    "                    _pdot = self.find_player_dot(_frame)\n"
    "                    _now_kf = int(time.time() * 1000)\n"
    "                    # ★[2026-11-15 Stage2 用户定稿] 其它玩家光点【不需快】: 复用本帧(不另截图), 500ms一次;\n"
    "                    #   自发光点仍每帧100fps(上梯用)不动。计数/分层结果写 self._other_players/_other_player_layer_count。\n"
    "                    if (_now_kf - getattr(self, '_other_player_scan_t', 0)) >= 500:\n"
    "                        self._other_player_scan_t = _now_kf\n"
    "                        try:\n"
    "                            self._update_other_players(_frame, _pdot)\n"
    "                        except Exception:\n"
    "                            pass\n"
)
assert src.count(ANCHOR2) == 1, "锚点②(_minimap_loop抓帧)命中%d次" % src.count(ANCHOR2)
src = src.replace(ANCHOR2, NEW_CALL, 1)

# ── 改3: __init__ 新字段(接在 _chat_player_dot_boxes 那行后, 保证存在) ──
ANCHOR3 = "        self._chat_player_dot_boxes = []   # 玩家光点取色槽热区[(槽号,x,y,w,h)]，每帧重算\n"
NEW_INIT = (
    "        self._chat_player_dot_boxes = []   # 玩家光点取色槽热区[(槽号,x,y,w,h)]，每帧重算\n"
    "        # ★[2026-11-15 Stage2] 其它玩家光点计数/分层(_minimap_loop 500ms 刷新); 空=当没有玩家\n"
    "        self._other_players = []           # [{'x','y','layer':台id或None}, ...] 小地图块坐标\n"
    "        self._other_player_layer_count = {} # {台id(层): 该层其它玩家数}\n"
    "        self._other_player_scan_t = 0       # 上次扫描时间戳ms\n"
    "        self._SELF_DOT_EXCL_PX = 4          # 排除自身光点的像素半径\n"
)
assert src.count(ANCHOR3) == 1, "锚点③(__init__字段)命中%d次" % src.count(ANCHOR3)
src = src.replace(ANCHOR3, NEW_INIT, 1)

io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK Stage2: 新增整图其它玩家检测(计数+分层)+500ms复用本帧调用; 自发光点100fps不动, 现流程无读取→零行为变化")
