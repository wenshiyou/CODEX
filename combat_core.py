# -*- coding: utf-8 -*-
"""战斗核心模块 (CombatCoreMixin) —— 8件事中第1批搬入: 锁怪判定 + 变大.

搬迁来源: dt_main.py HEAD 49d02ec7, 原文逐字搬迁(含注释), 行为零变化。
搬法: mixin 继承(同 roam_legacy.FallLegacy), self 语义不变。
依赖注入: set_logger(fn) 注入 _debug_log; 常量按 dt_main 当前值抄一份。
"""
import math
import random
import time
import traceback
import combat_logic


def set_logger(fn):
    global _debug_log
    _debug_log = fn


_debug_log = lambda *a, **k: None


# === 常量(抄 dt_main.py HEAD 49d02ec7 的值) ===
ATTACK_Y_UP = 60
ATTACK_Y_DOWN = 30
POST_STRIKE_CHECK_MS = 100
STRIKE_DEADLINE_MS = 200
COMBAT_FAR_RANGE = 1300
FAR_RANGE_Y_UP_DEFAULT = 150
FAR_RANGE_Y_DOWN_DEFAULT = 150
ROAM_ARRIVE_MAP_PX = 1.5   # 阶段B抄值(dt_main:518), 覆盖块以dt_main为准
ROAM_MIN_SIDE_PX = 24      # 阶段B抄值(dt_main:1669), 覆盖块以dt_main为准
# ★★[2026-11-24 用户定稿·巡游极限尺(优化版)] 极限停距 20~25 随机 / 短台最小可走带 / 提前刹车量。
#   沿革: 11-22 定20~25 → 11-23(a52787d3)改25~28 → 11-24 用户令收回20~25 并加短台钳制与提前刹车。
#   同时作废 FAR_STAND_SCAN_MS(11-23"站满8s才换端") —— 用户 11-24「到了最远的点上如果没有怪就等,
#   不要在空走回去了」→ 到端一律原地放大等, 换边只由打完怪经 _combat_reset_roam 触发。
#   单一真相源=dt_main 模块常量, 覆盖块(combat_core.FAR_STOP_*)以 dt_main 为准, 本处只是兜底。
FAR_STOP_MIN_PX = 20.0
FAR_STOP_MAX_PX = 25.0
FAR_NOFOLD_MIN_BAND_PX = 15.0
FAR_STOP_LEAD_PX = 4.0
# ★[2026-11-24 用户定稿·写死] 巡游↔巡怪 切换保持窗: 切入巡怪(复位巡游)后, 不满此窗不许再开/再喂巡游目标.
#   治的是"每秒 复位巡游→新开巡游→又复位"这种主权来回(真机 14:42 段「锁怪进常规范围→巡游复位」6 次/分,
#   每次紧接着就重发目的地). 反向"切入巡游后 1 秒不许接管巡怪"【没有】照字面做: 接管的前提是"锁到怪且
#   够得着", 拦它=该打的不打、巡游目标还挂着的会把打怪侧方向键挡在互斥闸外(本文件 1706~1708 注释记过
#   "有锁反而不走向怪"的实证), 代价大于收益. 该侧的抖由"锁不漂"(见 _b_lock 收口处)治.
HANDOVER_MIN_MS = 1000
# ★[2026-11-26 用户「选甲」·同一口径收成唯一定义] 时限名沿用工程原字 STALL_LOCK_MS:
#   它是用户 2026-09-28 定的「行4·锁怪哨」那把尺, 原定义在 dt_main:2332, 注释原话
#   「寻怪框内有怪却持续没锁上 / B锁开已锁却没出手(用户定3秒)」—— 两条判据与本轮用户缩范围后
#   留下的两条一字不差; 该哨本体在 27a8f183「解卡归一…死常量全部删除」中被拆, 常量漏删成 0 引用尸体
#   (已按规则17 查证: 零引用 + 不在任何 from dt_main import 名单内 + 面板无此项调档 → 真无用)。
#   所以这里不新造名字, 把定义收口到本模块并删掉 dt_main 的尸体, 语义与来历随名字一起搬过来。
#   ★放 combat_core 而非 dt_main 的第二个理由: 面板值反写常量的先例是 dt_main:1918
#     `combat_core.STRIKE_DEADLINE_MS = STRIKE_DEADLINE_MS` —— 可被反写的尺只能定义在被 import 方,
#     放 dt_main 会成环(dt_main import combat_core)。
#   ★与 STRIKE_DEADLINE_MS=200 是两把不同的尺, 别合用: 那把管"出手之后满 200ms 无血条无伤害=空怪",
#     本把管"锁上之后满 3 秒连第一刀都没出"。锁龄真源=_b_lock_time, 出手真源=_combat_first_strike_time。
STALL_LOCK_MS = 3000


class CombatCoreMixin:
    def _far_range_cfg(self):
        """黄框尺寸=面板"寻怪范围"弹窗(fight页"寻怪范围"按钮打开)手动设置的值:
        far_range_x(X左右各,默认1300) / far_range_y_up(Y上方,默认150) / far_range_y_down(Y下方,默认150)。
        ——与白框尺寸(rx/ry)是各自独立、分开设置的(用户2026-10-02)。读不到才退回内置默认。"""
        try:
            _fc = self._get_fight_config() or {}
            _x = max(50, int(_fc.get("far_range_x", COMBAT_FAR_RANGE) or COMBAT_FAR_RANGE))
            _yu = max(10, int(_fc.get("far_range_y_up", FAR_RANGE_Y_UP_DEFAULT) or FAR_RANGE_Y_UP_DEFAULT))
            _yd = max(10, int(_fc.get("far_range_y_down", FAR_RANGE_Y_DOWN_DEFAULT) or FAR_RANGE_Y_DOWN_DEFAULT))
            return (_x, _yu, _yd)
        except Exception:
            return (COMBAT_FAR_RANGE, FAR_RANGE_Y_UP_DEFAULT, FAR_RANGE_Y_DOWN_DEFAULT)

    def _effective_far_range(self):
        """【寻怪范围】生效值: 单一开关 _far_range_expand_on()——
        常规=面板 far_range_x/y_up/y_down; 放大=面板第二套 far_range_x2/y_up2/y_down2(填0的项沿用常规)。
        开关唯一判据=_far_persist_expand(到达巡游停点仍无怪→放大保持; 锁到的怪进常规范围才收回)。
        ★旧"打死怪→随机延时→扩大"(_far_should_expand)已于 2026-11-18 整套退场。"""
        try:
            _fc = self._get_fight_config() or {}
            _x = max(50, int(_fc.get("far_range_x", COMBAT_FAR_RANGE) or COMBAT_FAR_RANGE))
            _yu = max(10, int(_fc.get("far_range_y_up", FAR_RANGE_Y_UP_DEFAULT) or FAR_RANGE_Y_UP_DEFAULT))
            _yd = max(10, int(_fc.get("far_range_y_down", FAR_RANGE_Y_DOWN_DEFAULT) or FAR_RANGE_Y_DOWN_DEFAULT))
            _x2 = int(_fc.get("far_range_x2", 0) or 0)
            _yu2 = int(_fc.get("far_range_y_up2", 0) or 0)
            _yd2 = int(_fc.get("far_range_y_down2", 0) or 0)
            if _x2 > 0 or _yu2 > 0 or _yd2 > 0:
                if self._far_range_expand_on():
                    # 逐项独立:填0的项沿用常规;填了的项与常规取较大=只会变大不会变小(第二套是"扩大")
                    return (max(_x, _x2),
                            max(_yu, _yu2) if _yu2 > 0 else _yu,
                            max(_yd, _yd2) if _yd2 > 0 else _yd)
            return (_x, _yu, _yd)
        except Exception:
            return (COMBAT_FAR_RANGE, FAR_RANGE_Y_UP_DEFAULT, FAR_RANGE_Y_DOWN_DEFAULT)

    def _far_range_expand_on(self):
        """★[2026-11-12 用户定稿·寻怪范围唯一开关] ★★[2026-11-22 用户定稿·缩回口径统一"锁到的怪进常规框"]
        开: 巡游每段3~4s时限到/先撞端点极限线 → 停点置 _far_persist_expand=True → 放大;
        关: 唯一判据 = _far_lock_backoff_ok() —— 已锁到怪 且 该怪已在常规(第一套)寻怪范围内。
        同层: 人向怪走, 怪进常规框才缩; 跨层: 人跨过去, 怪进常规框才缩(用户:「统一好 全部是这样」)。
        ★当日退场的三条旧口径(用户点名「一下子缩回去 怪表会不会消失这个怪→锁是要在怪表里的」):
          ①"台号变/爬梯收尾即缩"自动复位 —— 刚到新层怪可能在台另一头, 一缩怪出表锁就断;
          ②"有怪进表(没锁上)立刻收回 + 无怪3~4s门槛" —— 放大后没找到怪前【一直放大】,
            闪怪不该掐断; 放大开启时机由巡游段时限(3~4s)管, 不在本闸重复设卡;
          ③"跨层坐标一下发/路径建好即缩"(11-20) —— 同①, 缩回时点统一改到"怪进常规框"。
        没锁 → 保持放大(找怪中, 停点站定扫描, 11-23用户定稿; 旧"端点来回折返"已作废)。打死怪/新一轮仍由 _far_note_kill 与
        轮界复位收回常规(那是轮边界, 下轮重新走3~4s再放大, 本闸不管)。"""
        try:
            _on = bool(getattr(self, '_far_persist_expand', False))
            if _on and self._far_lock_backoff_ok():
                self._far_persist_expand = False   # 进常规框: 当场收回(相位侧同步复位)
                self._far_expand_log(False, "锁到的怪进常规范围→缩回")
                return False
            return _on
        except Exception:
            return False

    def _far_cross_down_pending(self):
        """★[2026-11-24 用户口径「下跳的要下跳到绿线上重合才收」] 正在跨层/下跳途中且尚未落到
        出发时锁存的那个下层台 → True: 缩放大与让位打怪(同一把尺 _far_lock_backoff_ok)一律不放行,
        保持放大把这一程走完。人还在半空时怪只存在于放大框, 提前缩=怪出表锁断(套二注释 11-22 记的实测根因)。
        【降级出口】没锁存到层号(旧状态遗留/归台失败)→ False 放行, 沿用 _pf_of_dot 同线判据:
        _roam_on_target_layer 在无 tid 时结构上永False, 不降级就会把放大永久卡在半开。"""
        try:
            if getattr(self, '_clear_phase', '') != 'cross_down':
                return False
            if getattr(self, '_clear_down_tid', None) is None:
                return False
            return not self._roam_on_target_layer()
        except Exception:
            return False

    def _far_lock_backoff_ok(self):
        """★[2026-11-22 用户定稿·缩回放大的唯一闸] "缩回去不能把锁弄丢":
        缩回后这只怪必须还在识别表里 —— 判据=已锁到 且 同人同一条绿线(_roam_monster_same_line,
        巡路侧唯一同线口径) 且 距人X <= 常规 far_range_x(面板第一套; dist只按X算, 与打怪侧同源同尺)。
        别层/太远(只有放大框才看得见) → False: 保持放大继续向怪走, 走近了本闸自然放行。
        用户原话:「同层也是一样的 向怪移动时到达寻常范围内后再缩回」「跨层时也是一样,
        等人跨层移动后, 寻常范围内才(从放大框)消失」。"""
        try:
            if self._far_cross_down_pending():
                return False                      # 还在半空/未落到目标层绿线: 一律不缩不让位
            # ★★[2026-11-26 用户拍板方案A·幽灵复位根治] 定义首条"已锁到"补内检(11-24 L1788 已声明
            #   "闸内部自判有没有锁", 当时漏实现): 本闸只认决策包 target——包有【合法存活窗】(无锁空表
            #   家宽限留包 L222、判死当帧才撕包), 包-锁脱节期间旧 target 冒充"锁怪"→巡游出发 1~4s
            #   即被复位→按站位重算远端反向→"跑一点就折返"死循环(真机 07:49~07:50 怪表0/锁无
            #   仍连发复位 6 次)。锁不在=三条消费语义(复位/缩回/让位)一律不该放行。
            if getattr(self, '_b_lock', None) is None:
                return False
            _pkt = getattr(self, '_combat_decision_packet', None) or {}
            _tg = _pkt.get('target')
            if not _tg:
                return False
            if not self._roam_monster_same_line(_tg[0], _tg[1]):
                return False
            # ★[2026-11-22 定稿原话「跨层时等人跨层移动后, 寻常范围内才(从放大框)消失」——
            #   "常规框"= X+Y 两维(见 :102 与 _far_range_cfg 三元组), 下面从前只比了 [0] 一维。
            #   真机 00:16:40 到顶锁上 (958,256) 后本闸按 dist(X)≤500 放行缩回常规, 而常规窗
            #   Y上=100/Y下=20 够不到 Y=256(人 Y≈508) → [寻怪范围] 状态=LOCKED 怪数=0
            #   → 下帧目标出表、锁丢(00:16:41 又被到顶清一遍) → 00:16:42 交巡游走 4~6s 才
            #   重新放大看见 = 用户报的「上梯子后 要等好久才打怪」。补 Y 用现成第一套带
            #   (_far_range_cfg()[1]/[2], 与 dt_main _is_monster_on_platform:41085-41088 同尺同
            #   缺省常量), 不起第二把尺: Y 还够不着 → False → 保持放大继续向怪走, 走近自然放行。
            _cfg = self._far_range_cfg()
            if int(_pkt.get('dist') or 0) > int(_cfg[0]):
                return False
            _psp = getattr(self, '_player_screen_pos', None)
            if _psp:
                _dy = int(_tg[1]) - int(_psp[1])
                _lim = int(_cfg[1]) if _dy < 0 else int(_cfg[2])
                if abs(_dy) > _lim:
                    return False
            return True
        except Exception:
            return False


    def _publish_combat_decision(self, ch, merged, metric, fc, frame, bars, now_ms):
        """【阶段二·B识别线程=锁怪唯一脑子】每检测轮跑完整目标生命周期(选/维持/判死/同帧重选),
        原子写 _combat_decision_packet,主线只读它执行、永不自己选怪。B永不发键;出手事实由主线经
        _combat_exec_feedback 回传,血条/伤害数字由B在本检测帧感知。
        跳高打空(怪在面板跳高带内、出手后无血条无伤)=普通空怪drop、当帧重选最近一只,绝不降级cross;
        能不能跳高打到只由面板跳高Y范围决定(用户2026-09-18)。"""
        # ★[2026-11-01 21:08 用户「人物缓存去掉,什么时候都用最新坐标」]
        #   B的_ch来自识别帧(帧龄可达一个检测周期,实测滞后80px→真距91px被算成27≤75射程内空挥)。
        #   直打一律改读人物线程最新发布点;metric里的x_gap/dy也是旧人物算的,置None让
        #   build_buckets用最新px现算(公式与metric完全相同:|cx-px|、cy-py,只换人不用换算法)。
        if ch is None or not merged:
            if ch is None:
                # 人点都没了 → 立即清锁(盲打禁令,2026-11-02 08:43 纪律)
                self._combat_decision_packet = None
                self._b_lock_drop('人点丢')
                self._b_hp_confirmed = False
                self._b_lock_time = 0
                return
            if self._b_lock is not None:
                # ★★[2026-11-11 01:32 用户定稿] 家里还有人 → 不做失帧放手、不清锁、不发空包,
                #   沿用上一轮包。池里漏检宽限内没动的条目也算存在; 池真空且血伤停了才走原逻辑。
                if self._home_has_any():
                    self._flat_lock_miss = 0
                    return
                # 有锁但本帧怪表空 = 锁的目标漏检
                self._flat_lock_miss = int(getattr(self, '_flat_lock_miss', 0)) + 1
                # ★★[2026-11-12 用户「血伤还在,锁丢了,怪没死你却换目标了」] 血伤守卫:
                #   血伤窗(1.5s新鲜窗)内还有这只怪的记录 = 活着且正在被打 →
                #   漏检满N也【不放手不换目标】(hp_confirmed 一并不清), 走下方锚包咬住
                #   等识别恢复; 血伤窗也空了(真没影了)才放手重选。守卫咬住时 miss 清零,
                #   血伤窗自然过期(最多1.5s), 不会永久卡死。与判死同源(判死=血伤窗变空),
                #   两条路径不再打架: 血伤还在=咬住, 血伤停了=放手。
                # ★[2026-11-27 收口] 血伤守卫不再就地写 round_hp or round_dmg: 口径已收成唯一函数
                #   _lock_bleed_alive(dt_main), 红框补位(:43663)与本放手门共用同一条, 两处不再各算各的。
                _bleed = self._lock_bleed_alive()
                if self._lock_miss_full() and not _bleed:
                    # 血伤窗也空了(真没影了)才放手重选 —— 换怪只听判死模块(血伤窗), 不听锁
                    _debug_log("[特征直打] 怪表空 miss=%d 血伤也停了 → 放手重选" % self._flat_lock_miss)
                    self._flat_lock_miss = 0
                    self._combat_decision_packet = None
                    # 松方向键统一归主循环(检测线程只清包/清锁,不跨线程发键,避免抢追怪方向)
                    # ★[14:21 同方向优先重锁]记丢失侧,重选时同侧有怪只在该侧找
                    self._lost_lock_side = 1 if self._b_lock[0] >= ch[0] else -1
                    self._lost_lock_side_t = now_ms
                    self._b_lock_drop('丢锁')
                    self._b_hp_confirmed = False
                    self._b_lock_time = 0
                else:
                    # ★★[2026-11-02 22:27 用户定稿·锚留原地] 漏检帧不清决策包:
                    #   出【锚包】target=锁坐标(锚留原地不动)、state=pursue、anchor_only=True——
                    #   主线走向锚等点回来贴上(新点在关联窗内=同一只,锚贴新点),但【不出手】(打只认真实检出)。
                    #   ★★[2026-11-12 血伤守卫] miss满但血伤窗还在 → 同样走这里咬住:
                    #   换怪只听判死模块(血伤窗变空), 不听锁清没清; 咬住时 miss 清零重新计,
                    #   血伤窗自然过期(最多1.5s)后上面放手分支接管, 不会永久卡死。
                    if self._lock_miss_full():
                        _debug_log("[特征直打] 怪表空 miss=%d 但血伤窗还在 → 咬住不换目标(锚包)" % self._flat_lock_miss)
                        self._flat_lock_miss = 0
                    try:
                        self._combat_decision_packet = {
                            'target': (int(self._b_lock[0]), int(self._b_lock[1])),
                            'state': 'pursue', 'tier': None,
                            # ★[2026-11-27 ③-a 同笔收口] dist 全链只一把尺=水平X(见本文件 :946 注释:
                            #   读者 :168/:2399/dt_main:46359 全按"X差"用, Y 由 _far_lock_backoff_ok
                            #   :170-175 单独判层)。原来是 abs(dx)+abs(dy) 把 Y 混进水平尺。
                            'dist': abs(int(self._b_lock[0]) - int(ch[0])),
                            'cross_candidates': None, 'group': None,
                            'drop': False, 'new_target': False, 'alive': True,
                            'hp_confirmed': self._b_hp_confirmed,
                            'has_dmg': False, 'attacked': False, 'in_skill': False,
                            'empty_monster': False, 'anchor_only': True, 't': time.time()}
                    except Exception:
                        self._combat_decision_packet = None
                return
            # ★★[2026-11-11 01:32] 单帧空表不清包: 家里还有人就沿用上一轮锚包(锁不丢、不乱换),
            #   池真清空且血伤也停了才清。根治「一漏检就清包→主线清状态松键→人一顿一顿」。
            if not self._home_has_any():
                # ★★[2026-11-20 用户定稿] 原「怪表空且无锁 → 拿血伤框冒充目标出包(vital_only)」整块删除:
                #   ①那是插队: 「有血条的怪, 不要去优先锁, 还是一样要按最近的机制来」;
                #   ②它自带第二把血伤范围尺(在这另算一遍 atk1_distance/_atk_y_up/attack_y_down);
                #   ③血伤[2026-11-22 用户定稿·怪表只让怪进]不再以当贞框进怪表(补框退役)——
                #     真表空且无锁时血伤也【不冒充目标出包】, 两条路都堵死, 不需要再造第二条目标通道;
                #   真表空且无锁 = 这一轮确实没目标, 交回寻怪/巡游, 判死侧不受影响。
                self._combat_decision_packet = None
            return
        # ★★[2026-11-04 00:25 用户定稿·清退A7]旧「目标记忆 miss N 周期→停手重选」整块删除:
        #   第二套停手机制不再存在。换怪唯一口径 = 按住模式「血伤连续N帧没有(面板 失帧换怪)→松手换目标」。
        px, py = ch
        # ★[2026-10-30 18:31 用户「走不过去就放弃那只怪,向他反方向锁一个怪,且10秒内不去锁那个方向的怪
        #   —— 这样人物自然就向左边来了」]卡住解卡连试上不去时,_abort_unreachable_target 会把
        #   "走不通的那一侧"冻结 10 秒(_walk_side_freeze)。这里在选怪前就剔掉冻结侧的怪 →
        #   剩下的候选自然全是反方向,人物就往反方向走/锁,不用再对同一面墙反复试。
        _fz = getattr(self, '_walk_side_freeze', None)
        if isinstance(_fz, dict) and merged and (int(_fz.get('right', 0) or 0) > now_ms
                                                 or int(_fz.get('left', 0) or 0) > now_ms):
            _fz_r = int(_fz.get('right', 0) or 0) > now_ms
            _fz_l = int(_fz.get('left', 0) or 0) > now_ms
            _kept_fz = []
            for _mz in merged:
                _mcx = (_mz[0] + _mz[2]) // 2
                if _fz_r and _mcx > px + 10:
                    continue      # 右侧冻结:右边怪不锁
                if _fz_l and _mcx < px - 10:
                    continue      # 左侧冻结:左边怪不锁
                _kept_fz.append(_mz)
            if len(_kept_fz) != len(merged):
                if not _kept_fz:
                    # ★★[2026-11-20 用户定稿·不许站着干等] 「远距离锁怪时优先在一边找, 找完那一边
                    #   没有怪, 就可以去另一边找, 不是说在那里发呆, 等着不做事」——"优先一边"≠"死禁另一边"。
                    #   原写法: 除了被冻结那侧, 别的怪一只不剩时 → 家里还有人就直接 return 沿用旧包,
                    #   干等冻结到期(=_walk_side_freeze 最长 10 秒) → 这 10 秒既不锁怪也不出手,
                    #   正是你在面板上看到的"明明有怪却站着不动"。
                    #   现在: 优先那侧没怪 → 当场解除本次方向冻结, 拿全表照常选怪往下走;
                    #   真又撞上那面墙, 防卡腿(_abort_unreachable_target)会再次冻结, 有兜底, 不会来回跳。
                    self._walk_side_freeze = None
                    if now_ms - int(getattr(self, '_fz_release_log_ms', 0) or 0) >= 1000:
                        self._fz_release_log_ms = now_ms
                        _debug_log("[重锁] 优先那侧一只没怪 → 解除本次方向冻结, 全表照常选怪(不许干等冻结到期)")
                else:
                    merged = _kept_fz
        # 跳高腾空窗(起跳后SLOPE_AIR_MS):B用起跳落地锚点Y算分档/距离/血条B区,不拿空中Y重算换锁(治腾空时同层/上层分类错乱、刚起跳就换锁)
        _slope_air = now_ms < getattr(self, '_slope_air_until', 0)
        if _slope_air and getattr(self, '_slope_anchor_y', None) is not None:
            py = self._slope_anchor_y
        _skr = int(fc.get("atk1_distance", 150) or 150)
        # ★[2026-10-31] 去掉4/5打折:和主线stop_range(38635)对齐,用全射程。
        #   原来这里打8折(面板100→80),主线100就松键站定,但B线程80才让出手→中间20px人站着发呆,
        #   这就是"走到好近才打"的根因。现在两边都用全射程,进面板距离就出手。
        _stop = max(1, int(_skr))
        _aoe = int(fc.get("aoe_distance", 200) or 200)
        _yup = abs(int(fc.get("attack_y_up", -ATTACK_Y_UP)))
        _ydn = abs(int(fc.get("attack_y_down", ATTACK_Y_DOWN)))
        _ayv_up = fc.get("aoe_y_up"); _ayv_dn = fc.get("aoe_y_down")
        _ayup = abs(int(_ayv_up)) if _ayv_up is not None else None
        _aydn = abs(int(_ayv_dn)) if _ayv_dn is not None else None
        _sjmv = fc.get("slope_jump_y_min"); _sjxv = fc.get("slope_jump_y_max")
        try:
            # ★[2026-11-03 23:24 用户定稿] 跳高打同主攻Y口径:都填负数,下限=离基点近的(-100),
            #   上限=更高的(-200);内部高度=取负(高度恒正),区间[-下限,-上限]=[100,200]。
            _sjmin = -int(_sjmv) if _sjmv is not None else None
            _sjmax = -int(_sjxv) if _sjxv is not None else None
        except (TypeError, ValueError):
            _sjmin = _sjmax = None
        _slope_on = (_sjmin is not None and _sjmax is not None and _sjmax >= _sjmin)
        _far_x = self._effective_far_range()[0]   # 无怪扩大(11-22口径):放大保持期=第二套,combat_step选锁/越界判断同步
        _gp = bool(fc.get("group_priority"))
        _dual = bool(fc.get("aoe_dual"))
        _cand = list(merged)   # 纯最近(2026-09-20):不黑名单/不压制删怪,当帧检出全留,真假靠出手后无血无伤判死
        # ★[2026-11-20用户·删小窗单窗化] 检测唯一窗=大窗(每轮全量,已含攻击范围),S快表并表删除:
        #   不再有两套表/两套口径,闪进怪由大窗当帧检出+范围内当帧接管反应,无S旧点/重复框。
        # ★[2026-11-19·破重锁循环·非黑名单] 判死/丢锁drop后【一次性】跳过刚drop那只,选次近→
        #   静态假怪不再当帧重锁,左真怪/巡游/跨台/换向解锁;真怪打死框消失不受影响。
        # ★★[2026-11-22 用户定稿·重锁升级: 宽度=面板怪物关联窗 + 实弹实销]
        #   ① 避让宽度不再写死数——直接走唯一容差出口 lock_tol()(11-20起该出口就=面板
        #      「怪物关联窗」, 默认100, 面板20~300可调, 用户:「这样如果大了, 我也好调整」);
        #      窗内本来就判"同一只"(用户11-22重申: 关联窗会合并怪, 不是摆设), 避让与合并同尺。
        #   ② 原来"当轮消费"改成"下一次真正新锁时销账"——旧写法在假框闪没的那轮对着空候选
        #      白白作废一发, 闪回来的下一轮无防 = "判死后重锁原点"的直接成因
        #      (用户: 下次锁不要当贞锁他, 只限下一次新锁, 销账后恢复如常)。
        #      销账落点在下面 if _sw(新锁成立)处, 不在这里。
        # ★★★【2026-11-22 用户AB完·恢复生效(过滤三行已取消注释)】
        #   停用试效果时用户原话:「把那个下次锁怪锁100PX以外的先注释掉 不生效, 我看下是什么
        #   效果」。AB结论(真机逐贞证据, 21:41:26~34案 + monster_pipeline 11-18去状态化现状):
        #   ①"缓存框"不存在——池即当贞检出表(无跨帧保留), 消缓存无从消;
        #   ②每次"打死后第二次仍锁原位置"的新锁, 其当贞必带着框(如32秒 raw 3/3 下一贞即归0
        #      =YOLO在背景上闪检假框), 候选全来自当贞检出——它不是锁"没有", 是锁了当贞假框;
        #   ③故用户要的"消锁+消框+消怪池再锁"的等价实现=清锁(现成)+消池(池当贞自清, 无需动作)。
        #   [11-27 作废] 原第③项"再叠一层本过滤"已整条退役(见下), 死点不再享受任何特殊待遇。
        # ★★[2026-11-27 用户定稿·避让死点整体退役] 这里【不再对刚打死那只做任何特殊处理】。
        #   用户原话:「不管这个怪框边的上怪是不是同一只, 无所谓, 出框了就是新怪, 新怪一样按最近的来锁,
        #   没有区别的; 你只要保证你的锁是同方向最近的, 打怪时不要去锁就可以了, 一个方向打光再换另一个方向」。
        #   历史(留此一笔供追溯, 旧实装见 git e17dc43a 之前): 11-22~11-23 曾用"死点±关联窗内整批排除
        #   候选"(后收窄为只剔最近一只)防"打死又锁同点空打"。真机证伪其代价——01:03:56 死点=(529,445)
        #   把距死点仅45px的同贞真怪(574)一起消掉, 被迫锁 X差480 外那只, 人横跳几百px = 用户报的
        #   "有怪不锁、只管巡游/一点抖动一点乱跑"。
        #   空打防线不靠坐标避让, 改由两条真机制承担(均为现成, 未新增):
        #     ① 打怪期间不重锁 = 锁冻结门(哨兵状态器发布, 已出手且未判死→不换不清不重锁, 11-20/11-21 定稿);
        #     ② 锁错就快出结果 = 判死(无血无伤满窗→PHANTOM→清锁清缓存→当贞按最近重锁, 11-23 三条尺)。
        #   同方向最近的把关同样已有: pick_from_buckets 走近档 _side(plane)/跨层档 _side(cross) 同侧优先
        #   (combat_logic:382/397), 射程内档按 11-20 定稿不分方向纯最近。本笔不动它们。
        #   残留风险(据实, 不粉饰): 识别侧若在死点持续闪检假框, 会出现"锁→空打→判死→再锁"的短循环,
        #   每轮约一次判死窗(500ms); 该问题按用户铁律归识别侧, 不在决策层用坐标补丁硬防。
        # ★[2026-11-19·拆假怪排除补丁] 用户确认无假怪(红框纯视觉窗显示BUG),攻击不停另有根因,
        #   假怪排除清单前提不成立→整段拆除,候选=当帧检出全留(纯最近),真假靠出手后血伤判死。
        # 出手反馈判活(用户2026-09-20定稿):只看"出手后100~500ms窗+检测范围",【不再要求与当帧锁对齐、不再要求当帧站定射程内】。
        # 判活窗内把判活/保锁目标钉成"出手那只怪 feedback.pos"(打了没出结果前不被别的怪抢走);窗内见伤害数字或血条A/B=活着续锁,
        # 满500ms仍无血无伤=空怪/打死→drop。对齐仅留作日志参考(有对齐更好),不做门控(探针实测旧两门挡掉约1/3真实飘字)。
        _bl = self._b_lock
        _fb = getattr(self, '_combat_exec_feedback', None)
        _attacked = False
        _detect_open = False   # 攻击后0~500ms检测窗是否在窗内(探针日志用)
        _judge_pos = _bl       # 判活/保锁目标:默认当帧锁;攻击反馈窗内=最近一击那只怪
        _has_dmg = False

        # 判活(2026-09-25修):检测窗随每下攻击feedback.t在0~STRIKE_DEADLINE_MS(500ms)内检血条(combat_step A∪B)/伤害数字,
        # 任一出现=怪活着续锁续打;判死deadline改用【首次出手feedback.first,连续点按不刷新】,从第一下起满500ms两者皆无=空怪/打死→drop;
        # 不攻击(_fb无)不检测。旧版误用每下刷新的t计deadline,主攻约300ms连点致deadline永不到、空怪锁着不换,已修。
        if _fb and _fb.get('pos') and _fb.get('t'):
            _fpos = _fb['pos']
            _last_t = _fb.get('t', 0) or 0          # 最近一击时间(主攻每下刷新):仅用于"每下0~500ms开窗检伤害"
            _first_t = _fb.get('first') or _last_t  # 当前目标【首次出手】时间(连续点按不刷新,换目标/drop由主线清feedback)
            _el = now_ms - _last_t
            if _last_t and now_ms >= _last_t and 0 <= _el < STRIKE_DEADLINE_MS:
                _detect_open = True
                _judge_pos = _fpos   # 0~500窗内判活/保锁钉死最近一击那只怪,不要求对齐/射程
                # ★[2026-10-30 03:40] 出手窗伤害数字改用【面板模板那套】(颜色法已停用):
                #   常开块(每100ms)已跑过 dmg 模板(同一人物搜索带),此处取最近一次命中的时间戳判定。
                _dhit_ms = int(getattr(self, '_vital_dmg_hit_ms', 0) or 0)
                _has_dmg = bool(_dhit_ms) and (now_ms - _dhit_ms) <= STRIKE_DEADLINE_MS
                if _has_dmg:
                    self._dmg_last_hit_ms = now_ms   # 出手窗精确命中也刷新存活时间
            # 判死deadline以【首次出手first】计时(2026-09-25根因修复):旧代码误用每下刷新的t,主攻约300ms一下使now-t永远
            # <500ms、判死窗永远走不完→attacked恒False→空怪/尸体/背景锁着连续空打不换(日志曾连续9秒cast无血无伤drop=False)。
            # first连续攻击不刷新,从第一下起满STRIKE_DEADLINE_MS即认"已出手"并持续为真;当帧血条/伤害皆无→lock_status判drop换锁,
            # 见血/见伤续打(真怪被打死当帧起无血无伤,因first很早attacked已为真,立刻drop);走近中不出手无feedback不会误判。
            # ★[2026-10-30 21:17 用户定稿·只改直打这一处] 证据"从未出来"时,全局200ms门太急(血伤模板100ms
            #   才扫一轮,200ms内仅1~2次采样)→ 真怪被模板漏检会在200ms误drop、反复换怪抽搐。直打把"首次出手
            #   置attacked"的门限放宽到400ms(给4次采样机会);其它模式仍用STRIKE_DEADLINE_MS=200,一字不动。
            #   一旦见过血/伤,后续由1秒保持窗(DMG_ALIVE_HOLD)管理,不受此门影响。
            # ★[2026-10-31 用户定稿] 直打门限改500ms:300ms内伤害数字还没出来就被误判换怪,
            #   现在看怪死活统一按:先看伤害数字→再看血条→再看怪点特征,三样都没才换怪。
            # ★★[2026-11-23 用户拍板·起手判空怪=面板「失帧换怪」N贞, 毫秒尺退役]
            #   原判据 (now_ms-_first_t)>=STRIKE_DEADLINE_MS 是面板之外的第二把生死尺:
            #   门限一满"当帧无血伤即drop换怪", 而判死账(同一面板值)要连计N贞才出1——
            #   起手段 B 会先于判死自己换怪, 面板失帧数在这条路上形同虚设(用户点名收编)。
            #   现在: 首次出手后满【面板失帧换怪贞数】才给"已出手"资格——B每检测帧出一包,
            #   贞=检测帧, 与 target_state 计贞同帧源同面板值; 贞计数绑首刀时刻,
            #   换怪/drop清feedback时 first 变化自动复位, 不新增全清口。
            # ★★[2026-11-25 用户口径"没引用就删, 有引用就合并"] 本资格下游活着(556 传 combat_logic 的
            #   attacked 参数、537 _atk_attacked、834/838 诊断) → 尺保留; 但它原来自己再读一遍面板
            #   _vital_miss_max, 等于同一把失帧尺两处各数(判死侧 11-25 起给新怪+1贞, 这里仍按原值就会
            #   比判死早一贞开门) → 改读 target_state.empty_gate() 唯一算点, 两处必然同贞开门。
            if _first_t and now_ms >= _first_t:
                if getattr(self, '_atk_watch_first_t', 0.0) != float(_first_t):
                    self._atk_watch_first_t = float(_first_t)
                    self._atk_watch_frames = 0
                self._atk_watch_frames = int(getattr(self, '_atk_watch_frames', 0)) + 1
                if self._atk_watch_frames >= int(self._target_state.empty_gate()):
                    _attacked = True    # 首刀起满 empty_gate() 贞 → 持续"已出手", 此后血伤皆无=lock_status判空怪drop
                    _judge_pos = _fpos
        # ★★[2026-11-24 用户定稿「锁怪、打怪这些机制和怪框的更新位置要最新的, 框也要是最新的」]
        #   上面 _judge_pos 在出手后被钉成 feedback.pos=_fpos, 而主线只在【按下攻击键那三处】写它
        #   (dt_main 45676/45802/46156), 之后每贞不刷新 → 判距一直用"出手那一刻"的旧坐标:
        #     旧点算出来"还在射程内" → 走 lock_status 规则②, 当帧没血没伤就当帧 drop(打一下就换怪);
        #     旧点算出来"在射程外"   → 不判死, 于是对着空气一直按(空打不换)。
        #   本处只把【坐标】换成当贞表(_cand)里与旧点对齐那只框的最新中心 —— "钉住是哪一只、
        #   打了不被别的怪抢走"的语义一字不改; 当贞表里没有对齐框(这贞没检出)则沿用旧点, 与改前逐条一致。
        #   容差用现成唯一出口 combat_logic.lock_tol()(=面板「怪物关联窗」), 不另造数;
        #   取点口径与锁点/_locked_entry_miss 同一条: X=框水平中心(b[0]+b[2])//2, Y=框底边 b[3]。
        if _judge_pos is not None:
            # ★[2026-11-27 配对尺收口] 手抄的按框对齐循环改调唯一算点。
            #   唯一行为差: 旧写法 break 在"怪表顺序第一个"命中框, 新取"窗内最近"那只;
            #   窗内只有一只时逐条一致, 两只以上才可能不同 —— 而"两只以上取最近"正是用户 11-27 定稿口径。
            _jc = combat_logic.boxes_in_lock_window(_judge_pos, _cand)[2]
            if _jc is not None:
                _judge_pos = _jc   # 同一只怪, 换成这一贞的最新框中心
        # can_strike=判活目标【这一贞的最新框】在停步线+主攻Y带;只影响"曾见血后走近/跳打中"的保锁,满窗无血无伤两分支都drop
        _in_skill = bool(_judge_pos) and abs(_judge_pos[0] - px) <= _stop and -_yup <= (_judge_pos[1] - py) <= _ydn
        # 伤害数字已在上方攻击后0~500窗内对最近一击怪头顶检测(_has_dmg);此处不再另开检测(旧100~650/对齐/射程门全去)
        # ===== 判活检测端探针(2026-09-20,只观测不改决策):先证画面里能不能检出伤害数字/血条,再证门控对接 =====
        try:
            P = self._dbg_probe
            if not P.get('t0'):
                P['t0'] = now_ms
            _fposP = _fb.get('pos') if _fb else None
            _alignP = bool(_bl is not None and _fposP and combat_logic.in_lock_window(_fposP, _bl))   # [2026-11-27 配对尺收口]
            if _bl is not None and _fposP and _fb.get('first'):
                _elP = now_ms - (_fb.get('first') or 0)
                if not _alignP:
                    P['misalign'] += 1
                elif _elP <= POST_STRIKE_CHECK_MS:
                    P['early'] += 1
                elif not _in_skill:
                    P['notskill'] += 1
            # 无条件探针:出手后100~650ms,绕开_in_skill/_detect_open,直接看【面板模板】有没有命中伤害数字
            if _fposP and _fb.get('t'):
                _elP = now_ms - (_fb.get('t') or 0)
                if 0 <= _elP < STRIKE_DEADLINE_MS:
                    P['win'] += 1
                    # ★[2026-10-30 03:40] 探针也跟着换成模板法(颜色法已停用)
                    _p_hit = bool(int(getattr(self, '_vital_dmg_hit_ms', 0) or 0)
                                  and (now_ms - int(self._vital_dmg_hit_ms)) <= STRIKE_DEADLINE_MS)
                    if _p_hit:
                        P['probe_dmg'] += 1
                    if _has_dmg:
                        P['gate_dmg'] += 1
                    # [2026-09-27关闭] 伤害探针日志(141字符长,无频率控制,F10后log=226ms帧率降到3-5fps,发呆根因)
                    # _debug_log("[伤害探针] ...
            # 血条A/B命中复算(与combat_logic同口径,垂直180)——用【面板血条模板命中框】
            _bars_tpl = list(getattr(self, '_vital_hp_boxes', []) or [])
            if _bars_tpl and _bl is not None:
                P['hpframe'] += 1
                for (_bxP, _byP, _bwP, _bhP) in _bars_tpl:
                    _bxcP = _bxP + _bwP / 2.0; _bycP = _byP + _bhP / 2.0
                    _inaP = (_bl[0] - 35) <= _bxcP <= (_bl[0] + 35) and (_bl[1] - 150) <= _bycP <= (_bl[1] - 55)
                    _inbP = abs(_bxcP - px) <= _skr and (py - 150) <= _bycP <= (py - 55)
                    if _inaP or _inbP:
                        P['abhit'] += 1
                        break
            if not getattr(self, '_running', False):
                # 未运行(没点开始/F12或已停止):不统计不打印战斗判活;识别常开层照跑,照旧刷会造成'主攻0却血条命中=在打怪'假象(用户2026-09-22实锤长发呆根因)
                P['t0'] = now_ms
                for _kP in ('atk','aoe','win','probe_dmg','gate_dmg','hpframe','abhit','misalign','early','notskill'):
                    P[_kP] = 0
            elif now_ms - P['t0'] >= 5000:
                pass  # [日志清理2026-11-06]
                for _kP in ('atk','aoe','win','probe_dmg','gate_dmg','hpframe','abhit','misalign','early','notskill'):
                    P[_kP] = 0
                P['t0'] = now_ms
        except Exception as _pe:
            _debug_log("[判活探针] 异常: %s" % _pe)
        _pmode, _pcup, _pcdn = self._platform_cross_direction()
        # ★★[2026-11-20用户「把半秒去掉」] 这里原来算的是"脱检多久"(毫秒)与按性能档/贴身抬高的宽限门限
        #   (_grace_ms / _grace_floor = combat_logic.grace_floor(范围内300 / 范围外max(500, YOLO慢档+200))),
        #   喂给 combat_logic 决定"还能照最后一次位置顶多久"。整套毫秒尺已退役:顶多久现在只听
        #   面板「失帧清怪」的次数(#147/#651 那条按次数的路, 也就是面板上唯一那把尺), combat_logic
        #   侧的 lock_grace_ms/grace_limit_ms 入参也一并删除, 不留半死出口。
        _sel_pf_ids = self._active_platforms() if _pmode in ('single', 'multi') else []
        # ★★[2026-11-11 用户「就留一套,面板那个失帧换怪的,别的不要了」] 判活血伤证据
        #   只认 target_state 本轮口径(它按面板「失帧换怪」计轮), 删掉 500ms 伤害窗/1000ms 血条窗两套时间。
        _has_dmg_alive = bool(_has_dmg or self._target_state.hit_this_round
                              or not self._target_state.dead(now_ms))
        # ★★[2026-11-17 用户定稿·单一生死尺] 上式末项=判死没发就当"还有伤害信号"喂给 B:
        #   combat_step 的 lock_status.drop(出手+血伤一帧全空=drop→重选最近怪)从今天起【只跟随
        #   target_state】——判死(伤害计贞)没发信号, B 不许自行换锁重选, 「没有判死一直打」;
        #   判死=1 后 has_dmg_alive 落 False(血伤真全空时), B 才放手重选, 与 dt_main 换锁同帧闭环。
        #   (这是拆除第二套生死口径的那一刀: 原 B 侧"血条+伤害一帧全空即 drop"与第七版伤害计贞并行抢权。)
        # ★[2026-10-30 01:50 用户「血条和伤害照旧不要改,改了打不死怪,人离怪太近找不到点的」]
        #   ⇒ 直打**不许动血条/伤害判活**(1秒保持原样,三分支共用)。上一版把它置 True 是错的,
        #   已撤回。直打"怪没了还打" 改由「特征连续 FLAT_LOCK_MISS_MAX 次认不到就停手」治,
        #   那条走 _flat_lock_miss,和血伤判活并存、互不替代(血伤照旧判活,特征消失直接放手)。
        # ★[2026-10-29 15:45] 直打不做跨层移动(定稿"不当第二层的目标"),其余打怪逻辑全套照自由模式。
        # ★[2026-11-02 11:00 用户「你打开就好了」]直打跨层重新打开:
        #   原10-29定稿「直打不做跨层移动(不当第二层的目标)」作废。
        #   跨层锁怪/上梯走原tansit流程;选1台时仍按面板口径(单台=只锁该台,多台=按方向放行)。
        _allow_cross = True
        # ★[2026-11-01 20:13 用户批准A2·空怪判定显式化(直打)](方案附录·空怪新版)
        #   空怪=三条件同时成立:①已出手(本目标首击满500ms,连续点按不刷新)
        #   ②血伤池空(无hp/dmg条目——面板"失帧换怪"X就是打空后认空的等待轮数)
        #   ③怪物池认不到锁(锁X±40内没有池条目=特征真没了)。
        #   三条件齐=清锁换目标(不拉黑坐标,Y优先换最近);跳高打空也是这条,绝不转梯子(梯子只看Y差>跳高上限)。
        #   判定本体在combat_logic.lock_status(drop=出手了+没血+没伤,材料已是池口径),这里显式算一遍+落[空怪]日志,
        #   实测看日志就知道每次换怪是空怪还是别的缘故。
        _empty_monster = False
        # ★★[2026-11-04 00:25 用户定稿·清退A6]旧[空怪]判空整块删除(出过手+范围内无血伤→当场清锁换怪):
        #   换怪唯一口径 = 按住模式「血伤连续N帧没有(N=面板 失帧换怪)→松手换目标」,不再有第二套。
        # [2026-11-01 16:12 同方向优先]记录当前锁相对人物的方向(1右/-1左),怪死清锁后该值保留,
        #   选怪时同方向优先——当前怪一边的怪打光才换另一边。
        if getattr(self, '_b_lock', None) is not None:
            self._last_lock_side = 1 if self._b_lock[0] >= px else -1
            self._lost_lock_side = None   # ★[14:21]新锁建立,丢失侧偏好用完即清
        # ★★[2026-11-02 14:21 用户「失真丢锁后,重新在同一个方向去识别再锁它,这个方向实在没怪了才换方向」]
        #   丢锁后3秒内的重选:同侧有怪只在该侧找(过滤掉另一侧);同侧真空才放行全表(自然落到另一边/扩大/巡游)。
        if (getattr(self, '_b_lock', None) is None
                and getattr(self, '_lost_lock_side', None) is not None
                and (now_ms - int(getattr(self, '_lost_lock_side_t', 0) or 0)) <= 3000
                and merged):
            _lsx = int(self._lost_lock_side)
            # ★★[2026-11-20 用户定稿·射程内不限左右] 「攻击范围内时是不限左右锁怪的」
            #   原写法把【整张候选表】按侧收窄 → 对侧那些【已经进射程、当场就能打】的怪被挤掉,
            #   人偏去锁同侧更远的一只; 同侧那只还可能因平台档/Y 档被丢掉 → 结果谁都锁不上=站着。
            #   现在按你分的层: 方向优先只管【射程外那批】(走近途中的偏好, 不许左右横跳);
            #   射程内(面板 atk1_distance)的怪一律留在候选里, 不分左右, 按最近来。
            #   「找完这一边没怪就去另一边」在这里自然成立: 同侧真空 → 不收窄, 全表照常选。
            _skr_fz = int(fc.get("atk1_distance", 150) or 150)
            _same_m = [m for m in merged
                       if abs(((int(m[0]) + int(m[2])) // 2) - px) <= _skr_fz
                       or (1 if ((m[0] + m[2]) // 2) >= px else -1) == _lsx]
            if _same_m and len(_same_m) != len(merged):
                merged = _same_m
                if now_ms - int(getattr(self, '_relock_side_log_ms', 0) or 0) >= 1000:
                    self._relock_side_log_ms = now_ms
                    _debug_log("[重锁] 丢失侧=%s → 射程外只认这一侧%d只(射程内不限左右, 收窄后共%d只候选)"
                               % ("右" if _lsx > 0 else "左",
                                  sum(1 for m in _same_m
                                      if abs(((int(m[0]) + int(m[2])) // 2) - px) > _skr_fz), len(_same_m)))
                    # ★★[2026-11-12 用户「不管是不是范围内,都要判定八方向」「只能一个方向」]
                    #   「%s侧」不是八方向词表里的词 → 换成用这只怪的坐标算好的八方向词
                    #   (唯一出口 _mon_dir), 本条仍只有一个方向词。
                    _re_c = _same_m[0]
                    _re_dir = self._mon_dir((int(_re_c[0]) + int(_re_c[2])) // 2,
                                            (int(_re_c[1]) + int(_re_c[3])) // 2, px, py)
                    # 状态类: 同一次重锁只报一次(外面已有 1 秒节流, 这里再按锁身份收口)
                    self._state_once('decision|relock',
                                     (_lsx, int(getattr(self, '_b_lock_time', 0) or 0)),
                                     "重锁 方位=%s 同向还有%d只 原因：锁怪决策" % (
                                         _re_dir, len(_same_m)))
        # ★★[2026-11-20 用户「拉回后10秒只锁中心方向这条没必要了, 现在到端点就是直接拉回到中间一点,
        #   这样就够了」] 原 2026-11-03 19:24 定的"拉回结束后10秒窗内只锁中心方向那一侧的怪"整段
        #   物理删除(含 _bound_center_side/_bound_center_until 两个变量与清零候选的旁路 return)。
        #   删除原因: 该窗把候选整表清零(实测 02:10:45 候选2→0), 清零后连决策包都不发 → 有怪也不锁,
        #   把"锁不上"的责任错压到了取数环节; 防撞边现由"到端点即朝内走固定时长回中间"承担, 不需要它。
        #   选怪候选自此只有一个来源=当贞怪表(下面 _cand = list(merged)), 不再有按侧过滤的第二套。
        # ★★[2026-11-11 用户定稿] 每轮把「判定对象」喂给判死模块(只喂位置, 不喂成败结论)。
        # ★★[2026-11-20 用户定稿·血伤与对象解耦] 对象自此只用来"给这只怪续框/进池", 判死计贞
        #   不再认它 → 原来跟着一起喂的「已出手」(set_attacked: 由锁+出手反馈推出来的二手事实)
        #   整条删除, 判死只认【打过第一刀】这个一手事实(note_strike 锚, 在攻击侧按下那一刻钉)。
        try:
            self._target_state.set_target(_judge_pos or _bl)
            self._atk_attacked = bool(_attacked)
        except Exception:
            pass
        # ★[2026-11-20用户·删第三把尺] 原【未出手+脱检>400ms→立即丢锁】那一支整段删除:
        #   它是"框消失该不该丢锁"上叠在面板之外的第二套刻度(面板只有「失帧清怪」贞数这一把尺,
        #   实装在下面 #650/#667 用 _flat_lock_miss_max, 默认2贞; 400ms 换成时间后与面板设置脱钩,
        #   且实测 02:10:47 出现"未出手脱检>400ms→丢锁重选"后紧接 diag ltier=out 又锁不回去,
        #   丢得比重锁快 = 有怪不锁的直接成因之一)。背景假红框的去除交回面板贞数, 不再另开时间门。
        # ★[2026-11-21 旧标志退役] 原【错锁丢锁】一支("已出手+锁在范围外+当帧无血伤→丢锁")整段删除:
        #   它的"已出手"读的就是退役旧标志; 真机 20:43 类"范围外锁死一直按"的收口职责归判死
        #   (连续无血伤→判死=1→松手清场), 不再在本层另开一条绕过门锁的丢锁路。
        _dl = combat_logic.combat_step(
            # 平台锁怪X范围(用户2026-09-26最终定稿·动态):平台模式回调_platform_lock_x按光点在当前台位置动态给左右
            # 可锁窗口距离(端外只留100px),别台/屏外不锁不追不瞬移出台;自由模式combat_mode=random不调回调=全图最近口径。
            now_ms, px, py, _cand, _sel_pf_ids, _skr, _aoe, _far_x,
            # ★[2026-10-30 03:40] hp_bars(判活 A/B 区的"血条位置")改用【面板血条模板命中框】:
            #   颜色法血条(_detect_monster_hp_bars)整体停用,位置只剩模板法这一路。
            _judge_pos, list(getattr(self, '_vital_hp_boxes', []) or []), _has_dmg_alive, True, True,   # 常开判活:见伤害/血条续打,1秒无信号才drop(用户2026-10-19)
            self._b_lock_time, self._b_hp_confirmed,
            _attacked, _yup, _ydn, _allow_cross,
            group_priority=_gp, group_radius=_aoe,
            aoe_y_up=_ayup, aoe_y_down=_aydn, aoe_dual=_dual,
            can_strike=_in_skill, lock_tier=self._b_lock_tier,
            metric=(None if _slope_air else metric),  # 腾空窗:用空中Y算的metric作废,改以锚点Y现算
            # [2026-10-29 18:05 复盘] 17:26 的"直打禁跳高档"撤回:跳高打恢复原样(用户面板没录值时
            #   _slope_on=False 本就不启用;录了值就照常启用,不禁)。
            slope_y_up=(_sjmax if _slope_on else None),
            # ★[2026-11-01 19:15 用户「跳高打量Y差要在X差<150内才准」]直打跳高档加X差上限150:
            #   X差≥150=还没到怪正下方,Y差量不准→先水平走近,到150内再量:Y差≤面板跳高上限=跳高打,>上限=cross梯子。
            # slope_x_max 直打门已删(非直打不限制, 传None)
            # ★[2026-11-01 21:21] 跟随窗=面板关联窗(直打):与池关联同口径,三窗合一
            # ★[2026-11-02 10:09 用户「断开」]战斗跟随窗与已删除的怪物关联窗断开,固定100(原默认)
            # ★★[2026-11-04 02:45 用户「右边的关联窗默认是0 不限范围,可以自由设定」]改回接面板值:
            #   0=不限范围(整表都算同一只,取离旧锁最近的点),0-500 自由设定,落盘。
            # follow_win 直打门已删(非直打用默认40/50口径, 传None)
            combat_mode=_pmode, allow_cross_up=_pcup, allow_cross_down=_pcdn,
            # ★[2026-11-20用户「把半秒去掉」] 原 lock_grace_ms/grace_limit_ms 两个入参已随毫秒尺删除。
            platform_lock_x_fn=self._platform_lock_x,  # 动态锁怪X(2026-09-26):平台只锁当前台动态左右距离(端外留100窗口px)内、Y上60下20的怪
            # ★[2026-10-30 01:40 用户规则「找怪时选最近的方向」]
            # ★[2026-11-01 19:14 用户拍板「按新的,旧的直接删除:找最近的怪优先Y最近、再X最近」]
            #   直打不再用 X 优先,全部回归 Y 差最近优先、X 差其次(combat_logic 默认排序口径)。
            # ★[2026-11-02 22:27 用户定稿·锚第3条「新点出现才贴过去,优先选离人最近、且和人同方向的点」]
            #   nearest_first=True=射程内排序按(X距离,|Y差|)=离人最近优先。
            #   ★[2026-11-21 更正] 原句「同方向=last_side 同侧过滤并行生效」是假的: last_side 是
            #     零调用死参数(全仓 grep+AST 取证), 已删。同方向只在射程外生效, 由 combat_logic._side()
            #     的走近档/跨层档承担; 射程内档不调 _side, 只按 X 最近排序。
            nearest_first=True,
            same_greenline_fn=self._monster_same_greenline,  # 同绿线=同平台(2026-10-19):同一条录制绿线的坡上怪走过去打,不判跨层
            # ★[2026-11-13 用户「前提是所有的怪, 都是要在选择的台子上才去锁」]
            #   别台怪只有落在【已勾选的台子】上才可锁(本台优先不变), 未勾选台的怪一律不看。
            other_platform_ok_fn=self._monster_on_selected_platform,
            # ★★[2026-11-04 直打·拆死锁] 站定打(cast)必须同时满足面板X+Y:Y超主攻带却给cast →
            #   主线cast=站定不走、出手门又判Y超带不按键 → 不打/不走/不跳,且attacked恒False永不drop = 死锁。
            #   只对直打开;手动/随机/平台不传(默认False),行为一字不变。
            require_y_for_cast=False)
        # B锁生命周期回存
        self._b_hp_confirmed = _dl['hp_confirmed']
        self._b_lock_tier = _dl.get('tier')
        _tgt = _dl.get('target')
        _old = _bl
        _drop = bool(_dl.get('drop'))
        # ★[2026-11-22 口径统一]原"打死怪→随机延时→扩大"字样作废: 打死=新一轮先回常规,
        #   巡游到停点(3~4秒段)仍没锁到怪才放大保持。
        #   触发本块仍只在【真打死】时:drop=True 且【已确认过血条/伤害】(hp_confirmed=True)才算打死一只真怪;
        #   空怪/背景误检(drop 但从没见血)不算——那种情况要立刻换怪,不该按打死收尾。
        # ★★[2026-11-11 用户定稿·判死唯一出口] 「他说死了就换怪」：
        #   判定只读 target_state.is_empty / dead_kind（血伤关联窗 + 面板失帧换怪），
        #   combat_logic 的 drop 不再参与这里的生杀。
        # ★★[2026-11-13 用户「打完怪后一直在攻击不停一个位置」「还是一样的单号」根因修复]
        #   本块入场条件原为 `_old is not None`, 而 _old=本轮开头读的 _b_lock(40416);
        #   上一轮末尾 '池空'清锁(40760→_b_lock_drop)已把 _b_lock 清成 None → 本块整场没进过
        #   (实测 [打死]0 次 / [空怪]0 次, 同期 池空清锁 44 次): 条目从不删(所以号一直不变)、
        #   PHANTOM 的松攻击+清保持窗从不执行 → 打死的点下一帧又被锁回、攻击不停。
        #   修法: 用 _b_lock_drop 存的上一锁点(1 秒内)兜底, 块内取数一并改读 _dold。
        #   ★只兜判死处置这一处; 下方换锁比较(用 _old)口径一字未动。
        _dold = _old
        if _dold is None:
            _pv = getattr(self, '_b_lock_prev', None)
            if _pv is not None and (int(now_ms) - int(_pv[2])) <= 1000:
                _dold = _pv
        # ★★[2026-11-20 用户定稿·职责分离] 本块入场不再要求"上一锁点还在"(_dold is not None):
        #   判死只看血伤, 血伤全无就是全无, 跟锁断没断、对象在不在没有关系。
        #   (那条要求正是 11-13 记下"整块没进过"的老病根, 当时用 _b_lock_prev 兜了一半, 现整条去掉。)
        #   本块自此只做【换怪侧收尾】(扩大搜/清保持窗/松方向); "抬攻击键"整条搬去攻击侧
        #   无条件执行(dt_main _release_all_attack_keys), 判死处置不再代劳 —— 一件事一个地方。
        if self._target_state.is_empty:
            _dk = self._target_state.dead_kind
            try:
                # ★★[2026-11-14 用户「打死怪后不松攻击键的老问题又出来了」+「输1就是死了, 同步一下」]
                #   这块原来有两条收尾缺口:
                #     ① LOST / IDLE 两类【一条收尾都没写】(只写了 KILL 和 PHANTOM);
                #     ② PHANTOM 支注释写着"当帧真松攻击+方向", 代码实际只 _release_combat_move
                #        (松的是方向键) + 清三个保持窗标志, 【从没抬过攻击键】。
                #   而主线那句"判死输出1→松手"在 `if _hold_vk is not None:` 分支里, 真机
                #   11:13:53~11:14:14 一路 有目标=否(判死=是(IDLE) 空帧涨到96/3) → 那段根本走不到
                #   → 攻击键压着不抬 = 用户看到的"打死怪后不松攻击键"。
                #   现按契约在本块(判死处置, 唯一由判死进来的地方)走唯一收尾出口抬键:
                #   ★[2026-11-20 用户定稿·职责分离] 本块不再抬攻击键: "见1就松手"整条搬到攻击侧
                #     无条件执行(dt_main _release_all_attack_keys), 这里只做换怪侧收尾。
                if _dk == 'KILL':
                    self._far_note_kill(now_ms)          # 打死→新一轮范围先回常规(巡游到停点仍无怪才放大)
                    # ★[2026-11-20用户·清怪池残留] 池已退场,remove_near删除;防"打死又锁同点"由①锁冻结(打怪中不重锁)②判死清账后当贞重锁承担(11-27: 避让已退役)。
                elif _dk == 'PHANTOM':
                    # 空怪/假怪:换目标不回头(防重锁由锁冻结+判死清账承担; _sn_skip 避让已于 11-27 退役)
                    # ★[2026-11-20] 原 _ox2/_oy2=上一锁点(算完没人用)删除: 本块入场已不要求上一锁点。
                    # ★★[2026-11-12 用户「拉黑没用他还在那里打一直打」「判死后重新锁怪还是锁到同一个」
                    #   「这个空打的怪有没有入池」] 池是每轮检测无条件入池(monster_pipeline.py:164),
                    #   假怪框下一轮还会 append 回来 → 单删条目等于没删。判死模板一出 PHANTOM 结论就当帧落地:
                    #   ①长冷却拉黑(假怪位置不动, 3秒到期必被锁回同一点 → 用 PHANTOM_HOLD_MS; 该常量整仓0读,
                    #     2026-11-25 第四轮P10随死码清账已删);
                    #   ②当帧真松攻击+方向; ③清主攻保持窗/确认血, 不许继续对着空点按。
                    # [2026-11-13 用户「怪物的拉黑也是要去掉, 没用」] 拉黑调用已删, 只清锁/松键。
                    self._release_combat_move()
                    self._atk_hold_win_until = 0
                    self._atk_hold_target = None
                    self._atk_hold_confirmed = False
                    # ★★[2026-11-13 用户「把拉黑的日志去掉」] 怪物拉黑机制此前已整条删除,
                    #   这行还写着拉黑时长, 名不副实 → 整条不再落盘。
                    #   池条目删除与当帧松攻击照旧执行, 只是不再写这条日志。
            except Exception:
                pass
        _new_target = False
        # ★[2026-10-30 01:45 直打「只比X不比Y」] 主线判"换没换目标"也必须同口径,
        #   否则 B 线程认成同一只(只比X)、主线却因 Y 抖 50+ 判成新目标 →
        #   顺手清空判活记忆 + 记一次换锁事件 → 又回到"打一下换一下"。
        if _tgt is None:
            # ★★[2026-11-17 用户定稿·唯一机制] 怪消失分两条线收口, 判死与正常消失是二码事:
            #   ①没出过手: 框消失(锁定那只的池条目 miss 满面板「失帧清怪」=怪消失且锁点无血条)
            #     → 锁跟着消失, 直接换下一只重新锁, 不走判死。
            #     (顺带取代 11-11 的"宽限不清锁": 那条防的是1秒3次换锁, 现在消失计贞由池
            #      单点计数承担, 不再有"当帧表空就一直挂着"的第二套口径。)
            #   ②出过手: 锁先留着, 等判死(伤害计贞满,见 42257)发信号统一清锁换怪——
            #     判死没发就一直打。
            if _old is not None and self._target_state.is_empty:
                self._b_lock_drop('判死')
                self._b_hp_confirmed = False
                self._dmg_last_hit_ms = 0; self._hp_last_seen_ms = 0   # 判死清锁:清空存活记忆,防旧信号续命
            elif _old is not None and not bool(self._target_state.attacking) \
                    and self._locked_entry_miss(_old) >= max(1, int(getattr(self, '_flat_lock_miss_max', 2) or 2)):
                # 框消失→锁消失(未出手线): 池条目 miss 满面板「失帧清怪」
                self._b_lock_drop('框消失')
                self._b_hp_confirmed = False
                self._dmg_last_hit_ms = 0; self._hp_last_seen_ms = 0
        else:
            # ★★[2026-11-17 用户定稿·锁怪唯一新原则] (取代 11-11 锚点越限换锁——那套锚点+确认帧
            #   就是"一秒锁N次"的第二把尺, 整套拆除; 选怪"当帧最近的、范围内优先"由 combat_logic
            #   决策层单点承担, 本层不再有第二套换锁判据):
            #   ①当前锁没判死、框没消失 → 不换锁, 从锁上起一直打到判死(范围外目标同样, 除非他自己消失);
            #   ②同一只怪(容差内) → 只更新坐标;
            #   ③唯一例外(最优先): 攻击范围内出现怪且当前锁不在范围内 → 第一时间切过去打
            #     (B 决策层"射程内接管"当帧返回 tier='in' 的新目标, 这里认它换锁)。
            _sw = False
            # ★★[2026-11-20 用户定稿·定死]「正在攻击、没判死时, 不能清锁、不能换锁、不能重新锁」
            #   原来这条链第一条腿 `if _old is None or is_empty: _sw = True` 是全项目最大的洞:
            #   它不看"有没有出手", 只要锁被【任何一处】清成 None(真机 54 次清锁), 下一贞就
            #   "新建"一只 —— 语义上不算换锁, 实效上就是原地换锁(真机 38/53 同秒重锁),
            #   而且每次都带 new_target=True → 主线 clear_strike 把判死五贞账擦掉。
            #   (★[2026-11-21 判死重大重定义] 主线 new_target 处这个 clear_strike 已物理删除:
            #    计贞复位只两条——满贞出1当帧就地结算 / 最后一次出手满1秒没再出手自动清账(11-22定稿),
            #    换锁永不擦账 —— 20:43 风暴根洞已堵。)
            #   现在门(_lock_frozen: 已出手 且 未判死)关着时: 只许续同一只的坐标, 不清、不换、不重锁。
            _frozen = self._lock_frozen()
            if _frozen:
                if _old is None:
                    # 锁已被别处清掉(门本来也该拦住它, 走到这里说明是门前的残留) → 不重锁, 等判死开门
                    self._lock_frozen_log('重新锁(锁已被清空)')
                else:
                    # ★★[2026-11-27 用户定稿·②a-2 锁跟框] 攻击中(门内): 决策层这帧给的点若已不在锁上
                    #   那只的框里, 先用【它自己当贞的框中心】刷坐标 —— 定稿②"同一只只更新坐标"的延伸,
                    #   不换怪、不置 new_target、不动门, 只是不许锁继续攥着出手时刻的旧点(用户 11-26:
                    #   「锁怪/打怪/怪框更新一律必须取当贞最新框坐标, 禁止沿用出手时刻的旧点」)。
                    _fsame = combat_logic.in_lock_window(_tgt, _old)
                    _fmc = None if _fsame else combat_logic.boxes_in_lock_window(_old, merged)[2]
                    if _fsame:
                        self._b_lock = _tgt      # 同一只: 只续坐标, 不置 new_target
                    elif _fmc is not None:
                        self._b_lock = _fmc      # 同一只的当贞最新框: 只刷坐标(不新增锁的写点, 仍这一处)
                    else:
                        self._lock_frozen_log(
                            '换锁(锁外另一只)', '新=(%d,%d) 旧=(%d,%d)' % (
                                int(_tgt[0]), int(_tgt[1]), int(_old[0]), int(_old[1])))
            elif _old is None or self._target_state.is_empty:
                _sw = True
            elif (not bool(self._target_state.attacking)
                  and self._locked_entry_miss(_old) >= max(1, int(getattr(self, '_flat_lock_miss_max', 2) or 2))):
                # 正常消失线(未出手): 锁定那只的框已消失(池条目 miss 满「失帧清怪」) → 直接换,
                # 不走判死(没打过的怪不用判死, 判死与正常消失是二码事)
                _sw = True
            elif (not bool(self._target_state.attacking)   # ★刀1·打怪时不再锁怪: 已出手不换
                  and not combat_logic.in_lock_window(_tgt, _old)   # ★[2026-11-27 配对尺收口] 超窗=不在同一个关联窗框内(等价改写: 原为横差>窗 或 竖差>窗)
                  # ★★换锁接管开两条口, 两条都用现成尺, 不新加判定:
                  # ①[2026-11-24 用户定稿·给攻击留时间(射程内接管这一路)] 原样一字未动:
                  #   用户原话「只要攻击了就不会换了, 现在换来换去, 都是在攻击前」+「只限在攻击范围内」;
                  #   尺取现成 _combat_first_strike_time(每次 new_target 归零、真按下攻击键才钉上)
                  #   = 对【当前锁】砍没砍出第一刀。不用 target_state 首刀锚(11-21「换锁永不擦账」
                  #   绑停窗轮, 换锁不清 → 新锁会被误判成"已经砍过", 门等于白加)。
                  # ②[2026-11-27 用户定稿·锁跟着框动] 射程外追怪途中, 决策层当帧选出的那只与旧锁
                  #   超窗、但在人物【同一侧】→ 也走正路换锁。用户原话: 「攻击范围外的怪, 锁住他的框后
                  #   框是时时按里面的怪的位置更新的, 所以锁也要跟着框动, 框跟着怪动, 这样才是每贞最新,
                  #   不是说固定在第一次锁的位置; 包括有更近的怪也要时时锁过去」。
                  #   侧尺取本函数现成写法(532 行 `self._b_lock[0] >= px`), 与主线唯一方向尺
                  #   (dt_main 的 `t_cx >= px`)同口径, 人点/怪点取同一贞 B 整包 ch(11-11 整包定稿),
                  #   "更近"不新造尺: 取决策层同一条表达式 —— 桶行第一列 x_gap=abs(cx-px)(combat_logic:216),
                  #   走近段换更近那只用的就是 `r[0] < ld`(combat_logic:524, 你 11-20 定稿)。
                  #   ★[2026-11-27 你二次定稿]「如果他更近就换过去, 是不是二个怪还是一个怪不影响,
                  #   同方向锁更近, 攻击的时候肯定不换」→ 同侧但【更远】的一律不跟(上一笔只写了同侧,
                  #   会把锁跟到更远的怪上去, 本笔补严)。选哪只仍归决策层单点(11-17 定稿)。
                  #   ★为什么只放同侧: 11-24 要治的真病名就叫"锁漂到反方向、人突然掉头"(真机 14:42:18
                  #   向右锁 1009 同贞翻左 317 / 14:43:09 决策 594→431), 那是【跨侧】翻边; 同侧跟近
                  #   不会掉头。旧实装把"拦跨侧"写成了"拦一切超窗", 顺带把决策层按「锁最近的」算出的
                  #   同侧结论整个推翻 → 锁钉死在第一次锁的远点。实测 _dev\_log_live_20261126.log:788:
                  #   人物(539,432) 旧锁(160,428) 距379, 当帧最近(425,432) 距114, Y差仅4(同层同侧),
                  #   门=False 出手=False 首刀=False(根本没在攻击) → 仍维持旧锁 = 用户看到的"框钉住不动"。
                  and ((_dl.get('tier') == 'in'
                        and bool(getattr(self, '_combat_first_strike_time', 0)))
                       or (not _frozen and (_tgt[0] >= px) == (_old[0] >= px)
                           and abs(int(_tgt[0]) - px) < abs(int(_old[0]) - px)))):
                # 接管落锁: 射程内出怪(须已砍过第一刀) / 射程外同侧换到决策层当帧选的那只 → 第一时间切
                _sw = True
            # ★★[2026-11-27 用户定稿·跨层也进锁] 11-26 那道"决策层标 cross 就不进锁"的硬闸【整段拆除】:
            #   用户口径: 「跨层要不要进锁, 这个要看锁的规则来, 当时的情况能锁就锁上, 进行跨层,
            #   比如刚好当层没有怪了」+「锁怪也分好同层的才是直接去打, 不是同层的, 锁了后把坐标
            #   转给坐标巡路的, 把人带过去后再接着打」(跳高能打到的算同层, 照旧进锁照打)。
            #   拆闸后本层【不写任何跨层特判】, 三条现成尺自己把顺序管住:
            #   ①同层优先: combat_logic:201-204「plane 非空时不看 cross」→ 本层还有怪就轮不到跨层档;
            #   ②跨层候选只在放大窗里存在: _far_range_expand_on(:99) + :140「别层/太远(只有放大框才
            #     看得见)」, 放大开启时机=巡游行走4~6s计时到(:2368/:2287-2292)→"没怪走够才看得见";
            #   ③锁到 cross 后攻击侧零动作: dt_main:46112 state=='cross' → _combat_active=False →
            #     :46147 交唯一出口 _roam_feed_goal 喂坐标巡路; 到层 tier 自变 in/out 才开打。
            #   路上不丢锁由现成两闸护: _far_lock_backoff_ok(:136 怪进常规框才缩)、
            #   _far_cross_down_pending(:121 半空/未落到目标层绿线一律不缩不让位)。
            #   ★随本闸退役: _sw_from_lost 标记(只服务于"拦下新锁仍清旧锁"这一支, 无拦下=0读取方)。
            # 其余情况一律不换锁: B 维持旧锁(钉死/脱检续锁/同侧延续) → 坐标照 B 的当帧值更新
            if _sw:
                _new_target = True
                # ★[2026-11-22 用户定稿] 一次性避让在"真正发生新锁"的这一轮使命结束(只限下一次, 不拉黑不计时)。
                # ★[2026-11-23 #63] 手写销账退役: 账本唯一写方=战斗哨兵(它看见锁从无到有当拍自销,
                #   与本帧选锁先后无关), 本文件此处起只读账、不再动账。
                # ★[2026-11-19用户·锁怪异常检测] 打死/丢锁后第二次仍锁回原位置(容差内)→异常日志,
                #   抓"重锁原点死循环"。只读哨兵发布的死点(_sn_kill_pos, 纯观测/异常检测用), 不干预决策。
                _lkp = getattr(self, '_sn_kill_pos', None)
                if _lkp is not None and _tgt is not None:
                    # ★[2026-11-27 配对尺收口] "是否还在同一个关联窗框内"改调唯一算点(原此处手抄按框比法)
                    if combat_logic.in_lock_window(_tgt, _lkp):
                        _debug_log("[锁怪异常] 打死后第二次仍锁原位置(%d,%d) 新锁(%d,%d)" % (
                            int(_lkp[0]), int(_lkp[1]), int(_tgt[0]), int(_tgt[1])))
                self._combat_act("锁怪", "lock")
                self._b_lock_time = now_ms
                self._b_hp_confirmed = False
                self._lock_miss_run = 0     # ★刀1 防抖: 新锁起连续丢帧计数从头算
                self._vital_miss_count = 0  # ★[2026-11-24 用户定稿·新怪空打支线] 血条失帧账同样从头算:
                                            #   新锁不许继承上一只遗留的失帧数(旧账带进来=一锁上就够格认打空)
                self._dmg_last_hit_ms = 0; self._hp_last_seen_ms = 0   # 换目标:存活记忆重新累计,不拿旧怪飘字续新怪
                # ★★[2026-11-24 用户「左右锁变换不定 → 一贞只锁一次, 锁到哪个就是哪个, 锁最近的」]
                #   新锁只在本轮真决定换锁(_sw)时落【一次】, 落点=决策层当帧选出的最近那只
                #   (572 行 _tgt=_dl.get('target')); 本轮此后不许再有第二处改写锁。
                self._b_lock = _tgt
            elif not _frozen and _tgt is not None and _old is not None:
                # ★★[2026-11-24 用户定稿·治"锁漂到反方向"] 门开着但本轮没决定换锁 → 只许【同一只续坐标】。
                #   旧写法是末尾无条件 `if not _frozen: self._b_lock = _tgt`, 等于"没出手的每一轮都拿当帧
                #   最近那只改写锁": 不置 new_target、不打「锁怪」动作、也不报拒绝 → 锁静默漂到另一侧,
                #   人突然掉头(真机 14:43:09 报了「拒绝换锁」同秒决策已从 594 变 431; 14:42:18 起步向右
                #   锁 1009, 同贞又「新锁(317,442)」翻左)。11-17 定稿②"同一只怪(容差内)→只更新坐标"
                #   原来只在门内(681~683)成立, 门外漏掉 —— 本处把它补齐, 不是新加判据。
                #   "同一只"用现成唯一尺 combat_logic.lock_tol()(面板「怪物关联窗」), 不另造新数;
                #   ★[2026-11-27 缩窄] 同侧那一半已移交上面接管腿走正路换锁(置 new_target、打「锁怪」
                #   动作、失帧账从头), 能落到这里的只剩【跨人物两侧】的超窗新怪 —— 本处维持旧锁,
                #   守的还是用户 11-24 那句原意(不许翻边掉头), 不是"一切超窗都拦"。
                _dtx, _dty = combat_logic.lock_tol()   # 只给下面两条日志报数值用(同一个唯一出口)
                # ★[2026-11-27 用户定稿·配对尺收口] 判"是不是同一只"统一走 combat_logic.in_lock_window
                #   (关联窗=一个完整方框, 横差<=窗 且 竖差<=窗; 用户原话「一个框本来就是有宽有高,
                #   为一个完整的框」)。此处比法本来就与此一致, 改调函数是为消除"表达式各写各的"。
                # ★★[2026-11-27 用户定稿·②a-2 锁跟框] 门开着但本轮没决定换锁: 决策层这帧的点不在锁的
                #   框里时, 先看【锁上那只自己当贞的框】——还在同一个方框里就照它刷坐标, 别让它攥着旧点。
                #   这不是第三处写锁: 写锁仍只有"新锁"与"同一只续坐标"两处, 这里属于后者(定稿②原样),
                #   不换怪、不置 new_target、不重开失帧账之外的任何账。
                _msame = combat_logic.in_lock_window(_tgt, _old)
                _mmc = None if _msame else combat_logic.boxes_in_lock_window(_old, merged)[2]
                if _msame:
                    self._b_lock = _tgt     # 同一只: 只续坐标, 不置 new_target
                elif _mmc is not None:
                    self._b_lock = _mmc     # 同一只的当贞最新框: 只刷坐标
                    try:
                        self._rlog_throttle(
                            'lockfollow',
                            "锁跟框: 决策给(%d,%d)不在这只, 锁点照当贞框(%d,%d)刷 旧=(%d,%d)" % (
                                int(_tgt[0]), int(_tgt[1]), int(_mmc[0]), int(_mmc[1]),
                                int(_old[0]), int(_old[1])),
                            2000, log='exception')
                    except Exception as _fe2:
                        _debug_log("[锁跟框] 留痕失败(判定本身不受影响): %r" % (_fe2,))
                else:
                    # ★拦截必须留痕(章程八·5), 文案取现场真实判据与实测数值, 不写死固定原因
                    #   ★[2026-11-24 判据与文案同步] 本轮拦下接管多了一条"首刀未落", 日志必须把它带上,
                    #     否则真机只看到[锁不漂]分不清是"新怪不管"还是"给攻击留时间"在挡。
                    #   ★[2026-11-27 判据与文案同步] 拦的条件已从"一切超窗"缩成"跨侧超窗", 文案
                    #     必须写出人点与侧, 否则真机看不到"为什么这只没跟过去"。
                    _same_side = (_tgt[0] >= px) == (_old[0] >= px)
                    _nearer = abs(int(_tgt[0]) - px) < abs(int(_old[0]) - px)
                    _debug_log("[锁不漂] 本轮不换锁: 当帧最近(%d,%d) 与旧锁(%d,%d) 差(%d,%d) 超关联窗(%d,%d)"
                               " 人=%d 侧=%s 更近=%s → %s, 维持旧锁 出手=%s 门=%s 首刀=%s" % (
                                   int(_tgt[0]), int(_tgt[1]), int(_old[0]), int(_old[1]),
                                   abs(int(_tgt[0]) - int(_old[0])), abs(int(_tgt[1]) - int(_old[1])),
                                   int(_dtx), int(_dty), int(px),
                                   '同' if _same_side else '跨', '是' if _nearer else '否',
                                   '同侧但更远(定稿:同方向且更近才跟)' if _same_side else '跨侧(11-24:不许翻边)',
                                   str(bool(self._target_state.attacking)), str(_frozen),
                                   str(bool(getattr(self, '_combat_first_strike_time', 0)))))
                    try:
                        self._rlog_throttle(
                            'lockdrift',
                            "锁没挪到当帧最近那只: 差(%d,%d)px 超关联窗(%d,%d)px 侧=%s 更近=%s = 不跟" % (
                                abs(int(_tgt[0]) - int(_old[0])), abs(int(_tgt[1]) - int(_old[1])),
                                int(_dtx), int(_dty),
                                '同' if _same_side else '跨', '是' if _nearer else '否'),
                            2000, log='exception')
                    except Exception as _de:
                        _debug_log("[锁不漂] 异常上报失败(直接受害者=锁漂行为日志, 判定本身不受影响): %r"
                                   % (_de,))
        # ★★[2026-11-20用户「把半秒去掉」] 这里原来维护 _b_lock_last_seen_ms(锁最后一次仍在怪表的时刻),
        #   供上面那条毫秒尺算"脱检多久";毫秒尺退役后它没有读者了,连同一并删除(不留死变量)。
        #   顶多久/什么时候放手只剩按次数那一条路: 面板「失帧清怪」(#147/#651 与刀1 的 N 帧门)。
        # ★[2026-11-18 治发呆/空打/攻击不停·删当帧清锁] 本段原来的老写法是"当帧候选匹配不到锁点 →
        #   立马 _b_lock_drop('池空')", 且【没有已出手守卫】:
        #     ① 未出手: YOLO 漏检一帧就清锁 → 绕过刀1 的 N 帧防抖 → 锁建立即丢 = 发呆/乱锁;
        #     ② 已出手: 正在打、框抖一下也被当帧清锁 → 打断攻击 = 空打/该停不停/换怪乱。
        #   清锁的唯一权威 = 刀1 的 N 帧门(连续丢满「失帧清怪」才清; 已出手交判死)。
        #   所以这里既不清锁也不再记时间, 什么都不做。
        # [只读诊断] 锁怪横向大跳(>200px)时取证:这帧近身档(X<=停步线、Y主攻带)到底有没有怪、judge/feedback是谁
        if _new_target and _old is not None and _tgt is not None and abs(_tgt[0] - _old[0]) > 200:
            try:
                _near = []
                for _mb in merged:
                    _x1, _y1, _x2, _y2 = _mb[0], _mb[1], _mb[2], _mb[3]
                    _mcx = (_x1 + _x2) // 2; _mcy = _y2; _dx = abs(_mcx - px); _dy = _mcy - py
                    if _dx <= _stop and -_yup <= _dy <= _ydn:
                        _near.append((_mcx, _mcy, int(_dx), int(_dy)))
                _near.sort(key=lambda r: (abs(r[3]), r[2]))
                _jp = ('(%d,%d)' % (_judge_pos[0], _judge_pos[1])) if _judge_pos else None
                _fp = ('pos(%d,%d) el=%dms' % (_fb['pos'][0], _fb['pos'][1], int(now_ms - (_fb.get('t') or 0)))) if _fb else None
                # [2026-09-27关闭] 锁怪横跳诊断日志怪多层数多时频繁触发,占蒙板日志渲染CPU
                # _debug_log('[锁怪横跳诊断] old=(%d,%d)->tgt=(%d,%d) %s[%s] drop=%s grace=%dms px=%d 侧=%s->%s judge=%s fb=%s 近身档怪数=%d %s' % (
                #     _old[0], _old[1], _tgt[0], _tgt[1], _dl.get('state'), _dl.get('tier'), _dl.get('drop'), _grace_ms, px,
                #     ('右' if _old[0] > px else '左'), ('右' if _tgt[0] > px else '左'), _jp, _fp,
                #     len(_near), _near[:6]))
            except Exception as _je:
                _debug_log('[锁怪横跳诊断] 异常 %s' % _je)
        # drop当帧催下轮立刻全图重扫(B内部节流自处理,替代旧主线跨线程写_yolo_last_t)
        if _drop:
            self._yolo_last_t = 0.0
            self._bars_last_t = 0.0
        # ★★[2026-11-27 用户「用改包发锁」·③-a 包目标源统一成锁] 本包 target 原先发的是决策层这帧挑的
        #   裸点(_tgt=_dl.get('target'), 见 :639), 而漏检锚包口(:243)发的却是锁 —— 同一个字段两种来源,
        #   主线(dt_main:45805 t_cx,t_cy=_dl['target'])分不清拿到的是哪只 = 用户那句「锁的怪, 和方向
        #   认定的怪不是同一个吗」。真机三处症状(本轮 17:5x 段日志实锤): ①缩回闸只认包 target/dist,
        #   旧点冒充"已进常规框"→刚放大当帧就缩回→怪出表锁丢→巡游复位再空跑(5次停点3次刚放大就缩回,
        #   真跨层仅2次); ②过期cast包每帧拦出手(17:57:14 连刷13条, 目标点还是14秒前那只);
        #   ③转身按A怪方向、靠近按B怪方向, 两腿键互抵(17:56:54 转身要向左X661, 锁却是右边777;
        #   移动段"连续0.5s 位移85→83"=按半秒挪2像素)。
        #   现统一: 【有锁发锁】—— 锁在本函数内 :755/:757(门内续/跟框) :837(新锁/换锁) :860/:862
        #   (门外续/跟框) 全部写完之后才走到这里(本行在 :929 之后) = 当贞最新锁, 不是上一帧;
        #   【丢锁当帧】(_b_lock_drop 已把 _b_lock 置 None)才回退决策层裸点, 保证 target 不会为
        #   None 把主线 :45805 的解包炸掉。换锁被"攻击中绝不动锁"那道门拦住的帧, 本行照发锁 =
        #   用户定稿「锁怪锁哪个就打哪个、攻击中绝不重新锁」——换锁失败就不换目标。
        # ★dist 同一笔收口: 由本行真正交出去那个点现算, 且【只按X】。三个读者全都按"水平距离"用它:
        #   :168 缩回闸(注释原文「dist只按X算, 与打怪侧同源同尺」)、:2399 可达性、
        #   dt_main:46359 日志文案直接写「X差=%d≥%d」——旧写法取决策层的 abs(dx)+abs(dy)
        #   (combat_logic:117), 把 Y 也算进水平尺, 与打怪侧 in_attack_range(dt_main:46185 只看X)
        #   不同尺; 而 Y 本来就由缩回闸 :170-175 单独判一层(别层够不着), 不在 dist 里重复计第二次。
        _pkt_pt = self._b_lock if self._b_lock else _tgt
        self._combat_decision_packet = {
            'target': _pkt_pt, 'state': _dl.get('state'), 'tier': _dl.get('tier'),
            'dist': (abs(int(_pkt_pt[0]) - int(px)) if _pkt_pt else 0),
            'cross_candidates': _dl.get('cross_candidates'),
            'group': _dl.get('group'),
            'drop': _drop,
            # ★[2026-11-11 用户「换怪要写清楚:是找不到血伤,还是怪物池主动清空」]
            #   由B线程在判死那一刻定性,只此一处判定, 主线只读不重算。
            'drop_reason': ('' if not _drop else
                            ('怪物池已清空' if _tgt is None else
                             ('已出手仍找不到血伤' if _attacked else
                              '血伤断了'))),
            'new_target': _new_target, 'alive': _dl.get('alive'),
            'hp_confirmed': _dl['hp_confirmed'],
            'has_dmg': _has_dmg, 'attacked': _attacked, 'in_skill': _in_skill,
            'empty_monster': _empty_monster,
            't': time.time()}
        # ★★[2026-11-26 刀16-B·断言式定责日志] 纯只读取证: 不改任何状态、不发键、不参与任何判定,
        #   与 840 行「只读诊断」同一性质。用户2026-11-26 定调: **自愈要稳(判据严), 定责要当场**——
        #   出问题必须一眼看出卡在哪个组合上, 不许等超时才留痕。尺全用现成唯一口:
        #   关联窗=combat_logic.lock_tol()(与 795~808 锁不漂同一把), 上报=唯一限频口 _rlog_throttle,
        #   栏位=log='exception'(与 824 行同栏)。
        #   ★真机死锁链(2026-11-26 17:29:25~26 实证, 本断言就是为它写的; 引用按【语义锚】记,
        #     裸行号每施工就漂, 查不到就按名字搜):
        #     锁(475,442)当贞无框 + 从未出手 + attacking 被账本空刷成"真"
        #       (dt_main _combat_tick 入口刷账, 现约44873)
        #     → 哨兵冻结门永关(dt_main 哨兵线程 _att= 现约39705 / 门锁 _v= 现约43142)
        #     → 刀1清锁被挡(本文件「清锁的唯一权威=刀1的N帧门」833~839)
        #     → is_empty 恒False(target_state is_empty()「本轮没开账→不判死」现约752) → 判死永不出1
        #     → 全工程无一腿可解 = 用户看到的"上梯后站着不动"。
        #   ★[2026-11-26 用户「缩小监控范围」后本块只留两条断言: A 锁了不打 / B 有怪不锁, 各报一段,
        #     缺哪条查哪条。原②「锁咬空框」整条拆掉(属"锁的是不是空框"那一类, 不在用户两条内, 已记账),
        #     上下梯子前后 / 坐标巡路 / 落地那一秒 三类时段整段划出本机制(见下方 O1~O4), 不再拿它们
        #     来适配判据 —— 拿正常时段去凑门限, 只会把机制变成刷屏器。
        #   ★刀16-A 上线后本断言改读【源A 自报账】(attacking_pair[1]), 不再读双源 attacking:
        #     双源化会把脏账本的 attacking 压回假 —— 若仍读对外值, 断言①要抓的病根就被自己的解药遮蔽。
        try:
            # ★★[2026-11-26 用户「缩小一点监控范围, 就只管锁了怪不打怪、怪表有怪不锁的, 这二个问题;
            #   把上下梯子前后给单独拿出来, 不用来适配这个机制; 坐标巡路时也单独拿出来」]
            #   据此本块改成【先分时段, 再评两问】—— 不是在每条判据上各挂一个豁免 if(那样必漏、还会互相
            #   打架), 而是把不参与本机制的时段整段划出去: 命中 _out7 就【一个字不评、也不替它记账】,
            #   因为这些时段各有既定分工与现成口径(跨层状态机/巡路主权/落地重锁), 监控插进去只会把
            #   正常读成病(用户:「把正常的给误判了, 这个机制也没意义了」)。
            #   划出四条, 尺全是现成的, 一个新造判据都没加:
            #     O1 跨台档(tier=='cross')     = 「锁完怪不一定是打怪, 也有可能是丢坐标去巡路」;
            #                                    与本文件「决策层明标 cross 不当轮锁」同口径
            #     O2 坐标巡路在途              = roam_mod:999 现成口径(_roam_goal_ext 有值且未到点);
            #                                    目标在身, 不许当病, 更不许清(用户红线 H5)
            #     O3 上下梯子前后与期间         = _climb_state != 'none'(值域 none/to_ladder/climbing/
            #                                    jump_up/jump_down/teleport/descend, dt_main:4103 声明)。
            #                                    ★比 09-23 _in_vertical_motion 的软态口径宽一档 ——
            #                                    用户本轮要"前后都不算"; 只划监控, 那条行为口径一字未改
            #     O4 落地后那一秒(接管保持窗)    = 刀16-E 刚设的 _mv_roam_block_t 剩余 —— 那本来就是
            #                                    留给"重新清怪锁怪"的时间, 期间没锁没打全是应有状态
            _now_ms7 = int(now_ms) if now_ms is not None else int(time.time() * 1000)
            _tier7 = str(_dl.get('tier') or '')
            _st7 = str(_dl.get('state') or '')
            _g7 = getattr(self, '_roam_goal_ext', None)
            _out7 = ''
            if _tier7 == 'cross':
                _out7 = '跨台档(丢坐标去巡路)'
            # ★★★O2 必须限定 kind=='dest', 不能只看 _roam_goal_ext 有没有值(自查抓出的自废级错误):
            #   roam_mod.set_goal 对 GOAL_MON(巡怪=B线程锁怪给出的坐标, 正常打怪一路跟怪走)与
            #   GOAL_DEST【同样】写 _roam_goal_ext(roam_mod:61/71), 且 73 行顺手把 _roam_arrived_goal
            #   复位 None → 不限 dest 就是"只要在跟怪走就算巡路", 于是 A/B 两条在打怪全程被划出,
            #   监控等于永久哑火。'dest' 字面量沿用本文件既有 5 处同口径(1590/1654/1713/1765/2177),
            #   不 import roam_mod 取 GOAL_DEST: 它第 18 行 `from dt_main import ...`, 反向引用成环。
            elif (_g7 is not None and _g7[0] == 'dest'
                    and getattr(self, '_roam_arrived_goal', None) is None):
                _out7 = '坐标巡路在途(dest 目标在身)'
            elif str(getattr(self, '_climb_state', 'none') or 'none') != 'none':
                _out7 = '上下梯子前后/期间(%s)' % str(getattr(self, '_climb_state', 'none'))
            elif int(getattr(self, '_mv_roam_block_t', 0) or 0) > _now_ms7:
                _out7 = '落地接管保持中(留给重扫重锁的一秒)'
            # ★"该打"的准确定义: 用户「锁怪要在三秒内打, 只能是在攻击范围内的」→ 只认决策层已判
            #   "够得着就该出手"的两档: cast(射程内站定打) / slope(射程内跳高站定打,
            #   combat_logic:358 是 d<=skill_range 才给 slope)。
            #   ★不用上一版的 tier=='in' 一条: 按契约值域(in/out/slope/cross/None)自查发现它会漏掉
            #     slope(跳高)这类射程内该打的怪 —— 漏判比误判更隐蔽, 一并纠正。
            _should7 = _st7 in ('cast', 'slope')
            _lk6 = getattr(self, '_b_lock', None)
            if _out7:
                pass        # 时段划出: 不评不报不记账(见上 O1~O4)
            elif _lk6 is not None:
                # ★[2026-11-27 配对尺收口] 这里原来手抄了一遍"按框"比法(横差<=窗 且 竖差<=窗),
                #   改调唯一算点 boxes_in_lock_window —— 同一口径只留一处定义, 不留在诊断里各写各的。
                _has_box6 = bool(combat_logic.boxes_in_lock_window(_lk6, merged or [])[0])
                # ★断言A【锁了不打】(两条里的第一条, 只管"打"): 锁在身上 + 决策说够得着 + 锁龄满 3 秒
                #   + 从没出第一刀。上一版还额外要求"当贞无框"才报 → 于是"锁着射程内活怪、框就在眼前
                #   却不打"这一类根本抓不到, 而那才是用户这句话最直指的字面病; 故无框【降级成现场字段】,
                #   不再当门槛(门槛一多必误判)。
                #   ★两个尺都用现成真源, 绝不另立第三把:
                #     锁龄   = now_ms - _b_lock_time(本文件上锁当场写; dt_main:44274 已在用同款下发,
                #                其注释原话「只下发两个现成事实, 不新增判据」)
                #     首次出手 = _combat_first_strike_time(主线三处出手点唯一写, 本文件 736 行已在读它)
                #   两源取证照旧读【源A 自报账】而非对外 attacking: 双源化正是为了把脏账本压回假,
                #     若这里读对外值, 要抓的"账本空刷"就被它自己的解药遮蔽(病根在, 结论已落假, 一条不响)。
                _lt7 = int(getattr(self, '_b_lock_time', 0) or 0)
                _age7 = (_now_ms7 - _lt7) if _lt7 else 0
                _fs7 = int(getattr(self, '_combat_first_strike_time', 0) or 0)
                _p6 = self._target_state.attacking_pair()
                _att6 = bool(_p6[1])                 # A=自报账(16-A 病根所在)
                _b6 = _p6[2]                         # B=真实按键(None=没数据)
                _bsrc6 = _p6[3]                      # 取源: phys/inject/none
                _emp6 = bool(self._target_state.is_empty)
                _frz6 = bool(self._target_state.attacking) and not _emp6   # 对外值→冻结门的实际结果
                if _should7 and _age7 >= STALL_LOCK_MS and not _fs7:
                    self._rlog_throttle(
                        'chain_nostrike',
                        "[链路断言] 锁了不打: 锁(%d,%d)已%dms(门限%d) 决策=%s 却从未出第一刀 "
                        "当贞对齐框=%s 怪表%d只 账本=%s 真键=%s(取源%s) → 冻结门=%s 判死=%s "
                        "(查: 起手门/朝向门/发键没落)" % (
                            int(_lk6[0]), int(_lk6[1]), _age7, STALL_LOCK_MS, _st7,
                            str(_has_box6), len(merged or []), str(_att6), str(_b6), str(_bsrc6),
                            str(_frz6), str(_emp6)),
                        2000, log='exception')
            elif (merged or []):
                # ★断言B【怪表有怪不锁】(两条里的第二条, 只管"锁"): 当贞有框却无锁 → 责任在锁候选的闸。
                #   跨台档(O1)与坐标巡路在途(O2)已整段划走, 所以这里【不再重复挂 tier 条件】——
                #   上一版在此靠 _skip7 兜, 那是"在判定里补豁免"的旧写法, 按本轮口径收进时段划分一处。
                #   现场带决策档+怪数, 可直接对查刀6 同层门/失帧清怪/换锁准入。
                self._rlog_throttle(
                    'chain_nolock',
                    "[链路断言] 有怪不锁: 当贞怪表%d只 却无锁 决策=%s/%s 在打=%s "
                    "(查: 同层门/失帧清怪/换锁准入)" % (
                        len(merged or []), _st7 or '-', _tier7 or '-',
                        str(bool(self._target_state.attacking))),
                    2000, log='exception')
        except Exception as _ae6:
            # 章程八·5: 异常不许静默吞——本块是只读诊断, 出问题只影响取证, 绝不影响决策, 但要留痕
            _debug_log('[链路断言] 只读取证异常(决策链未受影响, 受害者=链路定责日志): %r' % (_ae6,))
        # ★★[2026-11-23 用户定稿·本块整套拆除] 「锁点连续2检测轮无怪框且本轮无血伤 → 抬手清锁」退役。
        #   用户原话:「把这一套空框的判死的不要了, 不要影响到别的功能」。
        #   拆的依据: 当年装它是因为判死恒不出1(钳0之前/入口②之前), 需要一条快腿兜底;
        #     现在判死两个入口都通(①攻击中满贞无伤害 ②打一半停手满1秒, 见 9de09802), 前提已不成立。
        #     真机 16:48~17:07 该块抢跑 16 次(2贞≈0.75秒, 比判死5贞≈1.9秒快2.6倍), 且它读的
        #     hit_this_round 正被采信侧筛搞得断续 → 把好端端在打的怪半路换走(「打一下就跑」)。
        #   拆后无残账: _lock_none_miss 只本块自用(全项目仅本处读/写, 已扫行确认);
        #     一次性避让账唯一写方=战斗哨兵(盯锁"从有到无"记账, 不问哪条路清的)照记不误;
        #     _lost_lock_side 主写点在本文件 159 行未动、读方 443~446 不变;
        #     抬键 11-22 已统一只走判死出1一条路, 本块从不按键 → 按键行为一字不变。
        #   唯一连带: 旧 782 行「决策包置空」不是本块自己的功能, 是替主线撕过期单子,
        #     已搬进 dt_main 判死收势正门(随本笔同提交), 属职责交接, 非新增机制。

    def _far_note_kill(self, now_ms=None):
        """[2026-11-18 A1清理] 记一次「打死怪」→ 新一轮: 寻怪范围先回常规, 巡游到对面仍无怪才放大。
        ★放大唯一开关 = _far_persist_expand(见 _far_range_expand_on / 刀3 巡游), 本函数【不再】自己
          摇"打死→延时→扩大"的旧定时(_far_kill_ms/_far_expand_at 已整套退场, 只有自身日志在读=死变量)。
        ★保留两件事: ① _far_persist_expand=False(新一轮先回常规) ② _combat_reset_roam(交刀3重开巡游)。"""
        try:
            self._far_persist_expand = False   # 新一轮: 范围先回常规, 到对面仍无怪才放大
            self._far_expand_log(False, "打死怪→新一轮, 范围先回常规")
            self._combat_reset_roam('击杀新一轮')
            # ★[2026-11-12 用户「只要是和怪相关的都加上去」] 句尾追加八方向方位。
            _fdir = ""
            try:
                _fk = getattr(self, '_combat_last_target_pos', None) or getattr(self, '_combat_locked_target', None)
                if _fk:
                    _fdir = " 方位=%s" % self._mon_dir(_fk[0], _fk[1])
            except Exception:
                _fdir = ""
            self._ulog('行为', "打完怪-原因这只血伤出过后断了, 开始巡游清台%s" % _fdir, key='far|kill')
            _debug_log("[清台] 打死怪→新一轮巡游(到对面半段仍无怪才扩大寻怪范围)")
        except Exception:
            pass

    # === 阶段B搬入: 巡游相位机+跨台触发+掉台归位目标+配套判定/日志 (原文逐字, 基线49d02ec7) ===
    def _roam_far_side_dest(self):
        """★★★[2026-11-17 用户定稿·巡游目标全新机制(旧"对面端点内侧30%台宽/中点分界"整段删除)]:
        ① 当前线 = 绿线XY与小地图光点重叠的那条(_pf_of_dot 口径); 拿不到 → None(不出发)。
        ② 远端 = 光点离得远的那个端点; 台长 = 两端点直线距离(小地图px)。
        ③ 停点 = 从远端往内收【20~25PX 随机】(FAR_STOP_MIN_PX/MAX_PX; 11-24用户定稿「20-25PX是巡游的极限值,
           向左只能到这, 向右也只能到这」——绝对极限距离, 台长百分比口径退场; 沿革: 11-22定20~25 →
           11-23(a52787d3)改25~28 → 11-24收回20~25)一次定死; 出发时锁存,
           中间不重抽(用户:「只要人没有到达,还是用同一个点」)。短台另有可走带限幅(见 stop_d 处)。
        ④ 到达判据 = 人到远端点的距离 ≤ 该随机停距 + 提前刹车量 FAR_STOP_LEAD_PX(11-24(二)用户令:
           停点本身就画在离端点 stop_d 处, 判据取 stop_d − LEAD 等于要人再向端点冲 LEAD px 才算到,
           而巡路到点半径只有 1.5px 不会多送 → 到端结构上永不成立(真机「到达对面极限线」0 条);
           取加号才是"提前刹车": 还差 LEAD px 到停点就先判到先松键, 抵掉跨一帧松键的 3~12px 过冲),
           元素锁存在
           self._clear_dest_meta={'far','stop_d','dest'}, 由 _arrived_far 消费 —— 不另设第二套判据。
           'dest' 同锁一次, 供复用旧 dest 的调用点核对 dest/meta 是否同一次算出(不成对=弃旧重算)。
        ⑤ 移动本体仍由巡路执行器(坐标巡路)完成, 本函数只算目标点, 不发键。"""
        try:
            dot = getattr(self, '_player_map_pos', None)
            if not dot:
                self._far_dest_why = '无光点坐标'
                return None
            cur = self._pf_of_dot((float(dot[0]), float(dot[1])))
            if not isinstance(cur, dict):
                cur = self._get_current_manual_platform()
            if not isinstance(cur, dict):
                self._far_dest_why = ('光点不在任何绿线上(dot=%s)' % (tuple(int(v) for v in dot),))
                return None
            pts = self._platform_points(cur) or []
            if len(pts) < 2:
                self._far_dest_why = '当前台折线点不足2(台%s)' % cur.get('id')
                return None
            xs = [float(p[0]) for p in pts]
            _y_l = self._platform_y_at_x(pts, min(xs))
            _y_r = self._platform_y_at_x(pts, max(xs))
            if _y_l is None or _y_r is None:
                self._far_dest_why = '端点Y取不到(台%s)' % cur.get('id')
                return None
            ex_l = (min(xs), float(_y_l))
            ex_r = (max(xs), float(_y_r))
            span = max(xs) - min(xs)
            if span < 2.0 * ROAM_MIN_SIDE_PX:
                self._far_dest_why = '台太短 span=%.0f(台%s)' % (span, cur.get('id'))
                return None
            mx, my = float(dot[0]), float(dot[1])
            dl = math.hypot(mx - ex_l[0], my - ex_l[1])
            dr = math.hypot(mx - ex_r[0], my - ex_r[1])
            far, near_x = (ex_l, ex_r[0]) if dl >= dr else (ex_r, ex_l[0])
            stop_d = random.uniform(FAR_STOP_MIN_PX, FAR_STOP_MAX_PX)   # ★[2026-11-24用户定稿] 极限线=离端点20~25PX(绝对px,非台长%);一次定死本段不换(沿革: 11-22定20至25 → 11-23改25至28 → 11-24按用户令收回20至25)
            # ★★[2026-11-24 用户点名「短台要加上，不删除」] 可走带限幅: 台长扣掉两端停距后剩得太少时,
            #   极限线会贴着端点甚至落到台外 → 人永远判不到、一路冲出台端(route_022 实测 台2 span=60,
            #   停距取25可走带只剩10px)。不足 FAR_NOFOLD_MIN_BAND_PX 就把停距收到刚好留出该带, 下限6px。
            #   只在这里算一次, _arrived_far 不再重算(一个结论只在一个地方算)。
            if span - 2.0 * stop_d < FAR_NOFOLD_MIN_BAND_PX:
                _sd0 = stop_d
                stop_d = max(6.0, (span - FAR_NOFOLD_MIN_BAND_PX) / 2.0)
                self._rlog_throttle('far_clamp',
                                    "短台限幅: span=%.0f 停距%.1f→%.1f (可走带不足%.0fpx)"
                                    % (span, _sd0, stop_d, FAR_NOFOLD_MIN_BAND_PX),
                                    3000, log='behavior')
            # 停点 x = 远端往内收 stop_d; y 取线在该 x 的高度
            tx = far[0] + ((near_x - far[0]) * (stop_d / span))
            _ly = self._platform_y_at_x(pts, tx)
            ty = float(_ly) if _ly is not None else float(far[1])
            _node = self._roam_snap_node(pts, tx, ty)
            dest = ((float(_node[0]), float(_node[1])) if _node is not None
                    else (float(tx), ty))
            self._clear_dest_meta = {'far': far, 'stop_d': float(stop_d), 'dest': dest}
            return dest
        except Exception as _fd_e:
            # ★[2026-11-18 诊断] 异常不再静默吞成 None(巡游"不生效"排查的最后一环)
            self._far_dest_why = '异常:%r' % (_fd_e,)
            return None

    def _roam_dest_keeps_pair(self, dest):
        """★[2026-11-24 优化版·dest 与极限线元数据必须成对] 复用旧 dest 的调用点有两处(to_opposite 支 /
        主出发支), 原写法 `dest or _roam_far_side_dest()` 是短路的: dest 还留着上一段时 meta 不刷新,
        而 meta 里躺的可能是【更早一段】的 far/stop_d → _arrived_far 拿错端点、极限线永不判到,
        只能靠 3~4s 时限兜底停 = 真机"到最远点还在向前冲"的第二条根因(第一条是进圈判到+跨帧过冲)。
        本函数只回答一句: 手上这个 dest 是不是当前 meta 算出来的那一个; 不是就返回 None 逼调用点重算
        (重算会同时刷新 dest 与 meta, 天然成对)。不另起第二套存储, 不在别处重复这个比对。"""
        if dest is None:
            return None
        try:
            _md = (getattr(self, '_clear_dest_meta', None) or {}).get('dest')
            if _md is not None and abs(float(_md[0]) - float(dest[0])) <= 0.5 \
                    and abs(float(_md[1]) - float(dest[1])) <= 0.5:
                return dest
        except Exception:
            pass
        self._rlog_throttle('dest_unpair',
                            "巡游旧停点与极限线元数据不成对 → 弃旧重算(dest=%s)"
                            % (tuple(int(v) for v in dest) if dest is not None else None,),
                            3000, log='exception')
        return None

    def _roam_on_target_layer(self):
        """★[2026-11-24 优化版] 下跳是否已落到【出发时锁存的那个下层台】——"到了下层"的唯一正面信号。
        判据用现成唯一归台口径 _pf_of_dot 比台号, 不另造第二套层高尺。
        为什么不复用 _arrived_at(下层中心点): 人一旦到下层, _clear_lower_platform_point 就以【新台】为
        当前台重新找更低一层, 返回的坐标已不是本次下跳的目标 → 该判据永假 → cross_down 出不来、
        放大收不回(11-22 之后真机没暴露, 是因为那条路径大多被"怪进常规框"提前缩了)。
        没锁存到台号(旧状态遗留/归台失败)→ False, 交回调用点的 _arrived_at 原判据, 不硬猜。"""
        _tid = getattr(self, '_clear_down_tid', None)
        if _tid is None:
            return False
        _dot = getattr(self, '_player_map_pos', None)
        if not _dot:
            return False
        try:
            _pf = self._pf_of_dot((float(_dot[0]), float(_dot[1])))
            return bool(isinstance(_pf, dict) and int(_pf.get('id', -1)) == int(_tid))
        except Exception:
            return False

    def _pf_vertical_relation(self, pf_a, pf_b):
        """★[2026-11-12 用户定稿] 两台关系只看【小地图Y】: 折线点两两最小差 >10px = 上下, ≤10px = 左右(并排同层)。
        另加一条保守门: X区间完全不重叠 → 一律按左右(防斜台被误判上下、白跳一层)。"""
        try:
            _pa = [float(p[1]) for p in self._platform_points(pf_a)]
            _pb = [float(p[1]) for p in self._platform_points(pf_b)]
            if not _pa or not _pb:
                return '左右'
            _xa = self._platform_x_range(pf_a)
            _xb = self._platform_x_range(pf_b)
            if _xa[1] < _xb[0] or _xb[1] < _xa[0]:
                return '左右'
            _d = min(abs(ya - yb) for ya in _pa for yb in _pb)
            return '上下' if _d > 10.0 else '左右'
        except Exception:
            return '左右'

    def _clear_lower_platform_point(self):
        """★[2026-11-12 用户定稿·切下层] 勾选台里找【紧邻下一层】的台, 返回其折线中点(地图坐标); 已最底/无更低台→None。
        口径: 只认与当前台为【上下】关系且 y_avg 更大(更低)的台; 取最低那层的 y_avg, 同层(±10)里取X离人最近的台。"""
        try:
            dot = getattr(self, '_player_map_pos', None)
            cur = self._get_current_manual_platform()
            if not dot or not isinstance(cur, dict):
                # ★★[2026-11-13 用户第5条] 换层是硬判定, 算不出必须留原因(原来静默 None)
                self._rlog_throttle('clear_lower_nocur',
                                    "换层不成立: 未识别当前台或没有光点坐标",
                                    3000, log='exception')
                return None
            _cur_y = self._platform_y_avg(cur)
            _cur_id = cur.get('id')
            # ★[2026-11-13 断点B] _active_platforms() 返回的是 1基编号 int 列表, 不是平台 dict;
            #   原来直接迭代+isinstance(dict) 过滤 → 恒空、切层目标永远 None。按编号筛 self.platforms 拿 dict。
            _sel_ids = set(int(x) for x in (self._active_platforms() or []))
            _sel_pfs = [_p for _p in (self.platforms or [])
                        if isinstance(_p, dict) and (int(_p.get('id', 0)) + 1) in _sel_ids]
            _lower = []
            for _pf in _sel_pfs:
                if _pf.get('id') == _cur_id:
                    continue
                if self._pf_vertical_relation(cur, _pf) != '上下':
                    continue
                _y = self._platform_y_avg(_pf)
                if _y > _cur_y + 10.0:            # 更低的层(★★2026-11-17 用户定稿: 层差阈值 12→10px)
                    _lower.append((_y, _pf))
            if not _lower:
                # ★★[2026-11-15 用户定稿「没选择的台子肯定不跳」·2026-11-17 阈值改 10]
                #   下跳【只认】当前勾选台正下方、y_avg 差 ≥10(屏上看不见)那一层;
                #   够不着 / 没勾 / 差<10(屏上看得到, 无怪本就该原地等) → 一律 return None。
                #   返回 None 后由上层 wait_expand 保持放大原地等(上下层有怪会被『有怪』分支正常去打,
                #   不会空跑; 见 wait_expand 分支)。删除依据第八节第5条, 不留半套。
                self._rlog_throttle('clear_lower_none',
                                    "不跨台: 当前台下方无 y_avg差≥10 的勾选台(看得见或没勾)→本层清完原地放大等",
                                    3000, log='behavior')
                return None
            _y0 = min(t[0] for t in _lower)       # 紧邻下一层(最低的y_avg)
            _band = [t[1] for t in _lower if t[0] <= _y0 + 10.0]
            mx = float(dot[0])

            def _dist(pf):
                pts = self._platform_points(pf)
                return min(abs(float(p[0]) - mx) for p in pts)

            # ★[2026-11-16 同选台口径] 下层候选按"离人近→远"排队过巡路引擎可达预检:
            #   不可达(没梯没跳连通的下层)不再喂成目标——原来喂出去=算不出路→_roam_no_path 停机;
            #   全部不可达→None, wait_expand 原地放大等(与"够不着就不跨"同一口径)。'unknown'(人离线)放行。
            _band = sorted(_band, key=_dist)
            for _best in _band:
                _ctr = self._fall_pf_center(_best)   # 用户2026-11-13: 下层台中心左右
                _tgt = None
                if _ctr is not None:
                    # ★[2026-11-14 点阵] 中心只用来定"去哪一侧", 落点取下层台真实录点(图节点)
                    _n1 = self._roam_snap_node(self._platform_points(_best), _ctr[0], _ctr[1])
                    _tgt = (float(_n1[0]), float(_n1[1])) if _n1 is not None \
                        else (float(_ctr[0]), float(_ctr[1]))
                else:
                    _pts0 = self._platform_points(_best)
                    if not _pts0:
                        continue
                    _tgt = (float(_pts0[len(_pts0) // 2][0]), float(_pts0[len(_pts0) // 2][1]))
                if self._roam_reach_check(dot, _tgt) == 'no':
                    self._rlog_throttle('lower_unreach_skip', "切下层: 台%d(y=%.0f)不可达已跳过(不喂目标不停机)" % (
                        int(_best.get('id', 0)) + 1, self._platform_y_avg(_best)), 3000, log='behavior')
                    continue
                return _tgt
            return None
        except Exception:
            return None

    def _pick_cross_target_platform(self):
        """★★★[2026-11-17 用户定稿·巡游放大后的选层口径(旧"任意有怪别台"评分删除)]:
        当前层没怪且已放大 → 只在【勾选台里与当前台为上下关系、|Δy_avg|≥10px】的台里找怪:
          只有一层有怪 → 去那层; 上下两层都有怪 → 去【怪多】的层;
          怪数打平 → 去【别人家玩家少】的层(★2026-11-24 用户令接回这一档:「找怪多人少的台子」);
          再打平 → 取离人近。
          |Δy|<10 = 并排同层不算跨层(用户:「上层离人物的层Y差小于10PX时原地等」)。
        没有任何上下层有怪 → None(交回: 下方勾选台Δy>10 才下跳, 否则原地等)。
        怪→台: 整张 self._monsters 屏幕框 _screen_to_map→_pf_of_dot 归台, 不依赖 B 单一锁。
        别人→台: 现成 self._other_player_layer_count(dt_main 每500ms扫小地图别的发光点归台), 同 _pf_of_dot
        口径与同一套台号, 不另造第二套人数字。"""
        try:
            dot = getattr(self, '_player_map_pos', None)
            # ★★[2026-11-26 刀16-G 四出口留痕·零行为变化] 本函数四个 return None 出口, 原先只有
            #   补源异常那条带日志, 其余全哑 → 真机"跨不了层"查不到是哪一步毙的(20:04 那轮
            #   [选台]零命中 + 跨台出发零命中, 无法区分 出口1 还是 出口3)。现四出口各一条归类留痕,
            #   一律走 _ulog(统一出口, hub 按 key 限频 5s) —— 本函数在 wait_expand 每帧被调,
            #   裸打必刷屏(16-F 同教训)。只读不判, 不改返回值, 不改任何阈值。
            if not dot:
                self._ulog('异常', "[选台] 出口1=人物光点拿不到(_player_map_pos 空) → 不跨层"
                                   "(归因: 人物定位/基点侧, 非选台判据)",
                           key='act|pk|nodot')
                return None
            _sel_ids = set(int(x) for x in (self._active_platforms() or []))
            _sel_pfs = [p for p in (self.platforms or [])
                        if isinstance(p, dict) and (int(p.get('id', 0)) + 1) in _sel_ids]
            if not _sel_pfs:
                self._ulog('异常', "[选台] 出口2=勾选台取不到台线(勾选%s 台线%d条 本台点%s) → 不跨层"
                           "(归因: 勾选台号与录制台线对不上, 属录线/勾选数据, 非选台判据)"
                           % (sorted(_sel_ids), len(self.platforms or []), str(dot)),
                           key='act|pk|noselpf')
                return None
            _cur = self._pf_of_dot((float(dot[0]), float(dot[1])))
            _cur_id = _cur.get('id') if isinstance(_cur, dict) else None
            _cur_y = self._platform_y_avg(_cur) if isinstance(_cur, dict) else None
            _mon_cnt = {}
            # ★★★[2026-11-27 用户定稿·接入跨层坐标] 坐标源优先取【当贞决策包的 cross 桶】:
            #   combat_logic :394/:532 早已把整桶随 state=cross 一起交付(_mk 第5个位置参数
            #   =cross_candidates, 值=build_buckets:318 返回的 cross), combat_core:877 原样透传进包
            #   —— 本函数原先只读包的 target(那一只), 从没读整桶, 等于货送到了没接。
            #   为何必须以桶为准: 桶里的框是【绿线判过"别的台子"的当贞最新框】(真机本轮
            #   [绿线门] 判=别的台子 21 条 / 状态=cross 11 拍), 而 self._monsters 是主线复制段,
            #   实测整窗常空(本轮 152 拍: 怪=0 有 61 拍), 所以真机 3 次选台全"出口3=候选空"
            #   → 跨台出发 0 条 = 用户报的"没有路径出来"。
            #   格式在此归一(桶=(x_gap,cx,cy) / _monsters=rect(x1,y1,x2,y2)), 下面归台(_screen_to_map
            #   →_pf_of_dot)、排除本台、限勾选台、计数【仍是一套, 不另造第二套口径】。
            #   cy 口径已核: 桶的 cx/cy 来自 metric(dt_main:42684 存的是 _bcx,_bcy=【框中心】, 真机
            #   实证 绿线门"怪屏(392,201)" 同只怪脚底=235, 201 即中心) → 与本扫描原 (y1+y2)/2 同口径,
            #   无需换算; 仅 combat_logic:215 在 metric 缺失时兜底成 y2(脚底), 偏差半框≈33屏px≈2图px,
            #   仍在 5px 吸附门内、且台间 Y 差 15.5~19 图px, 不会翻转归台结论。
            #   只在台子模式优先用桶; 桶空或自由模式 → 回退原 _monsters 全表扫描, 旧口径一字不动。
            _xcross = (getattr(self, '_combat_decision_packet', None) or {}).get('cross_candidates') or []
            if _xcross and self._platform_play():
                _mons = [(float(_t[1]), float(_t[2])) for _t in _xcross if len(_t) >= 3]
            else:
                _mons = [((int(_mb[0]) + int(_mb[2])) / 2.0,
                          (int(_mb[1]) + int(_mb[3])) / 2.0) for _mb in (self._monsters or [])]
            for _cx, _cy in _mons:
                try:
                    _mp = self._screen_to_map(_cx, _cy, kx=getattr(self, '_purple_k', None))
                except Exception:
                    continue
                if _mp is None:
                    continue
                _pf = self._pf_of_dot((float(_mp[0]), float(_mp[1])))
                if not isinstance(_pf, dict):
                    continue
                _pid = _pf.get('id')
                if _pid is None or _pid == _cur_id:
                    continue
                if (int(_pid) + 1) not in _sel_ids:
                    continue
                _mon_cnt[_pid] = _mon_cnt.get(_pid, 0) + 1
            _cands = [(pid, n) for pid, n in _mon_cnt.items() if n >= 1]
            if not _cands:
                # ★[2026-11-17 向上跨层发呆修复] 怪表(self._monsters)整窗常为空(巡游诊断 怪表=0,
                #   同秒[出手门诊断]怪表=2/3 = 主线复制段空窗), 本选择器只扫这张表 →
                #   勾选别台明明有怪也选不出。补数据源: B 决策包 state=cross 的目标(已被 B 判定
                #   同线打不到=要跨层去打)按同一口径归台入候选, 不绕过可达预检、不改主线定目标分工。
                _pkt0 = getattr(self, '_combat_decision_packet', None) or {}
                if str(_pkt0.get('state') or '') == 'cross':
                    _t0 = _pkt0.get('target')
                    if _t0:
                        # ★★[2026-11-22 用户拍板修·同§十二跨台腿一类病] 原文把 _t0=B锁【屏幕坐标】
                        #   不经换算直接当地图点丢给 _pf_of_dot 归台 → 归错台/归不到, 这条兜底常年空转
                        #   (不下发录点故不停机, 只废命中率)。现并上方正规循环(968~977)同一口径:
                        #   先 _screen_to_map 再 _pf_of_dot; 换算不出=不硬造候选, 异常留痕不吞。
                        _mp0 = None
                        try:
                            _mp0 = self._screen_to_map(float(_t0[0]), float(_t0[1]),
                                                       kx=getattr(self, '_purple_k', None))
                        except Exception as _e:
                            _debug_log("[选台] B跨层目标屏幕坐标换算异常: %s" % _e)
                        _pf0 = None
                        if _mp0 is not None:
                            try:
                                _pf0 = self._pf_of_dot((float(_mp0[0]), float(_mp0[1])))
                            except Exception as _e:
                                _debug_log("[选台] B跨层目标归台异常: %s" % _e)
                        if isinstance(_pf0, dict):
                            _pid0 = _pf0.get('id')
                            if (_pid0 is not None and _pid0 != _cur_id
                                    and (int(_pid0) + 1) in _sel_ids):
                                _cands = [(_pid0, 1)]
                                _debug_log("[选台] 怪表空→用B跨层目标屏幕(%d,%d)→地图(%d,%d)归台%d补候选"
                                           % (int(float(_t0[0])), int(float(_t0[1])),
                                              int(_mp0[0]), int(_mp0[1]),
                                              int(_pid0) + 1))
            if not _cands:
                # 候选空=【坐标源没数】(这拍B包没交cross桶 且 怪表正空窗) 或 【有数但归台没落到别的勾过的台】
                #   → 归因只看"坐标源几只"一个新读数, 不再用 state 猜(桶已优先于 state 成为坐标源)
                _pk3 = _pkt0.get('target')
                self._ulog('异常', "[选台] 出口3=候选空(坐标源%d只[桶%d/怪表%d], B包state=%s 目标=%s, 本台%s, 勾选%s) → 不跨层"
                           "(归因: 坐标源0只→这拍B侧没交cross桶且怪表正空窗, 属供数侧; 坐标源有数而候选空"
                           "→屏幕→地图换算或归台没落到【别的勾过的】台, 属换算/勾选侧)"
                           % (len(_mons), len(_xcross), len(self._monsters or []), str(_pkt0.get('state') or 'None'),
                              str(_pk3), str(_cur_id), sorted(_sel_ids)),
                           key='act|pk|nocand')
                return None
            _pid_by_id = {p.get('id'): p for p in _sel_pfs}
            # ★★[2026-11-17 用户定稿] 只认【上下层】: 上下关系 且 |Δy_avg| ≥ 10px 才是"另一层"。
            _lay = []
            # ★★[2026-11-24 用户定稿「加，加好要有效，不要加个空壳」] 别人家玩家数接进选台。
            #   数据源实测是活的: dt_main:30022 _update_other_players 由主循环每500ms驱动(41009),
            #   归台用同一个 _pf_of_dot、台号同为 _pf['id'](0基) → 与本函数 _pid 直接对得上, 不错位。
            #   此前全工程只有聊天页读它(ui_pages/chat.py:635), 引擎零消费 —— 本笔是第一个消费点。
            #   取不到数(这一拍没扫到别人光点) → 各台按 0 人参与排序 = 退化成旧口径(怪多→近), 不误跳台;
            #   "真没人"还是"没扫到"由 [选台] 日志的 别人N + 空表提示一眼分辨, 不许哑巴式生效。
            _opc = getattr(self, '_other_player_layer_count', None) or {}
            for _pid, _n in _cands:
                _pfd = _pid_by_id.get(_pid)
                if _pfd is None or _cur_y is None:
                    continue
                if self._pf_vertical_relation(_cur, _pfd) != '上下':
                    continue
                _dy_lay = abs(self._platform_y_avg(_pfd) - _cur_y)
                if _dy_lay < 10.0:
                    continue
                _ctr = self._fall_pf_center(_pfd)
                _near = (abs(float(_ctr[0]) - float(dot[0])) + abs(float(_ctr[1]) - float(dot[1]))
                         if _ctr is not None else 1e9)
                _lay.append((_pid, _n, _near, int(_opc.get(_pid, 0) or 0)))
            if not _lay:
                # 有候选台但全被毙: 只有两种死法(1344 不是『上下』关系 / 1347 |Δy|<10) → 打出各候选Y自证
                self._ulog('异常', "[选台] 出口4=候选台无一满足『上下关系且|Δy|≥10』(候选%s 本台id%s Y均%s"
                           " 各候选Y均%s) → 不跨层(归因: 台线Y分层关系/录线, 非选台漏判)"
                           % (sorted(k for k, _v in _cands), _cur_id,
                              (('%.1f' % _cur_y) if _cur_y is not None else 'None'),
                              dict((k, ('%.1f' % self._platform_y_avg(_pid_by_id[k]))
                                    if _pid_by_id.get(k) is not None else 'None') for k, _v in _cands)),
                           key='act|pk|nolayer')
                return None
            # ★排序口径(2026-11-24 用户定稿): 怪多 → 别人家玩家少 → 离人近 → 台号小
            #   (11-17 版只有 怪多→近; 用户要「怪多人少」→ 把"玩家少"这档按计数接回, 非百分比)
            _lay.sort(key=lambda t: (-t[1], t[3], t[2], t[0]))
            _order = [t[0] for t in _lay]
            # ★★[2026-11-16 用户「我选的台子是1和2, 坐标巡路把目标定在3, 开始运行就自动关闭」收口]
            #   B类根因(实锤见 _docs/坐标巡路目标点定错根因与方案 + 记录021): 台号=录制顺序编号, 重录后
            #   台号↔物理层漂移, 且当时最上层没有任何梯/跳连通 → 不可达台被喂出去 → 算不出路 → 停机。
            #   从此: ①按原评分排序后逐台用【巡路同一引擎】预检可达, 不可达点名跳过看下一台;
            #         ②判定带"勾选台=[台N(y=..)]"透出, 屏幕台层一眼可核对。全部不可达→None(不喂=不停机)。
            _sel_txt = ','.join("台%d(y=%.0f)" % (int(_p.get('id', 0)) + 1,
                                                  (self._fall_pf_center(_p) or (0.0, -1.0))[1])
                                for _p in _sel_pfs[:6])
            _tnow = time.time() * 1000.0
            for _best_id in _order:
                _pfd = _pid_by_id.get(_best_id)
                if _pfd is None:
                    continue
                _ctr = self._fall_pf_center(_pfd)
                if _ctr is None:
                    continue
                _n0 = self._roam_snap_node(self._platform_points(_pfd), _ctr[0], _ctr[1])
                _t = _n0 if _n0 is not None else _ctr
                _rc = self._roam_reach_check(dot, _t)
                if _rc == 'no':
                    _tnow = time.time() * 1000.0
                    _lt = getattr(self, '_cross_unreach_log_t', None)
                    if not isinstance(_lt, dict):
                        _lt = {}
                        self._cross_unreach_log_t = _lt
                    if _tnow - float(_lt.get(_best_id, 0) or 0) >= 3000.0:
                        _lt[_best_id] = _tnow
                        _debug_log("[选台] 勾选台=[%s] 台%d(y=%.0f)从人不可达(引擎无连通路径)→跳过看下一台 "
                                   "(重录绿线/梯子后请核对屏幕台层与台号)" % (_sel_txt, int(_best_id) + 1, _ctr[1]))
                    continue
                if (_tnow - float(getattr(self, '_cross_pick_log_t', 0) or 0) >= 3000.0
                        or getattr(self, '_cross_pick_last', None) != (int(_t[0]), int(_t[1]))):
                    self._cross_pick_log_t = _tnow
                    self._cross_pick_last = (int(_t[0]), int(_t[1]))
                    _stat = next(((a[1], a[3]) for a in _lay if a[0] == _best_id), (0, 0))
                    _debug_log("[选台] 勾选台=[%s] → 跨到台%d(y=%.0f) 怪%d 别人%d 目标=(%.0f,%.0f) 预检=%s%s" % (
                        _sel_txt, int(_best_id) + 1, _ctr[1], _stat[0], _stat[1],
                        float(_t[0]), float(_t[1]),
                        "引擎未建图,放行" if _rc == 'unknown' else "可达",
                        '' if _opc else ' (玩家计数空表:本拍没扫到别人光点,按0人排)'))
                return (float(_t[0]), float(_t[1]), _best_id)
            # ★★[2026-11-26 刀16-G 补漏口5] 走到这里=上面候选台【每台都】被可达预检判 'no' 而 continue,
            #   一台不剩。上面每台各有一条 [选台]「台N从人不可达」, 但没有"合计"这一条 → 光看日志数不清
            #   是"只毙一台"还是"全毙", 而全毙才是"跨不了层"的正主(19:05/20:06 三轮 怪数>0 却零跨层)。
            self._ulog('异常', "[选台] 出口5=上下层候选台全被可达预检判不可达(候选%s 勾选[%s]) → 不跨层"
                       "(归因: 巡路建图/录线连通性, 非选台漏判)"
                       % (sorted(a[0] for a in _lay), _sel_txt),
                       key='act|pk|allunreach')
            return None
        except Exception as _pk_e:
            # ★★[2026-11-26 刀16-G 补漏口6·修既存禁区] 原样是 `except Exception: return None` ——
            #   归台/台线均值/落脚点/可达检查任何一处抛异常, 都被静默吞成"不跨层", 日志零条
            #   (AGENTS.md 根因规矩5: 异常不许静默吞, 否则等于把崩溃改成功能悄悄不干活)。
            #   现落异常原句+栈尾(traceback 本文件第11行已import, 不新增依赖); 返回值仍 None, 不改行为。
            self._ulog('异常', "[选台] 出口6=选台器内部异常→按不跨层处理(归因: 本函数或台线数据) "
                               "%s: %s | 栈尾:%s" % (type(_pk_e).__name__, _pk_e,
                               ' '.join(traceback.format_exc(limit=2).split())),
                       key='act|pk|exc')
            return None

    def _return_platform_point(self):
        """★[2026-11-12 用户「旧归路换成新巡路」] 掉台回台目标: 该回的那一台, 返回其折线中点(小地图)。
        替代旧掉台归位线程的选台逻辑; 无勾选台/无光点→None(不出发)。
        ★★[2026-11-14 用户口径「目标点是最近的选择的台子的中心位置, Y最近, 然后X最近的台子」]
          旧实现是 min(|px-mx| + |py-my|) = 两轴【合并】曼哈顿 —— 人掉到台子上下方时(Y差大、X几乎不变),
          合并距离会让"另一台上 X 更近的点"胜出, 选到的不是【该回的那一层】。
          现按用户口径改成【两级排序】: 先 Y(该台绿线在光点X处的插值Y与光点Y之差 = 层差),
          Y 同层内再比 X(该台录点与光点的最小水平差), 完全相同再按台号定序(结果可复现)。
          Y 用的就是 _polyline_y_at 这一个口径(14887: X 超出折线范围时取最近端点Y, 不会返 None),
          不新开第三套"层高"算法。"""
        try:
            dot = getattr(self, '_player_map_pos', None)
            if not dot:
                return None
            # ★[2026-11-13 断点B同口径] _active_platforms() 是 1基编号 int 列表, 按编号筛 self.platforms 拿 dict。
            _ids = set(int(x) for x in (self._active_platforms() or []))
            _pfs = [p for p in (self.platforms or [])
                    if isinstance(p, dict) and (int(p.get('id', 0)) + 1) in _ids]
            if not _pfs:
                return None
            mx, my = float(dot[0]), float(dot[1])

            def _key(pf):
                _pts = self._platform_points(pf)
                if not _pts:
                    return (1e9, 1e9, 1e9)
                _ly = self._polyline_y_at(_pts, mx)
                _dy = abs(float(_ly) - my) if _ly is not None else 1e9
                _dx = min(abs(float(p[0]) - mx) for p in _pts)
                return (_dy, _dx, int(pf.get('id', 0)))

            # ★[2026-11-16 同选台口径·"目标不可达→停机"死路关闭] 按"Y层差→X近→台号"排序后逐台用
            #   巡路引擎预检: 不可达的勾选台不再喂成归位目标(原来喂出去→算不出路→_roam_no_path 停机);
            #   人离线(掉台常态)时预检='unknown' 判不了 → 放行首个选择, 归位不被预言机卡死。
            for _cand in sorted(_pfs, key=_key):
                _pt = self._platform_point_center(_cand)
                if _pt is None:
                    continue
                if self._roam_reach_check(dot, _pt) == 'no':
                    self._rlog_throttle('fall_unreach_skip', "掉台归位: 台%d(y=%.0f)不可达已跳过" % (
                        int(_cand.get('id', 0)) + 1, _pt[1]), 3000, log='behavior')
                    continue
                return _pt
            _debug_log("[掉台归位] 全部勾选台从(%.0f,%.0f)都不可达 → 不介入(等数据/怪), 不再喂目标停机" % (
                float(dot[0]), float(dot[1])))
            return None
        except Exception as _e:
            # ★[2026-11-14 第八节第5条] 原来这里 `except Exception: return None` 把"内部炸了"和
            #   "确实没勾台"压成同一个 None → 调用方只能报"算不出站位点", 分不清是哪种(今晚就是这么瞎的)。
            #   返回值不变(仍 None, 不改任何行为), 只把异常原文+栈尾带调用方打出来, 限频 1s 不刷屏。
            #   日志通道用现成且已验证的 'behavior'(_rlog 22715 只认 combat/behavior, 别开新渠道被丢掉)。
            traceback.print_exc()
            _debug_log("[掉台归位] _return_platform_point 异常→None(调用方=_roam_feed_goal②掉台分支): %r"
                       % (_e,))
            self._rlog_throttle('fall_target_exc', "掉台站位点计算异常: %r" % (_e,), 1000, log='behavior')
            return None

    def _roam_phase_log(self, ph, note=""):
        """★[2026-11-12 用户「把巡游的日志加上去」] 清台巡游的【阶段】变化时写一条:
        无 → 去对面 → 放大等刷新 → 切下层 → 复位。只在变化时写, 不逐帧刷屏。
        只读现成阶段变量, 不新算判定、不影响巡路与发键。"""
        try:
            if str(ph or "") != str(getattr(self, "_clear_phase_logged", None) or ""):
                _prev_ph = str(getattr(self, "_clear_phase_logged", None) or "")
                _cur_ph = str(ph or "")
                self._clear_phase_logged = _cur_ph
                self._rlog("[巡游] 阶段=%s %s" % (ph or "无(待出发)", note), log='behavior')
                # ★[2026-11-13 用户「你自己看下日志」] 同一句也进 debug.log: 行为面板与文件双写,
                #   否则我只能在面板里看, debug.log 里读不到阶段 → 没法定位卡在哪一步。
                _debug_log("[巡游] 阶段=%s %s" % (ph or "无(待出发)", note))
                # ★★[2026-11-13 用户「只弄当前的, 主要状态最多二个」] 成对的主要状态:
                #   进入=「巡游开始中」→ 期间状态栏不写别的 → 退出=「巡游结束」。
                if _cur_ph and not _prev_ph:
                    self._state_log("巡游开始中", major="巡游", enter=True)
                elif not _cur_ph and _prev_ph:
                    self._state_log("巡游结束", major="巡游", enter=False)
        except Exception:
            pass

    def _far_expand_log(self, want, why):
        """★[2026-11-12 用户「变大的寻怪范围的也加上去」] 寻怪范围【放大/收回】只在
        值变化时写一条(附原因), 与 [寻怪范围] 那行的范围值变化日志配合使用。"""
        try:
            _w = bool(want)
            _old = getattr(self, "_far_expand_logged", None)
            if _old is None:
                self._far_expand_logged = _w
                _debug_log("[寻怪范围] 初始=%s 原因=%s" % ("放大(第二套)" if _w else "常规(第一套)", why))
            elif _w != bool(_old):
                self._far_expand_logged = _w
                _debug_log("[寻怪范围] %s 原因=%s"
                           % ("放大(第二套)" if _w else "收回常规(第一套)", why))
                # ★★[2026-11-13 用户「寻怪放大中 / 寻怪恢复」] 成对的主要状态,
                #   放大期间状态栏不打印别的, 恢复时才放行其它状态。
                self._state_log("寻怪放大中" if _w else "寻怪恢复",
                                major="寻怪放大", enter=bool(_w))
        except Exception:
            pass

    def _roam_monster_same_line(self, cx, cy):
        """【怪与人是否同一条编号绿线——唯一口径】只回 True/False, 绝不回 None。
        ★[2026-11-15 根治"不跨台 + 原地"] 原来三处各自调 _monster_same_greenline, 而它对
          "判不到"返回 None, 各处处理又不一样: ②放行写的是 `_rs0 is not False`(None 当同线→交权返回,
          不出路径), 跨台腿写的是 `_rsame is False`(None 就不开跨台) —— 两处各"保守"一次,
          合起来就是"判不到线的怪: 既不直接打, 也不跨台, 也不巡游", 正是真机 01:42 那段
          goal=None、后面所有 TRACE 步骤全不出现、人原地发呆的成因。
        规则(一条, 不猜同线也不猜不同线):
          True  = 同一条绿线 → 巡路不出路径, 交打怪侧直接打;
          False = 不同线   → 允许跨台/坐标腿去弄;
          None  = 判不到   → 不猜, 交给可达性这个现成事实源: 够得着(先打得动)当同线,
                            够不着当不同线(放开跨台)。宁可多跨一次台, 也不要原地不动。"""
        try:
            _r = self._monster_same_greenline(cx, cy)
        except Exception as _e:
            _debug_log("[同线判定] 异常→按可达性兜底: %r" % (_e,))
            _r = None
        if _r is not None:
            return bool(_r)
        try:
            _reach = bool(self._roam_enemy_reachable())
        except Exception:
            _reach = False
        _debug_log("[同线判定] 判不到(None)→按可达性=%s 定腿(够得着=直接打, 够不着=可跨台)" % _reach)
        return _reach

    def _combat_reset_roam(self, why, force=False, keep_expand=False):
        """【战斗打断时的巡游复位唯一出口】只清"打怪相关"的, 跨层进度必须保住。
        ★[2026-11-15 BugDiagnoser gate 契约] 原来三处复位(②见怪进攻击范围 / ③池里有怪 /
          击杀回调 _far_note_kill)都直接 `_clear_phase=''` + 清 `_clear_cut_done`,
          于是阶段已经走到 wait_expand(已放大等刷新)或 cross_down(正在算/走下层)时,
          一有怪/一打死就把进度抹回起点 —— "到对面→攒2秒→切下层"每次从头再来,
          真实日志差分: cross_down=0、wait_expand 进入1/成功0、目的地翻转6次 = "不跨台"。
          工具给的修复方向: 只在阶段【不在】 wait_expand/cross_down 时才清。
        不在这里重复判"该不该让位"(那是调用方各自的守卫), 本函数只管"清哪些、留哪些"。
        ★[2026-11-24 用户「确定是这个问题就收了」·手抄复位收编] force=False(默认)=上面的保护照旧,
          老调用方行为一字不变; force=True=【连跨层进度一起作废】, 只给"接管方"用(掉台归位:
          人要被坐标巡路拉回台上, 本轮巡游连同下跳计划必须整条掐掉, 保住反而是错的)。
          加这个形参而不是在调用点再手抄一遍九项 —— 字段清单只许有一份(手抄已漏过一项: 归位那份
          没清 _roam_walk_deadline, 见本笔说明)。"""
        _ph = getattr(self, '_clear_phase', '')
        # ★[2026-11-24 用户重申口径「人物要进入到正常寻怪大小内才收; 下跳的要下跳到绿线上重合才收」]
        #   keep_expand=True=【只作废巡游进度, 不动放大】: 跨台/跨层出发必须保持放大(11-22定稿
        #   「没有找到怪前一直放大」+ 缩回唯一时点=进常规范围/落到目标层), 出口一关放大, 跨层途中的怪
        #   就掉出常规框→怪出表锁断。默认 False 照旧: 打怪打断就收回常规。
        if not keep_expand:
            self._far_persist_expand = False      # 放大保持: 打怪打断就收回常规, 这条照旧
        self._clear_idle_t = 0                    # 无怪诊断戳清零(刀8后无怪即出发, 不再攒等待窗)
        if _ph == 'cross_down' and not force:
            # 跨层动作进行中(下跳/爬梯没落地): 保住进度, 不动 phase / expand_t / cut_done
            _debug_log("[巡游复位] %s: 阶段=cross_down 保住跨层进度(不清 phase/cut_done)" % why)
            return False
        # ★★[2026-11-24 用户定稿「如果放大后有怪 就停下来打怪，打完怪后，重新算方向，并移动到另一端的
        #   20-25PX处」] wait_expand 从保护名单里【拿出来】: 打完怪必须能重开一轮——人正站在端点,
        #   重算"离得远的端点"天然翻到对头, 不需要另造翻边规则。
        #   11-15 把它一起保住是为了治"到对面→攒2秒→切下层每次从头再来"; 而今下跳进度只活在 cross_down
        #   这一支里, 保住 cross_down 已足够, 再保 wait_expand 的代价就是"打完怪站死在端点不换位"。
        self._clear_phase = ''
        self._clear_expand_t = 0
        self._clear_cut_done = False
        # ★[2026-11-19用户·修方向bug] 新一轮巡游必须清掉旧停点锁存,否则到左后仍用旧(远端=左)目标→继续向左。
        #   清掉后出发时按当前站位重算"离得远的端点"→自然反向。
        self._clear_dest = None
        self._clear_dest_meta = None
        self._clear_down_tid = None      # ★[2026-11-24] 下跳层号与 dest 同生命周期, 一起清(防陈旧误判到层)
        self._roam_walk_deadline = 0
        self._roam_patrol_deadline = 0   # ★[2026-11-26] 出发等待窗(0.5~1s)与行走计时(4~6s)同生命周期, 复位一起清
        # ★★[2026-11-24 用户「巡游换了巡怪后, 要一秒后才能换回巡游」·写死] 本函数是"战斗打断巡游"的
        #   唯一出口(掉台归位/怪进常规范围/锁怪进常规范围都走它), 所以"切入巡怪"的时刻只在这里记一次,
        #   不在三个调用点各抄一遍(手抄必分叉)。读它的唯一出口 = _feed_dest(开/续巡游目标的唯一喂入口)。
        #   记在【真复位成功】这条通路上: 上面 cross_down 早退(保住跨层进度)那一支没复位, 不该拦巡游。
        self._mv_roam_block_t = int(time.time() * 1000) + HANDOVER_MIN_MS
        return True
    def _roam_feed_goal(self, now_ms=None):
        """★[2026-11-12 用户拍板·巡路对接唯一出口] 主线每帧把「外部目标」喂给巡路模块:
          ①怪目标只来自 B 决策包(锁怪), 且只在该怪 state=cross(够不着/别台别层)时下发;
          ②有怪但不是 cross(够得着) → 清掉怪目标, 交回打怪(执行器内也按同一判据让位);
          ③无怪 → 家里有池/台子模式清目标; 否则发远侧目的地(无怪巡游)。
        ★目标只能由本方法写(模块约定「目标只由外部给」), 这是主线内唯一出口。"""
        try:
            m = self._roam_mod()
            # ★[2026-11-14 临时插桩·用完删] 0步: 谁在给巡路下发目标 / ①闸门命中了哪一条
            _debug_log("[巡路TRACE] 0-feed入口 | goal=%s play=%s bound_pull=%s inplace=%s "
                       "al=%s pk=%s climb=%s" % (
                           str(m.goal())[1:30], bool(self._platform_play()),
                           getattr(self, '_bound_pull', None) is not None,
                           getattr(self, '_inplace_running', False),
                           getattr(self, '_al_running', False),
                           getattr(self, '_pk_busy', False),
                           getattr(self, '_climb_state', 'none')))
            # ①辅助自己的键权/目标优先: 跨层走台/拉回/掉台归位/原地打怪/自动登录 期间不碰目标
            if (getattr(self, '_bound_pull', None) is not None
                    or getattr(self, '_inplace_running', False)
                    or getattr(self, '_al_running', False)
                    or getattr(self, '_pk_busy', False)      # ★2026-11-12 主动捡物独占: 不喂巡路目标
                    or getattr(self, '_climb_state', 'none') != 'none'):
                return
            g = m.goal()
            # ★★[2026-11-16 用户第4条「变动就清目标」] 坐标类目标(归位/跨台/切层)所属台子被取消勾选/删除
            #   → 立即作废重选, 不再挂着旧台目标硬走到"算不出路→停机"。判据=目标点归属台(_pf_of_dot 同源)还在勾选内;
            #   目标点本来就飘在台外(判不出归属) → 不拦, 交给各喂腿自己的重算。
            if (g is not None and g[0] == 'dest' and len(g) > 2
                    and str(g[2] or '') in ('掉台归位', '主线选平台跨台', '切下层')):
                _gp = None
                try:
                    _gp = self._pf_of_dot((float(g[1][0]), float(g[1][1])))
                except Exception:
                    _gp = None
                if _gp is not None:
                    _gid = int(_gp.get('id', 0)) + 1
                    if _gid not in set(int(x) for x in (self._active_platforms() or [])):
                        m.clear_goal('勾选台变动→目标台失效')
                        self._rlog_throttle('goal_selchg',
                                            "巡路目标(%.0f,%.0f)在台%d, 已不在勾选 → 清目标重选" % (
                                                float(g[1][0]), float(g[1][1]), _gid),
                                            3000, log='behavior')
                        return
            # ②掉台优先(用户2026-11-12「旧归路换成新巡路」): 人不在任何勾选台绿线上 → 巡路去最近台中点;
            #   旧掉台归位线程已物理删除(方案A 2026-11-12), 回台不再自己发键。
            if self._platform_play():
                _dot = getattr(self, '_player_map_pos', None)
                # ★[2026-11-14] 准入读"持续态唯一出口" _fall_off_state, 不再直接问每秒才答一次话的
                #   采样器: 以前非采样帧这里恒 False → 下面 ③巡游 立刻 feed 清台巡游目标把归位目标
                #   顶掉, 下一秒采样又判掉台再顶回来 = 每秒「掉台归位接管→巡游复位」+ 目的地
                #   (111,101)/(73,101) 来回换, 人原地不动(debug.log 22:01:41~45 实测)。
                if _dot is not None and self._fall_off_state(_dot, now_ms):
                    # ★★[2026-11-14 用户「一开始让归位介入时, 就要知道目标在哪里, 才要他介入,
                    #   不是介入了后才发现目标就在原地」·第八节第1条] 顺序改成
                    #   【先算目标 → 验目标有效 → 才介入】: 清巡游阶段/复位状态栏都是"介入"的
                    #   副作用, 目标算不出(None)时一律不碰, 只限频报一条"为什么不介入"。
                    #   原来先清阶段(旧 13760)、后算目标(旧 13784) → 目标为 None 的那些帧照样
                    #   把巡游阶段打回零 = 每秒刷「掉台归位接管→巡游复位」+ 无怪巡游攒不满出发窗。
                    # ★★[2026-11-14 用户「归位为什么是原地, 这本身不合理; 选的台子如果在原地,
                    #   需要归位吗? 这本身就是错的, 还要打补丁吗」]
                    #   原来这里有两步都是【几何最近点】口径, 合起来必然算出"原地":
                    #     ① _nearest_greenline_point(光点) = 逐段投影到最近绿线 → 人挂在哪,
                    #        那点基本就在他脚下(该死码本轮整段删除, 第八节第2条禁止最近点当目的地);
                    #     ② 我 11-14 又叠了一层 _roam_snap_any_node(全局最近录点) → 还是脚下。
                    #   归位的唯一目标 = 该回的那一台上的站位点(_return_platform_point:
                    #   勾选台里离人最近的台 → 该台折线中点, 本身就是真实录点=图节点)。
                    #   走到它必然落回绿线 → _fall_off_confirmed 自然清零 → 归位结束,
                    #   第二段由巡游/有怪目标照常接管。
                    _rp = self._return_platform_point()
                    # ★[2026-11-14 临时插桩·用完删] 掉台分支: 目标算不算得出/离人多远/被哪道闸拦住
                    _debug_log("[巡路TRACE] 0b-掉台目标 | dot=%s rp=%s ret_now=%s cross_now=%s "
                               "dist=%s" % (
                                   str(_dot), str(_rp),
                                   (g is not None and len(g) > 2 and str(g[2] or '') == '掉台归位'),
                                   (g is not None and len(g) > 2
                                    and str(g[2] or '') == '主线选平台跨台'),
                                   (None if _rp is None else "%0.1f/%0.1f" % (
                                       abs(float(_rp[0]) - float(_dot[0])),
                                       abs(float(_rp[1]) - float(_dot[1]))))))
                    # ★[2026-11-14] 这里【不再】做任何二次吸附, 也删掉我上一手误写的
                    #   _platform_points_by_point(全项目没有这个方法, 会被本函数外层 try
                    #   静默吞掉 → 归位整段不执行 = 又一种呆死)。
                    #   不需要吸附的证据: _return_platform_point → _platform_point_center
                    #   返回的就是 points[len(points)//2](dt_main:13661-13662), 本身即录制绿线点
                    #   = 点级图的节点(roam.py:148「① 绿线点…」), 目标天然在图上。
                    # ★★[2026-11-14 用户拍板B方案的必要第二处] 跨台途中不许归位抢目标:
                    #   roam_mod.feed 降级满 BRANCH_HOLD_N=3 帧照样换分支(rm:96-108, 实测第3帧
                    #   branch 就变回 '巡坐标'、goal 变成本台最近绿线点), 光加优先级(4)只多撑2帧。
                    #   口径与下面 _ret_now 完全一致(只看 goal 的来源字符串, 不新建第二套判据)。
                    #   ★[2026-11-16 第2条砍战斗直下后] 来源改认存活的那条腿 '主线选平台跨台'
                    #   (原匹配 '锁别台怪→巡路过去' 的直下发已物理删除, 旧串永不再产生=保护失效)。
                    _cross_now = (g is not None and g[0] == 'dest'
                                  and len(g) > 2 and str(g[2] or '') == '主线选平台跨台'
                                  and getattr(self, '_roam_arrived_goal', None) is None)
                    if _cross_now:
                        return      # 跨台腿还在走: 这一帧不喂归位点, 段号/规划/巡游阶段都不动
                    if _rp is None:
                        # 目标算不出 = 【根本不介入】(第八节第1条): 不清巡游阶段、不喂目标、
                        # 不复位别的支线, 只限频报"为什么不介入"。None 的现实来源(行号已按 190d8263 后核对):
                        #   ①无光点 _player_map_pos(13677-13679); ②认的台为空(13684-13685,
                        #   随机模式 _active_platforms()=[] 而 _platform_play() 读 _selected_platforms
                        #   仍为真 → 进得来却算不出目标); ③方法内异常(13699-13707, 现已带留痕不再静默)。
                        _debug_log("[掉台归位] 不介入: 站位点算不出 光点=%s 认的台=%s 模式=%s"
                                   % (str(_dot), str(self._active_platforms()),
                                      str(getattr(self, 'route_mode', '手动'))))
                        self._rlog_throttle('fall_no_target', "掉台归位不介入: 算不出该回台的站位点",
                                            1000, log='behavior')
                        return
                    # ★★[2026-11-14 判据改回 X±1/Y±2 后, "与当前位置有实际距离"必须真验(第八节第1条)]
                    #   这里原来写的"垂距口径下掉台与到位数学互斥, 所以不用距离闸"在新口径下【作废】,
                    #   反例可复现: 两点录成的台 (0,100)->(100,100), 站位点=points[len//2]=(100,100)就是端点;
                    #     人 x=101.2,y=100 → X 超出台右端 ±1 → 判掉台成立, 而人到站位点 |dx|=1.2、|dy|=0
                    #     → 目标当帧就判"到达" = 原地每秒接管(用户报的"在梯子下面不动")。
                    #   验距离用的仍是【它自己判到位所用的同一口径】, 不新造阈值:
                    #     到位 = |dx|<=ROAM_ARRIVE_MAP_PX 且 |dy|<=ROAM_ARRIVE_MAP_PX
                    #            (roam_mod.py:954 / dt_main.py:396 = 1.5) → 有效 = 不满足这条。
                    # ★★[2026-11-15 归位监管重启(用户「停了二秒就重启归位, 重启要重新算路径线」)]
                    #   令由解卡线程 FallReturnWatch 置(只置令不发键): 假到达(已报到达但人离线)/路上停2秒。
                    #   消费=清目标再重喂: seg/arrived 复位、影子重算路径(clear_goal 顺带松键, 执行器下帧重按)。
                    #   重启时绕过下面"脚下不介入"闸(那闸防的是正常介入抖动; 重启是显式恢复令)。
                    #   有界: 连续3次重启仍贴边离线(目标就在脚下但人不在绿线, 重算也是单点规划走不动)
                    #   → 放弃归位交回主线打怪, 不无限循环; 人再掉台会由2秒防抖重新介入。
                    _restart = bool(getattr(self, '_fall_restart_req', False))
                    if _restart:
                        self._fall_restart_req = False
                        _uf = (abs(float(_rp[0]) - float(_dot[0])) <= float(ROAM_ARRIVE_MAP_PX)
                               and abs(float(_rp[1]) - float(_dot[1])) <= float(ROAM_ARRIVE_MAP_PX))
                        if _uf and int(getattr(self, '_fall_restart_n', 0) or 0) >= 3:
                            self._fall_restart_n = 0
                            m.clear_goal('归位监管:贴边离线重启3次无效,交回主线')
                            self._rlog_throttle('fall_restart_giveup',
                                                "归位重启3次仍贴边离线: 交回主线打怪(人再掉台会重新介入)",
                                                3000, log='exception')
                            return
                        m.clear_goal('归位监管重启:重算路径')
                    if not _restart and abs(float(_rp[0]) - float(_dot[0])) <= float(ROAM_ARRIVE_MAP_PX) \
                            and abs(float(_rp[1]) - float(_dot[1])) <= float(ROAM_ARRIVE_MAP_PX):
                        # 目标就在脚下(走不动一格) → 同样【根本不介入】: 清了巡游阶段也只是每秒复位,
                        # 无怪巡游的出发等待窗永远攒不满。数值进 debug.log 便于真机定坐标。
                        _debug_log("[掉台归位] 不介入: 站位点(%.1f,%.1f)在到位%.1fpx内 光点(%.1f,%.1f)"
                                   % (float(_rp[0]), float(_rp[1]), float(ROAM_ARRIVE_MAP_PX),
                                      float(_dot[0]), float(_dot[1])))
                        self._rlog_throttle('fall_target_underfoot',
                                            "掉台归位不介入: 该台站位点就在脚下(走不动)",
                                            1000, log='behavior')
                        return
                    # ★★[2026-11-12 用户「巡游前把巡路的关了」/「巡路在走,巡游也在走,一起走」]
                    #   这里只负责【掉台归位】这一种目标; 巡游阶段复位只在"刚切入掉台归位"那一次做,
                    #   不能每帧做(每帧清 _clear_phase/_clear_idle_t 会让无怪巡游永远攒不满 3~4s 窗、
                    #   永远进不到 wait_expand → cross_down 永不触发 = 一层没怪也不去别层)。
                    _ret_now = (g is not None and g[0] == 'dest'
                                and len(g) > 2 and str(g[2] or '') == '掉台归位')
                    if not _ret_now:
                        # ★[2026-11-14 拨乱反正·用户「掉台了应当关锁、关主线, 走坐标巡路, 到点再开」]
                        #   这里就是"刚切入接管"那唯一的边沿 → 关锁挂在这(用现成唯一出口
                        #   _b_lock_drop, 它同时清锁与巡路目标, 下一句马上 feed 归位目标, 同帧闭环)。
                        #   不新造 _fall_lockout 之类的标志位: 边沿本来就在这个 if 里。
                        #   ★[2026-11-15] 这里只丢"当前锁"; "关总锁+抬残留攻击键+到点再开"统一挂在
                        #   帧首 _fall_return_active() 那一处(见 53794 起的收口块), 与本边沿互补不重复。
                        self._b_lock_drop('掉台归位接管')
                        # ★★[2026-11-24 用户「确定是这个问题就收了」·手抄复位收编进唯一出口]
                        #   这里原来自己抄了八行清字段(和出口那批一模一样), 而且【漏抄了第九项
                        #   _roam_walk_deadline】—— 手抄必分叉, 这就是现行证据(不是推测)。
                        #   现只调唯一出口, 并传 force=True 保住本处原有语义: 掉台归位=人要被坐标巡路
                        #   拉回台上, 本轮巡游连同下跳计划必须整条掐掉; 若套用出口默认的"cross_down
                        #   保住进度", 反而会把作废的下跳计划留在身上。清哪些/留哪些从此只有一份定义。
                        self._combat_reset_roam('掉台归位接管', force=True)
                        # ★[2026-11-13 用户「巡游开始有, 没巡游结束」] 掉台归位接管也是巡游结束,
                        #   走收口补「巡游结束」(内部按上次已记录阶段去重, 不刷屏)。
                        self._roam_phase_log('', "掉台归位接管→巡游复位")
                    m.feed('巡坐标', _rp, '掉台归位')
                    return
            _pkt = getattr(self, '_combat_decision_packet', None) or {}
            _tgt = _pkt.get('target')
            # ★[2026-11-26 刀7·跨层行动权唯一归巡游端点腿] 原"决策包跨层目标→即时喂跨台"腿整段废除:
            #   它无端点/放大条件, 一锁到别层怪就中途跨台 = 巡游放大/跨层/乱跑根子。现跨层目标在此不再短路,
            #   自然落入下方"清台一轮"交巡游 → 行走4~6s计时到停稳 → wait_expand → _pick_cross_target_platform 选台跨层
            #   (唯一出口, 见下)。旧实现见 git 历史(tag snap_刀7_改前_20261126)。
            # ★★[2026-11-13 用户「跨台是要放大寻怪范围 再锁怪 再跨层」·第②环第二处]
            #   原来只要决策包有锁定就进本分支(清巡路目标 + return) → 下面【清台一轮】整段
            #   (巡游/到对面/放大/切层)根本不执行 → 放大 0 次 → 别台怪永远进不了池 → 只在本台打。
            #   但只有【够得着却被证实打不到】那一种才该放行: 远怪(pursue 走近照旧打)、
            #   别层怪(刀7后跨层只走巡游端点腿; 掉台途中由 _cross_now 让路闸保护)都必须留在本分支,
            #   否则巡游出发会 clear_goal
            #   把跨台坐标目标杀掉 —— 所以这里用 _roam_enemy_unhitable, 不用 engaged。
            # ★★[2026-11-15 用户定稿「不跨台; 同层有怪还在算路径」] 放行条件收到"不同线"为止:
            #   原来只要 unhitable(=证实打不到) 就往下落到 ③清台一轮 → 巡游出路径。
            #   但"打不到"是【换目标/停手/判死】该管的事, 不是"这条绿线上没怪"的证据 ——
            #   同层(怪与人同一条编号绿线)有怪时, 巡路必须不出路径: 让位给打怪侧直接打或停手。
            #   所以: 不同线才允许继续走 ③(那是"要去别层/别台"的正常腿); 同线一律在此交权返回。
            #   认线走唯一口径 _roam_monster_same_line(内部就是 _monster_same_greenline,
            #   并把"判不到 None"按可达性定死, 不再让两处各自保守 —— 见该方法注释)。
            # ★★★[2026-11-27 用户定稿·放大即接入跨层, 不再加限制] 本让位支原样执行时的真机死结:
            #   放大已生效、当帧包 state=cross(绿线判过"别的台子")也照样被 clear_goal('有怪直接打')
            #   + _combat_reset_roam 复位 → wait_expand 相位掉回"无(待出发)"。实测(00:07 那轮):
            #   「锁怪进常规范围→巡游复位」31 次 / 阶段=wait_expand 仅 5 次, 每次只活一帧
            #   → 选台只抢得到复位前那一帧, 而下一帧包已被 B 侧空轮清成 None
            #   (dt_main:45599 _dlpkt 与选台读的是同一份包, 不存在第二份数)
            #   → [选台] 出口3 恒"坐标源0只[桶0/怪表0]" → 跨台出发 0 条 = 用户报的"没有路径出来"。
            #   现拆这道限制: 放大唯一开关 _far_persist_expand 为真 且 包 state=cross → 本帧不让位,
            #   落入下面③清台一轮 → wait_expand → _pick_cross_target_platform(上笔已接 cross 整桶)
            #   → m.feed('跨台',…) 对接坐标巡路。两个条件全是链上现成结论, 未新造任何判据/阈值。
            #   与 061e80ce 刀7 不打架: 刀7 废的是"【无端点/无放大条件】就中途跨台"这条乱跑根子,
            #   本豁免必须【放大已生效】才放行, 恰好就是刀7 要的那个前置; 怪一进常规范围
            #   _far_persist_expand 即被置 False(:114/:1612), 豁免自动失效, 照旧交回打怪。
            _xlink = (bool(getattr(self, '_far_persist_expand', False))
                      and str(_pkt.get('state') or '') == 'cross')
            if _tgt and not _xlink and (not self._roam_enemy_unhitable()
                         or self._roam_monster_same_line(_tgt[0], _tgt[1])):
                # ★★[2026-11-13 用户定稿·巡怪不做了]
                #   「巡怪不用做了, 就直接按最新的锁怪位置去打」
                #   → 巡路不再为怪出任何路径(不追怪/不跨层引路); 有怪就让位: 清巡路目标, 打怪侧按
                #     最新锁怪坐标自己走/出手。巡路只剩三件事: 巡游出发、放大、坐标巡路(掉台归位/切层)。
                self._cross_target_snap = None
                # ★[2026-11-20 用户「半路停止跨台后, 肯定要松键, 要不怎么打怪」]
                #   跨台腿被有怪打断时, 除了 clear_goal 松巡路套的键, 还要松【战斗套】移动键:
                #   否则方向键还按着, 人边走边砍 = 打不了。判据=本条腿的唯一来源串(不新造标志位)。
                _abort_cross = (g is not None and g[0] == 'dest' and len(g) > 2
                                and str(g[2] or '') == '主线选平台跨台')
                # ★★[2026-11-16 用户第2/4条·保活豁免物理删除] 原 11-13 给 goal='锁别台怪→巡路过去' 开了
                #   【有怪也不清目标】的豁免——那条 B 锁直下发已整块砍掉(见本文件"平台复核"处), 该来源
                #   永不再产生, 豁免按《新旧只留一套》删除: 有怪一律清巡路目标交回打怪; 跨台途中同台刷怪
                #   =停下先打(用户口径), 打完由"清台→放大→主线选平台跨台"自己重下目标(阶段进度另有保住逻辑)。
                m.clear_goal('有怪直接打')
                if _abort_cross:
                    # 跨台半路停止: 松战斗套方向键(force, 站定才能出手)
                    self._release_combat_move(why='跨台半路停止')
                # ★★[2026-11-22 用户定稿·口径统一] 原"缩回=锁到且进攻击距离"(11-13口径)废除:
                #   用户指出缩回必须"怪还在识别表里"才安全 —— 缩回唯一闸=_far_lock_backoff_ok()
                #   (锁到+同线+距人<=常规far_range_x)。同层远距离怪: 保持放大, 人向怪走,
                #   进常规框这一帧本闸放行缩回+复位巡游。让位(清巡路目标)照旧无条件。
                if self._far_lock_backoff_ok():
                    # ★★[2026-11-17 用户定稿第2条] 中间有怪 → 停下来打; 打完没怪 → 【新开巡游·重算一个新目标点】,
                    #   不按前面的目标点(旧"目标点锁存打完继续去同一个停点"机制删除)。
                    # ★★[2026-11-24 用户「按我最新的来, 多的那一套删除掉」] 这里原本在调完复位出口之后,
                    #   又手工清了一遍 phase/dest/dest_meta/idle_t + persist_expand —— 那是【第二套复位】,
                    #   且比"冗余"更糟: _combat_reset_roam 开头带 cross_down 保护(1279 保住跨层进度直接
                    #   return False), 手工那几行在出口【之后】无条件抹掉同一批字段 = 从上方绕过保护 →
                    #   正在下跳/爬梯跨层时只要怪进常规框, 跨层进度就被抹 = 本文件 1273 注释记录的
                    #   "到对面→攒2秒→切下层每次从头再来(不跨台)" 那个老症状的现行入口。
                    #   现只留唯一出口(它内部 1277/1278/1288/1293/1294 已清齐这几项, 一项不丢)。
                    self._combat_reset_roam('锁怪进常规范围')
                    # ★[2026-11-13 用户「巡游开始有, 没巡游结束」] 锁怪进常规范围=巡游结束, 补状态栏。
                    # ★[2026-11-26 随方案A补源值] 带真锁+包坐标——过闸必带锁, 行内数字即当帧事实底账。
                    _bkx = getattr(self, '_b_lock', None)
                    _pkx = getattr(self, '_combat_decision_packet', None) or {}
                    self._roam_phase_log('', "锁怪进常规范围→巡游复位 (锁=(%s) pkt=(%s) dist=%s)" % (
                        ('%d,%d' % (int(_bkx[0]), int(_bkx[1]))) if _bkx else '无',
                        ('%d,%d' % (int(_pkx['target'][0]), int(_pkx['target'][1]))) if _pkx.get('target') else '空',
                        _pkx.get('dist')))
                return
            # ③无目标 → 【清台一轮】用户2026-11-12定稿/11-24(二)口径:
            #   每次出发都按【当前站位】重算最远端 → 巡游向该端(极限线=端点内20~25PX, 11-24用户改回) →
            #   3~4s时限到【只负责开放大, 不停车】→ 撞极限线才停 → 保持放大扫台(缩回只等"锁到的怪进常规框") →
            #   台上有怪去跨台/可跳则下跳 →
            #   → 放大期间若为【上下层】关系且不在最底 → 向下切一层(只切一次, 目标=下层台中点, 由巡路走梯/下跳)
            #   → 到下层仍无怪 → 保持放大站等刷新(不再切层/不再巡游)。
            #   ★见锁即收: 有锁(_b_lock) → 停巡游/停放大/复位阶段(范围回常规)。
            #     [2026-11-20 改口径] 原写"池里有怪(决策包未出)即收"——怪在表里但锁不上时不该掐巡游,
            #     否则出现"停巡游又不打"的来回抖; 判据统一收下文的"有锁"。
            _ph = getattr(self, '_clear_phase', '')
            # ★[2026-11-16 用户P1「打怪时巡游/放大/换层不触发」·纯观察心跳, 零行为改动]
            #   现有日志只能证明"触发过"(12:21~12:32 共6次), 证不了"卡在哪道门"——5秒一条打全判据输入:
            #   阶段 / 无怪计时是否被反复清零(idle_t) / has_enemy / engaged / 放大保持 / 当帧怪表数 / 锁怪。
            #   拿到真机这段日志即可一刀定位: idle_t 永远攒不满=池有幽灵怪(P5同源); engaged 常真=复位过宽; 都不真=没进③分支。
            _hb_ms = float(now_ms) if now_ms is not None else time.time() * 1000.0
            if _hb_ms - float(getattr(self, '_clear_diag_t', 0) or 0) >= 5000.0:
                self._clear_diag_t = _hb_ms
                # ★[2026-11-24 判据改了·日志字段跟着改(章程第4条)] 原来这项打 engaged=_roam_enemy_engaged():
                #   那条自 11-22 起【已不是"停不停巡游"的判据】(现唯一闸=_far_lock_backoff_ok: 锁到+同线+
                #   进常规范围), 继续打它会把排查带回"锁了就该停"的旧尺上(真机 00:37 那段就是这么被带偏的)。
                #   字段改名 yield=现行闸的当帧结果; engaged 函数本身另有正当用途(1488 feed 侧 / 1779
                #   够得着就不下跳), 一字未动, 只是不再冒充让位判据。
                _debug_log("[巡游诊断] phase=%s idle_t=%s has_enemy=%s yield=%s expand=%s 怪表=%d 锁=%s" % (
                    _ph or '无',
                    getattr(self, '_clear_idle_t', 0),
                    self._roam_has_enemy(), self._far_lock_backoff_ok(),
                    getattr(self, '_far_persist_expand', False),
                    len(getattr(self, '_monsters', None) or []),
                    '有' if getattr(self, '_b_lock', None) is not None else '无'))
            # ★★[2026-11-20 用户「巡游的改成: 锁怪了才不去巡游, 没有锁上怪在也去巡游, 不这样抖动太大」
            #   +「以后都是这样, 要锁上才算」·停不停巡游的判据由"当帧有怪"换成"有锁"]
            #   上一版(同日)用的是 _roam_has_enemy()=_home_has_any(当帧权威怪表 或 本轮血伤)——
            #   后果: 同一屏里只要有一只怪飘着(哪怕锁不上、哪怕根本打不到), 巡游就被掐停,
            #   而锁又没有→打怪侧也不出手, 人就"停一下又不停"来回抖。按责任归属:
            #   【有没有怪】是识别侧的事实, 【要不要为此让位】必须有归属明确的目标才算,
            #   而"目标"的唯一出口就是锁(_b_lock) —— 所以判据认锁, 不认怪表条数。
            #   现在: 有锁 → 让位打怪(本闸); 没锁(哪怕表里有怪) → 继续巡游, 由出发/放大/跨层正常走。
            #   [11-22口径统一] 决定【收不收放大/复不复位巡游】的闸由 engaged 换为 _far_lock_backoff_ok
            #   (锁到+同线+进常规范围)——缩回不得把怪弄出表, 同层远处/跨层途中都保持放大继续走。
            #   怪闪一帧但锁还稳 → 照旧让位(锁的粘性由面板「失帧清怪」N贞管, 不在巡游这侧重算)。
            #   停手用 clear_goal(即时松键清规划), 不用 feed(None)——后者要连续 3 帧去抖
            #     (roam_mod.BRANCH_HOLD_N=3), 做不到"立马停"。
            # ★★[2026-11-24 用户「按我最新的来, 多的那一套删除掉」·拆 b68d9019 留下的补偿后门]
            #   原写法: `_has_e and (_eng_e or _ph == 'to_opposite')`, 且 1658 同一个后门又写一遍。
            #   后门来历(git 考古 b68d9019 11-20 02:22 提交说明原话): 当时 _eng_e 走旧 engaged 口径,
            #   "结构上永不成立 → 有怪照走", 于是补一条"有锁+正在巡游就停"顶一下; 之后 _eng_e 换成
            #   _far_lock_backoff_ok(锁到+同线+进常规范围, 与本文件 84~85 行定稿同尺), 它要顶的那条 bug
            #   已不存在, 后门却留着 → 锁一闪就把整轮巡游作废。
            #   真机 00:37~00:38 实测(正/反双证据): 同一秒诊断行写着「怪表=0 锁=无」, 这里照样报
            #   「有锁(够得着=False)→停巡游+松左右键」; 每 1~3 秒"新开巡游"一次, 目的地按当帧站位重算
            #   → 目标 X 在 81↔115↔118 反复翻转; 「到达对面极限线」「原地放大等怪」全 0 次,
            #   62 条移动段无一条归属【巡游】 = 你看到的"3~4秒就停 + 左右来回动 + 冲过极限线(人130>线118)",
            #   而 11-24 定的"一直走到对面 20~25PX 才停"一条都没跑成。现在让位只认这一把尺, 不再看相位。
            #   (_far_lock_backoff_ok 内部自判有没有锁 → 前置 _has_e 一并退场, 不留第二套判据)
            _eng_e = self._far_lock_backoff_ok()
            if _eng_e:
                # ★★[2026-11-17 用户定稿第2条] 巡游本轮作废: 打完没怪→新开巡游重算目标, 不追旧停点。
                # ★[2026-11-24 手抄收编·删纯冗余] 这里原来在出口之后又抄了一遍 phase/dest/dest_meta/
                #   patrol_deadline(块尾还有一行 idle_t) —— 出口 1288/1293/1294/1296 在【返回 True 前】
                #   已清这四项, 1278 的 idle_t 在【cross_down 早退之前】也照清, 全路径覆盖 → 这五行
                #   同条件、同字段集合、同值 = 严格冗余。删掉, 字段清单从此只留出口一份(本处与归位处
                #   同一个道理: 抄两遍迟早漏一项)。cross_down 时出口保住跨层进度返回 False, 该保护
                #   照旧生效 —— 本处不再手工补清, 免得又从上方绕过它。
                self._combat_reset_roam('怪进常规范围→让位打怪')
                # ★[2026-11-20 用户「立马停掉巡游松左右键」] 松键只在【本轮真有目标在走】那一帧做(边沿):
                #   巡游停下后 g 已为 None、phase 已清, 后续帧不再进这段 —— 否则每帧松键会把
                #   主线"向怪移动"的追怪方向键一遍遍松开 = 有锁反而不走向怪(用户实测第3条症状)。
                #   松的是【战斗套】移动键, 与跨台半路停止同一口径;  (2026-11-20 起 force 参数已不存在)
                #   清目标用 clear_goal(即时松巡路键+清规划), 不用 feed(None)——后者要连续 3 帧去抖。
                if g is not None:
                    self._release_combat_move(why='巡游有锁让位')
                    m.clear_goal('怪进常规范围→停巡游')
                    # ★[2026-11-24 判据改了, 文案必须跟着改(章程第4条)] 原文案"有锁(够得着=%s)":
                    #   现在【只有够得着才进得来这段】→ 那个 %s 恒为 True, 是假信息(会把人带回
                    #   "锁了就该停"的旧口径上去); 去掉, 同理由内层 `if _eng_e:` 恒真 → 降为无条件。
                    self._roam_phase_log('', "怪进常规范围→停巡游+松左右键→切主线打怪")
                    self._far_expand_log(False, "锁到怪收回常规范围")
                return
            _arr = getattr(self, '_roam_arrived_goal', None)

            def _arrived_at(pt):
                # ★★[2026-11-13 用户「让他能到达指定目标」] 到达 = 【人现在就站在这个点附近】。
                #   原来只比执行器报的 _roam_arrived_goal(=规划末点)。目标点若被吸附到绿线上,
                #   末点与原始目标差 >10px 就永远判不到"到达" → 每帧继续 feed 同一目标,
                #   to_opposite/cross_down 阶段推不动(表现为"走不到指定目标")。
                #   现在: 先看人当前光点是否已在目标 ±10 地图px 内(这是"到达"的字面意思),
                #   再保留"执行器明确报到达且末点≈目标"这条作为第二判据。
                if pt is None:
                    return False
                # ★★[2026-11-13 用户「还是不跨台」·实测根因] 到达只比 X(≤10px) 不比层:
                #   目标在别台(台2 y66)、人在台0(y100), 人沿台0走到目标 X 对齐 → 判"到达" →
                #   巡路停手、打怪上跳接管 → 人从没上梯, 表现为永远不跨台(20:59:17 交坐标后
                #   1.7s 就停了)。现在: 目标点/人光点都能判出台号时, 台号不同一律不算到达。
                _pf_dst = None
                _pf_me = None
                try:
                    _dot0 = getattr(self, '_player_map_pos', None)
                    if _dot0 is not None and _dot0[0] is not None:
                        _pf_dst = self._pf_of_dot((float(pt[0]), float(pt[1])))
                        _pf_me = self._pf_of_dot((float(_dot0[0]), float(_dot0[1])))
                except Exception:
                    _pf_dst = None
                    _pf_me = None
                _need_same_pf = (_pf_dst is not None and _pf_me is not None
                                 and int(_pf_dst) != int(_pf_me))
                try:
                    _dot = getattr(self, '_player_map_pos', None)
                    if _dot is not None and _dot[0] is not None:
                        # ★旧原理[备份13188]: 只看 X 到没到(差 ≤10px); Y 不比 —— 目标 y 与
                        #   被巡路吸附后的落点 y 天生有差, 比二维会永远"没到"。
                        if abs(float(_dot[0]) - float(pt[0])) <= 10.0:
                            if _need_same_pf:
                                return False        # 层不对: X 对齐也不算到(用户2026-11-13跨台)
                            return True
                except Exception:
                    pass
                if _need_same_pf:
                    return False
                return (_arr is not None
                        and abs(_arr[0] - pt[0]) <= 10.0)

            def _arrived_far(pt):
                """★★★[2026-11-17 用户定稿/11-24 停距收回20~25] 到达 = 人到【远端点】的距离已进入出发时
                随机定的 20~25PX 极限停距(再加提前量 FAR_STOP_LEAD_PX)之内。旧"越过绿线中点即算到"机制整段删除。
                层不对一律不算到(沿用跨台口径)。元数据缺失(异常)退回 _arrived_at 严格判据。"""
                try:
                    if pt is None:
                        return False
                    _meta = getattr(self, '_clear_dest_meta', None)
                    if not isinstance(_meta, dict) or 'far' not in _meta:
                        return _arrived_at(pt)
                    _dot1 = getattr(self, '_player_map_pos', None)
                    if _dot1 is None or _dot1[0] is None:
                        return False
                    _pf_b = self._pf_of_dot((float(_dot1[0]), float(_dot1[1])))
                    _pf_dst = self._pf_of_dot((float(pt[0]), float(pt[1])))
                    if (isinstance(_pf_b, dict) and isinstance(_pf_dst, dict)
                            and int(_pf_b.get('id', -1)) != int(_pf_dst.get('id', -2))):
                        return False        # 层不对: 不算到
                    _far = _meta['far']
                    d = math.hypot(float(_dot1[0]) - float(_far[0]),
                                   float(_dot1[1]) - float(_far[1]))
                    # ★★[2026-11-24 优化版/11-24(二)用户令改回加号] 提前量只能往【大】的方向加:
                    #   d 是"人到【端点】"的距离, 而停点(_roam_far_side_dest 上面那段)就画在离端点恰好
                    #   stop_d 处(tx = far + (near_x-far)·stop_d/span, |tx-far| = stop_d)。写成
                    #   "stop_d − LEAD" = 要求人再往端点冲 LEAD px 才算到端, 可巡路到点半径
                    #   ROAM_ARRIVE_MAP_PX=1.5px(dt_main:637)只把人送到停点、绝不多送 → 到端判据
                    #   结构上永不成立。真机实测(22:38:57 起的进程, 已含本套码):「到达对面极限线」
                    #   「wait_expand」「cross_down」「切下层」全 0 条, 人停是巡路自己"已到点"判的,
                    #   而那条不回清 dest → 下一段照喂同一个端点 = 用户说的"第二次不返回、继续向前"。
                    #   加号才是注释原意"提前刹车": 人还差 LEAD px 到停点就先判到、先松键,
                    #   抵掉"判到后还要跨一帧 _exec_release 才松键"的 3~12px 过冲。
                    return d <= max(1.0, float(_meta.get('stop_d', 0.0)) + FAR_STOP_LEAD_PX)
                except Exception:
                    return _arrived_at(pt)

            def _feed_dest(pt, src):
                # ★★[2026-11-24 用户「巡游和巡怪的切换, 一秒后才能换回」·写死] 巡怪刚接管(巡游被复位)
                #   不满 HANDOVER_MIN_MS, 本轮就不许把巡游目标重新喂回来 —— 这治的就是现场那一半:
                #   14:42 段「锁怪进常规范围→巡游复位」之后紧接着又重发目的地, 一秒内来回切.
                #   '切下层' 是跨层动作(下跳/走梯), 不属巡游↔巡怪切换, 不拦(拦它只会让跨层延后).
                _hb_left = int(getattr(self, '_mv_roam_block_t', 0) or 0) - int(time.time() * 1000)
                if src != '切下层' and _hb_left > 0:
                    _debug_log("[切换保持] 巡怪接管中(剩%dms/%dms) → 本轮不开巡游 dest=%s src=%s 锁=%s" % (
                        _hb_left, HANDOVER_MIN_MS, str(pt), src,
                        '有' if getattr(self, '_b_lock', None) is not None else '无'))
                    return
                if src != '切下层':
                    m.feed('巡游' if src == '清台巡游' else '巡坐标', pt, src)
                    return
                # ★★[2026-11-21 用户定稿「下层机制: 先下跳两次, 不成再按坐标走梯, 都不成回主线打怪」]
                #   这里原来和另一处(本函数 wait_expand 分支)一样, 只 m.feed('巡坐标',...) 把下层坐标交出去
                #   = 只给地址、从不踩下跳。交出去之后: 规划器嫌下跳贵(roam.py:35 DESCEND_COST=200
                #   注释原话"比梯子贵: 能梯就梯")→ 选梯子边 → 执行器只会按"向上"选梯
                #   (dt_main:12759 活代码唯一选梯调用写死 cdir=+1) → 人站梯顶要往下爬时上行尺必判不合格
                #   → 连续1500ms"无合格录制梯"→站着不动。实测 11:22:49~11:25:16 整轮 [动作] 下跳 0 次、
                #   发呆 14.6 秒零按键, 根因就是这条链, 不是梯子没录。
                #   现在真发起下跳: 走唯一入口 _descend_mod().start(四个发起方同一个口, 闸门只需读这一处)。
                #   进门自己关锁+清旧锁+松攻击与左右(dt_main:13273/13298), 本处不重复;
                #   两跳不成由下行状态机自己转方式二按坐标走梯(dt_main:13544/13547, 何时跳/何时横跳细节一字未改),
                #   走梯也不成→复位+回主线打怪(既有出口), 停在梯上不算失败(交解卡跳下+重规划)。
                _dj_cs = str(getattr(self, '_climb_state', 'none') or 'none')
                if _dj_cs != 'none':
                    # 任何垂直动作还在身上(下跳/走梯/爬梯/起跳)都不重复发起: cross_down 分支每帧重入,
                    # 判据只认全工程同一个事实源 _climb_state, 不另立第二把尺(避免两处口径不一致)。
                    return
                if self._roam_enemy_engaged():
                    # ★[用户定稿③] 下跳前本层已锁到且够得着的怪 → 不跳: 清掉路径交回主线打怪。
                    #   判据取现成唯一出口 _roam_enemy_engaged(打得着且没被证实打不到), 不用"怪表非空":
                    #   别层/太远的怪不该打断跨层(与本函数 1406 行既有的缩回口径保持同一把尺)。
                    m.clear_goal('切下层遇本层可打的怪→停跳交回主线')
                    self._clear_phase = ''
                    self._clear_dest = None
                    self._clear_dest_meta = None   # ★[2026-11-24] 成对清: 留着旧 far 会让下段 _arrived_far 拿错端点
                    self._clear_down_tid = None
                    self._clear_cut_done = False
                    self._roam_phase_log('', '切下层取消(本层有可打的怪)→清路径回主线打怪')
                    return
                _dj_dot = getattr(self, '_player_map_pos', None)
                if not _dj_dot or _dj_dot[0] is None:
                    self._rlog("切下层发不起下跳 原因：本帧拿不到人物光点(_player_map_pos=%r)" % (_dj_dot,),
                               log='exception')
                    return
                _dj_now = float(now_ms) if now_ms is not None else time.time() * 1000.0
                # ★★顺序: 先发起、后作废目标。理由两条(都是实测口径, 不是写法偏好):
                #   1) clear_goal 在"身上没有垂直动作"时会把这一趟的规划/段号一起作废(本轮按用户要求收窄),
                #      所以它在 start 【之前】调用等于"路径先扔了、人还没动身"; 万一 start 返回 False,
                #      就成了既没跳、路径也没了, 只能干等下一帧重算 —— 先发起成功再作废就没这个中间态。
                #   2) start 之后 _climb_state 已是 descend, clear_goal 只丢目标与到达标志, 规划按
                #      "接管中"留给收尾(驱动本身已不再依赖规划: 无目标+无规划也照常驱动状态机)。
                if self._descend_mod().start(float(_dj_dot[0]), float(_dj_dot[1]), _dj_now,
                                             float(pt[0]), float(pt[1]), src='切下层'):
                    # 这一段坐标巡路不再走了 → 目标当场作废(用户: 跳过这一段就把路径清掉;
                    #   "有怪来打断"与"刚开启没动就取消"两种时刻同理, 都走这同一个唯一出口)。
                    m.clear_goal('切下层已改直接下跳→这一段坐标巡路作废')
                    self._roam_phase_log('cross_down', "切下层→真发起下跳 目标=(%d,%d) 人=(%.0f,%.0f)(先两跳,不成转走梯)"
                                         % (int(pt[0]), int(pt[1]), float(_dj_dot[0]), float(_dj_dot[1])))
                else:
                    self._rlog("切下层下跳发起失败 原因：_descend_mod().start 返回False(入口内抛异常, 原文见debug.log)",
                               log='exception')
                return

            if _ph == 'cross_down':
                # [11-22用户统一口径] 下跳/走梯【途中】不收放大: 途中怪只在放大框里, 提前缩=怪出表锁断。
                # ★[2026-11-24 用户定稿「向下跨层时 到了下层，恢复到原来大小」] 改为"途中保持、到位即缩",
                #   到位信号见 _roam_on_target_layer(锁存的下层台号), 不再只认坐标圈——到层后本函数会重算出
                #   【更低一层】的目标坐标, 原 _arrived_at(_lp) 判据随之永假, cross_down 卡死、缩不回。
                _lp = self._clear_lower_platform_point()
                if self._roam_on_target_layer():
                    # ★★[2026-11-24 用户定稿] 到了下层 = 当场【恢复原来大小】; 但相位不动、链不断——
                    #   用户:「新台重新找更低，这是可以的，正常的，只要选择了，Y差大于10」= 逐层往下清台。
                    #   本函数上面那句 _lp 此时已按【新台】重算出更低一层: 有→下面照常真发起下跳(途中按
                    #   11-22 口径保持放大); 没有→ _lp is None → wait_expand 重新放大原地等刷新。
                    #   到达判据只认锁存的层号: 原 `_arrived_at(_lp)` 因 _lp 每帧重算(指向再下一层)必假,
                    #   会让 cross_down 出不来 → 收回时点永远到不了(这是既有卡死点, 非新造口径)。
                    if self._far_persist_expand:
                        self._far_persist_expand = False
                        self._far_expand_log(False, "下跳已落到下层台→先收回常规大小(再看有没有更低层)")
                    self._clear_down_tid = None      # 本层已到达: 锁存作废, 下一次下跳重新锁新层号
                    self._clear_cut_done = False     # 新的一层: 重新给一次下跳机会
                if _lp is None:
                    # ★★[2026-11-13 用户第5条] 算不出下层目标 ≠ 已到下层:
                    #   原因已由 _clear_lower_platform_point 写红字, 这里停在放大等刷新, 不假装到点。
                    self._clear_phase = 'wait_expand'
                    self._clear_dest = None
                    self._clear_dest_meta = None   # ★[2026-11-24] 与 dest 成对清(下跳链到此为止)
                    self._clear_down_tid = None
                    self._clear_expand_t = float(now_ms) if now_ms is not None else time.time() * 1000.0
                    self._roam_phase_log('wait_expand', "下层目标算不出(原因见异常栏)→停在放大等刷新")
                    if g is not None:
                        m.clear_goal('下层无目标')
                    return
                # ★[2026-11-24] 原"走到了下层中心点才进 wait_expand 保持放大等刷新"那段已并入上面同一个
                #   到达出口(只留一套收尾, 不留第二具尸体): 到层 = 收回常规 + 开新一轮, 不再站死在中心点。
                _feed_dest(_lp, '切下层')
                return
            if _ph == 'wait_expand':
                # ★★★[2026-11-17 用户定稿第3条/11-26改计时停] 行走4~6s计时到停点 → 开启放大 → 找上层/下层的怪:
                #   只有一层有怪→去那层; 两层都有→去怪多的层(_pick_cross_target_platform 已改此口径);
                #   没怪 → 下方勾选台 Δy>10 才下跳; 都没有 → 原地放大等刷新(11-24 定稿: 不换端不空走)。
                #   全程放大保持(「没有找到怪前一直放大」)不变, 缩回仍只由唯一闸 _far_lock_backoff_ok 决定。
                self._far_persist_expand = True      # 保持放大: 停点站定扫描期间都在放大窗里找怪
                self._far_expand_log(True, "计时到停点仍无锁→放大找上下层怪(怪进常规范围才收回)")
                _lay = self._pick_cross_target_platform()
                if _lay is not None:
                    # 跨台出发: 11-20 的"阶段/停点/时限一次收尾"保留(防每帧 放大→选台→收放大 来回刷,
                    #   01:57 实测根因), 但【缩回与本处脱钩】——途中怪只在放大框里, 提前缩=怪出表锁断;
                    #   人跨过去、怪进常规范围那一步, _far_lock_backoff_ok 自然放行缩回(11-22用户:
                    #   「跨层时也是一样, 等人跨层移动后, 寻常范围内才(从放大框)消失」)。
                    # ★[2026-11-24 手抄复位收编·跨台出发两套合一] 原这里手清六项(=第二套实现), 现走
                    #   与套一同一个出口的同一个态: 作废巡游进度但保持放大。多清的两项(下跳层号/本轮时限)
                    #   在此刻本就该作废, 且下一轮 _roam_new_round 必重写, 无副作用。
                    self._combat_reset_roam('跨台出发', keep_expand=True)
                    self._release_combat_move(why='跨台出发')
                    m.feed('跨台', (_lay[0], _lay[1]), '主线选平台跨台')
                    self._roam_phase_log('', '放大→上下层有怪→去怪多的层(台%s) 目标=(%d,%d)→跨层途中保持放大(怪进常规范围才缩)'
                                         % (_lay[2], int(_lay[0]), int(_lay[1])))
                    return
                if not getattr(self, '_clear_cut_done', False):
                    _lp = self._clear_lower_platform_point()
                    if _lp is not None:
                        # ★[2026-11-20用户] 下跳两过滤:①下层有勾选 ②Y差>10(_clear_lower_platform_point内已按此序);
                        #   满足即下跳; [11-22]缩回不再发生在本处——放大保持到跳完且怪进常规范围。
                        self._clear_cut_done = True
                        self._clear_phase = 'cross_down'
                        self._clear_dest = None
                        self._clear_dest_meta = None      # dest 与极限线元数据成对一起清(11-24)
                        # ★[2026-11-24 优化版] 锁存【本次要落到的下层台号】: 到层即缩的正面信号,
                        #   口径=现成 _pf_of_dot 归台(与选台/下层候选同一个尺), 消费点只有 _roam_on_target_layer。
                        try:
                            _dpf = self._pf_of_dot((float(_lp[0]), float(_lp[1])))
                            self._clear_down_tid = _dpf.get('id') if isinstance(_dpf, dict) else None
                        except Exception as _dl_e:
                            self._clear_down_tid = None
                            self._rlog_throttle('down_tid',
                                                "下跳层号锁存异常:%r → 到位退回坐标判据" % (_dl_e,),
                                                3000, log='exception')
                        # ★[2026-11-20用户] 下跳出发同样先松左右移动键(force), 再交巡路带向下跳点
                        self._release_combat_move(why='下跳出发')
                        self._roam_phase_log('cross_down', "无怪且下方勾选台Δy>10→向下跳 目标=(%d,%d)(保持放大)"
                                             % (int(_lp[0]), int(_lp[1])))
                        # ★★[2026-11-21 用户定稿] 与 cross_down 阶段重入处(上面 _feed_dest)合成同一个出口:
                        #   不再只交坐标, 由 _feed_dest('切下层') 真发起下跳 —— 两处若各写一套, 就会一处跳一处不跳。
                        _feed_dest(_lp, '切下层')
                        return
                # ★★★[2026-11-24 用户定稿·到端只等, 不许空走] 扫台什么都没有(无怪可跨 / 下方不可下跳)
                #   → 就地站定、保持放大等刷新, 一帧都不发方向键, 【不分大台小台, 也不再自动换端】。
                #   用户原话「所有说到了最远的点上，如果没有怪，就等，不要在空走回去了」「不能让他空走不停」。
                #   作废两版: 11-22 a52787d3「无怪立刻折返」= 真机左右穿梭不停; 11-23 9bba6bfa
                #   「站满 FAR_STAND_SCAN_MS 才换端」= 本质仍是空走, 只是慢一点, 11-24 一并否掉, 常量已删。
                #   本支剩下的活口只有上面两条(跨台/下跳); 换边只由【打完怪】经 _combat_reset_roam 触发
                #   ——人正站在端点, 重算"离得远的端点"自然是对头, 不需要另造翻边规则。
                if g is not None:
                    m.clear_goal('到端无怪→原地放大等(不换端)')   # 目标交空, 执行器自己松左右键
                _nw = float(now_ms) if now_ms is not None else time.time() * 1000.0
                if float(getattr(self, '_clear_expand_t', 0) or 0) <= 0:
                    self._clear_expand_t = _nw          # 本停点第一帧定死, 站定期间不重置(只用于计时留痕)
                # ★[2026-11-26 用户「问题二: 放大后就断了」——文案同步, 零行为变化] 这句原来写"停点无怪",
                #   但能走到这里的前提只是【选台 None + 下层 None】, 跟"有没有怪"无关: 真机 19:05:27/
                #   19:06:04/19:50:41 三次都是「怪数=4 锁=无」却打"停点无怪" → 把我一路误导成"确实没怪
                #   所以站着是对的"。规则4: 日志必须与判据同步, 不许把"够不着"写成"没有"。
                self._roam_phase_log('wait_expand', "放大选台无结果(够不着/没连通)→原地等刷新(不走 不换端)")
                self._rlog_throttle('far_stood',
                                    "原地放大等怪 已站%.1fs(到端不换端: 等刷怪/等下跳)"
                                    % ((_nw - float(self._clear_expand_t)) / 1000.0),
                                    3000, log='behavior')
                return
            if _ph == 'to_opposite':
                # ★[2026-11-24 优化版] 旧 dest 必须与 _clear_dest_meta 成对才许复用: 原写法
                #   `dest or _roam_far_side_dest()` 短路 —— dest 还留着时 meta 不刷新, 躺的是【更早一段】的
                #   far/stop_d → _arrived_far 拿错端点永不判到, 只能靠时限兜底停(= 期间一直向前冲)。
                _dest = self._roam_dest_keeps_pair(getattr(self, '_clear_dest', None))
                if _dest is None:
                    _dest = self._roam_far_side_dest()   # ★[2026-11-17新机制/11-24收回绝对值] 远端极限线(端点内20~25PX)
                    self._clear_dest = _dest
                if _dest is None:
                    # ★★[2026-11-13 用户第5条] 巡游目标算不出要留原因(原来静默丢目标返回):
                    #   到这里仍 None = 光点不在任何绿线上/台线取不到 → 报原因并停, 不假装在走。
                    self._rlog_throttle('clear_to_opposite_none',
                                        "巡游目标算不出: 光点不在绿线上或台线数据缺失(异常栏红字)",
                                        3000, log='exception')
                    if g is not None:
                        m.clear_goal('无空间巡游')
                    return
                # ★★★[2026-11-26 用户口径「一段只走4~6秒(连续随机), 撞20~25px设定线掉头往回走, 计时到停→放大」]
                #   反转 11-25「时限不当刹车/撞极限线才停/到端才放大」: 现【行走计时到 = 唯一停车判据】,
                #   撞极限线只作掉头边(不停), 放大点=计时到的位置(可能中途)。收回仍只由唯一闸 _far_lock_backoff_ok 放行。
                #   _roam_walk_deadline(出发首帧定 4~6s 连续随机)在本段消费; 掉头不重置计时。
                _now_p = float(now_ms) if now_ms is not None else time.time() * 1000.0
                if _now_p >= float(getattr(self, '_roam_walk_deadline', 0) or 0):
                    self._clear_phase = 'wait_expand'
                    self._clear_dest = None
                    self._clear_dest_meta = None                    # dest 与元数据成对一起清
                    self._clear_expand_t = _now_p                   # 进停点即攒"原地等"计时(仅用于留痕)
                    self._far_persist_expand = True                 # 没找到怪前一直放大(11-22口径不变)
                    self._roam_phase_log('wait_expand', "行走4~6s计时到→停止移动, 原地放大等刷新")
                    self._far_expand_log(True, "行走计时到→放大保持")
                    if g is not None:
                        m.clear_goal('行走计时到停点')
                    return
                # 撞极限线 → 不停, 掉头往回走: 按当前站位重算远端(自然翻到对头), 计时不重置;
                #   新 dest 的 _arrived_far 量大距离→False, 走到对头极限线再撞再掉头, 直到计时耗尽。
                if _arrived_far(_dest):
                    _rev = self._roam_far_side_dest()
                    if _rev is not None:
                        _dest = _rev
                        self._clear_dest = _rev
                        self._roam_phase_log('to_opposite', "撞极限线→掉头往回走(计时不重置)")
                _feed_dest(_dest, '清台巡游')
                return
            # 阶段='' : 无怪(判死/开局/怪跑光) → 等0.5~1s连续随机 → 出发巡游(用户2026-11-26「没怪也不要当帧」)。
            # ★[2026-11-26] 出发等待窗 _roam_patrol_deadline = now + uniform(500,1000)首帧定死, 到点才出发;
            #   出发设 _roam_walk_deadline = now + uniform(4~6s)连续随机, 行走段计时到=唯一停车判据,
            #   撞20~25px极限线掉头往回走(计时不重置), 计时到停→放大→接跨层(跨层只此一条, 无端点闸)。
            # ★★[2026-11-12 用户「巡路一抖一抖」] 出发门不挂偶发条件; 出发后 phase='to_opposite'
            #   一直保持目标到点, 不再每帧重判。
            # ★★[2026-11-20 用户「给了目标还上不去=巡路自己的事; 只要确认在走坐标目标且没怪, 把巡游关了, 不影响他」]
            #   已在走坐标目标(跨台/切层/归位, 尚未到达) → 本次【不出发巡游】: 不清目标、不动执行器,
            #   让同一条坐标巡路(和归位完全同一套)把目标走完。原来这里无条件 clear_goal('巡游前关巡路')
            #   = 目标刚下发即被巡游出发抹掉 → 上梯途中规划重来(给了目标也上不去)。
            #   到达后 _roam_arrived_goal 有值 → 本闸自动放开, 交巡游照常出发。
            #   目标真算不出路时由 roam 自己报异常+停止运行(_roam_no_path, 11-13定稿), 不会无限挂着。
            if (g is not None and g[0] == 'dest'
                    and getattr(self, '_roam_arrived_goal', None) is None):
                return
            _now_c = float(now_ms) if now_ms is not None else time.time() * 1000.0
            # ★[2026-11-26 用户「没怪也不要当帧, 改成0.5-1秒内随机时间出发」] 出发前攒一个0.5~1s连续随机等待窗:
            #   无怪首帧定死 _roam_patrol_deadline = now + uniform(500,1000), 到点才出发; 中途有怪由复位出口清窗重来。
            #   行走段另由 _roam_walk_deadline(4~6s连续随机, 下方出发点定)计时停车, 两把尺各管一段不混。
            if float(getattr(self, '_clear_idle_t', 0) or 0) <= 0:
                self._clear_idle_t = _now_c
                self._roam_patrol_deadline = _now_c + random.uniform(500.0, 1000.0)
            if _now_c < float(getattr(self, '_roam_patrol_deadline', 0) or 0):
                if g is not None:
                    m.clear_goal('等出发(0.5~1s随机)')
                return
            _idle0 = float(self._clear_idle_t)
            self._clear_idle_t = 0
            # ★★[2026-11-17 用户定稿第2条] 旧"本半段打完就地放大"分支整段删除:
            #   打完没怪 = 新开巡游(下面出发逻辑重新算一个 20~25PX 极限停点), 不再就地放大。
            # ★★[2026-11-20 用户「那就不要主动清锁,等他的锁没了再巡游」·出发清锁整段删除]
            #   原口径(2026-11-12)在这里 m.clear_goal 之后还补一刀 self._b_lock=None / _b_lock_tier=None。
            #   按责任归属复核: 能走到出发, 前提是本帧无怪(上面"当帧有怪→让位打怪"那道闸已 return);
            #   而无怪时锁本就该由锁自己的职责清掉——面板「失帧清怪」N贞(默认2)管框消失→丢锁
            #   (_flat_lock_miss_max, 见本文件丢锁段), 无怪 3~4s 才出发这段时间里锁早就空了。
            #   所以这里的清锁不属于巡游的职责, 是替锁代劳的重复动作; 留着还会造成
            #   "出发→把刚锁上的怪擦掉→下轮才重锁→判据读到无锁→再出发"的来回(用户点名的抖)。
            #   若真出现"无怪了锁还挂着", 那是【锁没锁准没锁稳】的问题, 去修锁, 不在巡游上贴补丁。
            m.clear_goal('巡游前关巡路')
            # ★★[2026-11-17 用户定稿第1条/11-24停距定稿/11-24(二)用户令] 每次出发【一律重算】远端:
            #   远端方向 + 端点内20~25PX绝对停距, 按【当前站位】重新算、重新抽一次。
            #   用户口径「巡游时每次重新算最远那端的距离」——停下来再动要算, 打完怪再动也要算。
            #   为什么这里重算不会抖: 本支只在 阶段=''(开局/复位后) 走一次, 走完即置 to_opposite,
            #   同段后续帧走上面 to_opposite 支(那边才复用旧 dest, 段内不重抽)。
            #   旧写法 keeps_pair(旧dest) or 重算 的复用支留着 = "停在旧停点上、下段照喂同一个端点"
            #   的现行入口(用户看到的"第二次不返回、继续向前走"), 按《新旧只留一套》去掉。
            _dest = self._roam_far_side_dest()
            self._clear_dest = _dest      # 锁存, 本段到达前不再重算
            if _dest is None:
                # ★[2026-11-18 诊断] 出发静默失败留原因(巡游"不生效"排查: 原来这里无声return)
                self._rlog_throttle('clear_depart_none',
                                    "巡游出发未成: %s" % (getattr(self, '_far_dest_why', '未知') or '未知'),
                                    3000, log='exception')
                if g is not None:
                    m.clear_goal('无空间巡游')
                return
            # ★[2026-11-26 用户「没怪也不要当帧, 0.5-1秒内随机出发」] 0.5~1s 出发等待窗已在上方首帧定死,
            #   到点才走到这里——本行不再重设出发窗, 下方另设行走4~6s计时。
            self._clear_phase = 'to_opposite'
            # ★[2026-11-26] 行走段4~6s连续随机计时(区间内任意值, uniform); 出发首帧定死, 段内不重抽, 掉头不重置。
            self._roam_walk_deadline = _now_c + random.uniform(4000.0, 6000.0)
            self._clear_cut_done = False
            self._roam_phase_log('to_opposite', "等0.5~1s出发→新开巡游(行走4~6s) 目标=(%d,%d) 停距=%.0fpx 实等=%.0fms"
                                 % (int(_dest[0]), int(_dest[1]),
                                    float((getattr(self, '_clear_dest_meta', None) or {}).get('stop_d', 0.0)),
                                    _now_c - _idle0))
            m.feed('巡坐标', _dest, '清台停点(坐标巡路)')
        except Exception:
            pass

    def _roam_enemy_reachable(self):
        """★[2026-11-13 从 _roam_enemy_engaged 拆出·判据一字未动]【够不够得着】唯一口径:
        ①决策包已有锁定目标 ②目标与本帧人物【同一层】(Y差在本层带内, 与平台复核同口径)
        ③目标距离 <= 面板攻击距离(_dt_rng)。
        ★第②条不可省: 决策包的 dist 只按 X 算, 上层怪正上方时 X差很小 → dist 很小会被误判
        「够得着」→ 一放大就缩回、永远不上/下层(实测 18:38:46 放大 → 18:38:47 就收回)。
        别层的怪(离得远)/还没锁上的怪 → False → 放大保持、巡游不复位。"""
        try:
            _pkt = getattr(self, '_combat_decision_packet', None) or {}
            _tg = _pkt.get('target')
            if not _tg:
                return False
            _pp = (getattr(self, '_raw_char_pos', None)
                   or getattr(self, '_player_screen_pos', None))
            if _pp is not None:
                _dy = float(_tg[1]) - float(_pp[1])
                # ★★[2026-11-27 用户方案要求第1条·判台只留绿线一套] 原第②条是拿 PLATFORM_Y_UP/DOWN
                #   的 Y 带判"同不同层"(11-19 f639defa2 落码)。昨天 13fa5cdd/71bd2037/79e4783c 三刀
                #   只断了 _is_monster_on_platform 那处判台兜底, 【这条腿一直在】——不是回滚写回来的,
                #   blame 钉死是 11-19 的原码。后果: 绿线已判 False(别的台子)的怪, 只要 Y 差落在
                #   上50/下20 带内, 本函数照样答"够得着" → 直接打不跨台 = 用户报的"锁上层怪不上去、
                #   在怪底下不停走"的上半段(下半段见 _pick_cross_target_platform 供数侧)。
                #   现台子模式只吃绿线唯一口径 _roam_monster_same_line(:1638, 只回 True/False,
                #   判不到时它自己按可达性定, 不新增第二把尺); 自由 random 没录绿线, 照旧按 Y 带
                #   (昨天定稿原话: 这一支本来就只能按屏幕 Y 带分主攻/跳高/跨层)。
                if self._platform_play():
                    if not self._roam_monster_same_line(float(_tg[0]), float(_tg[1])):
                        return False    # 别台: 够不着(交给坐标巡路上/下梯)
                elif not (-combat_logic.PLATFORM_Y_UP < _dy < combat_logic.PLATFORM_Y_DOWN):
                    return False        # 别层: 够不着(交给坐标巡路上/下梯)
            return int(_pkt.get('dist') or 0) <= int(self._dt_rng())
        except Exception:
            return False

    def _roam_enemy_unhitable(self):
        """★[2026-11-13 用户「跨台是要放大寻怪范围 再锁怪 再跨层」·实测断在第②环]
        【够得着、但已被证实打不到】= 先过 _roam_enemy_reachable, 再命中下列条件:
          ③判死已对外输出 dead()=1(血条/伤害连续失帧满贞全空) —— 现唯一活腿
          ①(2026-11-22 用户拍板退役)锁点==空打点(屏幕坐标+lock_tol): 人在动画面在滚, 假框
            下一帧坐标就变=防不住重锁, 真怪撞进那组坐标反被错防; _empty_spot 整套删除。
          ②(2026-11-18 A5 退役)编号冷却: 拆池后编号每帧变, 永不命中=死逻辑。
        真机后果: 这种怪原来把 _roam_enemy_engaged 顶成 True → 放大门 False(34200)+巡游复位
        (13835/13857) → 巡游永远走不到对面 → 放大 0 次 → 台间距246屏幕px 的别台怪进不了池 →
        只在本台打(探针 _dev/_probe_cross_chain_now.py 实测: 出发10次/到对面0次/放大0次/
        状态=cross 0次/空打282条/空打点104条)。
        ★必须先过 reachable: 别层怪也永远等不到血伤(dead=1), 但那是【该跨过去打】不是打不到,
          混进来会让 _roam_feed_goal 把跨台保活的坐标目标放行给巡游(clear_goal 杀掉跨台)。
        判不出(异常) → False, 保守照旧当有怪, 不拿猜测改行为。"""
        if not self._roam_enemy_reachable():
            return False
        try:
            _now_u = time.time() * 1000.0
            if self._target_state.dead(_now_u):
                return True                                   # ③ 判死已对外输出1(现唯一活腿)
            # ★[2026-11-22 用户拍板] 原①"锁点==空打点(屏幕坐标距离)"分支随 _empty_spot 整套删除:
            #   屏幕坐标跟人物走, 拉黑既防不住漂移的假框、又会错防同坐标真怪。
            #   判死结论保持期(dead=1 起约一刀间隔300ms, 11-22 出1即结)本腿拦巡游让位;
            #   结论收回后是否再锁同框=识别层的事。
        except Exception:
            return False
        return False

    def _roam_enemy_engaged(self):
        """★[2026-11-13 用户「放大后只有见到怪、锁到怪了、并到了怪的攻击范围才会缩回去」]
        缩回判据(唯一出口) = 【够得着】且【没被证实打不到】。
        与 _home_has_any 分工: 那个答「家里有没有人」, 这个答「这只怪现在打得着、也打得到」。
        ★放大门(34200)/巡游复位(13835/13857) 一律只读这里, 同一件事不留第二套判据。"""
        return self._roam_enemy_reachable() and not self._roam_enemy_unhitable()
