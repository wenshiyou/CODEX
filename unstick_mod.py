# -*- coding: utf-8 -*-
"""解卡模块(用户2026-11-12 定稿: 解卡归一, 只留两套)。

 1. 梯子解卡  LadderStuck.ladder_check()  ← 原 dt_main#36950-37053 整段原文(判据/横跳时序一字未改)
 2. 左右解卡  WalkStuck.walk_loop()       ← 原 dt_main#38363-38622 六个 _unstick_* 整段原文
其余解卡实现已按用户要求删除: 哨兵走路卡(与左右解卡重复)、旧爬梯相位机(0 调用)、旧主线卡2秒解卡、意图登记/哨兵弹窗。

★[2026-11-15 用户「在解卡线程上弄一个归位检测」] 监管线程又挂了一个【归位监管】(不是解卡):
 3. 归位监管  FallReturnWatch.check()     ← 只看归位走路段: 停2秒/假到达/断了/偏移 → 置令重启归位(重算路径)。
    只置令不发键(键权仍归主线执行器一家); 梯子上卡住归梯子解卡管(用户分工), 普通坐标巡路不监管
    (用户: 有怪卡住一会没事, 等怪出来原地打)。重启消费在 dt_main._roam_feed_goal 掉台分支。

线程拓扑不变: 监管线程(_move_watchdog_loop)每轮调 ladder_check + fall_return_check;
左右解卡仍由 unstick_worker 线程跑 walk_loop。解卡只发键, 不改主线状态; 归位监管只置令, 不发键。
"""
import time

from dt_main import (
    FALL_DEV_HOLD_MS,
    FALL_DEV_OFF_PATH_PX,
    LADDER_STUCK_DOT_DY,
    LADDER_STUCK_MS,
    LADDER_STUCK_X_TOL,
    LOG_RED,
    SLOPE_HIGH_DOWN_BLOCK_MS,
    _GRAB_STATS,
    VK_DOWN,
    VK_LEFT,
    VK_RIGHT,
    VK_UP,
    _debug_log,
    random,
    time,
    user32,)

# ==== 梯子解卡 ====


class LadderStuck(object):
    def __init__(self, bot):
        self.b = bot

    def ladder_check(self):
        """在梯上(后脑可见)第一次→本次跨度≥LADDER_STUCK_MS 且光点Y没动 → 松方向键+右+跳 横跳解卡。"""
        return _wd_check_ladder_stuck(self.b)


# ==== 左右移动解卡 ====


class WalkStuck(object):
    def __init__(self, bot):
        self.b = bot

    def reset(self):
        return _unstick_reset(self.b)

    def walk_loop(self):
        """独立线程体: 方向键压住且光点X满 UNSTICK_WINDOW_MS 没动 → 压方向+跳(最多3次→冻结该侧10秒)。"""
        return _unstick_loop(self.b)


# ==== 归位监管(2026-11-15 用户「在解卡线程上弄一个归位检测」; 不是解卡, 只置令不发键) ====


class FallReturnWatch(object):
    """归位监管: 归位指令发了但人卡在路上(没完成也没到目标) → 置令重启归位, 主线重算路径。

    用户2026-11-15 分工 + 2026-11-16 补全("中间断了/不动了/偏移了路径, 直接重算路径再继续"):
      · 卡在梯子上 → 梯子解卡管(归位与解卡同时运行), 本监管【跳过一切爬梯/下跳/起跳动作态】;
      · 卡在平台上不动 → 本监管: 光点停2秒 → 重启;
      · 已报到达但人不在绿线(假到达) → 立即重启;
      · 断了 = 归位活跃但影子规划为空(路径没了) → 攒满 FALL_DEV_HOLD_MS 重启(防帧间缝隙);
      · 偏移 = 光点到剩余路径折线(原段点 pts[seg:], 非"光点作线头"的显示线)距离
              > FALL_DEV_OFF_PATH_PX 连续 FALL_DEV_HOLD_MS(在走但走不到线上去/被顶歪) → 重启;
      · 普通坐标巡路(跨台等)卡住 → 不管(用户: 有怪等一会原地打, 问题不大)。
    重启 = 置 _fall_restart_req, 由主线 _roam_feed_goal 掉台分支消费(清目标重喂=段号/到达复位+重算路径)。
    本组件不发任何键、不改规划 —— 键权唯一出口仍是主线执行器, 不做第二个脑子。
    两次重启间隔冷却2秒(给执行器重新走路的时间); 连续重启计数 _fall_restart_n 由主线在
    "贴边离线3次重启无效"时消费为有界放弃(交回主线), 不无限循环。"""

    def __init__(self, bot):
        self.b = bot
        self._anchor = None      # (t0, x0, y0): 停稳判定锚点
        self._off_t0 = None      # 断了/偏移 连续起始ms(回到线上或规划恢复即清零)

    def check(self):
        b = self.b
        try:
            now = time.time() * 1000
            if not b._fall_return_active():
                self._anchor = None
                self._off_t0 = None
                b._fall_restart_req = False
                b._fall_restart_n = 0
                return
            # 梯子/下跳/起跳后等动作态一律跳过(用户: 梯子上有解卡, 不用管他); 只看走路段。
            if getattr(b, '_climb_state', 'none') != 'none' \
                    or int(getattr(b, '_roam_p2_seg', -1) or -1) >= 0 \
                    or b._in_vertical_motion():
                self._anchor = None
                self._off_t0 = None
                return
            mp = getattr(b, '_player_map_pos', None)
            if mp is None:
                return                       # 光点瞬丢=数据缺失, 锚点保留(同梯子解卡口径)
            x, y = float(mp[0]), float(mp[1])
            # ★[2026-11-16] 断了/偏移 每轮先判(不等停满2秒): 剩余路径=规划原段点 pts[seg:]
            #   (显示用的剩余路径以光点作线头、距离恒0, 不能用在这里)。
            _pl = getattr(b, '_roam_shadow_plan', None)
            _pts = list(getattr(_pl, 'pts', None) or []) if _pl is not None else []
            # plan=None=还没算过路(切入头几帧正常), 不算断; plan在而 pts空=真断了。
            _broken = _pl is not None and not _pts
            _dev = 0.0
            if _pts:
                _seg = int(getattr(b, '_roam_seg', 1) or 1)
                _rest = _pts[_seg:] if _seg < len(_pts) else _pts[-1:]
                try:
                    if len(_rest) >= 2:
                        _dev = b._point_to_polyline_dist(x, y, _rest)
                    elif _rest:
                        _dev = max(abs(x - float(_rest[0][0])), abs(y - float(_rest[0][1])))
                except Exception:
                    _dev = 0.0
            if _broken or _dev > FALL_DEV_OFF_PATH_PX:
                if self._off_t0 is None:
                    self._off_t0 = now
                _off_ms = now - self._off_t0
            else:
                self._off_t0 = None
                _off_ms = 0.0
            if self._anchor is None:
                self._anchor = (now, x, y)
                return
            t0, x0, y0 = self._anchor
            _arrived = getattr(b, '_roam_arrived_goal', None) is not None
            _off_line = not b._dot_on_any_platform(mp)
            _fake_arrive = bool(_arrived and _off_line)
            _off_bad = _off_ms >= FALL_DEV_HOLD_MS
            if max(abs(x - x0), abs(y - y0)) >= 2.0 and not _off_bad:
                # 在动(走路/被击退飞)且没偏出/没断: 刷新锚点、清重启计数。2px门槛=光点整数化±1抖动不算动。
                # "报了到达但人还在走"的瞬时窗同样按在走刷新(2026-11-15 原语义); 真离线会停下来走假到达触发。
                self._anchor = (now, x, y)
                b._fall_restart_n = 0
                return
            if not _off_bad and not _fake_arrive and (now - t0) < 2000.0:
                return                       # 停着: 还没停满2秒(假到达/断了/偏线不受这条限制)
            if now - float(getattr(b, '_fall_restart_last_t', 0) or 0) < 2000.0:
                return                       # 冷却: 上次重启后给执行器2秒重走, 不连环重启
            b._fall_restart_last_t = now
            b._fall_restart_req = True
            b._fall_restart_n = int(getattr(b, '_fall_restart_n', 0) or 0) + 1
            # 锚点留在原地(不清空): 下一轮若人动了要能立刻识别"重新走动→计数清零";
            # 冷却2秒挡住连环置令, 不会因保留锚点而重复触发。
            self._anchor = (now, x, y)
            self._off_t0 = None
            if _fake_arrive:
                _why = '已报到达但人离线(假到达)'
            elif _broken:
                # ★[2026-11-26 用户「问题一: 人在最边上掉台时, 说路径找不到」——留痕刀, 零行为变化]
                #   以前只报"无规划"两个字, 说不出【为什么】算不出(起点离线? 终点没节点? 目标台不在图上?),
                #   排查只能靠猜 = 违反规则4「日志文案必须与判据同步」。pts 空是判据, reason 就是它的因。
                _why = '路径断了(归位中无规划, 攒%.0fms; 引擎原话: %s)' % (
                    _off_ms, str(getattr(_pl, 'reason', '') or '-')[:80])
            elif _off_bad:
                _why = '偏移路径(离线%.1fpx>%.1f 攒%.0fms)' % (_dev, FALL_DEV_OFF_PATH_PX, _off_ms)
            else:
                _why = '路上2秒没动'
            _debug_log("[归位监管] %s: 光点(%.1f,%.1f) → 置令重启归位(第%d次,重算路径)" % (
                _why, x, y, b._fall_restart_n))
        except Exception as e:
            try:
                _debug_log("[归位监管] 检测异常: %r" % (e,))
            except Exception:
                pass


# ==== 对外 ====


class Unstick(object):
    """解卡总入口(两个解卡组件+一个归位监管), dt_main 只持有本对象。"""

    def __init__(self, bot):
        self.b = bot
        self.ladder = LadderStuck(bot)
        self.walk = WalkStuck(bot)
        self.fall = FallReturnWatch(bot)

    def ladder_check(self):
        return self.ladder.ladder_check()

    def walk_loop(self):
        return self.walk.walk_loop()

    def fall_return_check(self):
        return self.fall.check()


# ===== 以下原文搬迁 =====
# ---- dt_main:36950-37053 原文搬迁: _wd_check_ladder_stuck ----
def _wd_check_ladder_stuck(self):
        """爬梯卡住监管(独立监管线程,用户2026-09-28;2026-11-16 用户定稿三条件少一样都不行):
        【后脑勺在(≥BACK_ON_LADDER_THR) + 光点在梯子上(X贴梯且Y在梯身段内, _dot_on_ladder_body) +
        第一次后脑起算≥2秒且Y没动】三者齐备才横跳解卡; 任一不满足=不触发。
        逻辑:第一次出现后脑→记录时间和Y开始计时;Y动了→重置计时;第N次出现后脑→检查距离第一次的时间;
        超过2秒且Y没动=卡住,触发横跳;没超过2秒→继续等。
        只置令 self._ladder_stuck_cmd,绝不发键(物理横跳由主线_ladder_stuck_recover_tick执行)。
        正在解卡/令未消费/冷却窗/已达放弃次数 不检测。全程try自保护,绝不崩主线。"""
        try:
            now = time.time() * 1000
            # 不看climbing状态,任何时候都检测
            if getattr(self, '_ladder_stuck_phase', None) is not None:
                return  # 主线正在解卡,不重复检测
            # 用户2026-10-14卡梯门控顺序:先光点X贴某把录制梯±1→再检测后脑→再2秒Y不动。光点不贴梯(平台/地面,
            # 实测离最近梯8-13px)直接清掉卡梯计时返回、不检测后脑——从源头杜绝地面黑发团误检back+横版水平移动Y恒定不动导致每2秒误横跳。
            mp = getattr(self, '_player_map_pos', None)
            if mp is None:
                # ★★[2026-11-12 根因修正·用户「从根上解决,不要打补丁」] 光点瞬丢=数据缺失,
                #   不是"人动了"的反证。原来这里把 2 秒计时清零 → 每 100ms 一轮, 2 秒跨度
                #   永远攒不满(真机 debug.log 13:22:52/13:23:35 每次都断在 ~1000ms)。
                #   现在:只跳过本轮, 计时保留; 只有【真反证】(光点Y动了/横跳完成)才清零。
                self._ladder_stuck_last_y = None
                return
            # ★★[2026-11-16 用户定稿·解卡三条件少一样都不行: 后脑 + 光点在梯子上 + 停2秒]
            #   "在梯子上"从旧"只判X贴梯±1"升级为 _dot_on_ladder_body 的 X+Y 硬证(光点Y必须落在该梯
            #   y_top~y_bottom 段内): 旧门下同X的上/下平台站桩也被算"在梯上", 配黑发误检后脑=Y恒定2秒
            #   → 误横跳; 且没录梯子时旧门恒放行, "在梯子上"根本无从证明 → 现在证明不了=不在=不检测。
            #   计时生存规则沿用 2026-11-12 根治(数据闪烁≠反证): 本轮条件不满足只跳过, 计时保留,
            #   仅"真反证"(光点Y动了≥6px / 横跳完成)才清零。
            if not self._dot_on_ladder_body(mp[0], mp[1]):
                self._ladder_stuck_last_y = None
                return
            # ★★[2026-11-17 用户定稿] 人物光点与【梯顶】坐标重合(±0.5px 容差) → 不进行横跳解卡:
            #   到顶站着时(Y=梯端 y_top, 爬梯模块容差1判"到顶")在解卡眼里仍是"在梯身上",
            #   配后脑闪现一帧就被误判"卡在梯上"→横跳(实测 19:33:25 人到顶后脑早没了仍解卡)。
            #   到顶后的"补按100ms开打/松键开主线"由爬梯模块自己接管, 解卡让位。
            try:
                _lds_top = getattr(self, 'ladders', None) or []
                _dx_f = float(mp[0])
                _dy_f = float(mp[1])
                for _t in _lds_top:
                    if abs(float(_t['x']) - _dx_f) > float(LADDER_STUCK_X_TOL):
                        continue
                    if abs(_dy_f - float(_t['y_top'])) <= 0.5:
                        self._ladder_stuck_first_back_t = 0
                        self._ladder_stuck_first_back_y = None
                        self._ladder_stuck_miss_n = 0
                        return
            except (KeyError, TypeError, ValueError):
                pass
            # ★[2026-11-16] 原"没录梯子只在真爬梯状态才检测"(10-30)与"忙态放宽"(11-12)两道后续闸
            #   已被上面 _dot_on_ladder_body 硬门整体覆盖(没录梯=证明不了在梯上=直接不检测), 整段删除不留死码。
            # 光点已贴在梯上,才看后脑(用户2026-09-28:第一次后脑计时+Y没动+超2秒→横跳;Y在动就不用跳)
            # ★[2026-10-30 05:16 用户取消]「战斗锁怪中禁横跳解卡」这道闸已按用户要求撤销——
            #   战斗中站定也可能是真卡梯,横跳解卡照常;只保留下面"没录梯子只在climbing才检测"的闸。
            bv, _bs = self._back_head_visible()
            try:
                y = float(mp[1])
            except Exception:
                return
            # Y动了→重置第一次后脑计时(真在往上爬,不卡)
            # ★★[2026-11-12 用户「在梯上2秒不动就横跳, 逻辑别改」] 判据仍是"2秒不动",
            #   但"动"要与【第一次后脑时的 Y】比 ≥6px 才算真在爬: 光点整数化帧间抖动 2px 极常见,
            #   原来逐帧比 2px → 每 100ms 把 2 秒计时清零, 人真卡在梯上反而永远触发不了
            #   (真机日志 09:08:18 第一次后脑Y=70 → 攒到1660ms 被清零, 再来一次 Y=82)。
            _fb_y = self._ladder_stuck_first_back_y
            if self._ladder_stuck_first_back_t and _fb_y is not None \
                    and abs(y - float(_fb_y)) >= LADDER_STUCK_DOT_DY * 3.0:
                # ★[2026-11-12] 这是唯一保留的清零点(真反证=人在爬)。加一条日志,
                #   以后"解卡没反应"能直接看出是不是这一条把 2 秒跨度打断的。
                _debug_log("[监管线] 光点Y动了(%.1f→%.1f,差%.1f≥%.1f)重新计时" % (
                    float(_fb_y), y, abs(y - float(_fb_y)), LADDER_STUCK_DOT_DY * 3.0))
                self._ladder_stuck_first_back_t = 0
                self._ladder_stuck_first_back_y = None
            self._ladder_stuck_last_y = y
            # ★★[2026-11-17 用户定稿·收窄 11-12"数据闪烁≠反证"] 后脑连续缺失>3轮(≈300ms@100ms轮询)
            #   → 清零重计。原规则"计时保留"把判据放宽成"首帧有后脑+2秒后任意一帧有后脑"——
            #   中间 2 秒后脑早没了(人到顶/落地)也算数, 这就是"后脑不在也能触发"的原因;
            #   收窄后语义回到"2 秒期间后脑一直在": 单帧闪烁不清(保留原防抖意图), 连缺 300ms 就是真的不在。
            if not bv:
                self._ladder_stuck_miss_n = int(getattr(self, '_ladder_stuck_miss_n', 0) or 0) + 1
                if self._ladder_stuck_miss_n > 3:
                    self._ladder_stuck_first_back_t = 0
                    self._ladder_stuck_first_back_y = None
                    self._ladder_stuck_miss_n = 0
                    _debug_log("[监管线] 后脑连续缺失>3轮(约300ms) → 卡梯计时清零重计(后脑不在不解卡)")
            else:
                self._ladder_stuck_miss_n = 0
            if bv:
                if self._ladder_stuck_first_back_t == 0:
                    # 第一次出现后脑→记录时间和Y,开始计时
                    self._ladder_stuck_first_back_t = now
                    self._ladder_stuck_first_back_y = y
                    _debug_log("[监管线] 第一次后脑出现,开始计时(光点Y=%.1f)" % y)
                else:
                    # 第N次出现后脑→检查距离第一次的时间
                    _span = now - self._ladder_stuck_first_back_t
                    _first_y = self._ladder_stuck_first_back_y
                    _y_same = (_first_y is not None
                               and abs(y - float(_first_y)) < LADDER_STUCK_DOT_DY * 3.0)
                    if _span >= LADDER_STUCK_MS and _y_same:
                        # 超2秒且Y没动=卡住,监管线程直接发键横跳(用户2026-09-28)
                        _debug_log("[监管线] 爬梯卡住:第一次后脑到本次后脑跨度%.0fms≥%dms且光点Y=%.1f没动,直接横跳解卡" % (
                            _span, LADDER_STUCK_MS, y))
                        self._rlog("爬梯卡住(在梯%.0fs不动),横跳解卡" % (LADDER_STUCK_MS / 1000.0), LOG_RED, log='exception')
                        # 横跳时序:松键→按右键100ms→按跳(同时按右键)→松右键→松跳(用户2026-09-28)
                        for _vk in (VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT):
                            if _vk in self._random_move_keys:
                                self._key_up(_vk)
                        self._key_down(VK_RIGHT)
                        time.sleep(0.1)
                        self._combat_act("解卡一次", "unstick")
                        _jk = self._get_fight_config().get('jump_key', '')
                        _jvk = self._key_to_vk(_jk) if _jk else None
                        if _jvk is not None:
                            self._key_down(_jvk)  # 跳键也用keybd_event,和方向键一致
                        time.sleep(0.08)
                        self._key_up(VK_RIGHT)
                        if _jvk is not None:
                            self._key_up(_jvk)
                        _debug_log("[监管线] 横跳完成,重置计时继续检测")
                        self._rlog("横跳解卡完成，观察是否恢复移动", log='exception')
                        self._ladder_jump_last_t = now   # 记横跳时刻,哨兵爬梯判定避让窗用(防腾空误判)
                        # 重置第一次后脑计时,继续检测(一直卡一直跳)
                        self._ladder_stuck_first_back_t = 0
                        self._ladder_stuck_first_back_y = None
                        self._ladder_stuck_last_y = None
                    elif _span < LADDER_STUCK_MS:
                        _debug_log("[监管线] 第N次后脑出现,距第一次%.0fms<%dms,继续等" % (_span, LADDER_STUCK_MS))
        except Exception as e:
            try:
                _debug_log("[监管线] 爬梯卡住检测异常: %s" % e)
            except Exception:
                pass

# ---- dt_main:38363-38367 原文搬迁: _unstick_dir_held ----
def _unstick_dir_held(self, vk):
        """方向键是否真的按着: 以物理按键状态为准(GetAsyncKeyState)。
        ★★[2026-11-12 用户「左右解卡的只要人物从移动到停就立马跳,他没有检测是不是没有按压键」]
           原实现是「键册 OR 物理键」: 键册(战斗/巡路两套)只要残留一条没清, 人明明没按键
           也会被判成"正按着方向键在走" → 停下 1 秒就补跳。现在物理键查得到就以物理为准,
           查不到(异常/无user32)才退回键册, 并在返回里带上"是否物理"供调用方取证。"""
        try:
            return bool(user32.GetAsyncKeyState(vk) & 0x8000)
        except Exception:
            return (vk in getattr(self, '_combat_held_keys', ())
                    or vk in getattr(self, '_random_move_keys', ()))

# ---- dt_main:38369-38381 原文搬迁: _unstick_attack_vks ----
def _unstick_attack_vks(self):
        """攻击键VK表(主攻+群攻)。"""
        out = []
        try:
            _fc = self._get_fight_config() or {}
            for _n in (_fc.get("atk1_key", ""), _fc.get("aoe_key", "")):
                if _n:
                    _v = self._key_to_vk(_n)
                    if _v:
                        out.append(int(_v))
        except Exception:
            pass
        return out

# ---- dt_main:38383-38390 原文搬迁: _unstick_repress ----
def _unstick_repress(self, vk):
        """补压方向键=纯再按一次keydown(用户:多压一次没事,省一个判定)。
        不松键、不改两套键册(_combat_held_keys/_random_move_keys)——键册归主线管,
        补压只负责把"名义按住实际失效"的物理键顶回去,谁按的谁松。"""
        try:
            self._inject_key(vk, up=False)
        except Exception:
            pass

# ---- dt_main:38392-38396 原文搬迁: _unstick_reset ----
def _unstick_reset(self):
        self._unstick_mon = None
        # ★[2026-11-04 16:25] 基准一起清:下次重新从"当前光点"开始计时(轴也重判)
        self._unstick_axis = None
        self._unstick_last = None

# ---- dt_main:38398-38510 原文搬迁: _unstick_handle ----
def _unstick_handle(self, mdir, vk, mmp, now):
        """卡住了,按锁定怪相对位置三分支(方案第四步)。只读已发布属性+发键。"""
        _pp = (getattr(self, '_player_screen_pos', None)
               or getattr(self, '_raw_char_pos', None))
        _lk = getattr(self, '_b_lock', None)
        _fc = self._get_fight_config() or {}
        _jump = str(_fc.get("jump_key", "") or "")
        _below = False
        _dx = 0
        try:
            if _lk and _pp:
                _dx = abs(int(_lk[0]) - int(_pp[0]))
                _below = (int(_lk[1]) - int(_pp[1])) > self.UNSTICK_DOWN_Y
        except Exception:
            pass
        # 分支②下跳:人在上怪在下 且 已到怪正下(X差<150) → 松键+向下跳,落地自动清锁重锁(_enter_descend全套)
        if _below and _dx < self.UNSTICK_DOWN_X and _jump:
            if (now - int(getattr(self, '_slope_high_last_jump', 0) or 0)) < SLOPE_HIGH_DOWN_BLOCK_MS \
                    or self._bound_block_down():
                _unstick_repress(self, vk)      # 腾空余温窗/已到下限平台:这轮不下跳,只补压方向
                self._unstick_mon = {'vk': vk, 'dir': mdir, 'x0': mmp[0], 't0': now, 'atk': False}
                return
            _debug_log("[解卡] 卡住且怪在下方(X差%d<150) → 松键下跳+清锁重锁" % _dx)
            try:
                self._descend_mod().start(int(_pp[0]), int(_pp[1]), now, int(_lk[0]), int(_lk[1]),
                                         src="解卡·怪在下方")
            except Exception as _e:
                _debug_log("[解卡] 下跳发起异常: %s" % _e)
            _unstick_reset(self, )
            return
        # 分支③只走:人在上怪在下 但 X差≥150(还没到正下) → 只补压方向,不跳
        if _below and _dx >= self.UNSTICK_DOWN_X:
            _unstick_repress(self, vk)
            _debug_log("[解卡] 卡住且怪在下方但X差%d≥150 → 只补压方向不跳" % _dx)
            self._unstick_mon = {'vk': vk, 'dir': mdir, 'x0': mmp[0], 't0': now, 'atk': False}
            return
        # 分支①起跳(默认):补压方向键一次+跳一次;连续3次跳完光点没动 → 冻结该方向怪10秒→反方向锁怪
        _jumps = int(getattr(self, '_unstick_jumps', 0) or 0)
        if now - int(getattr(self, '_unstick_jump_t', 0) or 0) > self.UNSTICK_JUMP_STALE_MS:
            _jumps = 0
        if _jumps >= self.UNSTICK_JUMP_MAX:
            _lk3 = _lk
            if _lk3 and _pp:
                self._abort_unreachable_target(_lk3[0], _lk3[1], now, why='解卡连跳3次没动')
            else:
                _fz = getattr(self, '_walk_side_freeze', None)
                if not isinstance(_fz, dict):
                    _fz = {}
                    self._walk_side_freeze = _fz
                _fz[mdir] = now + 10000
                self._release_combat_move()
                try:
                    self._b_lock = None
                    self._b_lock_tier = None
                except Exception:
                    pass
            _debug_log("[解卡] 连续3跳光点没动 → 冻结%s侧10秒,改锁反方向;没反方向怪=站着等刷新" % mdir)
            # ★[2026-11-04 定稿] 解卡失败累计,失败3次停止运行
            self._unstick_fail_total = int(getattr(self, '_unstick_fail_total', 0) or 0) + 1
            _uf = self._unstick_fail_total
            _debug_log("[解卡] 解卡失败第%d/3次" % _uf)
            try:
                self._rlog("解卡失败第%d次(共3次,满3次停止运行)" % _uf, log='exception')
            except Exception:
                pass
            if _uf >= 3:
                _debug_log("[解卡] 解卡连续失败3次 → 停止运行")
                try:
                    self._rlog("解卡失败3次,已停止运行", log='exception')
                except Exception:
                    pass
                self._unstick_fail_total = 0
                try:
                    self._stop_random()
                except Exception as _e2:
                    _debug_log("[解卡] 停止运行异常: %r" % (_e2,))
                self._unstick_jumps = 0
                _unstick_reset(self, )
                return
            self._unstick_jumps = 0
            self._unstick_jump_t = 0
            _unstick_reset(self, )
            return
        # ★[2026-11-07 用户「检测一秒为一段、0.2秒左右一次」]动作节流:距上次补压/跳不足200ms → 本拍只等
        #   (判定窗口 UNSTICK_WINDOW_MS 不变,一段之内最多5次动作,而不是一段只动作一次)
        if now - float(getattr(self, '_unstick_act_t', 0) or 0) < 200:
            return
        self._unstick_act_t = now
        _unstick_repress(self, vk)
        if _jump:
            # ★[2026-11-07 用户「跳完一次后要1.5-2秒后才能再跳」]跳间隔:未到只补压方向,不加连跳计数
            # ★★[2026-11-09 随机修复]以 _combat_last_jump 为锚:跳完(锚变)才重摇一次,
            #   同一间隔内每帧读同一个值(原来每帧重摇 1500~2000 → 实测只剩 1500~1581,等于固定 1.5 秒)。
            _jlast = float(getattr(self, '_combat_last_jump', 0) or 0)
            _jgap = getattr(self, '_unstick_jump_gap', None)
            if _jgap is None or getattr(self, '_unstick_jump_gap_at', None) != _jlast:
                _jgap = random.randint(1500, 2000)
                self._unstick_jump_gap = _jgap
                self._unstick_jump_gap_at = _jlast
            if now - _jlast < _jgap:
                self._unstick_mon = {'vk': vk, 'dir': mdir, 'x0': mmp[0], 't0': now, 'atk': False}
                return
            # ★[22:16 第4条] 解卡跳之前先松攻击键
            self._release_atk_hold(force=True)
            self._press_game_key(_jump, duration=120)
            try:
                self._combat_last_jump = now
            except Exception:
                pass
        self._unstick_jumps = _jumps + 1
        self._unstick_jump_t = now
        self._unstick_mon = {'vk': vk, 'dir': mdir, 'x0': mmp[0], 't0': now, 'atk': False}
        _debug_log("[解卡] 朝%s压键2秒光点没动(<2px) → 补压方向+跳一次(%d/3)%s" % (
            mdir, self._unstick_jumps, "(与跳高打同时发生只看跳高打,互不干扰)"))

# ---- 缓存兜底哨(用户2026-11-25拍板: 在解卡线程上做检测, 当清未清/当停没停→介入强清一次) ----
# ★★挂解卡 worker(50ms一拍, dt:42381 独立daemon): 主循环卡死、检测线程死掉, 这根线程照跑,
#   是全工程唯一能兜"主线自己没走到清口"场景的活哨。只做"当清未清就强清"一件事,
#   绝不碰正常节奏(用户: 清的不要太严, 免得误判):
#   兜底① 锁着怪空转满30秒(伤害钟/血条钟/锁生钟三个全老)=判死腿被跳过或检测供断 → 强清一套;
#   兜底② 主循环心跳 t_main 停滞满8秒(5秒松键腿由现行看门狗 dt:591~602 负责, 本哨
#   接在其后收尾: 残按强制松 + 当清未清的缓存整套强清) = 当停没停/当清未清 → 复位一次。
#   两条共用30秒限频(误判面=最多每30秒一次复位, 判据本身已是硬异常);
#   清列与判死清账块同形(dt:45261~45270)+锁走唯一出口 _b_lock_drop, 不新建第二套清单。
#   原地打怪(_inplace_running)照常可兜: 它站定等刷=无锁状态, 兜底①要"锁着"才可能触发,
#   不误伤; 本哨也不发任何移动/攻击键, 与解卡判卡互不干扰(判卡腿各有 continue, 哨在它们之前跑完)。
_FB_SPIN_MS = 30000     # 兜底①: 空转锁判老阈值(用户2026-11-25 23:5x定稿 90→30s:
                        #   正常战斗几秒内必刷伤害/血条一钟, 30s 三钟全停仍是判死链死透;
                        #   误判面由 30s 限频兜住=最多一分钟两次复位)
_FB_STALL_S = 8.0       # 兜底②: 心跳停滞阈值(现行看门狗5s先松键, 哨留3秒余量再接管清)
_FB_GAP_MS = 30000      # 两条共用最小介入间隔


def _fb_watchdog(b):
    """兜底哨本体: 全只读判据+幂等清; 全程try, 绝不拖垮解卡本职。"""
    try:
        if not getattr(b, '_running', False):
            return
        # ★[2026-11-25 用户"运行中才介入"] park(游戏后台)闸: 本行下方原583处解卡判卡腿
        #   自己就不在后台判卡, 哨同规矩——后台截图停帧=三钟齐停是【正常暂停】不是死机,
        #   不加这道闸, 后台挂30秒就会被兜底①误当空转锁清一套(正反双检抓出的盲区)。
        if b._game_parked():
            return
        _now_ms = time.time() * 1000.0
        if _now_ms - float(getattr(b, '_fb_last_t', 0.0) or 0.0) < _FB_GAP_MS:
            return
        _why = None
        # 兜底①: 空转锁 —— 锁着怪, 但伤害/血条/锁生三钟全体老化>=30s
        if getattr(b, '_b_lock', None) is not None:
            _ts = max(int(getattr(b, '_dmg_last_hit_ms', 0) or 0),
                      int(getattr(b, '_hp_last_seen_ms', 0) or 0),
                      int(getattr(b, '_b_lock_time', 0) or 0))
            if _ts > 0 and _now_ms - _ts >= _FB_SPIN_MS:
                _why = "空转锁%.0fs(伤害/血条/锁生三钟全老=判死腿没走到)" % ((_now_ms - _ts) / 1000.0)
                # 先合法缴械: 门关着多半因"已出手未判死"(30s无血伤=空按残键), 强松后
                # attacking 至多1秒必假 → 锁冻结门自然开门; 本拍 _b_lock_drop 若仍被门
                # 拦回(内部留痕), 30s 后复看必清锁; 期间若伤害钟刷新(真打进去了)=判据不再
                # 满足, 哨自动收兵。原则: 哨不砸门, 只加速开门——11-20"攻击中不动锁"铁律不破。
                try:
                    if getattr(b, '_atk_hold_vk', None) is not None:
                        b._release_atk_hold(force=True)
                except Exception:
                    pass
        # 兜底②: 主循环卡死收尾 —— 心跳停满8秒(键由5s腿先松过, 这里扫缓存+残按的尾)
        if _why is None:
            try:
                _tm = float(_GRAB_STATS.get('t_main', 0.0) or 0.0)
            except Exception:
                _tm = 0.0
            if _tm > 0 and (time.time() - _tm) >= _FB_STALL_S:
                _why = "主循环心跳停%.0fs(当停没停/当清未清)" % (time.time() - _tm)
                try:
                    if getattr(b, '_atk_hold_vk', None) is not None:
                        b._release_atk_hold(force=True)
                except Exception:
                    pass
        if _why is None:
            return
        b._fb_last_t = _now_ms
        _n0 = 0
        try:
            if getattr(b, '_b_lock', None) is not None:
                b._b_lock_drop('兜底哨')          # 松锁唯一出口, 不另写第二套
            _n0 = len(b._monster_hub.targets() or [])
            b._flush_combat_caches()     # ★[2026-11-25 第10规] P02清单唯一定义(dt_main), 哨兵手抄14行退役
            b._b_hp_confirmed = False    # 哨兵特有: 血条判活旗清零(清单外, 与判死线同形)
            b._vision_scan_cache = None  # 哨兵特有: 视野缓存+新鲜戳(P02清单不含显示层)
            b._vision_scan_cache_t = 0.0
            b._combat_decision_packet = None
        except Exception as _e:
            _debug_log("[兜底哨] 强清异常:%r" % (_e,))
        _debug_log("[兜底哨] %s → 强清缓存一次(弃怪池%d+血伤/锁/视野/决策包整套)" % (_why, _n0))
    except Exception:
        pass


# ==== [2026-11-28 用户定稿] 转向兜底腿(挂在解卡线程上常驻监测, 不是第三套解卡) ====
FACE_FIX_COOLDOWN_MS = 1000     # 两次介入之间的冷却 —— 用户原话「一秒够了」, 唯一读者本函数
FACE_FIX_STALE_MS = 1500        # 事实新鲜期: whiff 500ms 一窗一条, 留 3 个窗没再报=人早不在出手
                                #   (怪跑了/已打死/停了), 这时转脸没有意义 → 不许凭陈旧账起转。


def _face_fix_watch(self):
    """★[2026-11-28 用户定稿·转向兜底腿] 怪物空打 + 人怪方向相反 → 置令, 交主线重走四拍调转脸向。

    用户口径(以最后一条为准):
      ①「什么是空打, 不就是打怪没有伤害数字出来吗」→ 就是 logger_hub:747 whiff 的现成结算口径,
         本函数不新算空打, 只读它登记下的时间戳;
      ②「是怪物空打…改成对象是怪物的空打, 然后人脸和怪的方向不一致时就介入」→ 两条同时成立才介入:
         obj_word=='怪物' 且 align_rel=='相反'(血条/残留位置类空打不介入: 脸转对了也打不着, 白走四拍);
      ③「放在解卡线程上, 时时监测着」+「一秒够了」→ 本线程 50ms 一拍常驻, 冷却 FACE_FIX_COOLDOWN_MS。

    ★只置令、绝不发键: 键权唯一出口仍是主线 _attack_micro_move 前摇支。手法照本文件
      FallReturnWatch:77「重启 = 置 _fall_restart_req, 由主线消费…本组件不发任何键、不改规划,
      不做第二个脑子」—— 本函数与该监管同类, 属"挂在解卡线程上的旁路监管",
      不违反 11-12「解卡归一, 只留梯子解卡+左右移动解卡」(那条管的是解卡【动作】有几套)。

    ★介入之前先有目标(AGENTS.md 根因规矩1, 用户原话「一开始让介入时, 就要知道目标在哪里」):
      准入含「锁怪还在」(读本线程一直在用的现成口径 _b_lock, 见 :531/:564, 不新建判据)。
      无锁怪根本不介入: 不清账、不置令 —— 连"往哪转才有得打"都不知道, 转了就是原地翻脸。

    三条判据全部吃现成结论, 本函数不新算任何尺(只读两个已发布时间戳+一本账)。
    全程 try 自保护, 异常必须限频报出来, 不许静默吞(规矩5)。"""
    try:
        now = time.time() * 1000.0
        _t_rev = float(getattr(self, '_face_whiff_rev_t', 0) or 0)
        if not _t_rev or (now - _t_rev) > FACE_FIX_STALE_MS:
            return False                       # 没有新鲜的"怪物空打且方向相反"事实, 不介入
        if getattr(self, '_b_lock', None) is None:
            # 目标无效 → 根本不介入(规矩1): 不置令、不清账、也不清事实(事实由新鲜期自己过期)
            if now - float(getattr(self, '_face_fix_diag_t', 0) or 0) >= 5000:
                self._face_fix_diag_t = now
                _debug_log("[兜底调转] 不介入: 无锁怪(_b_lock=None) 转脸没有目标 事实年龄%.0fms"
                           % (now - _t_rev))
            return False
        if float(getattr(self, '_face_fix_cmd', 0) or 0) > 0:
            return False                       # 上一道令主线还没消费, 不叠加(防账被反复作废)
        if int(getattr(self, '_atk_side_last', 0) or 0) == 0:
            # 账上本来就没"转过这个方向" → 同向豁免挡不住转向, 下一拍主线自己就会转
            #   → 兜底无事可做(硬置令反而会让主线重走一整拍四拍=纯浪费), 顺手吃掉这个陈旧事实
            self._face_whiff_rev_t = 0
            return False
        if (now - float(getattr(self, '_face_fix_last_t', 0) or 0)) < FACE_FIX_COOLDOWN_MS:
            return False                       # 用户定的一秒冷却, 这把尺只在这一处读
        self._face_fix_cmd = now
        self._face_fix_last_t = now
        self._face_whiff_rev_t = 0             # 一次事实只吃一发, 等下一次 whiff 重新登记
        _debug_log("[兜底调转] 怪物空打+人怪方向相反(事实年龄%.0fms) 锁怪在 → 置令作废方位账(现账=%d)"
                   % (now - _t_rev, int(getattr(self, '_atk_side_last', 0) or 0)))
        return True
    except Exception as _e:
        # 规矩5: 不许静默吞(11-26 实测: 每帧抛 bool.lower 被吞 18 次, 一次没驱动还零日志)
        if time.time() * 1000.0 - float(getattr(self, '_face_fix_err_t', 0) or 0) >= 5000:
            self._face_fix_err_t = time.time() * 1000.0
            _debug_log("[兜底调转·异常] %s: %s | 兜底本轮失效" % (type(_e).__name__, _e))
        return False


# ---- dt_main:38512-38620 原文搬迁: _unstick_loop ----
def _unstick_loop(self):
        """解卡独立线程:只读已发布属性(_player_map_pos/_b_lock/_player_screen_pos)+发键,
        绝不碰sct/cv2;不停主线、不重按主线状态,方向键补压由键册+物理双登记。50ms一拍。"""
        _debug_log("[解卡线程] 启动(光点没动=卡住:左右→直接跳最多3次;上下→按住↑3秒再松;梯子卡住归梯子那套)")
        _atk_vks = ()
        _atk_chk_t = 0
        while getattr(self, '_detect_running', False):
            try:
                time.sleep(0.05)
                # ★[2026-11-25 用户拍板] 兜底哨每拍先过一遍(内部自带未运行闸+30s限频, 开销=一次getattr)
                _fb_watchdog(self)
                if not getattr(self, '_running', False):
                    _unstick_reset(self, )
                    continue
                if self._game_parked():
                    _unstick_reset(self, )
                    continue
                # ★[2026-11-28 用户定稿·兜底腿] 必须排在下面几道早退【之前】—— 用户要治的场景就是
                #   「打完一边打另一边, 因为不用移动」= 原地打怪态(_inplace_running=True),
                #   挂到 :603 那道之后本兜底【一次都不会执行】。那道本身是 11-12 为防"补跳抢键"加的,
                #   只管解卡动作, 保留不动; 本监测只读时间戳+置令, 与解卡键权无冲突。
                _face_fix_watch(self)
                # 瞬移核对窗内不判卡(用户:「瞬移不成功不用解卡」):成败由_check_combat_teleport核对,
                # 核对中人没动≠走路卡住;窗结束成功继续追/失败自动改走路,之后才归解卡管。
                if getattr(self, '_combat_tp_pending', None) is not None:
                    _unstick_reset(self, )
                    continue
                # 垂直动作(爬梯/下跳/起跳硬闸)/掉台归位中不判卡(垂直/归位是状态机独占,方向键不是走路意图)
                if getattr(self, '_climb_state', 'none') != 'none' \
                        or getattr(self, '_fall_returning', False) \
                        or getattr(self, '_inplace_running', False):
                    # ★[2026-11-12 用户「原地打怪时解卡线程会补跳抢键」] 原地独占中不判卡:
                    #   原地按住方向=台内微挪/端点拉回, 光点不动是正常现象; 解卡补跳会把它的键账打乱。
                    _unstick_reset(self, )
                    continue
                # ★★[2026-11-04 16:51 用户定稿·只留左右,上下交梯子]
                #   用户原话:「左右卡住一律跳、满3次才冻结该侧,这个留着,在这个基础上去改,
                #   改成一秒卡住就跳;上下不要了,上下就用梯子解卡就行,上下的解卡只留一个梯子解卡」。
                #   ⇒ 判据回到【只有左右方向键】:压住 1 秒(UNSTICK_WINDOW_MS)光点X没动 → 直接跳,
                #     连跳满 3 次仍没动 → 冻结该侧 10 秒;垂直(↑↓)卡住不在这里管,由梯子解卡那套(后脑+光点Y)负责。
                #   主线不停:本线程一直是独立线程,只发键不抢主轴。
                _held_l = _unstick_dir_held(self, 0x25)
                _held_r = _unstick_dir_held(self, 0x27)
                if _held_l == _held_r:      # 都压或都没压=不是在走,不判
                    _unstick_reset(self, )
                    continue
                _vk = 0x27 if _held_r else 0x25
                _mdir = 'right' if _held_r else 'left'
                _now = time.time() * 1000
                _mmp = getattr(self, '_player_map_pos', None)
                # ★★[2026-11-12 用户「从移动到停就立马跳」] 同一侧必须【连续按住】满窗口才判卡:
                #   刚按下/刚换侧的那一拍不算(人刚起步光点还没动, 旧逻辑会立刻补跳);
                #   换侧或两侧都松(见上面 _held_l==_held_r 分流)即复位, 由下一次按住重新计时。
                if getattr(self, '_unstick_side_vk', None) != _vk:
                    self._unstick_side_vk = _vk
                    self._unstick_side_t = _now
                    self._unstick_last = None
                    self._unstick_last_t = _now
                    continue
                if _now - float(getattr(self, '_unstick_side_t', 0) or 0) < self.UNSTICK_WINDOW_MS:
                    continue
                # ★★[2026-11-04 05:14 用户「解移动卡时间太久,卡住四五秒才解;以前定的是两秒就直接加一个跳,主线程不用关」]
                #   原来:1 秒窗口内只要【有一瞬间方向键没按住】或【按过攻击键】就把窗口清零重来 →
                #   主线一边走一边松键/压攻击,窗口永远攒不满,实际要 4~5 秒才判卡。
                #   改成【进度计时】:记录光点X最后一次真位移的时刻,满 UNSTICK_WINDOW_MS(2秒)没动就判卡;
                #   判卡只跳一次/补压一次,主线程照常跑,不关主线。
                if _now - _atk_chk_t >= 100:
                    _atk_chk_t = _now
                    _atk_vks = _unstick_attack_vks(self, )
                _atk_now = False
                try:
                    _atk_now = any(user32.GetAsyncKeyState(_av) & 0x8000 for _av in _atk_vks)
                except Exception:
                    _atk_now = False
                if _atk_now:
                    self._unstick_atk_last_t = _now
                # ★★[2026-11-17 用户定稿] 攻击【前后一秒】不进行左右移动解卡检测:
                #   攻击键压着、或松开还没满 1 秒 → 计时清零跳过本轮, 攻击节奏不再被解卡误跳打断。
                #   (取代 11-04 的"_atk_busy 仅目标在范围内才豁免"——用户: 攻击前后一秒全部豁免,
                #    真机 19:35 段攻击中反复误跳即旧口径漏洞。)
                if _atk_now or (_now - float(getattr(self, '_unstick_atk_last_t', 0) or 0)) <= 1000.0:
                    self._unstick_last = None
                    self._unstick_last_t = _now
                    continue
                if _mmp is None:
                    self._unstick_last = None
                    self._unstick_last_t = _now
                    continue
                try:
                    _curp = (int(_mmp[0]), int(_mmp[1]) if len(_mmp) > 1 else 0)
                except Exception:
                    self._unstick_last = None
                    self._unstick_last_t = _now
                    continue
                if getattr(self, '_unstick_last', None) is None:
                    self._unstick_last = _curp
                    self._unstick_last_t = _now
                    continue
                if abs(_curp[0] - int(self._unstick_last[0])) >= self.UNSTICK_DOT_MIN_DX:
                    # 真在走:刷新基准,清"连跳没动"计数
                    self._unstick_last = _curp
                    self._unstick_last_t = _now
                    self._unstick_jumps = 0
                    continue
                if _now - float(getattr(self, '_unstick_last_t', 0) or 0) < self.UNSTICK_WINDOW_MS:
                    continue
                # === 卡住(方向键压住1秒、光点X没动)=== 左右一律直接跳,满3次冻结该侧
                _unstick_handle(self, _mdir, _vk, _mmp, _now)
                self._unstick_last = _curp
                self._unstick_last_t = _now
            except Exception as _e:
                _debug_log("[解卡线程] 异常: %s" % _e)
                try:
                    _unstick_reset(self, )
                except Exception:
                    pass
        _debug_log("[解卡线程] 退出")
