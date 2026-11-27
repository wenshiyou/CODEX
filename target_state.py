# -*- coding: utf-8 -*-
"""目标状态（TargetState）—— 独立功能模块·单一数据源（用户2026-11-10定稿）。

【这个模块干什么】只回答一个问题：现在【有没有目标】——怪、血条、伤害数字，
以及反过来的 is_empty（连续 N 个出手轮没有伤害数字=当前怪判死，应换怪；判死只看伤害，2026-11-23口径①）。
全项目"有没有怪/血伤/怪死没死"的判定只在这里算一遍，其它代码（has_target、
无怪分支、攻击松手、巡游门）只读结果，不再各自计算，保证同一功能只有一个口径、
不重复、好维护。

【判死口径（用户2026-11-23定稿·只看伤害数字有无；"与对象解耦"的空间筛选仍承11-20）】
  ★判死只回答一件事：【这一侧还有没有在掉伤害】。
  - 生死证据只看伤害数字一样（血条/怪框不算；2026-11-23 用户口径①「判死只看伤害数字
    的有无」，取代 11-20 的"血条+伤害两样"。血条另有用途=首攻目标与松手侧的"血伤"尺，
    不归判死管，那两把尺一字不动）；
  - 血伤【不归属到某一只怪头上】——「把攻击范围内这 300 算成一只怪，根本不用算到这个怪的哪一只头上」；
    带子(左右=技能+100 / 上下=血伤带)与"同侧"在喂入处按【人物】筛一次，本模块不再按【对象】筛第二遍；
  - 不看判定对象在不在、不看锁断没断、不看框有没有——「框断了、锁断了，跟实际攻击没有半毛钱关系」；
  - 从【第一刀】起计贞：连续多少贞（=empty_gate()，11-25分档：新怪=面板「失帧换怪」+1贞、打过的怪=面板值）没有伤害数字 → 判死输出1；
    没打过第一刀不计贞（走近段不判死；"起手要对象"是出手门的事，不归判死管）。
    ★2026-11-22 用户定稿: 贞只在【正在出手】的检测轮累计(最近一刀间隔 ATTACK_SLOT_MS=300ms 内出过手);
    没检测到攻击的轮【本来就不计】——计贞机制的前提就是"在攻击", 没攻击它自然不生效,
    这不是额外加的"冻结"动作, 机制只在攻击时生效, 仅此而已(用户原话: 多此一举)。
    "攻击了没有伤害"和"没攻击所以没伤害"是两码事: 前者记打空账, 后者本来就不记。
    两次出手段之间只要不超过 1 秒(STRIKE_VITAL_WIN_MS), 都算同一轮、账延续(3贞+900ms停顿+2贞=5贞判死);
    超过 1 秒 = 本轮断, 直接清 0, 下次重新起算。
  - ★★[2026-11-21 判死重大重定义·用户定稿] 判死=对【当前攻击动作要不要继续】的刹车:
    出 1 停攻, 没出 1 就一直打。计贞复位【双出口】(2026-11-22 用户定稿改):
    ①满贞出 1 的【当帧】就地清账——「判死输出1就是一轮的结束就是清账了」, 先把分类/贞数
      发布再 clear_strike, 1 对外保持一刀间隔(ATTACK_SLOT_MS=300ms)后自然归零(出手门停手这么久);
    ②最后一次出手满 1 秒没再出手(=本轮断了)自动清账——哪怕前面只空了两贞也结算, 下次从 0 重算。
    停从哪条路来(松手/判死/转身停顿/换模块)都算本轮结束。【换锁/锁点跳位永不擦账】——旧"换锁事件擦第一刀账"就是 20:43
    风暴「锁着无框一直攻击永不计满」的根洞。锚(_strike_ms)只当"本轮开过账"的分类输入,
    不再当判死入场闸。
  - 判死与"正常消失"是二码事：没出过手的怪消失按"正常消失"处理（刀1 _lock_miss_run 防抖），不走判死。
【对外契约（用户2026-11-20定稿·11-21重大重定义补收势·11-22空打点退役修订）】dead() 出 1 = 攻击模块必须松手，出 10 次松 10 次，
  不问有没有对象、不问按住还是点按；收势按【有没有锁着怪】分岔：
  有锁=清框(锁一清框自然没了)+清锁(_b_lock_drop唯一出口)+清锁当贞检测线程记
  _sn_skip 一次性避让·战斗哨兵线程记账(2026-11-23 #63; 原"_drop_skip_pos"同语义; 原"_empty_spot 位置标记"2026-11-22 用户拍板整套退役：
  钉屏幕坐标防不住漂移的假框、反会错防同坐标真怪)；没锁=纯松手。本模块自己不发键、不管移动、不判怪的真假。

【单向数据流】
  检测（识别线程产出怪/血条/伤害）→ 本模块（feed 原始数据 + 按轮统一结算）
  → 输入（外部据 has_target / is_empty 决定发键或松键）。本模块自己不发键。

【两个口径，分开给，别混用】
  round_* ：本轮"真命中"（不含保持），只在外部当帧喂入时为真 —— 巡游门要用它，
            否则刚打死那只的残留框会反复掐断巡游。
  has_*   ：本轮真命中（怪/血/伤害任一当帧非空）—— 长按判活用。

【边界】不截图、不键鼠、不读 dt_main 字段、不写盘；纯逻辑，仅依赖 threading/time，
可离线单测。所有方法异常只影响自己，不向调用方抛。
"""

import threading
import time

MODULE_NAME = "目标状态"

# ---- 窗口（要调只改这里）----
# ★★[2026-11-11 用户「变成一套,只要面板上的,以面板为主」] 新鲜窗不再用毫秒,改成【轮数】:
#   原 ROUND_FRESH_MS=1500ms = 见过一次血伤就 1.5 秒内都算"还有目标" → 打死之后
#   has_target/round_hit 恒真 → 沿用旧包继续打 1.5 秒(用户「死了还要打好几秒才停」)。
#   现在只容忍上一轮(检测轮数口径, 与面板「失帧换怪」同一套语言)。
ROUND_FRESH_ROUNDS = 1
ROUND_TOL_MS = 50.0       # 同一检测轮内各 feed 的时间戳容差；超过=进入新一轮
# ★★[2026-11-13 用户定稿·判死→攻击的契约] 判死结论对外输出节拍 = 50ms 一次 1/0。
#   检测约 100ms 一轮，主循环/攻击侧每帧都来问 → 同一结论在 50ms 内保持不变，
#   不许出现"这帧1、下帧0"的抖动(攻击侧据此抬键, 抖一次就是一次空挥)。
DEAD_OUT_MS = 50.0
# ★★[2026-11-12 用户定稿·血伤时间门] 血条/伤害只有在【自己按下攻击键后 1s 内】
#   出现才采信；持续按住攻击期间由外部每帧刷新攻击时刻、窗持续有效，松开 1s 后自动关闭。
#   窗外的血伤（背景纯色区恒满分假血条、别人的血伤）即使落在空间带内也不采信。
STRIKE_VITAL_WIN_MS = 1000.0
# ★★[2026-11-22 用户定稿·出手节奏尺] "此刻在不在攻击"对外值 + 计贞触发条件 + 判死出1后的停手长度, 全用这一把:
#   最近一个出手间隔(300ms)内出过手 = 在攻击; 超过一刀没出手(但还没满1秒) = 静默, 贞数冻结。
#   用户原话: 攻击了没有血伤, 和没攻击时没有血伤, 是两码事 —— 分开这两样的唯一凭据就是本尺。
#   "本轮断没断(清账)"另外算: 用上面 STRIKE_VITAL_WIN_MS(满1秒没出手才必结算), 两把尺各管各的。
ATTACK_SLOT_MS = 300.0
# ★★[2026-11-17 用户定稿·第七版] 第六版 0.5秒窗口集合值(DEAD_AGG_MS=500/_alive_t 锚)整条撤除:
#   判死回到【伤害单通道计贞】——出过手后连续 N 轮(面板「失帧换怪」_miss_max)无伤害=死。
#   血条/怪框不是生死证据; 出手前不判死。
#   ★[2026-11-23 注释归位] 原句括弧「血条只证明是怪/给怪续框」是 11-17 旧口径: 11-22 用户定稿
#   「怪表只让怪进」后, 血条补框(_vital_mon_boxes)已物理删除(dt_main 42259-42264)——
#   血条既不补框也不续框, 只剩两件事: 首攻目标/松手侧那把"血伤"尺(见本文件开头口径①),
#   以及 combat_core 的血伤守卫(怪表空但血伤窗还在→咬住不换目标, 出锚包只走不打)。
#   ★[2026-11-23 口径①重申] 11-20 曾把血条放回判死("血条+伤害两样全无"), 本轮按用户
#   「判死只看伤害数字」再撤: 结算与实时口径均只认 _r_dmg, 见 _roll_round/_effective_empty。
#   ★与 dt_main.STRIKE_DEADLINE_MS(200ms, B线程算"算不算已出手")不是一回事, 别合用。
# ★★[2026-11-11 用户定稿·根因] 原来是 200ms，而检测周期约 100ms → 三通道永远落在同一轮、
#   _empty_frames 只可能是 0/1，永远到不了「失帧换怪」5 → is_empty 恒 False → 打完不停。
#   改成 50ms：同一轮的三次 feed（几百微秒内）仍算一轮，下一轮（≈100ms 后）必然开新轮。


class TargetState(object):
    """目标状态判定器：外部喂数据，按检测轮统一结算，结果只读。"""

    def __init__(self):
        self._lock = threading.RLock()
        # ★[2026-11-13] Lock→RLock: 判死对外输出 dead() 要复用 is_empty 的同一套判据
        #   (不允许出现第二套生死口径), 需在同一线程内重入取锁。互斥语义不变。
        # 各通道最后一次"真命中"时刻（毫秒，0=从未）
        self._monster_t = 0.0
        self._hp_t = 0.0
        self._dmg_t = 0.0
        # ★[2026-11-11 统一口径] 各通道"最后真命中所在的检测轮序号"(-1=从未)，
        #   新鲜度只按轮数判(cur - seq <= ROUND_FRESH_ROUNDS)，与面板帧数同一语言。
        self._seq = 0
        self._seq_mon = -1
        self._seq_hp = -1
        self._seq_dmg = -1
        self._last_data_t = 0.0     # 最后一次喂入任何数据的时刻（判断检测是否还活着）
        self._running = False
        # 最近一次喂入的原始数量（诊断用）
        self._monster_n = 0
        self._hp_n = 0
        self._dmg_n = 0
        # ★★[2026-11-11 用户定稿·判死唯一出口] 关联窗 + 判死分类
        #   两个窗各管各的：怪用「怪物关联窗」、血条/伤害用「血伤关联窗」(含 Y 血伤带)。
        #   窗外的框/点不算这只怪的证据 → 别只怪的血条救不活当前目标。
        self._target_pos = None      # 判定对象位置 (x,y)；自此只管"怪框算不算这一只的"，与生死无关
        self._mon_win = 60           # 面板「怪物关联窗」mon_pool_win —— 只剩这一个用途
        self._same_box = None        # ★[2026-11-27 配对尺收口] "是不是同一只"的形状谓词, 由 dt_main 注入
                                     #   combat_logic.in_lock_window —— 本模块保持用户 11-10 定稿的零依赖。
        # ★★[2026-11-20 用户定稿·血伤与对象解耦] 原「血伤归一窗 vital_win / 自归属半径60px /
        #   血伤带Y(y_up,y_dn)」四条尺整条作废: 血伤不再算到哪一只怪头上; 带子与同侧在喂入处
        #   按【人物】筛一次(dt_main 血伤带 + strike_side), 本模块不再按【对象】筛第二遍。
        self._side = 0               # ★[同侧一把尺] 本轮打的哪一侧: 0=没打过第一刀 1=右 -1=左
        self._ever_hp = False        # 曾见血伤（区分「打死」与「假怪」）
        # ★[2026-11-13 第五版] 本轮目标是否【掉过伤害数字】—— KILL/PHANTOM 的唯一分界。
        #   不复用 _ever_hp(血条也算): 血条常年挂着会把"打不动的假怪"误分成 KILL。
        #   ★[2026-11-21 重大重定义] 复位改绑停窗清账(clear_strike, _roll_round 轮结束时调);
        #   换目标(set_target/换锁事件)不再擦账——旧"绑换锁擦账"=20:43 风暴根洞。
        self._ever_dmg = False
        # ★[2026-11-20] 原 _attacked(由锁+出手反馈推出来的"已出手"二手事实)整条删除:
        #   判死只认【打过第一刀】这个一手事实(下面 _strike_ms 锚, 攻击侧按下那一刻钉),
        #   不再认"有没有对象/锁在不在"——真机就是这两条腿把空帧账每 0.5~2 秒撕一次。
        self._last_attack_t = 0.0    # 最近一次自己攻击时刻(ms,0=从未)：血伤时间门锚点
        # ★★[2026-11-26 刀16-A·攻击双源] "在不在攻击"从此不许只信【自报账】(上面那把)。
        #   根因证据按【语义锚】记(裸行号每施工一次就漂, 查不到就按名字搜):
        #     dt_main _combat_tick 入口刷账(现约44873: 账本 _atk_hold_vk 非空就每帧无条件 note_attack)
        #     → 账本没清 = attacking 恒真
        #   → 哨兵冻结门永关(dt_main 哨兵线程 _att= 现约39705 / 门锁 _v= 现约43142)
        #   → 刀1清锁被挡(combat_core「清锁的唯一权威=刀1的N帧门」)
        #   → is_empty 恒False(本文件 is_empty() 里「本轮没开账→不判死」那行, 现约752)
        #   → 判死永不出1 → 用户看到的"上梯后站着不动"。下面四条=【真实按键事实】, 与自报账分家:
        #   思想同 11-12 解卡侧 unstick_mod._unstick_dir_held(「键册残留一条没清, 人明明没按键也被判成
        #   正按着 → 物理键查得到就以物理为准」) —— 同一个病根, 那次治方向键, 本次治攻击键。
        self._key_press_t = 0.0      # 攻击键最后一次真【按下】(dt_main._inject_key up=False)
        self._key_phys_t = 0.0       # 攻击键最后一次被查到【物理压着】(GetAsyncKeyState 实扫)
        self._key_phys_trust = False # 物理态是否可信; post 模式(PostMessage 投窗口)不更新全局异步键态=False
        self._disagree_t = 0.0       # A/B 开始不一致的时刻(ms,0=一致); 处置门槛=一整槽 ATTACK_SLOT_MS
        self._key_src = ''           # 最近一次 B 的取源标记(取证: phys/inject/none→退A), 供日志读
        # ★[2026-11-13 第五版] 本轮目标的【首次出手】时刻(ms,0=没打过): 假怪 500ms 锚
        self._strike_ms = 0.0
        # 失帧换怪门限（面板帧数，默认5）；连续空帧计数
        self._miss_max = 5
        self._empty_frames = 0
        # 当前轮基准时间戳 + 当轮三通道非空标志
        self._round_t = 0.0
        self._r_mon = False
        self._r_hp = False
        self._r_dmg = False
        self._r_atk = False        # ★[2026-11-22 出1即结] 本轮是否检测到出手(note_attack 当场记真/开轮按300ms尺定默认)
        self._now_ms = 0.0         # 判定基准时间=最后一次feed的时间戳(数据驱动,可离线单测)
        # ★[2026-11-13 契约输出] dead() 的 50ms 节拍缓存: 同一节拍内返回同一个 1/0
        self._dead_t = 0.0         # 上次发布时刻(ms)
        self._dead_val = 0         # 上次发布值: 1=死(攻击侧松手), 0=活
        # ★★[2026-11-22 用户定稿·出1即结] "判死结论"发布三兄弟: 满贞当帧先在这里落账, 再 clear_strike 清本轮账。
        #   本轮账清了之后, 收势/出手门/门锁/combat_core 这一刀间隔内读的就是这里的发布值(见 _dead_pub_on)。
        self._dead_pub_t = 0.0       # 出1时刻(ms, 0=没有结论挂着); 到期自然收回, 没人手工清
        self._dead_pub_frames = 0    # 出1时贞数(日志文案用, 账清后不读活账)
        self._dead_pub_kind = ''     # 出1时分类 KILL/PHANTOM(★先记分类再清账, 顺序不可反)
        self.debug_log = None       # 可选：外部传 _debug_log，打 1Hz 状态行
        self._log_t = 0.0

    # ---------------- 配置（外部面板传入）----------------
    def set_miss_max(self, n):
        """面板「失帧换怪」帧数（vital_miss_max，2-20）：伤害通道连续多少轮全空才判死
        （本值只是面板原值入账处，对外判死取 empty_gate()：新怪档自动 +1贞，11-25 分档）
        （2026-11-23口径①：判死只看伤害数字，血条不参与）。"""
        with self._lock:
            try:
                self._miss_max = max(1, int(n))
            except Exception:
                pass

    def set_win(self, mon_win=None, match_fn=None):
        """面板「怪物关联窗」——2026-11-20 起【只管怪框算不算这一只的】(续框/池)。
        ★原 vital_win(血伤归一窗)/self_win(自归属半径)/y_up/y_dn(血伤带Y)四个参数整条删除:
          血伤不归属到某一只怪, 带子由喂入处按人物筛一次, 这里不收第二遍(用户定稿)。
        ★[2026-11-27 配对尺收口] match_fn: 注入"是不是同一只"的唯一形状算法(=combat_logic.in_lock_window),
          判死侧不再自己写一遍比法; 没注入时走同形兜底, 不另立第二套口径。"""
        with self._lock:
            if mon_win is not None:
                self._mon_win = max(0, int(mon_win))
            if match_fn is not None:
                self._same_box = match_fn

    def set_target(self, pos):
        """判定对象位置 (x,y) 或 None。窗过滤以它为中心。
        ★[2026-11-21 判死重大重定义] 换目标/锁点跳位【不再清任何账】——
        计贞复位只绑停窗(见 clear_strike/_roll_round), 这里只更新位置。"""
        with self._lock:
            try:
                np_ = (int(pos[0]), int(pos[1])) if pos else None
            except Exception:
                np_ = None
            # ★★[2026-11-19 根因修复] 旧写法"位置一变就清_empty_frames"是永不判死的根:
            #   _judge_pos/锁点每轮随YOLO框抖±几px → 每轮都被当"换目标"清零 → 空帧攒不到N。
            # ★★[2026-11-21 判死重大重定义] 上一版"超窗(真换怪)才清伤害账+空帧"也整条退役:
            #   账只要还绑"换锁事件", 就必被换锁抖/锁点跳位中途擦掉(20:43 风暴根洞);
            #   新语义下这里一个字都不碰账, 只把判定对象位置更新(供续框窗当中心)。
            #   锚本来就不在这里清(判定对象在锁点/最近一击间 500ms 来回切, 一抖锚就作废)。
            self._target_pos = np_

    def note_attack(self, now_ms=None):
        """★[2026-11-12 血伤时间门] 自己按下攻击键时调用，记录攻击时刻；
        持续按住期间外部每帧调用以保持窗内，松开后停止刷新。
        ★[2026-11-22 出1即结] 顺手给本轮记"检测到出手"(_r_atk): 判死计贞只认出手轮,
        这一下是哪一帧按的就记在哪一轮账上, 结算读轮旗不读现在的钟, 不漂移。"""
        now = self._now(now_ms)
        with self._lock:
            self._last_attack_t = now
            if self._round_t:
                self._r_atk = True

    def note_strike(self, now_ms=None, side=0):
        """★[2026-11-13 用户定稿·第五版] 主线【按下攻击键】时调用: 钉"首次出手"锚。
        已有锚就不动(连续点按不刷新), 所以锚=【本轮】的第一刀时刻(11-21 重定义: 一轮=
        一次停窗前的连续出手段, 不再等于"一只怪")。
        判死据此算: 出手后连续 empty_gate() 轮没有任何伤害数字 = 当假怪/死怪(第七版计贞; 11-25新怪档+1贞)。
        ★为什么不跟 set_target 联动复位: 判定对象 _judge_pos 会在"当前锁点"与"最近一击那只"
          之间按 500ms 反馈窗来回切, 一抖锚就作废 → 500ms 永远凑不满(历史上这么坏过两次)。
          ★[2026-11-21 重大重定义] 复位只由停窗清账驱动(_roll_round 见 1 秒没出手调
          clear_strike), 换锁/new_target 事件不再擦账。
        ★与 note_attack 分工: note_attack 每帧刷(喂血伤时间门), note_strike 只钉第一下。"""
        now = self._now(now_ms)
        with self._lock:
            if not self._strike_ms:
                self._strike_ms = now
                # ★[2026-11-17 第七版] 伤害计贞从【第一刀】起算: 首次出手清空贞计数。
                self._empty_frames = 0
                # ★[2026-11-22 出1即结] 重新开账=上一轮发布结论作废(正常300ms早已自然到期, 这里兜底)
                self._dead_pub_t = 0.0
                self._dead_pub_kind = ''
                self._dead_pub_frames = 0
                # ★[2026-11-20 用户定稿] 同一刻钉"本轮打的哪一侧"(第一刀那一下目标在人物左/右):
                #   之后血伤只认这一侧 —— 这就是替掉"归属到某一只怪"的唯一一把尺。
                try:
                    _s = int(side or 0)
                    self._side = 1 if _s > 0 else (-1 if _s < 0 else 0)
                except Exception:
                    self._side = 0

    def clear_strike(self):
        """★[2026-11-21 判死重大重定义] "本轮结束"的唯一清账出口: 清首次出手锚 + 贞计数
        + 侧 + 血伤分类账, 下一刀从头重新起算。由 _roll_round 在停窗(1秒没出手)关死时调用;
        ★主线"换目标"事件不再调它(那是 20:43 风暴根洞: 每次换锁把第一刀账擦掉,
        5贞永不计满 → 判死永不1 → 攻击永不停), 全项目清账只此一个触发。"""
        with self._lock:
            self._strike_ms = 0.0
            self._ever_hp = False     # ★[2026-11-21] 血伤账也绑本轮: 轮结束一起清, 不串下一轮
            self._ever_dmg = False
            self._side = 0            # 同侧尺由下一刀重新钉
            self._empty_frames = 0    # 贞计数随清账复位(原第七版"随换目标复位"已改绑停窗)

    def _dead_pub_on(self, now):
        """★[2026-11-22 出1即结] 判死结论是否还在对外保持期(一刀间隔 ATTACK_SLOT_MS)内。
        满贞出1当帧账已就地清, 对外靠这里发布的结论撑住; 到期当场收回, 无人手工清。须持锁调用。"""
        if self._dead_pub_t and (now - self._dead_pub_t) < ATTACK_SLOT_MS:
            return True
        if self._dead_pub_t:
            self._dead_pub_t = 0.0
            self._dead_pub_kind = ''
            self._dead_pub_frames = 0
        return False

    def _settle_dead(self, now):
        """★★[2026-11-22 用户定稿·出1即结] 满贞当帧 = 出1 = 本轮结束 = 就地结算。
        顺序不可反: 先把分类/贞数发布(_dead_pub_*), 再 clear_strike 清账——
        账先清则 dead_kind 现算恒 PHANTOM, KILL 的"扩大搜怪"与收势分岔全丢(实装前点名的坑)。
        结论保持一刀间隔(300ms): 出手门据此不放新起手=「输出1后停约300ms再新攻击」,
        门锁据此开门(is_empty 走发布值)。300ms 自然到期, 不新增计时。"""
        self._dead_pub_kind = 'KILL' if self._ever_dmg else 'PHANTOM'
        self._dead_pub_frames = int(self._empty_frames)
        self._dead_pub_t = float(now)
        self.clear_strike()

    def dead_pub_t(self):
        """★[2026-11-25 第四轮P01·用户批] 结论发布时刻只读对外口(ms; 0=没有结论挂着)。
        唯一用途=主线收势闩比对: 只取原始值, 不做到期作废——作废仍只发生在 _dead_pub_on
        被 is_empty/dead()/snapshot 当场调用处; 要拿"作废前"的时刻, 须在调 dead() 之前先取本值。
        不新增状态、不新增计时(第四轮§一P01: 键现成, 只是没对外)。"""
        with self._lock:
            return float(self._dead_pub_t)

    def strike_side(self):
        """★[2026-11-20 用户定稿·同侧一把尺] 本轮打的哪一侧: 1=右 -1=左 0=还没打过第一刀。
        喂入处(dt_main 血伤带)据此把【另一侧】的血伤挡掉: 另一侧掉血是别的怪的,
        不给这一侧续命, 否则永远停不下来。本函数只读数, 不做几何计算。"""
        with self._lock:
            return int(self._side or 0)

    def _within_strike_win(self, now):
        """命中时刻是否落在最近一次自己攻击后的 STRIKE_VITAL_WIN_MS 窗内。须持锁调用。
        ★★[2026-11-23 根因修复·真机12:56~12:57 90秒判死恒0实锤] 负差不是"没攻击"是【戳倒挂】:
          检测端喂的 now=抓帧时刻(_now_det), 喂数发生在识别处理完之后(~100-250ms); 主线按下
          恰好落在"帧已抓、数未喂"窗口内(攻击期间每刀都如此)→ now-按键戳 恒为负 →
          旧口径判成"本轮断了"→_roll_round 每按一下 clear_strike 擦一次账 → 空帧永远0/3、
          判死永不出1、收势正门0次(真机全部症状一次解释)。L2 旧卷按因果顺序喂戳(单调增),
          倒挂永不出现 → 仿真全绿而真机瘫痪。规矩: 窗判定只问间隔大小, 倒挂钳到0, 账不许被擦。"""
        _at = float(self._last_attack_t or 0)
        if _at <= 0:
            return False
        _gap = now - _at
        if _gap < 0.0:
            _gap = 0.0
        return _gap <= STRIKE_VITAL_WIN_MS

    def _in_attack_slot(self, now):
        """★[2026-11-22 用户定稿·出手节奏尺] 最近一刀间隔 ATTACK_SLOT_MS(300ms) 内按过攻击 = 在攻击。
        「有没有攻击不按秒算，按每个300MS算」「300MS 只要攻击了 1MS 也算攻击了」——按下即占满这一刀,
        按住期间 note_attack 每帧刷新所以恒真, 停手超过一刀就是没在攻击。
        数据源仍是攻击层自报的 _last_attack_t, 本函数不新增状态, 只定读取口径。
        ★与 _in_dead_watch(1秒) 各管各的: 300ms 管「这贞攻没攻击(计不计得着)」,
          1秒管「本轮断没断(结不结算)」。须持锁调用。"""
        _at = float(self._last_attack_t or 0)
        if _at <= 0:
            return False
        _gap = now - _at
        if _gap < 0.0:
            _gap = 0.0      # ★[2026-11-23 同上根因] 喂戳倒挂钳0——刚按下这一刀当然算"在攻击"
        return _gap <= ATTACK_SLOT_MS

    # ────────── ★[2026-11-26 刀16-A] 攻击双源: 自报账(A) × 真实按键(B) ──────────
    #   为什么必须双源(不是把账本修好就完事): 账本/注入只证明"我发出去了", 证明不了
    #   "游戏真收到并在按着"。代码自己就有三处铁证(按语义搜, 行号会漂):
    #     dt_main 连续反打段「挥砍硬直里方向键被游戏吞掉」(现约46426/2239/45979 三处同话)
    #     dt_main _send_win_key 文档串「实测吃keybd_event、SendInput单独发不动」(现约34025/33851)
    #     dt_main _flush_attack_before_action「攻击键压着时游戏里人物动不了跳不了」(现约38266)
    #   所以"按了没反应"是真实现象, 单源必漏 —— 本刀取"物理态为主", 降级链见 _real_key_on。

    def note_key(self, now_ms=None, up=None, physical=None, trust=None):
        """★真实按键事实【唯一入账口】(只记事实, 不算判定; 与 note_attack 的自报账分家)。
        写方只允许 dt_main 两处: _inject_key(每次真按下=注入档) 与 _combat_tick(每帧物理巡检档)。
        physical=True: 本条来自 GetAsyncKeyState 实扫; up=True: 本条是"松开"(松开不入账, 见 _real_key_on);
        trust=False: post 模式(PostMessage 投窗口)不更新全局异步键态, 物理档自动让位注入档。"""
        now = self._now(now_ms)
        with self._lock:
            if physical is not None:
                self._key_phys_trust = bool(trust)
                if bool(trust) and not bool(up):
                    self._key_phys_t = now     # 查到"正压着"→刷新实扫时刻
            elif up is not None:
                if not bool(up):
                    self._key_press_t = now    # 真按下→刷新注入时刻

    def _real_key_on(self, now):
        """★源B 真实按键新鲜度(两档证据取最新一刻, 第三档兜底), 判据与源 A 【严格对称】:
        A=「note_attack 落在 ATTACK_SLOT_MS(300ms) 内」, B=「真按键落在同一把 300ms 内」。
        ①phys 实扫到压着的最新时刻(post 模式不采信) ②inject _inject_key 真按下的最新时刻
        ③两档都从未有数据 → 返回 None, 由 attacking_pair 逐位退回 A(外部没接上也不凭空收紧)。
        ★为什么不看"按下晚于抬起"(我早先的写法, 自查废掉): 点按一抬起 B 就假, 而 A 还差近 300ms
          才过期 → 每一刀之间的缝都被判成"账本与真键不一致" → 正常打怪被误介入, 正是用户警告的
          「监控要稳和准, 不要正常打怪就去介入了」。抬起/松开状态由物理档表达就够, 不参与判据。
        ★负差钳真: 与 _in_attack_slot 的负差钳0 同规矩, 喂戳倒挂不许误判成"没在攻击"。"""
        _t = 0.0
        _src = 'none'
        if self._key_phys_trust and self._key_phys_t > _t:
            _t, _src = self._key_phys_t, 'phys'
        if self._key_press_t > _t:
            _t, _src = self._key_press_t, 'inject'
        if _t <= 0.0:
            self._key_src = 'none'
            return None
        self._key_src = _src
        _g = now - _t
        return True if _g < 0.0 else (_g <= ATTACK_SLOT_MS)

    def attacking_pair(self, now_ms=None):
        """★双源对账出口(供 dt_main 每帧取证 + 不一致处置):
        返回 (在不在攻击, A自报, B真键, B取源, A有B无已持续ms)。对外布尔仍只有 attacking 一个,
        这里只把两源摊开给日志, 不立第二把尺(B=None 时 _on 就是 A, 与旧口径逐位相同)。
        ★基准同 attacking(726): 优先 self._now_ms(feed 数据戳, 可离线单测), 所以 dt_main 调用请【不传戳】
          ——两条读取路径必须同一把尺, 否则日志里的 A/B 与真在用的 attacking 会对不上。"""
        now = self._now(now_ms) if now_ms is not None else (self._now_ms or (time.time() * 1000.0))
        with self._lock:
            _a = self._in_attack_slot(now)
            _b = self._real_key_on(now)
            _on = _a if _b is None else bool(_a and _b)
            if _a and _b is False:
                # 只在"A 说在打、B 说没按"时攒时长; 处置门槛由读取方取【一整槽 ATTACK_SLOT_MS】,
                # 不另造尺(11-12 教训: 窗口一清零永远攒不满 —— 所以这里只在两源真不一致时才起算/清零)。
                if not self._disagree_t:
                    self._disagree_t = now
                _dg = now - self._disagree_t
            else:
                self._disagree_t = 0.0
                _dg = 0.0
            return _on, _a, _b, self._key_src, _dg

    def reset_attack_clock(self):
        """★不一致处置唯一清口: A(账本)与 B(真键)长期对不上, 两边一起归零【从零重测】,
        不许带脏账继续判。只清"攻击时刻族"; 首刀锚/判死账属另一类(由 clear_strike 与停窗结算管),
        本刀不碰 —— 一类问题一次只解决一类。
        ★_key_src 不写归零标记: 它每次 _real_key_on 都会被重写, 写了也观测不到(不留无效状态)。"""
        with self._lock:
            self._last_attack_t = 0.0
            self._key_press_t = 0.0
            self._key_phys_t = 0.0
            self._disagree_t = 0.0

    def _in_dead_watch(self):
        """★★[2026-11-21 用户定稿·判死重大重定义第1条「停=清账」]
        "算不算还在攻击"全项目唯一一处口径, 只剩一条腿: 按下过攻击且仍落在
        现成血伤时间门 STRIKE_VITAL_WIN_MS(1000ms) 内(=最近一秒内出过手)。
        攻击时刻 _last_attack_t 由 note_attack 维护: 按下那一下钉一次, 按住期间每帧刷新,
        松手停止刷新后自动过期。
        ★旧腿①「打过第一刀(锚)就永远在判死」整条退役: 锚不清账就永远在 watch,
          计贞账变成悬账; 配合"换锁擦锚", 正是 20:43 风暴「锁着无框一直攻击永不计满」
          的根洞。新语义下锚(_strike_ms)只当"本轮开过账"的分类输入(KILL/PHANTOM),
          不再当入场闸。
        ★★[计贞复位=两条出口(2026-11-22 用户定稿)] ①满贞出1当帧就地结算(_settle_dead→clear_strike),
          结论对外再保持一刀间隔(300ms)后自然收回; ②最后一次出手满 1 秒没再出手 = 本轮断,
          _roll_round 自动清账(锚/贞/侧/伤害账一起)。停不管从哪条路来(松手/判死/转身停顿/换模块),
          都汇成"不再出手"一个现象, 不枚举停因、不新增机制。
        ★"有没有对象"不参与(用户原话); 本函数不自算新阈值: 1000ms 是 11-12 定稿的血伤时间门,
          不是新尺子。须持锁调用。"""
        return self._within_strike_win(self._now_ms or (time.time() * 1000.0))

    def _in_band(self, cx, cy, vital=False):
        """点(框中心)是不是【这只怪】的证据。须持锁调用。
        ★★[2026-11-20 用户定稿·血伤与对象解耦] vital=True 一律放行:
          血条/伤害【不归属到某一只怪头上】——「根本不用算到这个怪的哪一只头上」
          「框断了、锁断了, 跟实际攻击没有半毛钱关系, 有血伤你还是要攻击」。
          血伤要过的两道(人物血伤带 + 本轮那一侧)在喂入处按【人物】筛一次,
          再加本模块的时间门; 这里不再拿"判定对象"筛第二遍(旧归一窗/60px/血伤带Y 三条尺作废)。
        vital=False(怪框)仍要对象+「怪物关联窗」: 它管的是"给这只怪续框/进池", 与生死无关。"""
        if vital:
            return True
        t = self._target_pos
        if not t:
            return False
        try:
            w = int(self._mon_win or 0)
            if w <= 0:
                return True
            # ★★[2026-11-27 用户定稿·配对尺收口] 原写法 `|dx|+|dy| <= w` 是【横竖相加】, 等于把面板
            #   「怪物关联窗」那个方框的四个角切掉成菱形(正左右容到窗值, 斜45°只容 0.707×窗值);
            #   同贞锁侧 combat_core 吃的是【按框】(横差<=窗 且 竖差<=窗) → 斜向走位时这里在攒空帧
            #   (往判死/换怪走), 那边却判"还是同一只"在续坐标 = 用户说的"锁的和方向认定的不是一只"。
            #   形状算法由 dt_main 构造点注入(=combat_logic.in_lock_window), 本模块保持 11-10 定稿的
            #   零依赖; 未注入时走同形兜底, 绝不另立第二把尺。
            _fn = getattr(self, '_same_box', None)
            if _fn is not None:
                return bool(_fn((int(cx), int(cy)), t, win=w))
            return (abs(int(cx) - int(t[0])) <= w and abs(int(cy) - int(t[1])) <= w)
            # ★[2026-11-27 用户定稿·G13 已收] 取点全工程统一【脚底】(框底边 b[3]): 调用方 feed_monsters
            #   已改喂 int(_b[3]) —— 与决策层 combat_logic:269 `cy = y2`、群攻计数 dt_main:46620
            #   `_am_cy = _am_y2`、失帧账 combat_core:430「Y=框底边」同一口径, 不再差半个框高。
        except Exception:
            return False

    # ---------------- 输入（外部检测端喂）----------------
    def set_run(self, running):
        """运行闸：停机即清所有命中与空帧计数，避免残留框继续参与判活。"""
        with self._lock:
            self._running = bool(running)
            if not self._running:
                self._monster_t = self._hp_t = self._dmg_t = 0.0
                self._monster_n = self._hp_n = self._dmg_n = 0
                self._empty_frames = 0
                self._round_t = 0.0
                self._r_mon = self._r_hp = self._r_dmg = False
                self._seq_mon = self._seq_hp = self._seq_dmg = -1
                self._ever_hp = False
                self._ever_dmg = False      # ★[第五版] 伤害账一并清
                self._target_pos = None
                self._side = 0              # ★[2026-11-20] 同侧尺复位
                self._strike_ms = 0.0     # ★[第五版] 停机清首次出手锚, 下次重新算
                self._empty_frames = 0    # ★[第七版] 贞计数一并清
                # ★[2026-11-22 出1即结] 发布结论随停机一起收回, 不带进下次开机
                self._dead_pub_t = 0.0
                self._dead_pub_kind = ''
                self._dead_pub_frames = 0
                # ★[2026-11-22 用户拍板·停机必清攻击时刻]「点了停止, 任何东西都要清零, 特别是计数
                #   和按键压下去的东西」: 这列一直漏在停机清单外——停机后 300ms 内立刻点开始,
                #   会拿停机前那一刻误读"正在攻击"(门锁误关死、血伤窗记错刀)。本列唯一读方是
                #   _within_strike_win/_in_attack_slot 两把尺(全项目 grep 无外部读点), 清假=开机
                #   一切从"没攻过"重算, 正是停机语义; 历史无记录说它要留(不是防某 bug 的设计)。
                self._last_attack_t = 0.0

    def _roll_round(self, now):
        """若 now 已进入新检测轮：先结算上一轮空帧，再开新轮。须持锁调用。"""
        self._now_ms = now
        if self._round_t and (now - self._round_t) <= ROUND_TOL_MS:
            return  # 还是同一轮
        if self._round_t:
            # ★★[2026-11-21 判死重大重定义, 11-22 用户定稿改三条, 11-23 用户定稿·②入口补全]
            #   用户口径原话: 「判死就一种, 没有多种; 二个入口 ①累积五贞空伤害 ②打了一半中间停了1秒以上」
            #   —— 结论只有一个(出1)、动作只有一个(交收势), 差别只在哪个入口先到。
            #   ①断=最后一次出手起满 1 秒没再出手 = 本轮结束 → 开过账 = 出1(见下); 没开账 = 作废;
            #     (两次出手段间隔≤1秒=同一轮账延续: 3贞+停900ms+2贞=第5贞; 间隔>1秒=本轮已断, 直接判死);
            #   ②本轮开着: 当轮有伤害 → 贞清零; 没伤害且当轮检测到出手(一刀间隔300ms内) → +1;
            #     当轮没出手 → 一个字不碰(机制前提就是在攻击才生效, 没检测到攻击不算, 不是主动冻结);
            #     ★[2026-11-23口径①] 这里原为"血条或伤害任一→清零续命": 血条已从判死撤出, 只认伤害。
            #   ③贞数满 empty_gate()(11-25分档: 新怪=面板+1贞/打过的怪=面板值)当帧 = 出1 = 本轮结束 = 就地结算(_settle_dead:
            #     先发布分类/贞数, 再清账), 不再拖到满1秒尾才清——「出1就是一轮的结束」。
            #   ★旧"换锁/超窗(set_target)复位"整条退役: 账绑换锁事件必被擦(20:43 风暴根洞)。
            if not self._in_dead_watch():
                # ★★[2026-11-23 用户定稿·入口②] 打了一半、停满 1 秒 = 判死出1。
                #   旧写法此处只有 clear_strike(擦账不出1) → ②这条路永远不判死, 真机"空打很长时间"即此。
                #   ★不能裸改: _in_dead_watch 读 _last_attack_t(1000ms 现钟), 而 clear_strike 不清它,
                #     所以停手之后这条腿【每贞都会进】; 若在这里无条件出1, 结论保持期(300ms)会被
                #     每贞续命 → dead 恒1、攻击键恒松、永远换不了怪(=把"不停手"翻成"永远停手").
                #   闩用现成的 _strike_ms(本轮开过账=打过刀): _settle_dead 内部 clear_strike 会把锚清零,
                #     故一次停手只出一个1; 压根没开账(走近段/已结算后)照动作废, 与 is_empty 文档
                #     "本轮没开账→不判死"同一条尺, 不新增判据、不新增计时。
                if self._strike_ms:
                    self._settle_dead(now)     # ②停手满1秒 = 本轮结束 = 出1(先发布分类/贞数, 再清账, 顺序不可反)
                else:
                    self.clear_strike()        # 没开账就断: 本轮作废, 幂等(全项目清账仍只此一处触发)
            elif self._r_dmg:
                self._empty_frames = 0         # ★2026-11-23口径①: 只有伤害续命——这贞有伤害→清零(迟到的伤害也是本轮证据); 血条不参与判死(_r_hp只喂松手/首攻侧)
            elif self._strike_ms and self._r_atk:
                # 本轮开过账且本轮检测到出手(轮旗) → 记一笔打空。没出手/已结算的轮不碰账(②)。
                self._empty_frames += 1
                if self._empty_frames >= self.empty_gate():   # ★11-25 门限走唯一算点 empty_gate()(新怪+1贞)
                    self._settle_dead(now)     # ③满贞: 先发布结论, 再就地清账
        self._round_t = now
        self._seq += 1          # ★[2026-11-11 统一口径] 进入新一轮, 轮序号+1(新鲜度按轮数判)
        self._r_mon = self._r_hp = self._r_dmg = False
        # ★[2026-11-22 出1即结] 开轮默认: 开轮时刻还落在上一刀的300ms内=这轮接着算出手轮
        #   (按住段每帧 note_attack 会再记真; 中途才按的那下记在按它的那轮, 见 note_attack)
        self._r_atk = self._in_attack_slot(now)

    def feed_monsters(self, monsters, now_ms=None):
        """怪表（YOLO 识别结果）。★只把「怪物关联窗」内的真检出记为当轮有怪证据(_r_mon)。
        ★[2026-11-18 第八版三源] 怪框现在是判活三源之一(怪+血+伤皆无才计贞); 置 _r_mon,
          由轮结算续命, 本处不直接动 _empty_frames。"""
        now = self._now(now_ms)
        try:
            boxes = list(monsters or ())
        except Exception:
            boxes = []
        with self._lock:
            self._roll_round(now)
            self._last_data_t = now
            self._monster_n = len(boxes)
            if boxes:
                self._monster_t = now
                for _b in boxes:
                    try:
                        # ★★[2026-11-27 用户定稿·G13 取点统一"脚底"] 怪Y 取框底边 b[3], 不再取垂直中心:
                        #   参照点本身(_target_pos ← combat_core:580 _judge_pos/_bl)是脚底系;
                        #   决策层选怪 combat_logic:269 `cy = y2`、群攻计数 dt_main:46620 `_am_cy = _am_y2`
                        #   (注释原文「怪脚Y-人脚Y」)、失帧账 combat_core:430「Y=框底边」全是脚底。
                        #   唯独这里取中心 → 同一只怪竖直方向恒差半个框高, 框在眼前也配不上,
                        #   白攒空帧把正在打的怪推向判死(用户报的"打着打着当空怪换掉"的其中一条腿)。
                        if self._in_band((int(_b[0]) + int(_b[2])) // 2, int(_b[3])):
                            self._r_mon = True
                            self._seq_mon = self._seq   # ★统一口径: 记录命中所在轮序号
                            break
                    except Exception:
                        continue

    def feed_hp(self, hp_boxes, now_ms=None):
        """血条命中框 (x,y,w,h)。★[2026-11-20 用户定稿] 喂进来的血伤不再算到某一只怪头上:
        能到这里都已经过【人物血伤带 + 本轮那一侧】筛选, 本模块只再过一道血伤时间门。"""
        now = self._now(now_ms)
        try:
            boxes = list(hp_boxes or ())
        except Exception:
            boxes = []
        with self._lock:
            self._roll_round(now)
            self._last_data_t = now
            self._hp_n = len(boxes)
            nd = 0
            for _b in boxes:
                try:
                    # ★[2026-11-20 血伤与对象解耦] 不再问"这根血条是不是这只怪的"(归属整条作废):
                    #   带子与同侧在喂入处按人物筛过一次, 这里只剩血伤时间门。
                    if self._within_strike_win(now):
                        nd += 1
                except Exception:
                    continue
            if nd > 0:
                self._hp_t = now
                self._r_hp = True
                self._seq_hp = self._seq     # ★统一口径: 记录命中所在轮序号
                self._ever_hp = True         # 曾见血条: 只进诊断快照(ever_hp); 判死分类不认它, 只认掉过伤害=_ever_dmg
                # ★[2026-11-23 用户口径①] 血条退出判死: _r_hp 仍置真, 但只喂 has_hp/hit_this_round
                #   (首攻目标与松手侧那把"血伤"尺); 判死结算(_roll_round/_effective_empty)只看
                #   _r_dmg, 血条不再清贞续命。原"第八版三源续命"注释随旧口径一并作废。

    def feed_dmg(self, now_ms=None, hit=False, dmg_boxes=None):
        """伤害数字。★[2026-11-20] 口径与血条同一条: 人物血伤带+同侧已在喂入处筛过,
        这里只过按下攻击 1s 时间门; 不再按"血伤关联窗"归属到某一只怪。"""
        now = self._now(now_ms)
        boxes = None
        if dmg_boxes is not None:
            try:
                boxes = list(dmg_boxes or ())
            except Exception:
                boxes = []
        with self._lock:
            self._roll_round(now)
            self._last_data_t = now
            if boxes is not None:
                nd = 0
                for _b in boxes:
                    try:
                        # ★[2026-11-20 血伤与对象解耦] 同 feed_hp: 只过时间门, 不算归属。
                        if self._within_strike_win(now):
                            nd += 1
                    except Exception:
                        continue
                hit = nd > 0
            self._dmg_n = 1 if hit else 0
            if hit:
                self._dmg_t = now
                self._r_dmg = True
                self._seq_dmg = self._seq    # ★统一口径: 记录命中所在轮序号
                self._ever_hp = True
                self._ever_dmg = True        # ★[第五版] 本轮目标掉过伤害 → 分类才算 KILL
                self._empty_frames = 0       # ★[2026-11-23口径①] 伤害=判死唯一生死证据: 当帧续命清零; 血条/怪框不续命

    # ---------------- 判定（唯一口径，只在这里算）----------------
    def empty_gate(self):
        """★★[2026-11-25 用户定稿·空打分档] 判死/空打共用的【有效门限贞数】, 全工程只在这里算:
        本轮【没掉过伤害】(_ever_dmg=False)=新怪 → 面板「失帧换怪」+1贞(首刀出血伤慢, 多宽限一贞);
        本轮【掉过伤害】(_ever_dmg=True )=打过的怪 → 面板值原样。
        判据取现成的 _ever_dmg(写点只有 feed_dmg 命中一处), 与 KILL/PHANTOM 分类同一把尺, 不另造口径;
        停手满1秒出1 时 clear_strike 把 _ever_dmg 清零 → 隔一秒再打自动又算新怪, 不新增状态字段。
        ★不会误判死: 掉伤害那一帧 :501 置真 与 :502 空帧清零 是同函数相邻两行,
          门限由 N+1 收回 N 的同时账已归零, 不存在"账攒满5、门限一收立刻出1"的路径。
        调用方(408/643 两处比较、combat_core 起手资格、snapshot 回显)一律取本值, 不许各自再算。"""
        with self._lock:
            return int(self._miss_max or 1) + (0 if self._ever_dmg else 1)

    def _read(self):
        with self._lock:
            now = self._now_ms
            return dict(run=self._running, now=now,
                        mt=self._monster_t, ht=self._hp_t, dt=self._dmg_t,
                        seq=self._seq, smon=self._seq_mon, shp=self._seq_hp,
                        sdmg=self._seq_dmg,
                        mn=self._monster_n, hn=self._hp_n, dn=self._dmg_n,
                        last=self._last_data_t, miss_max=self.empty_gate(),
                        empty=self._empty_frames)

    def _effective_empty(self):
        """已结算空帧 + 当前轮实时空帧。★[2026-11-22 用户定稿] 当前轮要算"空"也须满足同一前提:
        本轮开过账(打过第一刀) 且 当轮检测到出手(一刀间隔300ms内) 且 当轮无伤害 —— 
        没检测到攻击的轮本来就不算(机制前提就是在攻击才生效), 显示口径与结算口径同一条尺。
        须持锁。"""
        e = int(self._empty_frames)
        if self._strike_ms and self._round_t and not self._r_dmg \
                and self._r_atk:
            e += 1
        return e

    @staticmethod
    def _now(now_ms):
        return float(now_ms if now_ms is not None else time.time() * 1000.0)

    def _round_true(self, d, key):
        """★[2026-11-11 统一口径] 本轮真命中：该通道最后命中所在轮序号与当前轮相差 ≤
        ROUND_FRESH_ROUNDS(=1轮)。不再用毫秒新鲜窗——见过一次就 1.5 秒算真的时代结束。"""
        try:
            _s = int(d[key])
        except Exception:
            return False
        return _s >= 0 and (int(d["seq"]) - _s) <= ROUND_FRESH_ROUNDS

    # ---------------- 输出（别处只读）----------------
    @property
    def round_monster(self):
        d = self._read()
        return d["run"] and self._round_true(d, "smon")

    @property
    def hit_this_round(self):
        """本轮「血伤关联窗」内是否有血伤证据（血条或伤害）。松手/继续攻击只看这个。
        ★[2026-11-23] 这是松手/首攻侧的尺, 不是判死尺——判死只看伤害, 见 _roll_round。"""
        with self._lock:
            return bool(self._running and (self._r_hp or self._r_dmg))

    @property
    def round_hp(self):
        d = self._read()
        return d["run"] and self._round_true(d, "shp")

    @property
    def round_dmg(self):
        d = self._read()
        return d["run"] and self._round_true(d, "sdmg")

    @property
    def has_monster(self):
        d = self._read()
        return d["run"] and self._round_true(d, "smon")

    @property
    def has_hp(self):
        d = self._read()
        return d["run"] and self._round_true(d, "shp")

    @property
    def has_dmg(self):
        d = self._read()
        return d["run"] and self._round_true(d, "sdmg")

    @property
    def has_target(self):
        """怪/血条/伤害任一在新鲜窗内 = 还有目标。"""
        d = self._read()
        if not d["run"]:
            return False
        return self._round_true(d, "smon") or self._round_true(d, "shp") \
            or self._round_true(d, "sdmg")

    @property
    def round_hit(self):
        """本轮任一通道真命中（不含保持），巡游门 fresh 口径用。"""
        d = self._read()
        if not d["run"]:
            return False
        return self._round_true(d, "smon") or self._round_true(d, "shp") \
            or self._round_true(d, "sdmg")

    @property
    def raw_counts(self):
        """★[2026-11-11 用户「是哪个就写哪个」] 最近一次真实检出的原始个数
        (怪物, 血条, 伤害)。日志写"识别到什么"只读这个:
        不用 round_*(1.5秒新鲜窗, 见过就一直算真 → 三项恒全上), 免得日志失真。
        判定仍走 round_*/has_*, 这里只供显示。"""
        d = self._read()
        if not d["run"]:
            return (0, 0, 0)
        try:
            return (int(d["mn"] or 0), int(d["hn"] or 0), int(d["dn"] or 0))
        except Exception:
            return (0, 0, 0)

    @property
    def attacking(self):
        """★[2026-11-22 用户定稿·口径修订] "此刻是不是在攻击"对外唯一只读值, 全项目这一处:
        按【一刀间隔】算(ATTACK_SLOT_MS=300ms 内按过攻击=在攻击), 不再用 1 秒糊——
        「有没有攻击不是按秒算, 按每个300MS内来算」。供门锁 dt_main._lock_frozen 等外部只读。
        ★"本轮断没断(结不结算)"是另一把尺: _in_dead_watch(1秒), 两把尺各管各的不混用。
        ★[2026-11-26 刀16-A] 这把尺加第二个来源: A(攻击层自报账) ∧ B(真实按键) ——
        光"我以为我在打"不算, 还得"键真的在按着"。B 三档降级见 _real_key_on;
        外部没喂 B 数据时(_key_src='none')逐位等于旧口径, 不凭空收紧也不凭空放宽。"""
        with self._lock:
            return self.attacking_pair()[0]

    @property
    def is_empty(self):
        """★★[2026-11-23 用户定稿·口径①] 死没死全项目只看这一个数, 而它只认伤害数字:
        「判死只看伤害数字的有无——只要没有伤害，哪怕血条挂着、怪在那里也要判死」。
        - 停机 → True(没在跑, 谈不上打不打);
        - 本轮没开账(结算后/停窗后/走近段还没出过手) → False(不判死; "起手要对象"归出手门, 不归判死);
        - 打过 → 连续 empty_gate()【检测到出手的】检测轮 伤害数字全无(11-25分档: 新怪=面板+1贞/打过的怪=面板值)
          → 出1=本轮结束=当帧就地结算(11-22定稿); 结论对外保持一刀间隔(300ms)——期内本值仍 True,
          到期自然收回。没检测到出手的轮不计数: 攻击了没血伤 ≠ 没攻击没血伤(用户原话)。
        ★原"没有判定对象→True(IDLE)"整条删除: 那是把"没锁到怪"冒充成"打死",
          还让攻击侧误以为"判死要有对象"。真机 13:34:53 dead=1 kind=IDLE 就是这么来的。
        ★面板「失帧清怪」(怪物那个)仍不参与判死——它管锁点框的防抖消失(刀1 _lock_miss_run)。"""
        d = self._read()
        if not d["run"]:
            return True
        with self._lock:
            now = self._now_ms or (time.time() * 1000.0)
            if self._dead_pub_on(now):
                return True         # ★[2026-11-22 出1即结] 账当帧已清, 结论保持一刀间隔(300ms)内仍为真
            if not self._in_dead_watch():
                return False        # ★[2026-11-21 重定义1] 停窗=本轮已结束(账已清): 不计贞不判死
            if not self._strike_ms:
                return False        # ★[2026-11-22] 本轮没开账(结算后/还没第一刀): 没出手的轮不计, 防虚报1
            # 活账+当贞实时一笔(同一把出手尺, 见 _effective_empty): 满贞当帧立刻见 1, 不等下一轮结算
            return self._effective_empty() >= self.empty_gate()   # ★11-25 与结算口同一算点, 不许各写各的

    @property
    def dead_kind(self):
        """判死分类（只在 is_empty=True 时有意义）——★[2026-11-20] 只剩两类:
        KILL    = 本轮【掉过伤害数字】→ 真打死(走"打完扩大范围搜下一只");
        PHANTOM = 打过第一刀但从头到尾没有一条伤害 → 空怪/打不动的点(用户「当假怪处理」)。
        ★原 IDLE(没有判定对象)整类删除: 判死不认对象, "没锁到怪"不是"死", 那是选怪侧的事;
        ★原 LOST(没出手也没伤害)不可能再出现——没打第一刀根本进不了判死。
        ★为什么不用 _ever_hp(见过血条就算KILL): 血条只证明"那是只怪", 不证明"我打到了"。
          实测假血条常年挂着, 用它的后果是"打不动的假怪"被分类成 KILL →
          走【打死】那条(0.3~1.5s 后扩大寻怪范围)而不是当假怪处理, 方向完全错。"""
        if not self.is_empty:
            return ''
        with self._lock:
            if self._dead_pub_kind:
                # ★[2026-11-22 出1即结] 账已就地清(血伤账清零), 分类读发布那一刻定好的值,
                #   不再现算——现算会把 KILL 恒误读成 PHANTOM("扩大搜怪"就丢了)。
                return self._dead_pub_kind
            return 'KILL' if self._ever_dmg else 'PHANTOM'

    def dead(self, now_ms=None):
        """★★[2026-11-23 用户定稿·口径①] 对外唯一判死值, 语义="伤害单通道计贞":
          1 = 【该停手】—— 打过第一刀后连续 empty_gate()轮 伤害数字全无(11-25分档: 新怪+1贞);
          0 = 【还在掉伤害 / 还没起算】—— 本轮有伤害当帧续命, 或还没打过第一刀。
              攻击侧据此继续按住; 没有判死就一直打。
              ★★[2026-11-20 契约] 攻击模块收到 1 必须松手, 输 10 次松 10 次, 不管此刻有没有
                对象、锁断没断、那一下是按住态还是点按态。
              具体是哪一种【只看 dead_kind】, 两类各有各的收尾:
                KILL    = 本轮掉过伤害数字 → 真打死(走"打完扩大范围搜下一只")
                PHANTOM = 打过但从头到尾没一条伤害 → 空怪/打不动的点(当假怪处理, 不回头)
          0 = 还能打 → 攻击模块可以按。
        ★想按"真打死"做事(扩大寻怪范围/记一次打死)只认 dead_kind=='KILL',
          绝不再拿 dead()==1 当"死了"用 —— 11:13 真机就是这条混用把"没对象"显示成"判死=是 空帧96/3"。
        ★什么时候再按不归本模块：攻击模块自己等"射程内有怪检出"，那是它那一侧的事；
          身体走到哪归巡路。本模块只出这一个数，不按键、不管移动、不判怪的真假。
        ★输出节拍 DEAD_OUT_MS(50ms)：50ms 内重复调用返回同一个值——检测约 100ms 一轮,
          主循环每帧都来问，不许出现"这帧1下帧0"的抖(抖一次就是一下空挥)。
        ★判据只走 is_empty 这一套(RLock 重入复用)，本函数不再另算第二套生死口径。"""
        now = self._now(now_ms)
        with self._lock:
            if self._dead_t and (now - self._dead_t) < DEAD_OUT_MS:
                return int(self._dead_val)
            self._dead_t = now
            self._dead_val = 1 if self.is_empty else 0
            return int(self._dead_val)

    def snapshot(self):
        """只读快照（诊断/日志用），不含可变引用。"""
        d = self._read()
        with self._lock:
            # ★[2026-11-22 出1即结] 结论保持期内账已清(活账=0), 文案读发布时的贞数
            # ★[2026-11-23 根因刀·显示口径归零顺序] 先走 _dead_pub_on 让到期结论【当场作废】再读——
            #   旧写法直接读 _dead_pub_t, 而作废只发生在 is_empty/dead() 被读时: 保持期已过、
            #   无人问判死的帧里, 面板会拿着发布残留的旧贞数显示"空帧=3 判死=否"(账不清反报满)。
            #   倒挂卷停手段实锤(尾账3/判死否)。显示与判定必须同一次过期、同一本账。
            _now_snap = self._now_ms or (time.time() * 1000.0)
            eff_empty = self._dead_pub_frames if self._dead_pub_on(_now_snap) \
                else self._effective_empty()
        return {
            "running": d["run"],
            "has_monster": self._round_true(d, "smon"),
            "has_hp": self._round_true(d, "shp"),
            "has_dmg": self._round_true(d, "sdmg"),
            "has_target": self.has_target,
            "is_empty": self.is_empty,
            "dead_kind": self.dead_kind,
            "hit_round": self.hit_this_round,
            "ever_hp": bool(getattr(self, '_ever_hp', False)),
            "round_hit": self.round_hit,
            "empty_frames": eff_empty,
            "miss_max": d["miss_max"],
            "raw_n": {"monster": d["mn"], "hp": d["hn"], "dmg": d["dn"]},
            "data_age_ms": int(d["now"] - d["last"]) if d["last"] else -1,
        }

    def log_tick(self):
        """可选 1Hz 状态行（外部主循环每帧调，内部自己限频）。"""
        if not callable(self.debug_log):
            return
        now = time.time() * 1000.0
        if now - self._log_t < 1000.0:
            return
        self._log_t = now
        try:
            s = self.snapshot()
            def _cn(v):
                return "是" if v else "否"
            _rn = s["raw_n"] or {}
            # ★[2026-11-14 用户「输1就是死了, 你改成了 是, 同步一下」] 判死必须带分类:
            #   旧日志"判死=是 空帧=96/3"其实是 IDLE(根本没对象), 看的人当成"死了96贞"。
            #   1 的四类: KILL=真打死 PHANTOM=空怪 LOST=目标丢失 IDLE=没对象。
            self.debug_log("[目标状态] 有目标=%s 判死=%s(%s) 空帧=%d/%d 本轮命中=%s 怪%d 血条%d 伤害%d 数据龄=%d毫秒"
                           % (_cn(s["has_target"]), _cn(s["is_empty"]),
                              str(self.dead_kind or '-'),
                              s["empty_frames"], s["miss_max"], _cn(s["round_hit"]),
                              int(_rn.get("monster", 0) or 0), int(_rn.get("hp", 0) or 0),
                              int(_rn.get("dmg", 0) or 0), s["data_age_ms"]))
        except Exception:
            pass
