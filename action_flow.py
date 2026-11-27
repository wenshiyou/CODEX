# -*- coding: utf-8 -*-
"""动作录制回放器 · 数据层（动作段 / 图片模板 / 流程节点图）
2026-10-20 新建（方案 v4 的 S1）。只做 json 存取与编号规则，不碰 UI、不碰游戏。

编号规则（用户 2026-10-20 16:27 定案）：
- 段/模板按创建顺序编号 1..N，**不做手动排序**；
- 删除中间项后自动重排保证编号连续 → 主面板「录制一/二/三」永远显示 1/2/3 号。
流程（flows）每套带名字，供主面板/别的功能按名字引用。
"""
import os
import json
import time

_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
ACTION_RECORDS_FILE = os.path.join(_DATA_DIR, "action_records.json")
ACTION_TPL_DIR = os.path.join(_DATA_DIR, "action_tpl")

_SCHEMA_VERSION = 4


class ActionFlowStore(object):
    """data/action_records.json 的读写门面。单实例，UI 侧持有一个。"""

    def __init__(self, path=None):
        self.path = path or ACTION_RECORDS_FILE
        self.data = {"version": _SCHEMA_VERSION, "segments": [], "templates": [], "flows": []}
        self.load()

    # ---------------- 基础存取 ----------------
    def load(self):
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fp:
                d = json.load(fp)
            if isinstance(d, dict):
                for k in ("segments", "templates", "flows"):
                    if isinstance(d.get(k), list):
                        self.data[k] = d[k]
            print("[动作录制] 已加载 %d 段 / %d 模板 / %d 套流程" % (
                len(self.segments()), len(self.templates()), len(self.flows())))
        except Exception as e:
            print("[动作录制] 配置加载失败(按空表继续):", e)
        self._renumber()

    def save(self):
        self._renumber()
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as fp:
                json.dump(self.data, fp, ensure_ascii=False, indent=1)
            return True
        except Exception as e:
            print("[动作录制] 保存失败:", e)
            return False

    def _renumber(self):
        """删除后重排：段/模板 id 恒为 1..N；flow 补 id。"""
        for key in ("segments", "templates"):
            lst = self.data.get(key) or []
            for i, it in enumerate(lst):
                it["id"] = i + 1
        for i, f in enumerate(self.data.get("flows") or []):
            if not f.get("id"):
                f["id"] = "f%d" % (i + 1)

    # ---------------- 动作段 ----------------
    def segments(self):
        return self.data.get("segments") or []

    def get_segment(self, sid):
        for s in self.segments():
            if s.get("id") == sid:
                return s
        return None

    def segment_name(self, sid):
        s = self.get_segment(sid)
        return (s or {}).get("name") or ""

    def add_segment(self, name="", win_w=0, win_h=0):
        seg = {"id": 0, "name": name or "", "win_w": int(win_w or 0), "win_h": int(win_h or 0),
               "actions": [], "created": time.strftime("%Y-%m-%d %H:%M:%S")}
        self.data.setdefault("segments", []).append(seg)
        self._renumber()
        return seg["id"]

    def rename_segment(self, sid, name):
        s = self.get_segment(sid)
        if s is not None:
            s["name"] = name or ""

    def delete_segment(self, sid):
        self.data["segments"] = [s for s in self.segments() if s.get("id") != sid]
        self._renumber()

    def move_segment(self, sid, new_pos):
        """把第 sid 段移动到第 new_pos 位(0基)。用于"录制管理"里的排序(上移/下移)。
        [2026-10-22 新增] 段 id 恒为 1..N(见 _renumber)，所以按【列表下标】移动再重新编号。
        返回 True=移动成功 / False=参数非法或段不存在。"""
        _lst = self.segments()
        _idx = None
        for _i, _s in enumerate(_lst):
            if _s.get("id") == sid:
                _idx = _i
                break
        if _idx is None:
            return False
        try:
            _to = int(new_pos)
        except (TypeError, ValueError):
            return False
        _to = max(0, min(_to, len(_lst) - 1))
        if _to == _idx:
            return True
        _item = _lst.pop(_idx)
        _lst.insert(_to, _item)
        self.data["segments"] = _lst
        self._renumber()
        return True

    def set_segment_actions(self, sid, actions, win_w=0, win_h=0):
        s = self.get_segment(sid)
        if s is None:
            return False
        s["actions"] = actions or []
        if win_w:
            s["win_w"] = int(win_w)
        if win_h:
            s["win_h"] = int(win_h)
        return True

    # ---------------- 图片模板 ----------------
    def templates(self):
        return self.data.get("templates") or []

    def get_template(self, tid):
        for t in self.templates():
            if t.get("id") == tid:
                return t
        return None

    def add_template(self, name="", file="", threshold=0.9, match_frames=2, search_rect=None, kind=""):
        tpl = {"id": 0, "name": name or "", "file": file or "",
               "threshold": float(threshold), "match_frames": int(match_frames),
               "search_rect": search_rect, "kind": kind or ""}
        self.data.setdefault("templates", []).append(tpl)
        self._renumber()
        return tpl["id"]

    def rename_template(self, tid, name):
        t = self.get_template(tid)
        if t is not None:
            t["name"] = name or ""

    def delete_template(self, tid):
        self.data["templates"] = [t for t in self.templates() if t.get("id") != tid]
        self._renumber()

    # ---------------- 流程（节点图） ----------------
    def flows(self):
        return self.data.get("flows") or []

    def get_flow(self, fid):
        for f in self.flows():
            if f.get("id") == fid:
                return f
        return None

    def new_flow(self, name=""):
        """建一套最小流程：开始 → 结束（用户往里加框拉线）。"""
        fid = "f%d" % (len(self.flows()) + 1)
        while self.get_flow(fid) is not None:
            fid += "x"
        flow = {"id": fid, "name": name or ("流程%d" % (len(self.flows()) + 1)),
                "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                "nodes": [
                    {"id": "n1", "type": "start", "x": 60, "y": 300, "title": "开始"},
                    {"id": "n2", "type": "end", "x": 500, "y": 300, "title": "结束"},
                ],
                "edges": [{"from": "n1", "port": "out", "to": "n2"}]}
        self.data.setdefault("flows", []).append(flow)
        return flow

    def delete_flow(self, fid):
        self.data["flows"] = [f for f in self.flows() if f.get("id") != fid]

    def save_flow(self, fid, name, nodes, edges):
        f = self.get_flow(fid)
        if f is None:
            f = self.new_flow(name)
            fid = f["id"]
        f["name"] = name or f.get("name") or ""
        f["nodes"] = nodes
        f["edges"] = edges
        return fid


# ==================== 动作录制器（纯逻辑，不依赖 win32，可在无GUI环境单测）====================
REC_MAX_MS = 5 * 60 * 1000        # 单次录制上限 5 分钟
REC_MAX_ACTIONS = 2000            # 单次上限 2000 条动作


class ActionRecorder(object):
    """把钩子事件转成一段动作（坐标=游戏窗口客户区，项目铁律：不用屏幕绝对坐标）。
    用法：start() → 每帧 feed_key/feed_mouse → stop() 取 actions。
    不录鼠标移动（用户2026-10-20定案：只录点击+滚轮，回放不乱跑）。
    鼠标按下抬起合并成一条 click（回放内部就是 down+up 连发，录两遍没意义）。"""

    def __init__(self, win_left=0, win_top=0, max_ms=REC_MAX_MS, max_actions=REC_MAX_ACTIONS,
                 win_w=0, win_h=0):
        self.win_left = int(win_left)
        self.win_top = int(win_top)
        self.win_w = int(win_w or 0)
        self.win_h = int(win_h or 0)
        self.max_ms = int(max_ms)
        self.max_actions = int(max_actions)
        self.actions = []
        self.t0 = None
        self.pressed = set()
        self._lb_down = None
        self.stop_reason = ""

    # ---------- 生命周期 ----------
    def start(self, win_left=None, win_top=None, now_ms=None):
        if win_left is not None:
            self.win_left = int(win_left)
        if win_top is not None:
            self.win_top = int(win_top)
        self.actions = []
        self.pressed = set()
        self._lb_down = None
        self.stop_reason = ""
        self.t0 = int(now_ms if now_ms is not None else _now_ms())

    def set_win_size(self, w, h):
        self.win_w = int(w or 0)
        self.win_h = int(h or 0)

    def elapsed(self, now_ms=None):
        if self.t0 is None:
            return 0
        return int((now_ms if now_ms is not None else _now_ms()) - self.t0)

    def full(self, now_ms=None):
        """是否达到上限（时长/条数），调用方据此停录。"""
        return (self.elapsed(now_ms) >= self.max_ms) or (len(self.actions) >= self.max_actions)

    # ---------- 事件入口 ----------
    # [2026-10-22] 动作录制控制键：F11=开始/停止录制。
    #   这个键【绝不能录进动作里】(录完回放时会多按一次F11 = 多停一次录制)。
    #   钩子是全键模式(all_keys=True)，F11 一定会进来 → 必须在这里挡掉。
    CONTROL_KEYS = {0x7A}   # VK_F11

    def feed_key(self, vk, down, now_ms=None):
        if self.t0 is None:
            return
        vk = int(vk)
        if vk in self.CONTROL_KEYS:
            return          # 录制控制键不录
        if down:
            if vk in self.pressed:      # 按下重复（系统抖动）不重复录
                return
            self.pressed.add(vk)
        else:
            if vk not in self.pressed:  # 没按下过就松开=噪声，丢
                return
            self.pressed.discard(vk)
        self._push({"t": self._t(now_ms), "type": "key", "vk": vk, "down": bool(down)}, now_ms)

    def feed_mouse(self, kind, sx, sy, extra=0, now_ms=None):
        """sx/sy = 屏幕绝对坐标；内部换算成窗口客户区坐标。"""
        if self.t0 is None:
            return
        cx = int(sx) - self.win_left
        cy = int(sy) - self.win_top
        # 只录游戏窗口内的点击：点工作台/主面板那些不算（顺带避免"点录制按钮结束"那次自录）
        if self.win_w > 0 and self.win_h > 0:
            if not (0 <= cx < self.win_w and 0 <= cy < self.win_h):
                return
        if kind == "lb_down":
            # 记下"按下点+按下时刻"，抬起时才落一条 click（t 用按下时刻=用户真正动手的时刻）
            self._lb_down = (cx, cy, self._t(now_ms))
            return
        if kind == "lb_up":
            # 若按下点没记到（按下发生在窗口外/录制前），用抬起点兜底
            pos = self._lb_down or (cx, cy, self._t(now_ms))
            self._lb_down = None
            self._push({"t": pos[2], "type": "mouse", "button": "left",
                        "x": pos[0], "y": pos[1]}, now_ms)
            return
        if kind in ("rb_down", "mb_down"):
            button = "right" if kind == "rb_down" else "middle"
            self._push({"t": self._t(now_ms), "type": "mouse", "button": button,
                        "x": cx, "y": cy}, now_ms)
            return
        if kind in ("rb_up", "mb_up"):
            return                            # 右/中键按下抬起合并成一条
        if kind == "wheel":
            if extra:
                self._push({"t": self._t(now_ms), "type": "wheel", "delta": int(extra)}, now_ms)
            return
        # move：默认不录（用户定案）

    # ---------- 收尾 ----------
    def finish(self):
        """停止：给所有还按着的键补一条"松开"（防录制中断残留按下态），返回动作列表。

        【2026-10-22 真机 bug 修复】原来只写了注释没实现：用户按住移动键(方向键)时点「结束」，
        钩子立刻拆→"松开"事件丢了→录到的只有"按下"没有"松开"→回放时键一直卡在按下态，
        人物不停在走（用户原话"播放是一直播不停…没法按停"）。现在按 pressed 集合补齐。"""
        self.stop_reason = "手动停止"
        if self.pressed:
            _now = self.elapsed()
            for _vk in sorted(self.pressed):
                self.actions.append({"t": _now, "type": "key", "vk": _vk, "down": False})
            self.pressed = set()
        return self.actions

    def _t(self, now_ms):
        return self.elapsed(now_ms)

    def _push(self, act, now_ms=None):
        if self.full(now_ms):
            self.stop_reason = "达到上限自动停止"
            return
        self.actions.append(act)


def _now_ms():
    import time as _t
    return int(_t.time() * 1000)
