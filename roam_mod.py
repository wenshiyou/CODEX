# -*- coding: utf-8 -*-
"""巡路模块(用户2026-11-12定): 巡路【整体】在这里, dt_main 只留转发壳。

纪律:
 1. 目标只能外部给(via `set_goal`): B线程锁怪目标('monster') 或 归位目的地('dest')；
    巡路自己不允许挑目标(旧的 _offtable 自选怪 / _roam_target_mx 自选巡游X 已删)。
 2. 下方 7 个巡路方法 = 从 dt_main 整段原文搬迁(含注释), 方法体里 `self` 就是 bot,
    所以 `self._xxx` 语义完全不变; 引用的 dt_main 模块级常量/函数用显式 import 引入。
 3. 对外只认: `tick(now)` / `set_goal(...)` / `clear_goal()` / `state()` / `goal()`。

调用方(dt_main 主循环/归位线程) 只通过本模块接口, 不再直接摸 `_roam_*` 方法。
"""
import os
import time
import hashlib
import traceback   # ★[2026-11-14] 只给 _roam_exec_tick 的异常诊断打栈用(钉 bool.lower 崩溃点)

from dt_main import (
    PURPLE_K_DEFAULT,
    ROAM_ARRIVE_MAP_PX,
    ROAM_MIN_SIDE_PX,
    TP_COOLDOWN_MS,
    VK_LEFT,
    VK_RIGHT,
    _debug_log,
    route_files,
)
import roam as _rm

# ==== 对外接口 ====
GOAL_MON = "monster"          # 目标=怪(B线程锁怪给出的屏幕坐标→地图坐标)
GOAL_DEST = "dest"            # 目标=目的地坐标(归位/外部指定)
BRANCH_PRI = {"跨台": 4, "巡坐标": 3, "巡游": 1}   # ★[2026-11-15 用户「把巡怪删除了」] 巡怪一档已撤:
#   同层(怪与人同一条编号绿线)不需要路径 —— 锁到就直接打; 要跨台/上梯的怪由 43721 那条
#   feed('跨台', 怪坐标) 交给【坐标巡路】算路。所以"巡怪"这条腿既不再下发, 也不参与仲裁。
# ★★[2026-11-14 用户「放大 锁怪 生成路径 跨层, 就这四条上分析哪一条被关了」·实测根因]
#   原来跨台与掉台归位共用 '巡坐标' 这一档 → feed 同优先级即刻覆盖(roam_mod:89 的 >=),
#   而 _fall_off_confirmed 要求【连续2秒不在任何勾选绿线】才算掉台(dt_main:38697) —— 跨台途中
#   人正在梯子上/两台之间, 必然满足 → 归位每帧把目标换成"本台最近绿线点", 跨台坐标活不过2秒。
#   真机 23:30:14~23:34:55 一段: [平台复核]交坐标 31 条、已到对面→放大 21 条、生成路径 50 次,
#   但 掉台归位接管→巡游复位 40 次 / 清目标 原因=掉台归位·起跳 10 次, cross_down(真跨层) 0 条。
#   拆成独立一档(4)后: 跨台途中不再被归位顶掉; 反过来跨台到达/清目标后, 归位照常接管(3<4 只在
#   当前就是跨台时不让位, 降级仍需连续 BRANCH_HOLD_N 帧)。
BRANCH_HOLD_N = 3             # 降级/清空需连续帧数(去抖)

STATE_IDLE = "idle"
STATE_MOVING = "moving"
STATE_WAIT = "waiting"        # 已收到目标、还没算出规划(与「无目标」区分开)


class RoamModule(object):
    """巡路整体模块: 一个 tick 入口 + 外部目标两路来源。"""

    def __init__(self, bot):
        self.b = bot

    # ---- 目标(只由外部写) ----
    def set_goal(self, kind, pos, src=""):
        """外部下发目标。kind=GOAL_MON/GOAL_DEST; pos=(地图x, 地图y)。src 仅日志用。"""
        b = self.b
        _new = (kind, (float(pos[0]), float(pos[1])), str(src or ""))
        _old = getattr(b, "_roam_goal_ext", None)
        # 同目标幂等: 完全相同的(kind/src/±2px内坐标)不重发 → 不递增版本、不复位段号、不重规划。
        # 依据: set_goal 原来无条件 _roam_goal_ver+=1 + _roam_seg=1, 而调用方多按帧调用;
        #   同目标每帧重发会让执行器每帧从第1段重来(段号复位+强制重规划)=原地抖动。
        if (_old is not None and len(_old) >= 3 and _old[0] == kind
                and str(_old[2] or "") == _new[2]
                and abs(float(_old[1][0]) - _new[1][0]) <= 2.0
                and abs(float(_old[1][1]) - _new[1][1]) <= 2.0):
            return True
        b._roam_goal_ext = _new
        b._roam_goal_ver = int(getattr(b, "_roam_goal_ver", 0) or 0) + 1
        b._roam_arrived_goal = None
        b._roam_seg = 1
        # ★★[2026-11-13 用户「状态栏加上 开始坐标巡路 / 到达坐标」] 只认【巡坐标】支线:
        #   dest 目标且来源不带"巡游"(巡游支线由 _roam_phase_log 自己报开始/结束)。
        try:
            if kind == GOAL_DEST and "巡游" not in _new[2]:
                b._state_log("开始坐标巡路")
        except Exception:
            pass
        return True

    # ---- 唯一仲裁入口(四支: 跨台 / 掉台归位·切下层 / 锁怪 / 巡游坐标) ----
    def branch(self):
        """当前锁存的分支名('fall'/'monster'/'dest'), 无则 None。"""
        return getattr(self.b, "_roam_branch", None)

    def feed(self, br, pos=None, src=""):
        """一帧一次喂候选, 由模块判优先级+去抖, 返回 (当前分支, 是否切换)。

        优先级: 跨台(锁到别台怪交来的坐标,4) > 巡坐标(掉台归位/切下层,3) > 巡怪(2) > 巡游(1)。
        升级立即生效;
        降级或清空需连续 BRANCH_HOLD_N 帧(判据在阈值附近抖动时不换目标);
        同分支同坐标由 set_goal 幂等吸收, 不重置段号。
        """
        b = self.b
        cur = getattr(b, "_roam_branch", None)
        _pri = BRANCH_PRI.get(br, 0)
        _cpri = BRANCH_PRI.get(cur, 0)
        if br is not None and _pri >= _cpri:
            b._roam_branch_n = 0
            _sw = (cur != br)
            b._roam_branch = br
            if pos is not None:
                _trc("0c-谁在下发目标", br=br, src=src, pos=pos); self.set_goal(GOAL_DEST, pos, src)
            return br, _sw
        _n = int(getattr(b, "_roam_branch_n", 0) or 0) + 1
        b._roam_branch_n = _n
        if _n < BRANCH_HOLD_N:
            return cur, False
        b._roam_branch_n = 0
        _prev = cur
        b._roam_branch = br
        if br is None:
            if self.goal() is not None:
                self.clear_goal("仲裁:无候选")
        elif pos is not None:
            _trc("0c-谁在下发目标", br=br, src=src, pos=pos); self.set_goal(GOAL_DEST, pos, src)
        return br, (_prev != br)

    def clear_goal(self, why=""):
        b = self.b
        b._roam_goal_ext = None
        b._roam_goal_ver = int(getattr(b, "_roam_goal_ver", 0) or 0) + 1
        # ★[2026-11-14 拨乱反正] 接管中(上梯/下跳未收尾)【不清规划、不清段号、不松键】:
        #   这份规划是"我正走在第几段"的唯一依据, 段号一清零、爬梯状态机的到顶推段就无处可推,
        #   人就会挂在梯上没人管(合并前主循环每帧都驱动, 所以清了对它没影响 —— 那是巧合不是设计)。
        #   目标恢复后 _roam_tick 照常重算, 接管结束时执行器自己会把段号归 1。
        # ★★[2026-11-21 用户「路径没用了要随时清掉: 跳过这一段/刚开启还没动就取消巡路」·判据收窄]
        #   上面这条保护原本用 _climb_in_progress(=状态机非none 【或】段号>=0) 判"接管中"。
        #   "或段号>=0"是多余的一半, 而且有害: 状态机已经归 none(人早已不在梯上/不在跳)时,
        #   段号还留在身上 → 保护以为"接管还在" → 规划、段号一起不清 → 作废的路径一直挂着,
        #   下一次接管还会拿这份旧规划当"我在第几段"的依据。25 个 clear_goal 调用点全受影响
        #   (combat_core '有怪直接打'/'巡游前关巡路'/'有锁→停巡游'、dt_main '起跳前被范围内怪打断' 等)。
        #   现在只认一个真事实源: 垂直动作还在不在身上(_climb_state != none) —— 在, 就照旧留规划留段号
        #   (收尾要用它, 一个字不改原意); 不在, 就把这一趟的规划/段号/接管句柄一次作废, 不留残。
        if str(getattr(b, '_climb_state', 'none') or 'none') == 'none':
            b._roam_shadow_plan = None
            b._roam_shadow_goal = None
            b._roam_seg = 1
            b._roam_p2_seg = -1          # 接管句柄同批作废: 作废旧段号却留着旧句柄=半条腿
            b._roam_p2_ver = -1
        # ★[2026-11-14 拨乱反正·第4条] 与 set_goal(第71行) 对称: 清目标必须同时清"到达标志"。
        #   原来不清 → 残留上一次到达的点, 而 dt_main 的跨台让位闸/归位让位闸
        #   判据是 `_roam_arrived_goal is None`(="跨台腿还没走到头") → 清过目标之后再喂跨台坐标目标
        #   (现唯一来源 '主线选平台跨台'; 旧 '锁别台怪→巡路过去' 直下发已于 2026-11-16 物理删除)
        #   会被当成【已到达】, 让位失效、掉台归位也不让位,
        #   表现就是"该跨台时不跨、该归位时抢不动"。(方案文档把它判成"实际无害", 判轻了)
        b._roam_arrived_goal = None
        self._exec_release(why or "无目标")
        return True

    def goal(self):
        return getattr(self.b, "_roam_goal_ext", None)

    def state(self):
        b = self.b
        if getattr(b, "_roam_goal_ext", None) is None:
            return STATE_IDLE
        if getattr(b, "_roam_shadow_plan", None) is None:
            return STATE_WAIT
        return STATE_MOVING

    # ---- 下跳组件(本模块的一部分) ----
    def descend(self):
        """下跳组件单例: `start/tick/state` 原样, 底层仍是 _enter_descend/_climb_state_machine。"""
        _d = getattr(self.b, '_descend_comp', None)
        if _d is None:
            _d = Descend(self.b)
            self.b._descend_comp = _d
        return _d

    # ---- 唯一 tick 入口 ----
    def tick(self, now_ms):
        """一帧: 无目标且没在接管 = 松键返回False; 有目标=算路+走;
        ★[2026-11-14] 【接管中(上梯/下跳没收尾)即使没有目标也必须继续驱动】——
        以前这里只看"有没有目标", 与 _roam_tick 里两道同样的闸门一起,
        把合并前主循环那 3 处驱动点删掉后留下的空缺变成了死锁(详见 _roam_tick 注释)。"""
        b = self.b
        if getattr(b, "_roam_goal_ext", None) is None and not _climb_in_progress(b):
            if getattr(b, "_roam_exec_vk", None):
                self._exec_release("无目标")
            return False
        return _roam_tick(b, now_ms)

    # ---- 内部转发(名字保持与 dt_main 原方法一致, 方便对照) ----
    def end(self):
        return _roam_end(self.b)

    def has_enemy(self, now_ms=None):
        return _roam_has_enemy(self.b, now_ms)

    # ★[2026-11-14 拨乱反正] 这里原有 shadow_tick()/exec_tick() 两个转发壳:
    #   f7219e7d 把巡路搬进本模块时, dt_main 的调用改成了统一走 tick(), 这两个【一个调用点都没留下】
    #   (全项目 grep 只剩它们自己的 def 行; 模块内部用的是 _roam_shadow_tick/_roam_exec_tick 本体)。
    #   留着比删掉更坏: 下一个读代码的人会以为"还能单独驱动影子规划/执行器", 照着调一次,
    #   结果绕开 tick 的接管闸门(见 _roam_tick 里 _climb_in_progress 那段) —— 正是这批问题的老配方。
    #   旧实现要参照就走 git 历史, 不在代码里留尸体。

    def _exec_release(self, why=None):
        return _roam_exec_release(self.b, why)

    def _drop_seg(self, seg, plan, why, exc=None):
        return _roam_drop_seg(self.b, seg, plan, why, exc)


# ===== 下跳组件(原 descend_mod.py 整体并入; 逻辑一字未改) =====
DESC_IDLE = "idle"
DESC_RUNNING = "running"
DESC_DONE = "done"
DESC_TO_LADDER = "to_ladder"

class Descend(object):
    """下跳组件(巡路模块的一部分, 用户2026-11-12「下跳直接打进巡路模块」): 下跳封装：一层薄壳，把成熟的下跳机制包成"一个模块、一个入口"。"""

    def __init__(self, bot):
        self._bot = bot
        self._active = False
        self._t0 = 0
        self._n = 0          # 本次下跳被 tick 驱动了多少帧(仅诊断)
        self._src = ""       # 本次下跳是谁发起的(巡路/掉台归位/选台跨层/下层怪横跳下台)
        self._roam_n = 0     # ★[2026-11-12 用户「巡路第一次下跳/第二次下跳」] 同一趟巡路内连续下跳序号
        self._roam_n_ver = -1  # 归属的巡路规划版本: 换一趟巡路(版本变)才重新从 1 数

    # ---------- 入口 ----------
    def start(self, px, py, now_ms, target_x=None, target_y=None, src=""):
        """要下跳就调这里（原 `_enter_descend` 的全部语义原样保留）。
        target_x/target_y 不传时用当前光点，行为与打怪侧"原地先下跳"一致。
        src=发起方(2026-11-12 用户「这些过程要单独打印出来」): 日志一律在这里出,
        真实判据=本函数确实被调用+目标Y确实取自当前/传入光点。"""
        b = self._bot
        try:
            _tx = float(px if target_x is None else target_x)
            _ty = float(py if target_y is None else target_y)
            b._enter_descend(_tx, _ty, float(px), float(py), now_ms)
        except Exception:
            self._active = False
            try:
                b._rlog("下跳发起失败(下行入口异常)", (0, 0, 220), log='exception')
            except Exception:
                pass
            return False
        self._active = True
        self._t0 = float(now_ms or 0)
        self._n = 0
        self._src = str(src or "")
        # ★[2026-11-12 用户「下跳 / 巡路第一次下跳…要单独打印」] 唯一出口出一行"发起",
        #   判据=下行入口已真的被调起(上面没抛异常), 不做任何推测。
        try:
            if self._src == "巡路":
                # ★★[2026-11-12 用户「巡路第一次下跳·第二次下跳…」] 序号口径 = **同一趟巡路内**
                #   第几次下跳; 一趟巡路换了新规划(_roam_plan_ver 变)才重新从 1 数。
                #   落地成功不清零(原来那样每趟都显示"第1次", 用户要看的是这一趟走到第几次下跳)。
                _ver = int(getattr(b, '_roam_plan_ver', 0) or 0)
                if _ver != self._roam_n_ver:
                    self._roam_n_ver = _ver
                    self._roam_n = 0
                self._roam_n += 1
        except Exception:
            pass
        return True

    # ---------- 每帧驱动 ----------
    def tick(self, px, py, now_ms):
        """推进一帧。返回当前状态常量（见模块头）。
        下跳本体仍 `_climb_state=='descend'` → 原样调 `_climb_state_machine`（它就是下行状态机）。
        状态已不是 descend：区分「它自己转走梯子」和「下跳结束」两种结果，让调用方按需接手。"""
        b = self._bot
        if not self._active:
            return DESC_IDLE
        _st = getattr(b, "_climb_state", "none")
        if _st == "descend":
            try:
                b._climb_state_machine(float(px), float(py), now_ms)
            except Exception:
                self._active = False
                return DESC_DONE
            self._n += 1
            _st2 = getattr(b, "_climb_state", "none")
            if _st2 == "descend":
                return DESC_RUNNING
            if _st2 == "to_ladder":
                self._active = False
                return DESC_TO_LADDER
            self._active = False
            return DESC_DONE
        # 进 start 后第一帧就已经不在 descend（入口内部失败/被别处重置）
        self._active = False
        return DESC_TO_LADDER if _st == "to_ladder" else DESC_DONE

    # ---------- 结果 ----------
    def state(self):
        """当前状态：idle/running/done/to_ladder（不推进，只看）。"""
        if not self._active:
            return DESC_IDLE
        _st = getattr(self._bot, "_climb_state", "none")
        if _st == "descend":
            return DESC_RUNNING
        return DESC_TO_LADDER if _st == "to_ladder" else DESC_DONE

    def active(self):
        return bool(self._active)

    def stop(self):
        """放弃本次下跳（只清本模块的"在跑"标志；下跳状态机本身由调用方/主线复位）。"""
        self._active = False


# ===== 以下为从 dt_main 整段搬迁的巡路方法体(原文, 含注释; self=bot) =====
# ---- 巡路一帧(整体模块内部实现; 用户2026-11-12 定: 目标只能外部给) ----


def _combat_act(b, word, key):
    """★★[2026-11-13 用户「打怪那里只留[动作清单]」] 补出来的动作出口统一由此发,
    1 秒限频, 走 _ulog('动作') → 打怪栏白名单; 不改任何判定/发键。"""
    try:
        b._ulog('动作', word, key='act|' + key, ttl_ms=1000)
    except Exception:
        pass

def _state_coord_done(b):
    """★★[2026-11-13 用户「开始坐标巡路 / 到达坐标」] 到达事件唯一出口:
    只在【巡坐标】支线真正走完时写一条状态栏; 巡游/巡怪不写。"""
    try:
        _g = getattr(b, "_roam_goal_ext", None)
        if _g and _g[0] == GOAL_DEST and "巡游" not in str(_g[2] or ""):
            b._state_log("到达坐标")
    except Exception:
        pass

def _roam_goal_cat(self):
    """★[2026-11-13 用户「一个是巡游 一个是巡坐标 还有一个是巡怪 三个」]
    巡路只有三个目标类型, 判断只看目标本身:
      巡怪   = goal.kind == monster      (B 线程锁怪给的怪坐标)
      巡游   = goal.kind == dest 且来源里带"巡游"(清台巡游/无怪巡游)
      巡坐标 = 其它 dest             (掉台归位/原地打怪 goto/定时休息/切下层…)
    返回 (key, tag, 动作名)。动作名=发起这条腿的那件事, 直接取 set_goal 的来源。"""
    try:
        _g = getattr(self, "_roam_goal_ext", None)
        if not _g:
            return ("none", "[巡路·无目标]", "无")
        _src = str(_g[2] or "") or "-"
        # ★[2026-11-15 用户「把巡怪删除了」] 原来这里 _g[0]==GOAL_MON 就归到"[巡怪支线] 追怪(锁怪下发)";
        #   巡怪不再是一条腿: 同层有怪=直接打(不出路径), 跨台/要上梯的怪=feed('跨台',怪坐标)走坐标巡路。
        #   所以下面只按来源分 巡游 / 巡坐标(含跨台), 不再产生"巡怪"这一类。
        if "巡游" in _src:
            return ("roam", "[巡游支线]", _src)
        return ("coord", "[巡坐标支线]", _src)
    except Exception:
        return ("coord", "[巡坐标支线]", "-")


def _roam_branch_log(self, cat, tag, act, state):
    """★★[2026-11-13 用户「巡路三支线怎么还是一起的 → 各自独立出口」]
    三条支线【各自独立前缀 + 各自独立限频记忆】, 互不串:
      _roam_branch_last_<cat> 一条支线一份, A 支线的状态不会被 B 支线覆盖,
      所以 A→B→A 时 A 只在自己状态真变了才再写一条, 不会跟着 B 一起刷。
    出口仍是项目唯一的 _debug_log, 不新建第二套日志器。"""
    try:
        _attr = "_roam_branch_last_" + str(cat)
        if str(state) == str(getattr(self, _attr, "") or ""):
            return
        setattr(self, _attr, str(state))
        _g = getattr(self, "_roam_goal_ext", None)
        _gs = "无" if not _g else "(%d,%d)" % (int(_g[1][0]), int(_g[1][1]))
        _debug_log("%s 动作=%s 目标=%s 段=%s 相位=%s %s"
                   % (tag, act, _gs, getattr(self, "_roam_seg", 0),
                      getattr(self, "_roam_phase", None), state))
    except Exception:
        pass


# ★★★[2026-11-14 临时插桩·用完就删] 巡路全链 TRACE —— 用户「所有和巡路相关的每一步都打上日志」
#   用途: 一眼看出卡在哪一步(下发?仲裁?算路?吸附?接管?让位?按键?)。
#   摘除方法: 全局搜 "ROAM_TRACE" 与 "[巡路TRACE]" 两处关键字, 删调用+本开关即可, 无其他耦合。
ROAM_TRACE = True


def _trc(step, **kw):
    """临时追踪日志: 只在 ROAM_TRACE=True 时打, 内容 = 步骤名 + 关键判据值快照。"""
    if not ROAM_TRACE:
        return
    try:
        _debug_log("[巡路TRACE] %s | %s" % (step, " ".join(
            "%s=%s" % (k, str(v)[:26]) for k, v in kw.items())))
    except Exception:
        pass


def _roam_tick(self, now_ms):
    """巡路一帧: 只看外部目标 `_roam_goal_ext`(set_goal 写入)。
    无目标 = 松键、不动作(返回 False), 绝不自己挑目标;
    有目标 = 算路(影子) + 走(执行器)。
    旧的"自己决定出发 / 自选巡游目标X / 到达后自停"整段已删:
    用户原话「目标不能巡路自己来定, 要不B线程给他的锁怪目标, 要不发归位时给他目的地」。"""
    _cat, _tag, _act = _roam_goal_cat(self)
    _trc("1-tick入口", goal=str(getattr(self, '_roam_goal_ext', None))[1:32], cat=_cat, tag=_tag,
         climb=getattr(self, '_climb_state', 'none'), p2=getattr(self, '_roam_p2_seg', -1),
         seg=getattr(self, '_roam_seg', 1),
         arrived=str(getattr(self, '_roam_arrived_goal', None))[1:18],
         has_plan=getattr(self, '_roam_shadow_plan', None) is not None)
    # ★★[2026-11-14 拨乱反正·第4档: 驱动点没迁移进来] 合并前(f7219e7d^) _climb_state_machine
    #   在主循环里另有 3 处每帧驱动(旧 39991/40034/40873) + 巡路执行器 1 处(旧 44850),
    #   合并后只保留了巡路这一条链, 而这条链原来【两道闸门都以"目标/规划还在"为前提】:
    #     无目标 → 松键 return False;  无规划 → 松键 return False
    #   于是"爬到一半目标被清(判死/丢锁/仲裁/归位接管…)"时, 挂在身上的 to_ladder/climbing/descend
    #   一帧都没人驱动: ↑ 还按着、人卡在梯中段、日志一条不出
    #   (debug.log 实证: 22:41:38 抓住后停 Y=77 达 14.9s 被横跳解卡掰出;
    #                 22:41:53 进"重试序列第1轮"后到 22:42:06 手动停止 全程静默)。
    #   驱动权唯一是对的(第八节第3条), 错的是把它绑在目标上 —— 现在只认"有没有接管在身上"。
    #   状态怎么收尾仍由 _climb_state_machine 自己那套小地图判据决定, 这里不碰任何上梯判据/按键时序。
    _climbing = _climb_in_progress(self)
    # ★★[2026-11-14 纠正我上一刀的过度限制(40588590)] 那一版把重算规划也写成
    #   `if not _climbing: _roam_shadow_tick(...)` → 后果实测: 23:22:45 还在"发键中",
    #   之后接管状态一滞留, 规划器永远不再运行 = 【目标点在、路径永远出不来】(23:22:48 起全线归零)。
    #   正确的切分是两件事各管各的:
    #     · 要不要算路径  → 只看"有没有目标"(本函数下面照常 shadow_tick, 不再被接管状态挡);
    #     · 谁来收尾接管  → 看"有没有接管在身"(_climb_in_progress), 它只决定【不早退/不清规划】。
    #   接管期间不换"正在走的段"这件事, 本来已由 _roam_plan_ver/_roam_p2_ver/_roam_seg_ver 和
    #   clear_goal 的保护负责, 不需要在这里再堵一层——两处堵同一件事就是我这次的多算一处。
    if getattr(self, '_roam_goal_ext', None) is None:
        if not _climbing:
            _roam_branch_log(self, "none", "[巡路·无目标]", "无", "松键(没有目标)")
            _roam_exec_release(self, "无目标")
            return False
        # 无目标但接管未完: 一律交给执行器把状态机走完(不松↑、不清段号, 由它自己判到顶/掉下)。
        # ★[2026-11-21 口径统一·修我这次自己踩的坑] 原来这里多挡一道"手里没规划就松键早退",
        #   与下方 441~445「算不出路但人还挂在梯上/下跳中 → 绝不能松键停摆, 继续驱动收尾」自相
        #   矛盾: 同一种"接管在身上、手里没规划"的局面, 有目标时继续驱动、无目标时却撒手, 人就会
        #   停在半空没人管。切下层这一路正是"先丢目标再动身", 不走继续驱动就第一帧之后没人 tick。
        #   执行器本来处理得了无规划: 接管分支 acts 为空 → 只跑 _climb_state_machine, 状态一归
        #   none 立刻 release 并收回挂着的段号, 不会留下尾巴。
        _roam_branch_log(self, _cat, _tag, _act, "发键中(接管收尾)")
        return _roam_exec_tick(self, now_ms)
    _roam_shadow_tick(self, now_ms)
    _sp0 = getattr(self, '_roam_shadow_plan', None)
    _trc("2-算路结果", pts=len(getattr(_sp0, 'pts', []) or []),
         acts=len(getattr(_sp0, 'acts', []) or []),
         reason=str(getattr(_sp0, 'reason', '') or ('plan=None' if _sp0 is None else ''))[:24],
         seg=getattr(self, '_roam_seg', 1), ver=getattr(self, '_roam_plan_ver', 0),
         cost=getattr(_sp0, 'cost', 0))
    if getattr(self, '_roam_shadow_plan', None) is None:
        if _climbing:
            # 算不出新路, 但人还挂在梯上/下跳中 → 绝不能松键停摆, 继续驱动收尾
            _roam_branch_log(self, _cat, _tag, _act, "发键中(接管收尾)")
            return _roam_exec_tick(self, now_ms)
        _roam_branch_log(self, _cat, _tag, _act, "松键(算不出路)")
        _roam_exec_release(self, "无规划")
        self._roam_phase = 'parked'      # ★[2026-11-12] 有目标但没算出路: 与「无目标/已让位」区分
        return False
    # ★[2026-11-14 第4条·日志必须与实情同步] 原来"发键中"是在调用执行器【之前】就印好的,
    #   执行器里任何一条早退(让位/无路径/已到点)都会让它变成谎报 —— 真机"目标有、路径有、
    #   人不动、日志却写发键中"就是这么来的。现在按执行器的真实返回值印。
    _routed = _roam_exec_tick(self, now_ms)
    _roam_branch_log(self, _cat, _tag, _act, "发键中" if _routed else "本帧未接(让位/已到点/无规划)")
    return _routed


# ---- 2026-11-14 新增: "有没有接管在身上"的唯一判据(驱动权用它, 不用"有没有目标") ----
def _climb_in_progress(bot):
    """True = 上梯/下跳的接管还没结束, 每帧必须继续驱动 _climb_state_machine 收尾。
    只看两件事, 都是现成事实源, 不新造标志位:
      ① _climb_state != 'none'  —— 爬梯状态机自己的相位(none/to_ladder/climbing/jump_up/...);
      ② _roam_p2_seg >= 0       —— 巡路执行器为本段接管记下的段号(它负责到顶后推段号)。
    第八节第3条: 驱动权唯一 —— 本函数只回答"该不该驱动", 不回答"怎么收尾"。"""
    try:
        if str(getattr(bot, '_climb_state', 'none') or 'none') != 'none':
            return True
        _p2 = getattr(bot, '_roam_p2_seg', -1)
        return _p2 is not None and int(_p2) >= 0
    except Exception:
        return False
# ---- dt_main:13654-13719 原文搬迁: _roam_end ----
def _roam_end(self):
        """结束巡游:物理松开左右移动键(_move_horizontal同款_random_move_keys键)。
        ★[2026-10-30 用户] 去掉原15秒冷却(ROAM_COOLDOWN_MS),下次无怪按同样流程再走。
        ★★[2026-11-12 合并后] 巡游的走路键是巡路执行器按的: 先走它的松键出口, 再清打怪键册,
           否则下面 _release_combat_move 抬掉物理键、执行器却记着"还按着"→ 下一帧不补按, 人不走。"""
        _ph0 = getattr(self, '_roam_phase', None)   # ★松键出口会复位相位, 取证先取
        _combat_act(self, "停巡路", "roamstop")
        try:
            self._roam_exec_release("巡游结束")
        except Exception:
            pass
        # ★[2026-11-10 用户定稿] 有怪/有目标却结束巡游 = 巡游白走一段、该做的打怪没做成 → 异常栏
        try:
            if _ph0 in ('going', 'waiting'):
                _pkE = getattr(self, '_combat_decision_packet', None) or {}
                _mnE = len(getattr(self, '_monsters', None) or [])
                if _pkE.get('target') or _mnE:
                    self._loghub.conflict(
                        "锁定怪后打怪", "巡游走了一段才交权",
                        "检出怪%d只 目标%s" % (
                            _mnE, '有' if _pkE.get('target') else '无'),
                        "无怪对向巡游", key='conflict|roam|end')
        except Exception:
            pass
        # ★★[2026-11-06 用户「走了一半后残留框早就没了,过了好多秒怎么会又突然出现,肯定不正常」]
        #   [巡游·停因] 取证:任何一次结束巡游都打出【是谁叫的 + 当时的全部判据快照】,
        #   专门抓"走一半突然停/过几秒又冒出一个判据"的真相,不靠猜。
        try:
            if getattr(self, '_roam_phase', None) in ('going', 'parked', 'waiting') \
                    and time.time() - float(getattr(self, '_roam_stop_log_t', 0) or 0) >= 1.0:
                self._roam_stop_log_t = time.time()
                import traceback as _tb
                _fr = [x.strip().split('\n')[0].strip() for x in _tb.format_stack()[-4:-1]
                       if 'dt_main.py' in x]
                _vbx = 0
                try:
                    _vbx = len(self._vital_boxes())
                except Exception:
                    pass
                _debug_log("[巡游·停因] 态=%s 调用者=%s | 锁=%s 冻结=%s 决策包target=%s "
                           "怪表=%d 血伤框(本轮)=%d 三判据=%s 台子=%s"
                           % (getattr(self, '_roam_phase', None),
                              ' < '.join(_fr)[-150:],
                              getattr(self, '_b_lock', None),
                              getattr(self, '_walk_side_freeze', None),
                              (getattr(self, '_combat_decision_packet', None) or {}).get('target'),
                              len(getattr(self, '_monsters', None) or []),
                              _vbx,
                              bool(getattr(self._target_state, 'round_monster', False)),
                              bool(getattr(self, '_selected_platforms', None))))
        except Exception:
            pass
        self._roam_phase = None   # 补清相位(原漏清:非直打结束巡游后phase卡going,互斥闸误挡战斗移动)
        # ★★[2026-11-06 根因]结束巡游不能只抬物理键:
        #   直接 _key_up 会留下 “_combat_held_keys 说按着 / _combat_move_dir 说往右” 的假状态,
        #   之后 _set_combat_move 早退不补按 → 人永远不走(只能跳)。统一走 _release_combat_move 把键册一起清。
        try:
            self._release_combat_move()
        except Exception:
            pass
        try:
            self._key_up(VK_LEFT)
            self._key_up(VK_RIGHT)
        except Exception:
            pass

# ---- dt_main:44529-44534 原文搬迁: _roam_has_enemy ----
def _roam_has_enemy(self, now_ms=None):
        """巡游门 = 【家里有人吗】唯一总闸(见 _home_has_any)。
        ★[2026-11-11 01:32 用户定稿] 只要怪池还有条目或有血伤就不巡游;
          两个都空了也还要先过【放大寻怪范围】那一关(_roam_tick waiting 分支的顺序闸)。
        返回 True = 还有怪/还在打, 本帧不巡游。"""
        return self._home_has_any()

# ---- dt_main:44544-44703 原文搬迁: _roam_shadow_tick ----
def _roam_shadow_tick(self, now):
        """★[2026-11-11 用户「归位直接被巡路取代」]巡路内核【影子模式】: 只算规划、不发任何键。

        目的: 接线前先用真机日志验证「点级绿线图算出的路」和现有打怪走位是否一致/更好。
        口径: 人=光点 _player_map_pos; 怪=_b_lock 屏幕坐标 → _get_monster_map_pos_verified 映射;
              图=当前方案 route_%03d_platforms/ladders; 跳跃容差=_gap_jump_map_d()(面板跳跃值÷k)。
        开销: 目标不动 250ms 全量一次; 目标动了最多 80ms 一次(route_022 151节点/10k边实测 ~1.3ms);
              本方法不 press/release, 发键全在 _roam_exec_tick。
        """
        try:
            import roam as _rm
            pm = getattr(self, "_player_map_pos", None)
            _goal_ext = getattr(self, '_roam_goal_ext', None)
            if _goal_ext is None or pm is None:
                self._roam_shadow_goal = None
                # 无目标=清规划; 画面直接读规划(轨迹镜像字段已废), 清 plan 就等于清画面, 不留旧死线
                self._roam_shadow_plan = None
                self._roam_seg = 1
                return
            # ★[2026-11-12 用户「换了目标就别按旧点列走」] 目标版本一变: 丢旧规划/旧段号, 本帧重算。
            #   原来 _roam_goal_ver 只写不读(死字段): set_goal 后仍按上一条规划的 pts 走到旧终点。
            _gver = int(getattr(self, '_roam_goal_ver', 0) or 0)
            if _gver != int(getattr(self, '_roam_plan_goal_ver', -1) or -1):
                self._roam_plan_goal_ver = _gver
                # ★[2026-11-12 用户「换目标/怪动别停帧」] 只清段号+强制本帧重算, 不清规划:
                #   清 plan 后若撞上下面 80ms 重算下限会 return, tick 见 plan=None 就松键 → 走一帧停一帧。
                self._roam_shadow_t = 0.0
                if int(getattr(self, '_roam_p2_seg', -1) or -1) < 0:
                    self._roam_seg = 1
                self._roam_jump_seg = -1
            # ★[2026-11-12 用户「切方案/重录绿线后巡路还按旧图走」] 图版本键=方案号+两文件【内容指纹】。
            # ★★[2026-11-13 更正·实测] 原来用 mtime 当版本键: 绿线文件被周期性重写(日志
            #   15:22:43 / 15:23:05 / 15:23:25 每约20秒一条"绿线图建好了"), 内容一个字没变也重建
            #   → 白算 10139 条边, 还把已拉黑的死边(mark_dead)一起丢掉 → 跨台时反复去走同一条
            #   走不通的边。现在: mtime 没变→沿用上次指纹(只 stat 不读文件); mtime 变了→才算 sha1,
            #   内容相同就不重建。切方案/真改绿线仍然照旧立刻重建。
            try:
                _rid0 = int(getattr(self, "current_route", 1) or 1)
                _pf0, _ld0 = route_files(_rid0)
                _mt0 = (os.path.getmtime(_pf0) if os.path.exists(_pf0) else 0,
                        os.path.getmtime(_ld0) if os.path.exists(_ld0) else 0)
                if (getattr(self, "_roam_engine_mt", None) == (_rid0, _mt0[0], _mt0[1])
                        and getattr(self, "_roam_engine_key", None) is not None):
                    _vkey = self._roam_engine_key          # mtime 未变: 内容必然未变
                else:
                    def _sig(_p):
                        try:
                            with open(_p, "rb") as _f:
                                return hashlib.sha1(_f.read()).hexdigest()
                        except Exception:
                            return "missing"
                    _vkey = (_rid0, _sig(_pf0), _sig(_ld0))
                    self._roam_engine_mt = (_rid0, _mt0[0], _mt0[1])
            except Exception:
                _vkey = None
            # ★[2026-11-12 用户「跳是变化的,不要对接死了」]跳高/跳远是自动学出来的活值:
            #   引擎只在 None/图变时重建,若构造时把值拷进去,学到新值后巡路还用旧值。
            #   这里每次巡路前把引擎的两个阈值同步成最新生效值(重建路径下面构造时也已用最新值)。
            _eng0 = getattr(self, "_roam_engine", None)
            if _eng0 is not None:
                try:
                    _eng0.jump_d = max(1.0, float(self._gap_jump_map_d()))
                    _eng0.jump_high = max(1.0, float(self._gap_jump_high_map_d()))
                except Exception as _e:
                    _debug_log("[巡路影子] 同步跳值失败:%r" % (_e,))
                # ★[2026-11-16 用户「把拉黑的先关了」] 拉黑关闭时, 把引擎里【已存在】的死边也清掉,
                #   否则上一轮已拉黑的梯边仍断图(死边跨 stop/start 持久)。清一次即可, 每拍 clear 开销可忽略。
                if not getattr(self, '_roam_dead_enabled', False):
                    try:
                        if getattr(_eng0, 'dead', None):
                            _eng0.dead.clear()
                    except Exception:
                        pass
            eng = getattr(self, "_roam_engine", None)
            if eng is not None and _vkey is not None \
                    and _vkey != getattr(self, "_roam_engine_key", None):
                _debug_log("[巡路影子] 方案/绿线文件变了 → 重建绿线图")
                eng = None
                self._roam_engine = None
            if eng is None:
                _pf, _ld = route_files(int(getattr(self, "current_route", 1) or 1))
                if not (os.path.exists(_pf) and os.path.exists(_ld)):
                    return
                _lines = _rm.load_lines(_pf)
                if not _lines:
                    return
                eng = _rm.Roam(_lines, _rm.load_ladders(_ld), self._gap_jump_map_d(),
                               self._gap_jump_high_map_d(),
                               self._roam_teleport_map_d())   # 跳远+跳高+瞬移(2026-11-13 瞬移归进巡路)
                self._roam_engine = eng
                self._roam_engine_key = _vkey
                _brk = list(getattr(eng, 'breaks', None) or [])
                if _brk:
                    _debug_log("[巡路影子] 绿线断口 %d 处(同线相邻点间距>3.5px, 只能跳/下跳跨): %s"
                               % (len(_brk), "; ".join("(%.0f,%.0f)-(%.0f,%.0f) d=%.1f"
                                                       % (p1[0], p1[1], p2[0], p2[1], dd)
                                                       for p1, p2, dd in _brk[:8])))
                _bad = list(getattr(eng, 'bad_ladders', None) or [])
                if _bad:
                    _debug_log("[巡路影子] 未接通梯子 %d 条(不会出现在路上): %s"
                               % (len(_bad), "; ".join("id%s %s" % (x.get('id'), x.get('reason'))
                                                       for x in _bad)))
                _debug_log("[巡路影子] 绿线图建好了：%d 个落脚点、%d 条连线；一步最远能跳 %.1f 像素(面板%d游戏px)"
                           % (len(eng.nodes), sum(len(v) for v in eng.adj.values()),
                              eng.jump_d, self._gap_jump_map_d()))
            _gp = (float(_goal_ext[1][0]), float(_goal_ext[1][1]))
            # ★[2026-11-11 用户「路径要时时跟着锁怪来变动」] 目标动了就重算, 但保留下限:
            #   目标移动 >=2 小地图px(且距上次 ≥80ms) → 重算; 否则 250ms 兜底一次。
            #   ★[2026-11-14 文案如实] 注释原来写"只重算剩余段(replan_tail, 0.28ms)" —— 实现
            #   从来都是下面那句全量 eng.plan(); replan_tail 无任何调用, 已随本次拨乱反正删除。
            _goal = (float(_gp[0]), float(_gp[1]))
            # ★[2026-11-12 用户「到达目标后每 250ms 又重算同一条路」] 已经在目标上就不重算:
            #   目标没动(±2px) 且人在目标 1.5px 内 → 直接返回, 不动键、不刷日志。
            _arr = getattr(self, "_roam_arrived_goal", None)
            if _arr is not None and abs(_goal[0] - _arr[0]) + abs(_goal[1] - _arr[1]) < 2.0 \
                    and abs(float(pm[0]) - _goal[0]) + abs(float(pm[1]) - _goal[1]) <= 1.5:
                return
            _gprev = getattr(self, "_roam_shadow_goal", None)
            _since = now - float(getattr(self, "_roam_shadow_t", 0) or 0)
            # ★[2026-11-12] 目标移动就重算, 但加 80ms 下限: 怪每帧都在动, 不限频=每帧一次 Dijkstra
            #   (route_022 实测 1.3ms/次, 151 节点 10k 边)。80ms 仍是"实时跟着怪".
            _moved = ((_gprev is None
                       or abs(_goal[0] - _gprev[0]) + abs(_goal[1] - _gprev[1]) >= 2.0)
                      and _since >= 80)
            _due = (_since >= 250)
            _pold = getattr(self, "_roam_shadow_plan", None)
            if not _moved and not _due:
                return
            self._roam_shadow_t = now
            self._roam_shadow_goal = _goal
            plan = eng.plan((float(pm[0]), float(pm[1])), _goal)   # 只有一套: 点级绿线图
            self._roam_plan_src = 'point'
            # ★[2026-11-13 用户第5条] 算不出路:
            #   怪 → 放弃换一只; 目标坐标 → 红字异常 + 停止运行(点位/录图有问题, 必须人查)。
            if not plan.pts and _goal is not None:
                _gx = getattr(self, '_roam_goal_ext', None)
                _gk = GOAL_DEST
                if _gx is not None and len(_gx) >= 1:
                    _gk = _gx[0]
                _roam_no_path(self, _gk, _goal, str(getattr(plan, 'reason', '') or ''))
                self._roam_shadow_plan = plan
                return
            self._roam_shadow_plan = plan
            _combat_act(self, "生成路径", "path")
            # ★[2026-11-12] 每次新规划都从第1段走; 巡路自己正在爬梯/下跳时不动段号,
            #   但记一个版本号: 爬完若规划已换, 段号必须回到1(否则 _p2+1 指向新点列的无关段)。
            self._roam_plan_ver = int(getattr(self, '_roam_plan_ver', 0) or 0) + 1
            # ★★[2026-11-15 根治「段号越界 → 误判到达 → 人发呆 + 黄线闪一下就没了」]
            #   真机 00:56:01 实测: [巡路TRACE] 2-算路结果 pts=7 acts=7 seg=8
            #     → 执行器命中 `seg >= len(plan.acts)` 那条 = 置 _roam_arrived_goal、判"已到"、松键;
            #     → 显示裁头 min(seg-1, len-1)=6 → 只剩末点 → 你看到的"闪一下就消失"。
            #   越界的来源就是原来这段「只有目标换过才回第1段」: 段号跨规划保留,
            #   而每次重算都【从人当前位置出发】(roam.py: Plan.pts[0] 定义=离人最近的节点),
            #   点数会从 16 缩到 7, 旧段号 8 就成了不存在的下标。
            #   而"不回头走过过的点"本来就由"重算从当前位置出发"天然保证 —— 保留旧段号是错的定义,
            #   不是防抖手段; 防抖靠上面的节流(目标位移≥2px 且 ≥80ms / 250ms 兜底)。
            #   当年据此定成"新规划出来就回第1段" —— 2026-11-16 已被下面【按坐标重锚】取代:
            #   同目标重建=从正在走那段的终点继续走(回1会左右打摆=用户"掉下来反而往反方向走")。
            #   唯一例外: 巡路自己发起的接管(_roam_p2_seg>=0, 上梯/下跳正走在那一段上)不动段号。
            #   原 _roam_seg_ver 只服务于这个错定义, 已无其他读取方, 随之删除(第八节第5条)。
            # ★★[2026-11-16 用户「刚掉下来后, 他不向路径的方向移动而向反方向在动」·从根治]
            #   上面"回第1段"太粗: 光点一动(≥2px/80ms)就重建, 而新点列第0点=【离人当前最近节点】——
            #   人挪几步, 起点节点跟着换, 段号却清回1 = 反复重走"离人最近那一小段"; 当它排在人背后,
            #   vk 左右翻向(真机 12:32:24~32: 段=1未接↔段=2发键 每帧打摆)=倒着走/碎步。
            #   正解=线段式"从当前段继续": 用【正在走段的终点坐标】在新点列重锚(从原段号起找≤3px最近
            #   点, 找到=继续走那段, 找不到=回第1段); 按坐标不按下标, 越界误判到达(11-15那条病)天然不可能。
            #   目标变(set_goal)照旧回第1段(它自己的口, 不在这); 接管帧不进这里(p2 驱动点自带 re-anchor)。
            if int(getattr(self, '_roam_p2_seg', -1) or -1) < 0:
                _seg_old = int(getattr(self, '_roam_seg', 1) or 1)
                _anchor = None
                if _pold is not None and getattr(_pold, 'pts', None) and 1 <= _seg_old < len(_pold.pts):
                    _anchor = (float(_pold.pts[_seg_old][0]), float(_pold.pts[_seg_old][1]))
                _re = 1
                if _anchor is not None and getattr(plan, 'pts', None):
                    for _i in range(1, len(plan.pts)):
                        _q = plan.pts[_i]
                        if abs(float(_q[0]) - _anchor[0]) <= 3.0 and abs(float(_q[1]) - _anchor[1]) <= 3.0:
                            _re = _i
                            break
                self._roam_seg = _re
            # ★[2026-11-15 单一事实源] 这里原来还把 plan 复制成 _roam_shadow_pts/_acts/_cost
            #   三个镜像给渲染线程读 —— 但只有这一路会写它们, "算不出路/无目标"等路径只写
            #   _roam_shadow_plan, 于是画面与规划会分家(出现过"规划在、黄线没了")。
            #   镜像字段全部删除, 渲染改读 _roam_display_path()(直接取 plan.pts/plan.acts)。
        except Exception as _e:
            _debug_log("[巡路影子] 异常: %r" % (_e,))

# ---- dt_main:44706-44720 原文搬迁: _roam_exec_release ----
def _roam_exec_release(self, why=None):
        """松开巡路执行按下的方向键【唯一出口】。"""
        try:
            _vk = getattr(self, '_roam_exec_vk', None)
            if _vk:
                self._inject_key(int(_vk), up=True)
                try:
                    self._key_owner.pop(int(_vk), None)
                except Exception:
                    pass
            self._roam_exec_vk = None
            self._roam_phase = None        # ★[2026-11-12] 巡游相位复位(going/parked → None)
        except Exception:
            pass

# ---- dt_main:44732-44753 原文搬迁: _roam_drop_seg ----
def _roam_drop_seg(self, seg, plan, why, exc=None):
        """★[2026-11-12] 巡路「这一段过不去」的【唯一出口】: 松键 + 拉黑该边 + 丢当前规划让 shadow 重算。
        原来卡住/跳失败/上梯超时/起梯没起来 各自写一套松键+日志, 口径还不一致 → 收成一处。
        exc=(标题, 说明, 建议, key) 时顺手写异常栏。返回 False(调用方直接 return)。"""
        self._roam_exec_release(why)
        # ★★[2026-11-16 用户「把拉黑的先关了」] 死边拉黑【暂关】: 真机实锤——唯一一把梯的梯边被一次
        #   爬梯超时(15s)拉黑后, dead_key 无序双向全禁 → 整图断连 → 归位永远"无连通路径" → 停机,
        #   且死边跨 stop/start 持久(引擎只在数据变更时重建) → 反复重启也好不了。先关拉黑:
        #   失败仍松键+丢规划重算(下面照旧), 只是不再永久禁边。要恢复: 置 _roam_dead_enabled=True。
        if getattr(self, '_roam_dead_enabled', False):
            try:
                _eng = getattr(self, '_roam_engine', None)
                if _eng is not None and plan is not None and seg >= 1 and seg < len(plan.pts):
                    _eng.mark_dead(tuple(plan.pts[seg - 1]), tuple(plan.pts[seg]))
            except Exception:
                pass
        self._roam_shadow_plan = None
        self._roam_shadow_t = 0
        self._roam_seg = 1
        if exc:
            try:
                self._loghub.exception(exc[0], exc[1], exc[2], exc[3], key=exc[4])
            except Exception:
                pass
        return False

# ---- 巡路走段选方向(纯判定, 供 _roam_exec_tick 与 L2 共用) ----
def _roam_walk_vk(self, dx, now):
    """巡路水平段该按哪个方向键。★用户2026-11-12「巡路时是规定不能换向」「一秒转换十来次」:
    搬迁丢掉了方向锁——原来每帧按 dx 符号重算, 光点抖 ±1 地图像素(k=16.4 屏幕像素)就
    松键再按反向键, 一秒十几次(反脚本最易抓的高频翻转)。规则:
      ① 已按着左/右时保持原方向;
      ② 只有目标确实翻到另一侧且 |dx| >= 2*ROAM_ARRIVE_MAP_PX(死区) 才换;
      ③ 换向最小间隔 150ms(now/时间戳均为毫秒)。
    返回 0x27(右)/0x25(左)。"""
    _wish = 0x27 if dx > 0 else 0x25
    _cur = int(getattr(self, '_roam_exec_vk', 0) or 0)
    if _cur in (0x25, 0x27) and _cur != _wish:
        _need = 2.0 * float(ROAM_ARRIVE_MAP_PX)
        _flip_ok = (abs(dx) >= _need
                    and (float(now) - float(getattr(self, '_roam_dir_t', 0) or 0)) >= 150.0)
        if not _flip_ok:
            return _cur
    return _wish

# ---- 算不出路时的出口(用户2026-11-13 第5条) ----
def _roam_no_path(self, kind, goal, reason=""):
    """★[2026-11-13 用户「怪掉出绿线就不打,放弃; 怪的路径算不出来就放弃换一只;
    目标坐标算不出来就有问题, 要查原因, 只能先停止运行, 在异常栏中红字发原因」]
    怪: 只放弃换一只(池里剔掉该点+清锁清路+行为日志), 不报警不停止。
    目标坐标: 判定为录图/点位问题 → 红字异常 + 停止运行, 让人去查。
    goal 单位=小地图 px。"""
    try:
        _gx, _gy = int(goal[0]), int(goal[1])
    except Exception:
        return "skip"
    if kind == GOAL_MON:
        # ★[2026-11-20用户·清怪池残留] 池已退场,remove_near删除;放弃锁/松键照旧。
        try:
            self._b_lock_drop('怪无路径放弃')
        except Exception:
            pass
        self._roam_exec_release("怪无路径放弃")
        return "give_up"
    _msg = ("[异常] 巡路目标坐标(%d,%d)算不出路: %s — 点位/绿线数据有问题, 已停止运行, "
            "请查该点是否落在绿线上" % (_gx, _gy, reason or "-"))
    try:
        self._rlog(_msg, (0, 0, 255), log='exception')
    except Exception:
        pass
    try:
        self._add_log(_msg)
    except Exception:
        pass
    # ★★[2026-11-16 用户「是要停,但是要有提示呀」] 原来只写日志栏红字, 屏上没任何提示 →
    #   用户只看到"结束运行"不知道为啥, 以为开关坏了。补屏上常驻大字(线程安全投递, 主循环渲染),
    #   与双基点停机同一套 _show_lost_banner; 停机行为本身不变。启动成功时由 _start_random 清除。
    try:
        self._show_lost_banner("已停止运行：目标(%d,%d)算不出路 [%s] 请查该点绿线/梯子数据" % (
            _gx, _gy, reason or "点位/绿线问题"))
    except Exception:
        pass
    try:
        self._roam_exec_release("目标无路径停机")
    except Exception:
        pass
    try:
        self._stop_random()
    except Exception:
        pass
    try:
        self._running = False
    except Exception:
        pass
    return "stopped"


# ---- 2026-11-14 拨乱反正: 这里原有【两个假机制】, 已整段删除 ----
#   ① `_roam_gap_landed(py, seg, now, jn, j0)` —— "过台落地验收": 它读的 seg 来自
#      `_roam_gap_seg`, 而那份数据只有下面②那个死函数会写; 点级图(唯一在用的规划)从不产
#      tgt_y/gap 段 → 每次都是 seg=None → 恒 return False, 永远验收不出结果,
#      却让人以为"跳段有落地校验"(排查时最容易被它误导)。
#   ② `_legacy_plan(self, pm, goal)` —— "图算不出路时的旧过台兜底": 34566a08(11-13 15:41)
#      按用户「只剩点级图, 删旧过台规划调用与兜底」把【调用点】删了, 函数体留在这儿当尸体。
#      全项目 grep 只剩 def 一行, 零调用。
#   两者一起删的依据(第八节第5条: 旧分支/调用/注释尸体整段物理删除, 要看旧实现去 git 历史)。
#   对应在册测试 `_verify_legacy_plan.py` / `_verify_gap_landed.py` 同步退册——
#   留着就是"给一个不存在的机制做绿证", 比没有更坏。
#   跳段现在的到达判据只有一条: 双轴进 ROAM_ARRIVE_MAP_PX(见 exec_tick), 加"3次/2000ms 拉黑重算"。


# ---- dt_main:44755-45056 原文搬迁: _roam_exec_tick ----
def _roam_exec_tick(self, now):
        """★[2026-11-11 用户「把你的巡路完美一下 …上,下,左,右,上梯,跳,跨层,到达指定目标地」]
        巡路执行器(键权唯一出口)。段型→动作:
          ACT_WALK   → 左/右键水平接近(到点 |dx|<=ROAM_ARRIVE_MAP_PX 推进下一段)
          ACT_LADDER → _enter_to_ladder_up 起 + 每帧驱动 _climb_state_machine, 到顶(状态回 none)推进
          ACT_DESCEND→ _enter_descend 起 + 同上驱动, 落地(状态回 none)推进
          ACT_JUMP   → 先左右对准, 每900ms起跳一次(最多3次), 到点推进; 6s不到写异常栏
        接管条件: 有规划+光点; 无打怪目标(_b_lock 空 && 决策包 target 空); 不在跨层/掉台里。
          巡游(无怪对向走)期间也由本执行器走, 无规划时降级纯水平(见下方兜底)。
          巡路自己发起的上梯/下跳(_roam_p2_seg>=0)期间照常驱动状态机, 不被"爬梯中"挡回。
        超时: 同一段上梯/下跳 >15s → _reset_climb + 松键 + 异常栏(不推进段号)。"""
        try:
            import roam as _rm
            _dm_desc_running = DESC_RUNNING
            _dm_desc_to_ladder = DESC_TO_LADDER
            plan = getattr(self, '_roam_shadow_plan', None)
            pm = getattr(self, '_player_map_pos', None)
            # ★★[2026-11-16 用户「B·借线段式原理, 收口单一接管驱动点」·从根治"走过头"]
            #   线段式旧原理: 每段自带完成判定(ladder 段=爬到顶才结束、walk 段=到 to_x), 按当前段类型一路做到
            #   完成, 没有"全局点走完=到达"去抢。现代码 goal 还在时, 原来靠下面"seg越界=到达"那条判定收尾, 而
            #   接近/爬梯途中影子规划越缩越短、_roam_seg 越界是常态 → 一越界就被判"到点"松键 return, 状态机一帧
            #   都吃不到 → goto_tick 朝真实梯X的引力失效 → 人靠 WALK 惯性走过梯=走过头。
            #   收口: 只要挂着爬梯/下跳接管(_climb_in_progress), 本帧【唯一该做的事】就是驱动状态机, 且排在所有
            #   "到达判定/按段走路"之前, 完成只认状态机自己(爬到顶→_climb_state 回 none):
            #     · goal 已清 None → 走完松键交回主线(巡游/打怪照常, 同旧收尾);
            #     · goal 还在     → 本段完成=推段(_p2_ver==plan_ver→_p2+1, 规划换过→回第1段重走), 下一段继续。
            #   没接管的帧【完全不进这里】, 下面按段走路/到达逻辑一字未动。
            if pm is not None and _climb_in_progress(self):
                _p2 = int(getattr(self, '_roam_p2_seg', -1) or -1)
                if _p2 < 0:
                    _p2 = int(getattr(self, '_roam_seg', 1) or 1)
                    self._roam_p2_seg = _p2
                    self._roam_p2_t = now
                    self._roam_p2_ver = int(getattr(self, '_roam_plan_ver', 0) or 0)
                _acts_p2 = list(getattr(plan, 'acts', None) or []) if plan is not None else []
                _p2act = _acts_p2[_p2] if _p2 < len(_acts_p2) else None
                if _p2act == _rm.ACT_DESCEND:
                    # ★下跳段由 descend_mod 驱动; 它自己两次跳不下会转走梯(to_ladder), 不套巡路 15s 超时。
                    _dst = self._descend_mod().tick(float(pm[0]), float(pm[1]), now)
                    if _dst == _dm_desc_running:
                        return True
                    self._roam_p2_seg = -1
                    if getattr(self, '_roam_goal_ext', None) is None:
                        self._roam_exec_release("接管收尾(下跳)")
                        return False
                    return self._roam_drop_seg(_p2, plan, "下跳不成转走梯")
                else:
                    self._climb_state_machine(float(pm[0]), float(pm[1]), now)
                if getattr(self, '_climb_state', 'none') == 'none':
                    self._roam_p2_seg = -1
                    if getattr(self, '_roam_goal_ext', None) is None:
                        self._roam_exec_release("接管收尾")   # 走完: 松键, 下一帧巡游/打怪照常接管
                        return False
                    if int(getattr(self, '_roam_p2_ver', -1) or -1) == int(getattr(self, '_roam_plan_ver', 0) or 0):
                        self._roam_seg = _p2 + 1
                    else:
                        # 爬梯/下跳期间规划被换过: 新点列第 _p2+1 段不再是刚到的位置 → 从第1段重走
                        self._roam_seg = 1
                    return True
                # 仍挂着爬梯、超 15s 没回 none → 判失败: goal 在丢段重算, goal 没了强制复位交回主线。
                if now - float(getattr(self, '_roam_p2_t', 0) or 0) > 15000:
                    self._reset_climb()
                    self._roam_p2_seg = -1
                    if getattr(self, '_roam_goal_ext', None) is None:
                        self._roam_exec_release("接管15秒超时复位")
                        _debug_log("[巡路执行] 接管(爬梯/下跳)挂身>15秒没收尾: 强制 _reset_climb 交回主线")
                        return False
                    return self._roam_drop_seg(
                        _p2, plan, "上梯15秒没结束",
                        exc=("巡路上梯超时", "没做成",
                             "第%d段上梯 15秒未结束" % _p2,
                             "已拉黑该边重算; 反复出现=该点位不可达", 'roam|p2timeout'))
                return True
            # ★★[2026-11-13 用户「按原来的原理来…补齐上去」·P1 根因]
            #   规划只有 1 个点 = 目标投影后与人所在节点重合(人已经站在目标上)。
            #   原原理: roam_legacy.py:873-884 `_landed_on_target`「真站在目标台绿线上才算出到达」,
            #   旧段驱动走完最后一节点就置到达。而这里原来把它和「没有规划」一起松键 return,
            #   且【不设 _roam_arrived_goal】→ 调用方 dt_main.py:13559-13661 的 _arrived_at()
            #   永远 False → 清台 to_opposite 永不推进到 wait_expand → 巡游/放大/切层全停(原地站着)。
            _pts1 = list(getattr(plan, 'pts', None) or [])
            if plan is not None and len(_pts1) == 1 and pm:
                _fp = (float(_pts1[0][0]), float(_pts1[0][1]))
                self._roam_exec_release()
                self._roam_arrived_goal = _fp
                self._roam_seg = len(list(getattr(plan, 'acts', None) or [])) or 1
                _state_coord_done(self)
                # ★[2026-11-13 用户「可以」] 状态栏之外把到达日志补回: debug.log 里要能读到到达,
                #   否则只剩状态栏一行, 事后无法对时间线。
                self._rlog_throttle('roam_arrived_single',
                                    "巡路 到达目标(%d,%d): 目标已重合(单点规划)" % (
                                        int(_fp[0]), int(_fp[1])), 2000, log='behavior')
                return False
            if not plan or not getattr(plan, 'pts', None) or len(plan.pts) < 2 or not pm:
                # ★★[2026-11-12 用户拍板「1.合并」] 巡游兜底: 光点离线(离绿线>START_SNAP)或目标点
                #   不在图上时没有规划, 但巡游原本能水平走过去。这里降级成纯水平方向键,
                #   仍然是本执行器发键(唯一键权出口), 不再回老 _move_horizontal 两套抢键。
                # ★[2026-11-12 用户「目标只能外部给」] 没有规划=松键停手; 旧的"自选X水平兜底"已删。
                self._roam_exec_release()
                return False
            _pkt = getattr(self, '_combat_decision_packet', None) or {}
            _tgt0 = _pkt.get('target')
            _ge = getattr(self, '_roam_goal_ext', None)
            if _ge is None:
                self._roam_exec_release("目标没了")
                return False
            # ★[2026-11-12 用户「锁了之后不是直接去打, 要经过主线」] 目标=怪时判据改为 B 的当帧状态:
            #   仍是 cross(够不着/别台别层) → 巡路继续走过去; 一变 pursue/cast/slope(够得着) → 立刻松键让位。
            #   原来只看「有锁就松」→ GOAL_MON 永远走不动(锁定即让位), 等于没接。
            if _ge[0] == GOAL_MON and _pkt.get('state') != 'cross':
                self._roam_exec_release()
                if int(getattr(self, '_roam_p2_seg', -1) or -1) >= 0:
                    self._roam_p2_seg = -1
                return False
            # ★[2026-11-12 用户「打怪锁上就停下」] 目标怪在别台时打怪不会出手(只打同台),
            #   巡路继续走过去; 到台后绿线转 True, 下一帧这里立刻交权给打怪。
            # ★★[2026-11-12 用户拍板「1.合并」] 巡游期间也由本执行器走路(不再让位给 _move_horizontal):
            #   仍让位的只有跨层行进与越线拉回(它们自己的键权在打怪那边)。
            # ★★[2026-11-12 冲突②] 掉台归位/跨层/其它辅助在跑时巡路必须让位, 不能两套一起按方向键。
            # ★[2026-11-13 接线审计] 原来这里挂了两个【全工程没有任何写入点】的字段:
            #   `_combat_transit` 0 写入(只此一处读)、`_fall_returning` 只在永不启动的旧归位线程里写
            #   (旧归位线程已按用户2026-11-12 方案A 物理删除) → 两个条件恒假, 让位表看上去全, 实际不生效。
            #   删掉, 只留真有写入点的四个: 捡物独占 / 越线拉回 / 原地打怪独占 / 打怪出手态。
            #   跨层行进由下面 `_climb_state != none` 单独挡(见 859 行), 不在这里重复。
            # ★★[2026-11-14 用户「巡路开始前把别的机制关掉, 只留巡路的」·主权收口]
            #   越线拉回 / 平台边缘回退 是"只在选中台内打怪"的【范围守护】: 它们的前提是"人不许离开",
            #   而 跨台(打完怪去别的台子)与 掉台归位 的【定义就是要离开】→ 两者天生互斥。
            #   原实现却把守护放在让位表最前面: 巡路一迈步就越线 → 守护置令并松开巡路的左右键
            #   (dt_main:38553-38555 真的会 _release_combat_move + key_up 左右) → 执行器又因
            #   _bound_pull/_platform_retreat_active 让位 → 人一步都出不去。真机两种现象同源:
            #   "掉台只有目标没动作" 与 "打完怪去别的台子也一样卡住"。
            #   现在: 巡路有在途目标(goal 非空 且 未到点)= 守护一律让路, 并就地取消已经在跑的拉回令
            #   (取消动作只清 _bound_pull 这一个已有状态, 不新增标志位、不新增键权出口)。
            _g_now = getattr(self, '_roam_goal_ext', None)
            _traveling = bool(_g_now) and getattr(self, '_roam_arrived_goal', None) is None
            _trc("3-让位判定", traveling=_traveling, goal=str(_g_now)[1:26],
                 arrived=str(getattr(self, '_roam_arrived_goal', None))[1:18],
                 bound_pull=getattr(self, '_bound_pull', None) is not None,
                 pf_retreat=getattr(self, '_platform_retreat_active', False),
                 atk_hold=int(getattr(self, '_atk_hold_vk', 0) or 0))
            if _traveling and getattr(self, '_bound_pull', None) is not None:
                self._bound_pull = None
                _debug_log("[巡路在途] 越线拉回让路: 已取消进行中的拉回令")
            _yield_to = None
            # ★★[2026-11-23 用户定稿·把这条让位接回【已有】那把窗, 非新增机制]
            #   用户原话:「巡路的移动只有遇到攻击才会抬, 要不然它是一直压着的; 攻击了后, 正常移动/巡怪
            #   是松不开的, 现在能松开是有问题的」。
            #   退化的点: 原判据只认【攻击键此刻正按住】(_atk_hold_vk), 而真机走的是点按 ——
            #   c4e5833f(11-20「见1就松手」)的说明原话就是「真机是 60~300ms 重按一次、held 恒 False
            #   (全程走②点按态)」→ 这条让位恒不成立 → 攻击吞不掉移动 → 巡路每帧重按、打怪侧每帧抢抬
            #   (实测 17:50:40 单秒 79 条「[动作] 松左/右键 来源=打怪」, 方向键按住仅 1~2 毫秒)。
            #   现在补上现成的「主攻持续」保持窗 _atk_hold_win_until(面板 atk1_hold, 缺省 2000ms;
            #   开打那一刻 dt_main:45341 设, 松手/判死 37329/45170/9903 清零): 窗内=正在攻击 → 巡路
            #   不发键也不重按(压住); 窗一过自动走下面的让位结束分支交还, 按原目标继续走, 路不断。
            _hv0 = int(getattr(self, '_atk_hold_vk', 0) or 0)
            _hw_left = int(getattr(self, '_atk_hold_win_until', 0) or 0) - time.time() * 1000.0
            if _hv0 or _hw_left > 0:
                _yield_to = '打怪出手中(按住vk=%d/持续窗余%dms)' % (_hv0, int(max(0.0, _hw_left)))
            elif not _traveling and getattr(self, '_bound_pull', None) is not None:
                _yield_to = '越线拉回'
            elif not _traveling and getattr(self, '_platform_retreat_active', False):
                _yield_to = '平台边缘回退'
            elif not _traveling and getattr(self, '_inplace_retreat_active', False):
                _yield_to = '原地打怪回退'
            if _yield_to is not None:
                # ★★[2026-11-14 可见化·不改行为] 这条让位原来【一个字都不打】: 上层早已印好
                #   "[巡坐标支线] …发键中"(那行是在调用本函数【之前】打的, 不代表真按了键),
                #   于是真机出现"目标有、路径有、人不动"而日志完全看不出被谁挡(第4条反面教材)。
                #   现在按"结论变了才写"限频打一条是谁让的位 —— 只加日志, 让位条件与动作一字未改。
                try:
                    if getattr(self, '_roam_yield_last', None) != _yield_to:
                        self._roam_yield_last = _yield_to
                        _debug_log("[巡路让位] 本帧交权给=%s | goal=%s 段=%s"
                                   % (_yield_to, str(getattr(self, '_roam_goal_ext', None))[:44],
                                      str(getattr(self, '_roam_seg', 1))))
                except Exception:
                    pass
                self._roam_exec_release()
                return False
            if getattr(self, '_roam_yield_last', None) is not None:
                _debug_log("[巡路让位] 让位结束(不再被 %s 挡), 恢复发键" % self._roam_yield_last)
                self._roam_yield_last = None
            seg = int(getattr(self, '_roam_seg', 1) or 1)
            if seg >= len(plan.acts) or seg >= len(plan.pts):
                self._roam_exec_release()
                _end = plan.pts[-1] if plan.pts else (0, 0)
                self._roam_arrived_goal = (_end[0], _end[1])
                _state_coord_done(self)
                return False
            act = plan.acts[seg]
            tx, ty = float(plan.pts[seg][0]), float(plan.pts[seg][1])
            dx, dy = tx - float(pm[0]), ty - float(pm[1])
            _trc("4-本段", seg=seg, n=len(plan.pts), act=act,
                 tgt="(%0.1f,%0.1f)" % (tx, ty), dot="(%0.1f,%0.1f)" % (float(pm[0]), float(pm[1])),
                 dx="%0.2f" % dx, dy="%0.2f" % dy, arrive_px=ROAM_ARRIVE_MAP_PX,
                 jump_d=getattr(getattr(self, '_roam_engine', None), 'jump_d', None),
                 vk=getattr(self, '_roam_exec_vk', 0), jn=getattr(self, '_roam_jump_n', 0))

            # ★[2026-11-16 用户「B·收口单一接管驱动点」] 原来这里还有第二段"挂接管(_p2>=0)驱动状态机"的代码,
            #   现已【整段删除】: 挂着爬梯/下跳接管的帧全部在函数开头(_climb_in_progress 那个块)统一驱动并 return,
            #   能走到这里的必然是【没接管】的走路/跳帧。留着那段 = 第二个"看着还在工作、实际永不可达"的假机制。

            # ── 跳段: 横向对准 + 起跳(用户2026-11-12「跳，全部接完」) ──
            # ★[2026-11-12 用户「水平段欠垂直就停摆」] 水平已到、还欠垂直 → 也按跳处理,
            #   复用同一套"对准/起跳/重试/拉黑重算", 不再 return False 干站着。
            # ★[2026-11-12] 欠垂直只在【目标在上方且差 >4px】时按跳: 坡道 walk 段 dy 常有 2~3px,
            #   拿 1.5px 判会把正常坡道走成原地蹦。向下的 4px+ 落差说明这条 walk 边本身不合理。
            _need_vert = (act == _rm.ACT_WALK and abs(dx) < 0.8 and dy <= -4.0)
            if act == _rm.ACT_WALK and abs(dx) < 0.8 and dy >= 4.0:
                return self._roam_drop_seg(seg, plan, "walk段落差%+.1fpx(图给错边)" % dy,
                                           exc=("巡路段位错", "走不通",
                                                "第%d段 walk 但落差%+.1fpx 目标(%d,%d)" % (seg, dy, tx, ty),
                                                "已拉黑该边重算; 该平台绿线可能录成斜坡", 'roam|walkgap'))
            if act in (_rm.ACT_JUMP, _rm.ACT_TELEPORT) or _need_vert:
                _combat_act(self, "上跳", "jump")
                # ★★[2026-11-13 用户「按原来的原理来」·P2 根因]
                #   原原理: roam_legacy.py:846-871 `_fall_exec_gap(self, seg)` 一次调用只做一个段,
                #     `tries=0/act_t=0` 在函数体内初始化 → 起跳记账天然【按段隔离】。
                #   现状把起跳记账放在实例级 _roam_jump_seg/_t/_n, 而"段变了就清零"原来在
                #   落地验收(下面 _roam_gap_landed)【之后】才执行 → 换到新跳段时用的还是上一段的
                #   jn/j0: 上一段 jn>=1 且 >300ms, 新段 tgt_y 恰好接近当前 Y → 误判"已落到对岸"
                #   直接推段, 这一跳其实没跳。现在把清零提到验收之前。
                # ★★[2026-11-14 拨乱反正·记账身份=段的两端点, 不是段号]
                #   原来只比段号 `_roam_jump_seg != seg` → 影子每 250ms/目标一动就重规划(rm:580
                #   _roam_plan_ver += 1), 新规划里"第 2 段"可能是另一个缺口, 却沿用上一段留下的
                #   jn=3/j0 → 首帧直接判"跳3次没过"把这条边拉黑, 一次键都没按(实测 presses=[])。
                #   为什么不用 _roam_plan_ver 当身份: 它每次重规划都变 → 记账会被 250ms 清零,
                #   "最多3次"的上限就此失效(变成无限起跳) —— 那是在修一个错定义时造出另一个。
                #   端点才是这段的身份: 同一个物理缺口(起点/落点都没变) → 计数继续累计;
                #   端点变了(哪怕段号一样) → 是另一段, 从头计。与后面 mark_dead 应有的
                #   有向边身份是同一个概念(下一批统一到一处定义)。
                _pts_all = list(getattr(plan, 'pts', None) or [])
                _edge_now = None
                if 0 < seg < len(_pts_all):
                    _edge_now = (tuple(_pts_all[seg - 1]), tuple(_pts_all[seg]))
                if _edge_now != getattr(self, '_roam_jump_edge', None):
                    self._roam_jump_edge = _edge_now
                    self._roam_jump_seg = seg
                    self._roam_jump_t = 0
                    self._roam_jump_n = 0
                # ★[2026-11-14 拨乱反正] 这里原来还有一段"过台落地验收"(_roam_gap_landed +
                #   _roam_gap_seg): 它依赖的数据只有已删除的死兜底会写, 点级图从不产 →
                #   恒 False, 白占一个分支还误导排查。整段删除。
                #   跳段的到达判据从此只有一条(下面这行): 双轴进 ROAM_ARRIVE_MAP_PX;
                #   跳不过去由"3次/2000ms → _roam_drop_seg 拉黑重算"兜。
                if abs(dx) <= ROAM_ARRIVE_MAP_PX and abs(dy) <= ROAM_ARRIVE_MAP_PX:
                    self._roam_exec_release()
                    self._roam_jump_seg = -1
                    self._roam_seg = seg + 1
                    return True
                # ★[2026-11-12 用户「跳段落不上另一条绿线,原地蹦」] 跳是带方向的:
                #   对准容差放宽到 jump_d*0.5(缺口跳要留助跑), 起跳【不松方向键】(松了就原地蹦),
                #   落地双轴进容差才松; 重试也保持方向按住再跳。
                try:
                    _jtol = max(ROAM_ARRIVE_MAP_PX,
                                float(getattr(getattr(self, '_roam_engine', None), 'jump_d', 0) or 0) * 0.5)
                except Exception:
                    _jtol = ROAM_ARRIVE_MAP_PX
                _vk = 0x27 if dx > _jtol else (0x25 if dx < -_jtol else 0)
                if _vk and int(getattr(self, '_roam_exec_vk', 0) or 0) != _vk:
                    self._roam_exec_release()
                    self._inject_key(_vk, up=False)
                    self._roam_exec_vk = _vk
                _n = int(getattr(self, '_roam_jump_n', 0) or 0)
                _t0 = float(getattr(self, '_roam_jump_t', 0) or 0)
                # ★★[2026-11-14 用户「按距离起跳: 离多远就起跳, 然后上去」] 只改【起跳前】的判据,
                #   跳的动作/时长/重试计数/拉黑/上梯机制一字未动。
                #   取代 d25fe00d(11-13 16:02) 那条「人必须先走到本段起点 plan.pts[seg-1] ±0.5px 才许跳」:
                #   它的假设是"本段起点=绿线端点最后一点", 但 roam.py 建跳边是【任意点对】
                #   (只要求 dx<=jump_d 且 向上dy<=jump_high), Dijkstra 完全会把跳段起点落在台内
                #   2~6px 的普通点上 → 人要么在那个台内点前反复"对准", 要么对准后在离缺口很远处起跳,
                #   6px 跳距耗在平地上, 落点自然对不上(真机 11:32: 起跳x=78 → 落回x=84, 恰=学习跳远6.0)。
                #   ACT_JUMP 新判据只看一件事: 人到【本段落点(tx,ty)】的水平差 |dx| 是否已进入
                #   这一跳的能力范围 —— 能力值用【建图同一个 jump_d】(面板"跳跃距离"jump_distance
                #   + 学习生效值的路径), 不新造第二个阈值; 没进范围就照上面 967-971 已按好的方向键
                #   继续朝落点走过去, 到了距离再起跳。
                #   ACT_TELEPORT 与 _need_vert(walk 欠垂直) 保留原「先站到段起点」判据不动:
                #   瞬移的能力值是 teleport_d 不是 jump_d, 要不要同样按距离起跳等你确认, 不在这个 hunk 里猜。
                if act == _rm.ACT_JUMP:
                    try:
                        _jmp_d = float(getattr(self._roam_engine, 'jump_d', 0) or 0)
                    except Exception:
                        _jmp_d = 0.0
                    if _jmp_d > 0 and abs(dx) > _jmp_d:
                        return True          # 还没进跳距范围: 继续朝落点走, 不起跳
                else:
                    # ★★[2026-11-13 用户定稿「要跳时就在端点最后一点起跳」] (现仅管瞬移/欠垂直段)
                    #   起跳点 = 本段起点(上一段末点); 必须先走到该点 ±0.5px 才许按跳,
                    #   没对准就继续朝它走、不跳。
                    try:
                        _p0 = list(getattr(plan, 'pts', None) or [])[seg - 1] if seg >= 1 else None
                    except Exception:
                        _p0 = None
                    if _p0 is not None:
                        _dxp = float(_p0[0]) - float(pm[0])
                        _dyp = abs(float(_p0[1]) - float(pm[1]))
                        if abs(_dxp) > 0.5 or _dyp > 1.5:
                            _vkp = 0x27 if _dxp > 0.5 else (0x25 if _dxp < -0.5 else 0)
                            if _vkp and int(getattr(self, '_roam_exec_vk', 0) or 0) != _vkp:
                                self._roam_exec_release()
                                self._inject_key(_vkp, up=False)
                                self._roam_exec_vk = _vkp
                            return True      # 还没站到段起点: 走过去, 不跳
                if _n >= 3 and (now - _t0) >= 2000:
                    self._roam_jump_seg = -1
                    return self._roam_drop_seg(seg, plan, "跳3次没过")
                if _n == 0 or (now - _t0) >= 900:
                    self._roam_jump_n = _n + 1
                    self._roam_jump_t = now
                    if act == _rm.ACT_TELEPORT:
                        # ★[2026-11-13 瞬移归进巡路] 跨缺口空档>跳远时按瞬移键(原旧链 _gap_cross_tick 的动作)
                        _tpk = ""
                        try:
                            _tpk = str(self._get_fight_config().get("teleport_key", "") or "")
                        except Exception:
                            _tpk = ""
                        if not _tpk:
                            self._roam_jump_seg = -1
                            self._roam_exec_release("瞬移键未配置")
                            self._loghub.exception("瞬移键未配置", "跨不过缺口",
                                                   "打怪页瞬移键为空, 巡路瞬移段(%d段)无法跨缺口" % seg,
                                                   "到打怪页配置瞬移键", key='roam|notpkey')
                            return False
                        try:
                            self._tp_fp_arm(now, 1 if dx > 0 else -1, 'x', post_window=True)
                        except Exception:
                            pass
                        self._press_game_key(_tpk, duration=120)
                        self._combat_last_h_teleport = now
                    elif not self._fight_jump_key():
                        # ★[2026-11-12] 跳键没配: 不是"跳了没上去", 别拉黑路径; 报配置问题并停手。
                        self._roam_jump_seg = -1
                        self._roam_exec_release("跳跃键未配置")
                        self._loghub.exception("跳跃键未配置", "跳不了",
                                               "打怪页跳跃键为空, 巡路跳段(%d段)无法起跳" % seg,
                                               "到打怪页配置跳跃键", key='roam|nojumpkey')
                        return False
                    else:
                        # ★★[2026-11-14 修 e72db38d 接错的那一行] 原原理 roam_legacy.py:904-905:
                        #   `elif jk: self._press_game_key(jk, duration=120)` —— 传进去的是【键名】。
                        #   e72db38d 补按键时写成 self._press_game_key(self._inplace_jump_key(), 120):
                        #     ① _inplace_jump_key() 内部自己就按了一次(60~90ms, act="掉台归位·起跳"),
                        #        于是巡路跳段的按键被打上掉台归位的标签、时长也不是 120ms;
                        #     ② 它的返回值是【布尔】, True 又被当键名传进 _press_game_key
                        #        → _key_to_vk(True) 打日志后 return None → 120ms 这次按键【被静默丢掉】,
                        #        debug.log 里 [键名异常] _key_to_vk 收到非字符串 True(bool) 就是它,
                        #        配合 15:34 的"上跳发起5次/时间线跳0次"完全对得上。
                        #   现在按原原理取键名真按一次(时长120ms、act 归回巡路), 不再调 _inplace_jump_key。
                        # ★跳的动作(怎么按/按多久之后的时序)与上梯机制一字未动, 只修"键从哪来、有没有真按"。
                        self._press_game_key(self._fight_jump_key(), duration=120, act="巡路跳段·起跳")
                _lt = getattr(self, '_roam_exec_last', None)
                if not isinstance(_lt, tuple) or _lt[2] != seg:
                    self._roam_exec_last = (float(pm[0]), float(pm[1]), seg, now)
                elif now - float(_lt[3]) >= 800:
                    self._roam_exec_last = (float(pm[0]), float(pm[1]), seg, now)
                return True

            # ── 水平段: 左右走 ──
            if act == _rm.ACT_WALK:
                if abs(dx) <= ROAM_ARRIVE_MAP_PX:
                    # ★[2026-11-13 用户「还是抖动,巡路时」「可以」] 到点不再松键:
                    #   原来每 ≤3.5px 段就 _roam_exec_release() 一次 → 按住/松开交替 = 一抖一抖;
                    #   方向真变了由下面 825-828 的松+按处理, 这里只推进段号。
                    self._roam_seg = seg + 1
                    # ★★[2026-11-12 用户「巡路 到落脚点1/13(107,67) 剩下12段 这种的不要打印了,
                    #   这个过程中的节点不要了」] 每个落脚点一条的过程日志整条删除(一次巡游十几条),
                    #   只留"收到目标""走N段按X""到达"这几种。到达状态更新一行未改。
                    return True
                # ★[2026-11-16 用户"一个引力"重构] 巡路里'路径要经过梯子'时: 前瞻到下一步是上梯, 就【当帧直接】
                #   把人整体交给成熟爬梯状态机 _ladder_mm_goto_tick, 由它按"唯一引力"朝真实梯X走: 到跑跳带→跑跳、
                #   过了带→朝梯走到梯底直跳、停就停。绿线落脚点只是"这里能走", 不是"必须朝它走完"——所以这里不再
                #   去对齐落脚点的 dx, 也就不再出现"被排在梯另一侧的落脚点带着走过梯=走过头"。
                #   ① _climb_state≠none 时漫游执行器被既有让位门挡住、不再抢键(引力唯一);
                #   ② 左右键由 _enter_to_ladder_up 内 _release_move_conflicts 统一松, 再交引力重按(不再"保惯性");
                #   ③ 不再判 band(±8)/engine.ladder_band 交棒距离——goto_tick 自身 LADDER_MM_X_HALF=60 就近锁梯够得着。
                #   开关 _use_ladder_early_arm 关=退回'走到梯底 ROAM_ARRIVE_MAP_PX(1.5)才交棒'(那时 ad≈0, 不触发跑跳)。
                if getattr(self, '_use_ladder_early_arm', True):
                    _arm_j = -1
                    for _j in range(seg + 1, min(len(plan.acts), seg + 4)):
                        if plan.acts[_j] == _rm.ACT_LADDER and all(
                                plan.acts[_k] == _rm.ACT_WALK for _k in range(seg, _j)):
                            _arm_j = _j
                            break
                        if plan.acts[_j] != _rm.ACT_WALK:
                            break
                    if _arm_j >= 0:
                        # ★[2026-11-16 用户"一个引力"重构·只删不加] 删掉 band(±8)交棒距离判定 + "同向保
                        #   惯性/反向先松"那套。绿线落脚点只是"这里能走", 不是"必须朝它走完"——之前人被排在
                        #   梯另一侧的落脚点带着走过梯=走过头。现在前瞻到下一步是上梯, 就【当帧直接】交给爬梯
                        #   状态机 _ladder_mm_goto_tick, 由它按"唯一引力"朝真实梯X走: 到跑跳点跑跳、过了朝梯
                        #   走到梯底直跳、停就停。goto_tick 自身 LADDER_MM_X_HALF=60 就近锁梯(够得着), 不再被
                        #   落脚点绑架。左右键由 _enter_to_ladder_up 内 _release_move_conflicts 统一松, 再交引力重按。
                        _combat_act(self, "上梯", "ladder")
                        self._roam_seg = _arm_j
                        self._roam_p2_seg = _arm_j
                        self._roam_p2_t = now
                        self._roam_p2_ver = int(getattr(self, '_roam_plan_ver', 0) or 0)
                        _sx = _sy = None
                        try:
                            _p0 = plan.pts[_arm_j - 1] if _arm_j >= 1 else None
                            _p1 = plan.pts[_arm_j]
                            _k0 = float(getattr(self, '_purple_k', 0) or PURPLE_K_DEFAULT)
                            _pm0 = (float(pm[0]), float(pm[1]))
                            _ps0 = getattr(self, '_player_screen_pos', None)
                            if _ps0 and _p0 is not None:
                                for _ld in (getattr(getattr(self, '_roam_engine', None), 'ladders', None) or []):
                                    _a = (float(_ld.get('x', 0)), float(_ld.get('y_top', 0)))
                                    _b = (float(_ld.get('x', 0)), float(_ld.get('y_bottom', 0)))
                                    _m1 = (abs(_a[0] - _p0[0]) <= 4 and abs(_a[1] - _p0[1]) <= 4
                                           and abs(_b[0] - _p1[0]) <= 4 and abs(_b[1] - _p1[1]) <= 4)
                                    _m2 = (abs(_b[0] - _p0[0]) <= 4 and abs(_b[1] - _p0[1]) <= 4
                                           and abs(_a[0] - _p1[0]) <= 4 and abs(_a[1] - _p1[1]) <= 4)
                                    if _m1 or _m2:
                                        _sx = float(_ps0[0]) + (_a[0] - _pm0[0]) * _k0
                                        _sy = float(_ps0[1]) + (_a[1] - _pm0[1]) * _k0
                                        break
                        except Exception:
                            _sx = _sy = None
                        self._enter_to_ladder_up(float(pm[0]), float(pm[1]), now,
                                                 monster_screen_x=_sx, monster_screen_y=_sy)
                        if getattr(self, '_climb_state', 'none') == 'none':
                            # [2026-11-16 晚 上梯前清怪整体取消: 原"闸1拦下→原地等清怪"分支已删, 恢复直上梯]
                            self._roam_p2_seg = -1
                            return self._roam_drop_seg(
                                _arm_j, plan, "上梯起不来(没锁到梯)",
                                exc=("上梯起不来", "没锁到梯",
                                     "第%d段 梯端点(%d,%d) 附近没识别到梯" % (
                                         _arm_j, float(plan.pts[_arm_j][0]), float(plan.pts[_arm_j][1])),
                                     "看梯子是否录在绿线附近", 'roam|laddernostart'))
                        return True
                _vk = _roam_walk_vk(self, dx, now)
                _cur = int(getattr(self, '_roam_exec_vk', 0) or 0)
                if _cur != _vk:
                    self._roam_exec_release()
                    self._inject_key(_vk, up=False)
                    self._roam_exec_vk = _vk
                    self._roam_dir_t = now
                    # ★★[2026-11-13 用户「巡路几段的这个,不是说了,小过程不要吗」]
                    #   「巡路 走N段 按右 目标(x,y) dx=+2.0」是每段按键的过程日志, 整条删除。
                    #   按键动作仍照做(上面三行一行未改), 只是不再逐段写盘。
                _lt = getattr(self, '_roam_exec_last', None)
                if not isinstance(_lt, tuple) or _lt[2] != seg:
                    self._roam_exec_last = (float(pm[0]), float(pm[1]), seg, now)
                elif now - float(_lt[3]) >= 800:
                    if abs(float(pm[0]) - _lt[0]) < 0.5 and abs(float(pm[1]) - _lt[1]) < 0.5:
                        return self._roam_drop_seg(
                            seg, plan, "卡住(光点800ms没动)",
                            exc=("巡路卡住", "没走成",
                                 "段%d 目标(%d,%d) dx=%+.1f 光点没动" % (seg, tx, ty, dx),
                                 "已拉黑该边重算绕路; 反复出现=该边被墙/梯挡住",
                                 'roam|stuck'))
                    self._roam_exec_last = (float(pm[0]), float(pm[1]), seg, now)
                return True

            # ── 上梯段 ──
            if act == _rm.ACT_LADDER:
                _combat_act(self, "上梯", "ladder")
                self._roam_exec_release()
                self._roam_p2_seg = seg
                self._roam_p2_t = now
                self._roam_p2_ver = int(getattr(self, '_roam_plan_ver', 0) or 0)
                # ★[2026-11-12 用户「选梯只按就近,可能选到路线外的梯」] 按这一段规划用的梯端点选梯:
                #   梯边在 roam.py#172-179 由「梯(x,y_top)↔梯(x,y_bottom)」吸附建边, 这里反查同一把梯,
                #   把它的端点换成屏幕坐标交给 _enter_to_ladder_up 当固定终点参照 → 不会被就近带到别的梯。
                _sx = _sy = None
                try:
                    _p0 = plan.pts[seg - 1] if seg >= 1 else None
                    _p1 = plan.pts[seg]
                    _k0 = float(getattr(self, '_purple_k', 0) or PURPLE_K_DEFAULT)
                    _pm0 = (float(pm[0]), float(pm[1]))
                    _ps0 = getattr(self, '_player_screen_pos', None)
                    if _ps0 and _p0 is not None:
                        for _ld in (getattr(getattr(self, '_roam_engine', None), 'ladders', None) or []):
                            _a = (float(_ld.get('x', 0)), float(_ld.get('y_top', 0)))
                            _b = (float(_ld.get('x', 0)), float(_ld.get('y_bottom', 0)))
                            _m1 = (abs(_a[0] - _p0[0]) <= 4 and abs(_a[1] - _p0[1]) <= 4
                                   and abs(_b[0] - _p1[0]) <= 4 and abs(_b[1] - _p1[1]) <= 4)
                            _m2 = (abs(_b[0] - _p0[0]) <= 4 and abs(_b[1] - _p0[1]) <= 4
                                   and abs(_a[0] - _p1[0]) <= 4 and abs(_a[1] - _p1[1]) <= 4)
                            if _m1 or _m2:
                                _sx = float(_ps0[0]) + (_a[0] - _pm0[0]) * _k0
                                _sy = float(_ps0[1]) + (_a[1] - _pm0[1]) * _k0
                                break
                except Exception:
                    _sx = _sy = None
                self._enter_to_ladder_up(float(pm[0]), float(pm[1]), now,
                                         monster_screen_x=_sx, monster_screen_y=_sy)
                if getattr(self, '_climb_state', 'none') == 'none':
                    # ★[2026-11-12] 起梯入口没把状态机拉起来(附近没有可识别梯) → 不能当"上梯完成"推进段号
                    #   [2026-11-16 晚 上梯前清怪整体取消: 原"闸1拦下→原地等清怪"分支已删]
                    self._roam_p2_seg = -1
                    return self._roam_drop_seg(
                        seg, plan, "上梯起不来(没锁到梯)",
                        exc=("上梯起不来", "没锁到梯",
                             "第%d段 梯端点(%d,%d) 附近没识别到梯" % (seg, tx, ty),
                             "已拉黑该边重算; 看梯子是否录在绿线附近", 'roam|laddernostart'))
                return True

            # ── 下跳段 ──
            if act == _rm.ACT_DESCEND:
                _combat_act(self, "下跳", "descend")
                self._roam_exec_release()
                self._roam_p2_seg = seg
                self._roam_p2_t = now
                self._roam_p2_ver = int(getattr(self, '_roam_plan_ver', 0) or 0)
                self._descend_mod().start(float(pm[0]), float(pm[1]), now, tx, ty, src="巡路")
                if getattr(self, '_climb_state', 'none') == 'none':
                    self._roam_p2_seg = -1
                    return self._roam_drop_seg(seg, plan, "下跳起不来(状态机没起)")
                return True

            # ── 未知段型: 停手说清楚 ──
            self._roam_exec_release()
            return False
        except Exception as _e:
            # ★[2026-11-12] 异常时方向键可能正按着: 必须走一次松键出口, 否则键卡住、
            #   下一帧 shadow/打怪都以为是自己按的 → 人一直朝一个方向跑。
            # ★★[2026-11-13 用户「异常要放在异常中呀」] 异常必须进【异常栏】, 不能只写 debug.log:
            #   01:56 那次 AttributeError(_roam_drop_seg 缺失) 连抛 105 次, 行为栏只看到
            #   "松键 原因：执行异常", 没人知道到底错在哪。这里限频 3 秒一条写异常栏, 带异常原文。
            # ★★[2026-11-14 用户「先钉死崩溃点」] 原来只打异常 repr, 看不出是哪一行把 bool 传进了
            #   _key_to_vk(dt_main:32050 kn=key_name.lower()) → 执行器整帧作废 → 上梯段驱动点
            #   (本文件 878 行)永远到不了 → _climb_state=to_ladder 挂 51 秒、状态机日志 0 条、
            #   40 秒所有动作 0.0s = 人在梯子下发呆不起跳(真机 01:09:05~01:09:23 每帧抛)。
            #   只补【栈尾6行 + 3秒限频】诊断, 不改任何判定/发键; 钉到行之后本段可删。
            #   ★放在松键【之前】: 松键出口自己也可能抛(探针实测), 放后面就永远打不出栈。
            try:
                _now_tb = time.time() * 1000.0
                if _now_tb - float(getattr(self, '_roam_exc_tb_t', 0) or 0) >= 3000.0:
                    self._roam_exc_tb_t = _now_tb
                    _tb = traceback.format_exc().strip().splitlines()
                    _debug_log("[巡路执行·栈] %s" % (" | ".join(_tb[-6:]),))
            except Exception:
                pass
            self._roam_exec_release("执行异常")
            _debug_log("[巡路执行] 异常: %r" % (_e,))
            try:
                self._rlog_throttle('roam_exec_exc',
                                    "巡路 执行异常: %s" % (_e,), 3000, log='exception')
            except Exception:
                pass
            return False
