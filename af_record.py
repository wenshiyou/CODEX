# -*- coding: utf-8 -*-
"""动作录制（极简重写版）2026-10-22

老版本 _af_* 有 72 个方法，6 轮修不好。这个文件是【彻底重写】：
  - 点面板「开始录」按钮 → 开始录制（起钩子收按键）
  - 按钮变成「结束录」→ 点一下 → 停止录制 → 弹起名窗口 → 保存
  - 不碰前台/焦点、不用 tk 窗口显示状态、不删老代码（怕动坏别的）

设计原则（新思维）：
  1. 点击检测【不依赖 cv2 鼠标回调】—— 用主循环 + GetAsyncKeyState 轮询左键，
     配合当前鼠标坐标判断点在哪个按钮上（物理按键检测，绝对可靠）
  2. 状态只存在【类属性】上，不用复杂的状态机/队列/线程间同步
  3. 钩子线程只做一件事：收按键 → 存列表。主循环轮询状态、做收尾
  4. 保存框：用项目现成的 _af_ask_text（tk），复用 _tk_root
"""
import os
import time
import threading
import queue
import ctypes
import ctypes.wintypes as wt

# ★用独立的 WinDLL 实例，不用 ctypes.windll.user32——
#   dt_main 已给那个实例设了 GetCursorPos.argtypes=[POINTER(它自己的POINT类)]，
#   跨模块传不同类型会 ArgumentError: expected LP_POINT。
#   这里用全新实例 + 自己声明 argtypes，和项目完全隔离。
_u32 = ctypes.WinDLL("user32", use_last_error=True)


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


_u32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
_u32.GetCursorPos.restype = ctypes.c_bool
_u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_u32.GetAsyncKeyState.restype = ctypes.c_short



# 键映射：只录常用键
VK_NAMES = {
    0x41: "a", 0x42: "b", 0x43: "c", 0x44: "d", 0x45: "e", 0x46: "f", 0x47: "g",
    0x48: "h", 0x49: "i", 0x4A: "j", 0x4B: "k", 0x4C: "l", 0x4D: "m", 0x4E: "n",
    0x4F: "o", 0x50: "p", 0x51: "q", 0x52: "r", 0x53: "s", 0x54: "t", 0x55: "u",
    0x56: "v", 0x57: "w", 0x58: "x", 0x59: "y", 0x5A: "z",
    0x30: "0", 0x31: "1", 0x32: "2", 0x33: "3", 0x34: "4", 0x35: "5",
    0x36: "6", 0x37: "7", 0x38: "8", 0x39: "9",
    0x20: "space", 0x0D: "enter", 0x10: "shift", 0x11: "ctrl", 0x12: "alt",
    0x09: "tab", 0x1B: "esc", 0x25: "left", 0x26: "up", 0x27: "right", 0x28: "down",
    0x70: "f1", 0x71: "f2", 0x72: "f3", 0x73: "f4", 0x74: "f5", 0x75: "f6",
    0x76: "f7", 0x77: "f8", 0x78: "f9", 0x79: "f10", 0x7A: "f11", 0x7B: "f12",
    0x08: "backspace", 0x2E: "delete", 0x21: "pageup", 0x22: "pagedown",
    0x23: "end", 0x24: "home", 0x2D: "insert",
}


class SimpleRecorder:
    """极简动作录制器：点开始→收按键→点停→存。"""

    def __init__(self, host):
        self.host = host              # MinimapRouteRecorder 实例
        self.active = False           # 录制中
        self.events = []              # [{t,vk,down}]
        self.t0 = 0.0
        self._thread = None
        self._stop = threading.Event()
        self._closing = False       # 已请求停止、等 tick 收尾
        self._q = queue.Queue()       # 线程→主循环的结果

    # ---------- 开始/停止 ----------
    def start(self):
        if self.active:
            return
        if getattr(self.host, "_running", False):
            self.host._af_toast("bot 正在跑，先点停止再录")
            return
        if not self.host.window_rect:
            self.host._af_toast("还没采集基点，请先到角色识别面板【基点采集】")
            return
        # ★[2026-10-23 用户定案·去绑定] 点「开始录」后，先在游戏窗口【定位基点】上真实
        #   【右键】单击一下 = 把游戏窗口激活到前台（真实单击是唯一稳的激活方式，
        #   SetForegroundWindow 常被前台锁挡）。必须排在起泵线程【之前】——钩子还没装，
        #   这一下不会进 events（用户明确不要让激活单击被录进动作）。
        #   为什么是「基点」不是「随机点」：基点是游戏内固定视觉特征(同人物特征里的
        #   基点/图标识别)，右击它=激活窗口且落点确定；随机点有被识别/误触风险。
        #   为什么是「右键」不是「左键」：录的动作里没有右键(只录左键+键盘)，右键不会
        #   被录进去污染。为什么「去 hwnd 绑定」：绑定句柄那步已去掉(用户:绑定太危险)，
        #   基点位置由截图+模板匹配算出(window_rect)，不碰窗口句柄。
        #   host 没这个方法(老实例/单测)时静默跳过。
        try:
            _cb = getattr(self.host, "_af_activate_game", None)
            if callable(_cb):
                _cb()
        except Exception:
            pass
        self.active = True
        self._closing = False
        self.events = []
        self.t0 = time.time() * 1000.0
        self._stop.clear()
        self._thread = threading.Thread(target=self._pump, daemon=True, name="simple_rec")
        self._thread.start()
        self.host._af_toast("开始录制：去游戏里操作，点「结束录」停止")

    def stop(self):
        """请求停止：置停止标志。★注意 active 仍保持 True（按钮显示"结束录"），
        直到 tick() 拿到结果、真正收尾才清 —— 否则 tick 的 `if not active: return`
        会把结果跳掉，保存框就永远不弹。"""
        if not self.active:
            return
        self._stop.set()
        self._closing = True

    def toggle(self):
        """点按钮 = 录制中→停，否则→开始。"""
        if self.active:
            self.stop()
        else:
            self.start()

    # ---------- 钩子线程 ----------
    def _pump(self):
        try:
            from dt_main import GlobalHotkeyListener, GlobalMouseListener
            kl = GlobalHotkeyListener(all_keys=True)
            ml = GlobalMouseListener(with_move=False)
            # ★[2026-10-23 修·鼠标钩子从未安装]★
            #   原写法 `if not kl.install() or not ml.install():` —— `or` 是【短路求值】：
            #   键盘钩子装成功时 `not True` = False → 后半段【根本不执行】→ 鼠标钩子永远装不上
            #   → 录制期间所有鼠标点击/滚轮不进 events → 结束时 events 为空
            #   → 只弹"没录到任何动作，不保存"，保存窗口永远不出来（用户看到=点结束没反应）。
            #   现改成分别安装、再统一判定；失败信息带上是哪一个没装成。
            _ok_k = kl.install()
            _ok_m = ml.install()
            if not (_ok_k and _ok_m):
                try:
                    if _ok_k:
                        kl.uninstall()
                    if _ok_m:
                        ml.uninstall()
                except Exception:
                    pass
                # [2026-10-25取证]带上两个钩子的Win32错误码(键盘能装/鼠标装不上时用于对比定位)
                _err_k = getattr(kl, "last_err", -1)
                _err_m = getattr(ml, "last_err", -1)
                self._q.put({"ok": False,
                             # [B15·2026-10-23防封]文案改口径：原写"要用管理员权限启动"是错的。
                             # B6 已实测：普通权限(Medium/IsUserAnAdmin=False)下 WH_KEYBOARD_LL/WH_MOUSE_LL
                             # 都能装上并收到事件(句柄 0x8c0e67/0x91e0ec1，收到2个键盘事件)——
                             # 低级钩子 hMod=NULL、在本进程回调、不注入别的进程，不需要管理员。
                             # 装不上的真实原因通常是：①本进程没有消息循环/消息泵被卡住
                             # ②同一进程里重复装同类钩子冲突 ③句柄被提前 uninstall。
                             "err": "钩子装不上(键盘=%s err=%d / 鼠标=%s err=%d)——低级钩子不需要管理员权限，"
                                    "请重进一次录制；若仍失败请把 debug.log 发我"
                                   % (_ok_k, _err_k, _ok_m, _err_m)})
                return
            # 只录游戏窗口内的点击
            _wr = self.host.window_rect or {}
            wl = int(_wr.get("left", 0)); wt_ = int(_wr.get("top", 0))
            ww = int(_wr.get("width", 0)); wh = int(_wr.get("height", 0))
            # ★[2026-10-23 用户定案] 坐标以【窗口基点】为根(不相对窗口原点)。
            #   host._af_anchor_base_pos() 返回基点屏幕中心(由锚点模板匹配算出,无hwnd);
            #   无此方法/无基点→退回窗口原点(兼容未采基点/单测/老实例)。
            _bx, _by = wl, wt_
            _cb = getattr(self.host, "_af_anchor_base_pos", None)
            if callable(_cb):
                try:
                    _anc = _cb()
                    if _anc:
                        _bx, _by = int(_anc[0]), int(_anc[1])
                except Exception:
                    pass
            while not self._stop.is_set():
                kl.pump(); ml.pump()
                now = time.time() * 1000.0
                # 键盘
                try:
                    while True:
                        ev = kl.events.get_nowait()
                        vk, down = ev
                        self.events.append({"t": now - self.t0, "type": "key",
                                            "vk": int(vk), "down": bool(down)})
                except queue.Empty:
                    pass
                # 鼠标：只在游戏窗口内
                # ★事件格式是 tuple (kind, x, y, extra) —— 不是 dict！
                #   （老代码写成 ev.get("kind") → 'tuple' object has no attribute 'get'
                #     → 用户看到"录制失败: 录制线程异常"）
                # ★[2026-10-23 用户定案] 只录【鼠标左键】：右键/中键/滚轮一律不录；
                #   鼠标移动钩子侧本就 with_move=False 不收（见 dt_main.GlobalMouseListener），
                #   三层加在一起=录制内容只有"左键+键盘"两项。
                try:
                    while True:
                        ev = ml.events.get_nowait()
                        if not isinstance(ev, tuple) or len(ev) < 3:
                            continue
                        k, sx, sy = ev[0], int(ev[1]), int(ev[2])
                        extra = int(ev[3]) if len(ev) > 3 else 0
                        # 仍在游戏窗口内才录(窗口矩形判定;基点只是坐标根,不参与判定)
                        if ww > 0 and wh > 0 and not (wl <= sx < wl + ww and wt_ <= sy < wt_ + wh):
                            continue      # 点在窗口外，不录
                        if k in ("lb_down", "lb_up"):
                            # 以【窗口基点】为根存相对坐标(与回放端 _af_anchor_offset_const 闭环)
                            _cx = sx - _bx; _cy = sy - _by
                            self.events.append({"t": now - self.t0, "type": "mouse",
                                                "kind": k, "x": _cx, "y": _cy,
                                                "data": extra})
                except queue.Empty:
                    pass
                time.sleep(0.01)
            try:
                kl.uninstall(); ml.uninstall()
            except Exception:
                pass
            self._q.put({"ok": True, "events": list(self.events)})
        except Exception as e:
            try:
                self._q.put({"ok": False, "err": "录制线程异常: %s" % e})
            except Exception:
                pass

    # ---------- 主循环驱动 ----------
    def tick(self):
        """主循环每帧调：看录制是否结束 → 收尾。
        ★条件用 `active or _closing`：stop() 后 _stop 已置位但钩子线程还在拆钩子收尾，
          这期间 active 仍是 True，所以这里能正常拿到结果。"""
        if not (self.active or self._closing):
            return
        try:
            res = self._q.get_nowait()
        except queue.Empty:
            return
        self.active = False
        # ★[2026-10-23] 收尾三个出口必须写 debug.log：
        #   _af_toast 只走面板日志区、不进 debug.log → 失败时用户和排查的人都看不到原因，
        #   只能靠猜。这里每条出口打一笔，下次跑一眼就能区分
        #   「钩子装不上 / 录制期间没收到键鼠事件 / 弹窗了但界面没出来」。
        try:
            from dt_main import _debug_log as _log
        except Exception:
            def _log(_m):
                print(_m)
        if not res.get("ok"):
            _log("[新录制] 收尾: 录制失败 err=%s" % (res.get("err") or "未知"))
            self.host._af_toast("录制失败: %s" % (res.get("err") or "未知"))
            return
        n = len(res.get("events") or [])
        if not n:
            _log("[新录制] 收尾: events为空 → 不保存(录制期间没收到任何键鼠事件)")
            self.host._af_toast("没录到任何动作，不保存")
            return
        _log("[新录制] 收尾: events=%d 条 → 弹保存窗" % n)
        # 弹起名窗口（复用项目现成的 _af_ask_text，主线程 tk root）
        # ★[2026-10-23] force_own_root=True：自建 Tk + mainloop，不挂 _tk_root 的 Toplevel。
        #   挂 Toplevel 那条路实测窗口显示不出来（_tk_root 是 withdraw 的隐藏根），
        #   且 _af_ask_busy 靠 after+事件泵清，泵没跑到就永久卡死 → 保存窗永远出不来。
        self.host._af_ask_text("保存录制", "给这套动作起个名字（最多三套）：",
                               initial="动作%d" % (len(self.host._af_store.segments()) + 1),
                               parent=None, force_own_root=True,
                               on_done=lambda name: self._save(name, res["events"]))

    def _save(self, name, events):
        if not name:
            self.host._af_toast("已取消，本次录制的 %d 个动作没保存" % len(events))
            return
        if len(self.host._af_store.segments()) >= 3:
            self.host._af_toast("最多只能录三套，先删掉一套再录")
            return
        _sid = self.host._af_store.add_segment((name or "录制").strip(), 0, 0)
        self.host._af_store.set_segment_actions(_sid, list(events), 0, 0)
        self.host._af_store.save()
        self.host._af_toast("已保存第 %d 段「%s」%d 个动作" % (_sid, name, len(events)))

    # ---------- 面板上的按钮点击判定（主循环驱动，不走 cv2 回调） ----------
    # ★判定区改为"lie 页面板上半区"：用户实测点了 3 次全偏了
    #   （屏幕554,913 / 776,936 / 1818,20，而按钮只在 1457~1545, 797~828）
    #   86x25 的按钮太小太难点中 → 现在点面板这片区域都算"开始录/结束录"。
    #   真正的输入框/删除/播放由 _af_handle_mouse 优先处理，不会互相抢。
    # ★[2026-10-23 用户定案] 热区 = 按钮图【刚好大小】。
    #   按钮图 88x31，以入口框(34,754,86,25)为中心贴 → 占面板 (33,751)~(121,782)。
    #   只向外扩 3px 容差（防手抖），【不再放大】——
    #   用户原话「热区太大了，调一下，刚成刚好大小，不要因为点不上你就无限放大」。
    #   （历史：86x25→+26px→面板下半区461x200 都过大，会误触发行内输入框/删除/播放）
    HIT_BOX = (30, 748, 94, 37)      # (x0,y0,w,h) → 面板内 (30,748)~(124,785)

    def check_click(self, x, y):
        """每帧调：看左键是否点在「开始录/结束录」的宽判定区内 → 切换录制状态。
        返回 True=点中了（本次点击已被消费）。"""
        _hx, _hy, _hw, _hh = self.HIT_BOX
        if not (_hx <= x < _hx + _hw and _hy <= y < _hy + _hh):
            return False
        self.toggle()
        return True


# ---------- 主循环驱动的鼠标点击检测（替代 cv2 回调） ----------
# 之前 _on_mouse 回调不可靠（点不中/不触发）—— 改为：主循环每帧用
# GetAsyncKeyState(VK_LBUTTON) 检测左键按下瞬间，配合 GetCursorPos 拿屏幕坐标。
# 物理按键检测，不依赖任何窗口/事件队列，绝对可靠。
class MouseClickWatcher:
    """主循环每帧调：检测"左键按下瞬间"，算出它点在哪个 cv2 面板按钮上。"""

    VK_LBUTTON = 0x01

    def __init__(self, host):
        self.host = host
        self._was = False      # 上一帧左键状态

    def tick(self):
        """返回 (是否新按下, 屏幕x, 屏幕y)；没按下返回 (False, 0, 0)。"""
        pressed = bool(_u32.GetAsyncKeyState(self.VK_LBUTTON) & 0x8000)
        new_press = pressed and not self._was
        self._was = pressed
        if not new_press:
            return (False, 0, 0)
        pt = POINT()
        if not _u32.GetCursorPos(ctypes.byref(pt)):
            return (False, 0, 0)
        return (True, pt.x, pt.y)
