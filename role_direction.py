"""角色方向（RoleDirection）—— 独立功能模块·独立线程。

【这个模块干什么】全程序关于"方向"的唯一出口：角色朝哪边、该往哪边转、要不要转、
方向与按键怎么换算，全部只在本文件里算一次；其它代码只许读结果，不许自己再算第二套。

【判定优先级，用户2026-11-07定稿，顺序不许改】
  1) 脸：识别到脸且分数 > FACE_MIN_SIM，且在 FACE_TRUST_MS 内 → 以脸为准。
     每识别一次脸都会把结果（分数+方向）写进本模块，作为初始值。
  2) 方向键（脸找不到，或脸相似度 ≤ FACE_MIN_SIM）：
       - 同一方向持续按住 ≥ KEY_HOLD_MS_ANY(100ms)：任何状态都采纳；
       - 当前不在攻击状态、按住 ≥ KEY_HOLD_MS_IDLE(65ms)：也采纳。
     这两条的值可以直接覆盖第 1 条留下的值（脸已经不可用，覆盖是应该的）。
  3) 都没有 → 输出"最后已知方向"(记忆)。记忆由第 1、2 条不断改写, 它【就是】本模块对外的那个值。
     ★[2026-11-21 用户「全部只看方向模块的输出值，不用管脸和记忆」] 本条原写「记忆不得作为转向或
     出手依据 / 没脸没键就等着」——那道资格闸正是"锁了不打"的根因(真机 16:52 那 15 秒 左/右键按下
     0 次、拦刀 37 次), 已摘除。现在只有 value=0(连记忆都没有=开机至今从没认向过)才等。

【输入的真相来源】
  - 脸：dt_main 每次识别到脸调一次 feed_face（唯一喂点）。
  - 键：所有机制（巡路/战斗/掉台/平台/原地/跳）按下或松开方向键，都调 key_down/key_up，
        本模块自己维护"按着哪些键、按了多久"。不许再喂"意图方向"这种二手数据。
  - 攻击态：set_attacking。
  - 目标：set_target(tx, px)，用于算"该往哪边转"。

【转向（用户2026-11-11定稿；★2026-11-26 用户点名解封重造：「要分开，按住和检测，不能混在一起，要按完后再检测」）】
  - 每发=【点按段+检测段】两拍，严格分离——旧模型"按着键期间每帧看脸"，按住转身时人物在跑动、
    脸分恒 0.43~0.48 够不到 0.6（真机 13:29:06~20 转 6 发耗 14 秒的根因），自今按与测分家：
      点按段 TURN_TAP_RANGE(70~90ms，用户令「写-就是随机」→【每发区间随机】)：松攻击/松左右→按住目标方向→满时【松键】；
      检测段 TURN_DETECT_MS(上限100ms，用户 11-26 方案要求：「转完后检测时间最长100MS 只要检测到了立马开始打怪，
        不需要一定要等完一百MS」→窗内任何一张合格新脸到=当帧判成立即恢复，不干等满窗)：
        松键站定后到达的【新脸】分≥FACE_MIN_SIM 且方向=目标 → 本发成，当帧恢复出手。
  - 成功：松键出手，TURN_COOL_MS(1000ms) 冷却内不再转（11-11 定稿保留）。
  - 检测窗用尽没确认 → 记 1 发(_turn_try)，下一发重新点按+检测（用户「没有成功后检测完后再转一次」）；
    非攻击(soft)：一发不成即放手当已好，不重试（沿 11-11「非攻击超时放手」原语义）。
  - ★连败止境 TURN_WAIT_LIMIT(5)（用户 11-26「5次不成功就报警 等人工来处理 报警加写上日志异常」）：
    攻击触发连败满 5 发 → 【报警】(行为栏+异常栏各一条, 带目标/脸分/次数) + 【停转待人工】(_turn_alarm
    锁存, 期间不出手也不转身, 脚本不停·用户「不停止运行」)。解锁=换目标/清锁(abort_turn 既有唯一口)后重新数。
  - ★历史止境说明（11-21 记录保留）：当年封顶拦的是"转不过去时无限次【加长按住】方向键→人被带出台边
    + 同方向长按是防脚本特征"。11-26 改点按制后两患结构性消失；连败 5 发即报警停转，不存在无限点按流。
  - 按压/次数旧档(900/1350/3000×8 阶梯、10 发上限、N+2 起检延后)已整段作废删除，勿按旧词找码。

【边界】本模块不读 dt_main 的任何字段、不键鼠、不截图、不写盘；线程只做判定，
崩溃也只影响自己（线程里全部 try 包住，不会把主程序带崩）。

【封条 · 2026-11-21 用户「方向模块好了，打上封条」】
  本模块到此定稿。未经用户点名，内部逻辑与阈值一律不动，含：脸/键/记忆三层与它们的先后、
  0.60/0.45 两条分数、1200ms 脸窗、100/65ms 按键窗、贴身 10px 死区、转身成功"只认新脸"。
  ★2026-11-26 用户点名解封【仅转向段】重造为两段制(见头部【转向】)：旧"900×1.5 按压阶梯、10 发止境"
  作废，新口径=点按 70~90ms 随机 + 检测 100ms 封顶 + 连败 5 发报警停转待人工；其余封项(三层先后/
  两分数线/脸窗/键窗/死区/只认新脸)一字未动。
  ★[2026-11-27 用户「检测是100MS封顶 不是300」] 上面这行的"300ms"是当年手误: 实装常量自始至终是
  TURN_DETECT_MS=100.0(见下方阈值区), 头部【转向】段第29行也写的100ms封顶——三处只这一处没落, 现改齐。
  纯文案订正, 不动任何数值/逻辑/判定。
  对外只有一条口径：别的模块【只读输出值 value】（要汉字就读 value_cn / word_of），
  不读 source 去分脸/键/记忆，更不许自己再算一份人物朝向（用户 11-21 定为永久口径）。
  已按这条收口的三处：should_turn、_inplace_turn_check、_inplace_cast（提交 7867e9dd）。
  今后要动本文件，先按第 14 规：再三确认分析 + 提出申请，批了才动。
"""

import threading
import random
import time

MODULE_NAME = "角色方向"

# ---- 阈值（用户2026-11-07 / 2026-11-11 定；要调就只改这里）----
FACE_MIN_SIM = 0.60         # 脸采信线
FACE_DROP_SIM = 0.45        # 脸丢弃线：中间带沿用上一次来源（防来源一秒翻一次）
FACE_TRUST_MS = 1200.0      # 脸新鲜窗口（毫秒；实测脸龄常到 770ms）
KEY_HOLD_MS_ANY = 100.0     # 攻击中：同向按住≥此值算一次转向
KEY_HOLD_MS_IDLE = 65.0     # 非攻击：同向按住≥此值算一次转向
LOOP_MS = 50.0              # 本线程判定周期（毫秒）

# ---- 转向（用户2026-11-11定稿；★2026-11-26 用户点名解封重造，全参数见头部【转向】段）----
# ★[2026-11-27晚 封存说明] 本尺唯一读者是 should_turn(下方"后摇静置段"), 而 should_turn 在用户
#   「朝向状态机停用」定稿后已无任何调用点(全工程 grep 只剩注释提及) → 本尺实际失效。现役前摇尺
#   = dt_main.ATTACK_FACE_PRE_LAG_MS = 30(用户当晚「停攻击松攻击键+30MS后+转向」, 50→30 以本轮为准)。
#   此处保留不删: 规矩17 要求删码前先查用途, 本常量属被主动停用的状态机遗产, 若日后复活状态机
#   需一并复活它 —— 但绝不允许两头各留一把不同值的前摇尺同时生效。
TURN_ATK_LAG_MS = 50.0          # ★[2026-11-27 用户方案要求第1条] 转向前静置(攻击后摇等待)：起转那一帧主线做完「关攻击模块/松攻击/松方向键」后，先站这么久【不按转身键】再进点按段。用户原话「停攻击松键后 攻击会有一点后摇 所以会转不过去…松攻击松方向键后+50MS再转向」。★命名说明: dt_main:2357 另有一个 TURN_SETTLE_MS=300, 那是【转身后】不采信旧脸的窗, 与本常量方向相反, 故本常量避开同名(已挂账: 两名易混, 待用户定是否一并改名)
TURN_TAP_RANGE = (70.0, 90.0)   # 点按段：每发按压时长【区间随机】(用户「70-90MS」「写-就是随机」)，同捡物50~90ms笔法
TURN_DETECT_MS = 100.0          # 检测段【上限】(用户 11-26 方案要求:「转完后检测时间最长100MS 只要检测到了立马开始打怪，不需要一定要等完一百MS」): 窗内任何一张"分≥0.6且方向=目标"的新脸到=当帧判成立即恢复, 100ms 只是"这发败"的封顶不干等。脸帧由人物线程随截图帧出(忙档实测 20~45ms/帧, 100ms≈2~5张脸机会)。★怪检测窗11-26起也只剩攻击/移动两态(站定档已删), 本窗与那把尺无关。
TURN_WAIT_LIMIT = 5             # 连败满此发数 → 报警+停转待人工（用户「5次不成功就报警 等人工来处理」；换目标/清锁自动解锁重数）
TURN_COOL_MS = 1000.0           # 转向成功后，这么久之内不再转（11-11 定稿保留）
#   ★旧按压阶梯 TURN_BASE_MS/TURN_GROW/TURN_FLAT_FROM_TRY/TURN_FLAT_MS/TURN_MAX_TRY 已整删(11-26)，勿按旧词找码。
DEAD_PX = 10.0              # 贴身死区：|X差|≤此值不分左右

# 来源标记（输出用）
SRC_FACE = "脸"
SRC_KEY = "方向键"
SRC_MEM = "记忆"
SRC_NONE = "无"

# 转向状态（should_turn 的返回值）
ST_TURN = "turn"
ST_OK = "ok"
ST_WAIT = "wait"

# ★[2026-11-11 用户定稿] 角色方向的【中文输出词】也由本模块唯一提供:
#   1=右 / -1=左 / 0=未知。别处(日志/面板)一律直接读 RoleDirection.value_cn / word_of,
#   ★不许再自己把数字 1/-1 换算成「右/左」, 也不许另起一套词形(模块独一性)。
# ★[2026-11-11 14:2x 用户定稿] 日志里的朝向词改成重复 8 个字(「左左左左左左左左」/
#   「右右右右右右右右」), 一眼可见; 比对处(logger_hub._dir_rel)都只取首字符, 不受影响。
_CN_DIR = {1: "右" * 8, -1: "左" * 8, 0: "未知"}

# 方向键码（Win32 VK）：左 0x25 / 右 0x27
VK_LEFT = 0x25
VK_RIGHT = 0x27
_VK_DIR = {VK_RIGHT: 1, VK_LEFT: -1}
_DIR_VK = {1: VK_RIGHT, -1: VK_LEFT}


def _dir_int(v):
    """把各种写法统一成 1=右 / -1=左 / 0=未知（None/''/'?'/0 都算未知）。"""
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        try:
            i = int(v)
        except Exception:
            return 0
        return 1 if i > 0 else (-1 if i < 0 else 0)
    s = str(v).strip().lower()
    if not s:
        return 0
    if s.startswith("r") or s in ("right", "→", "1"):
        return 1
    if s.startswith("l") or s in ("left", "←", "-1"):
        return -1
    return 0


# ★[2026-11-18 真机crash实锤] crash.log 10:54:50 dump 同时挂着 4 个 role_direction._loop 线程
#   (设计=全进程唯一实例唯一线程)。重复初始化会再造实例+旧线程永不回收——多线程并发吃同一批
#   帧/共享态, 是本仓慢性 access violation 的头号温床。收口: 进程级单例工厂 get_shared()。
# ★★[2026-11-20 F1·用户批准] 单例工厂补锁: 原 `if _SHARED[0] is None` 无锁, 两根线程同时
#   跑进 engine.__init__ 会各造一个实例(各带一根 _loop)——这正是 11-20 02:02 crash dump 里
#   同刻挂着【两根】 role_direction._loop 的唯一代码内成因。唯一性归本模块自守, 不外推到调用方。
_SHARED = [None]
_SHARED_LOCK = threading.Lock()


def get_shared():
    """全进程唯一 RoleDirection: 第一次构造, 之后返回同一对象(同一根线程)。带锁防并发双造。"""
    with _SHARED_LOCK:
        if _SHARED[0] is None:
            _SHARED[0] = RoleDirection()
        return _SHARED[0]


class RoleDirection(object):
    """角色方向判定器。外部喂数据，内部算，结果读 value/source/snapshot/should_turn。"""

    def __init__(self):
        self._lock = threading.Lock()
        # 脸（每次识别覆盖=初始值）
        self._face_dir = 0
        self._face_score = 0.0
        self._face_t = 0.0
        # 按键：vk -> 按下时刻ms（按着才有条目）
        self._keys = {}
        self._key_attacking = False
        # 目标（tx, px）
        self._tgt = None
        # 输出（成对写，读方一律走 snapshot/value_cn）
        self.value = 0
        self.source = SRC_NONE
        # 记忆：上次确定过的方向（脸有效→脸；键被采纳→键）。只做显示/诊断。
        self.memory = 0
        # 转向状态（★11-26 两段制：tap=点按段(按着等时长) / detect=检测段(松键站定等新脸)，见头部【转向】）
        self._turning = False
        self._force = False        # 本次转向是否"攻击触发"(才有连败报警; 非攻击一发放手)
        self._turn_t0 = 0.0        # 本发点按段起点(ms)
        self._turn_try = 0         # 本目标已败发数(成功/换目标清零)
        self._turn_phase = ''      # '' | 'tap' | 'detect'
        self._turn_need = 0        # 本串转向的目标方向(点按段回传用)
        self._turn_tap_ms = 0.0    # 本发点按时长(tap 起点在 TURN_TAP_RANGE 区间随机)
        self._turn_t_release = 0.0 # 本发松键时刻=检测窗起点(detect 段只认此刻之后到达的新脸)
        self._turn_alarm = False   # ★连败满 TURN_WAIT_LIMIT 锁存: 停转待人工, 换目标/清锁才解
        self._turn_cool_until = 0.0
        # 线程
        self._thread = None
        self._live = False
        # ★[2026-11-20 F1] 线程生命期专用锁(不复用 _lock: 那把管数据, 别把 join/建线程挂上去)
        #   + 唯一性打点状态(F2: 每次复用/新建都留一条带 tid 的痕, 限频 5 秒)
        self._own_lock = threading.Lock()
        self._uniq_t = 0.0
        self._uniq_last = None
        self._log_t = 0.0
        self.debug_log = None      # 可选：外部传一个 _debug_log 进来，打 1Hz 状态行
        # ★[11-26 用户「报警加写上日志异常」] 转向边沿的【行为栏/异常栏】回调: ops_log(kind, msg),
        #   kind='behavior'|'exception'; 由 dt 注入(self._rlog 分发)。未注入=静默, 不影响判定。
        self.ops_log = None

    # ---------------- 输入 ----------------
    def feed_face(self, score, direction, now_ms=None):
        """每识别一次脸调一次。score=相似度(0~1)，direction='r'/'l' 或 ±1。
        不管分数够不够都记录（作为初始值/诊断），是否采信由本模块按阈值决定。"""
        try:
            d = _dir_int(direction)
            s = float(score or 0)
        except Exception:
            return
        with self._lock:
            self._face_score = s
            self._face_dir = d
            self._face_t = float(now_ms if now_ms is not None else time.time() * 1000.0)

    def key_down(self, vk, now_ms=None):
        """任何机制按下方向键 → 喂这里（唯一按键入口之一）。非左右键忽略。"""
        if vk not in _VK_DIR:
            return
        now = float(now_ms if now_ms is not None else time.time() * 1000.0)
        with self._lock:
            if vk not in self._keys:
                self._keys[vk] = now

    def key_up(self, vk, now_ms=None):
        """任何机制松开方向键 → 喂这里。"""
        if vk not in _VK_DIR:
            return
        with self._lock:
            self._keys.pop(vk, None)

    def set_attacking(self, flag, now_ms=None):
        with self._lock:
            self._key_attacking = bool(flag)

    def set_target(self, tx, px):
        """锁定的怪X / 人物X（像素）。转向方向由本模块按死区算。"""
        try:
            self._tgt = (int(tx), int(px))
        except Exception:
            self._tgt = None

    def abort_turn(self):
        """换目标/清锁时调用(用户「换目标重置计数」): 丢弃本目标的转向进度, 不计失败、不停运行。
        ★11-26: 同清两段制相位 + 【报警锁存】(用户「等人工来处理」=人工换怪/清锁即视为已处理, 新目标重数)。"""
        with self._lock:
            self._turning = False
            self._turn_try = 0
            self._turn_t0 = 0.0
            self._turn_phase = ''
            self._turn_need = 0
            self._turn_t_release = 0.0
            self._turn_alarm = False

    # ---------------- 转向结果日志（★[2026-11-21 用户「朝向的日志打二条」第②条] 纯观测） --------
    def _turn_log(self, what, now, tgt, n, kind=None):
        """转向边沿日志(成功/未确认再转/连败报警)。为什么必须打在本模块里:
        这些结论只在这里算(should_turn 转向段), 以前算完改个状态就 return, 一句不报 →
        真机只看得到调用方那句"被转向中拦住,这一帧停攻让路", 说不出到底转成没转成、按了几次、每次多久。
        一次边沿一条, 不是周期日志(2026-11-13 用户已把 [角色方向] 1Hz 心跳整条删掉——见本模块 _loop 内
        那条「右右右右右右 这二条删除掉」的定稿注释, 这里不刷屏、不复活它)。
        n = 第几发。★11-26 两段制重造: 旧「第N/10次」分母(TURN_MAX_TRY)已删——连败 5 发即报警停转, 没有分母。
        kind(11-26 新增): 'ok'→行为栏一条「转身成功 共转N次」(用户刀2: 统计一次转了几次即可);
        'alarm'→行为栏+异常栏各一条(用户「报警加写上日志异常」); 其余只进 debug 栏。
        其余字段全取现成值: 用时=now-_turn_t0(本发起点)、脸分/脸龄=_face_score/_face_t、方向词=dir_word。
        零新判定; 打印自身异常不外抛(与本模块 _loop 观测段同一做法), 观测绝不伤功能。"""
        try:
            with self._lock:
                _fs, _ft = self._face_score, self._face_t
            _w = self.dir_word(*tgt) if tgt else "未知"
            if callable(self.debug_log):
                self.debug_log("[转身结果] %s 需向%s 第%d发 本发用时%dms 强制=%s 脸分%.3f 脸龄%dms"
                               % (what, _w, n, int(now - self._turn_t0),
                                  "Y" if self._force else "N",
                                  _fs, int((now - _ft) if _ft else -1)))
            if kind and callable(self.ops_log):
                if kind == 'ok':
                    self.ops_log('behavior', "转身成功 共转%d次(每发点按70~90ms+检测)" % n)
                elif kind == 'alarm':
                    self.ops_log('behavior', "转身报警: 连转%d次未成功, 停转等人工(换目标/清锁自动恢复)" % n)
                    self.ops_log('exception', "转身连败异常: 需向%s 连发%d次未转成(最新脸分%.3f 脸龄%dms), 不出手待人工, 脚本继续运行"
                                 % (_w, n, _fs, int((now - _ft) if _ft else -1)))
        except Exception:
            pass

    # ---------------- 换算（唯一出口，别处不许再写 0x27/0x25 或 "right"/"left"） ----------------
    @staticmethod
    def vk_of(d):
        return _DIR_VK.get(_dir_int(d), 0)

    @staticmethod
    def word_of(d):
        return _CN_DIR.get(_dir_int(d), "未知")

    @staticmethod
    def dir_word(tx, px):
        """目标相对人物的左右词（几何量不在这里算，只出词）。"""
        try:
            dx = float(tx) - float(px)
        except Exception:
            return "未知"
        if abs(dx) <= DEAD_PX:
            return "贴身"
        return "右" if dx > 0 else "左"

    # ---------------- 判定（唯一口径，只在这里判一次）----------------
    def _key_state(self):
        """按着的方向键 → (方向, 起始时刻)。左右同时按/都没按 = 未知。"""
        with self._lock:
            kd = dict(self._keys)
        r, l = kd.get(VK_RIGHT), kd.get(VK_LEFT)
        if r is not None and l is None:
            return 1, r
        if l is not None and r is None:
            return -1, l
        return 0, 0.0

    def _decide(self, now):
        with self._lock:
            fdir, fscore, ft = self._face_dir, self._face_score, self._face_t
            last_src = self.source
            katk = self._key_attacking
        kdir, ksince = self._key_state()
        # 1) 脸：迟滞带（有效线以上采信；丢弃线以上的中间带沿用上一次来源）
        if fdir and ft > 0 and (now - ft) <= FACE_TRUST_MS:
            if fscore > FACE_MIN_SIM:
                self.memory = fdir
                return self._out(fdir, SRC_FACE)
            if fscore > FACE_DROP_SIM and last_src == SRC_FACE:
                return self._out(fdir, SRC_FACE)
        # 2) 键：达阈值算一次转向，写进记忆（覆盖脸留下的值）
        if kdir and ksince:
            held = now - ksince
            if held >= KEY_HOLD_MS_ANY or ((not katk) and held >= KEY_HOLD_MS_IDLE):
                self.memory = kdir
                return self._out(kdir, SRC_KEY)
        # 3) 都没证据 → 只报"最后已知方向"，不给转向依据
        if self.memory:
            return self._out(self.memory, SRC_MEM)
        return self._out(0, SRC_NONE)

    def _out(self, v, src):
        with self._lock:
            self.value = int(v)
            self.source = src
            return self.value, self.source

    @property
    def value_cn(self):
        """★[2026-11-11 用户定稿] 角色朝向的中文输出口(与 value 同步)。"""
        try:
            return _CN_DIR.get(int(self.value), "未知")
        except Exception:
            return "未知"

    def turning(self):
        """★[2026-11-27 用户定稿「朝向前把巡怪也关了, 转完后再打开攻击和巡怪」的谓词唯一出口]
        本串转向是否还在进行中。口径直接吃本模块现成的唯一账 _turning, 不另拼一套:
        它在 起转(:462/:473)置真, 只在 转成功(:411)/非攻击一放(:422)/连败报警(:432)/方向翻了(:397)/
        换目标清锁 abort_turn(:231) 五处清假 —— 与两段制相位 _turn_phase 全程成对(已逐处核),
        点按段(70~90ms按住)、【★11-27 用户方案要求第1条新增的转向前静置 50ms(第一发按身前站着不动)】、
        检测段(松键站定收新脸, 上限 TURN_DETECT_MS=100ms)期间都为真。
        ★为什么不用"转身键按没按"当口径: 检测段键已松开让人站定收脸, 键账此时为0 → 拿键账当谓词会在
          这100ms里放行别的发键腿, 人一边跑一边收脸 = 破用户 11-26「按完后再检测」那条。
        只读现成账: 不新增状态、不加阈值、不改任何判定。外部一律走本谓词, 不许各自读私有字段再拼一套。"""
        return bool(self._turning)

    def snapshot(self, now_ms=None):
        """★[2026-11-11 用户定稿] 一帧一份：打怪转向和所有日志都读这一份，不许再各读一个字段。"""
        now = float(now_ms if now_ms is not None else time.time() * 1000.0)
        v, src = self._decide(now)
        kdir, ksince = self._key_state()
        with self._lock:
            fdir, fs, ft = self._face_dir, self._face_score, self._face_t
            katk = self._key_attacking
            mem = self.memory
            tgt = self._tgt
        return {
            't': now,
            'value': v,
            'value_cn': _CN_DIR.get(v, "未知"),
            'source': src,
            'face': (fdir, fs, (now - ft) if ft else -1),
            'key': (kdir, (now - ksince) if ksince else -1, katk),
            'memory': mem,
            'target': tgt,
        }

    def should_turn(self, now_ms=None):
        """★[2026-11-11 用户定稿；★2026-11-26 用户点名解封·两段制重造, 见头部【转向】] 唯一的转向判决口。
        返回 (state, need, why)：
          ('ok',   0/None, ...)  方向已对 → 调用方当帧出手
          ('turn', ±1, ...)      点按段(首发起/连败重发) → 调用方按换键边沿按住 need 方向，本帧不出手
          ('turn', 0, ...)       ★检测段指令 → 调用方【松开转身键】站定等新脸(11-26「按完后再检测」)；不出手
          ('wait', 0/None, ...)  模块给不出值(脸/键/记忆全空)、或连败5发已报警停转待人工 → 不出手、不转、等
        """
        now = float(now_ms if now_ms is not None else time.time() * 1000.0)
        now = float(now_ms if now_ms is not None else time.time() * 1000.0)
        v, src = self._decide(now)
        with self._lock:
            tgt = self._tgt
        need = 0
        if tgt is not None:
            dx = tgt[0] - tgt[1]
            if abs(dx) > DEAD_PX:
                need = 1 if dx > 0 else -1

        with self._lock:
            katk = self._key_attacking

        # ---- 转向中（★11-26 两拍：tap=按住点按段(不看脸) / detect=松键站定等新脸）----
        if self._turning:
            if self._turn_need != need:
                # 转身途中目标方向翻了(怪跨过人) → 本串作废按新方向重启：不计败、不清报警(11-21「换目标重置计数」同义)
                self._turning = False
                self._turn_phase = ''
                self._turn_try = 0
            else:
                if self._turn_phase == 'tap':
                    # ★★[2026-11-27 用户方案要求第1条「松攻击松方向键后+50MS再转向」] 本串第一发(_turn_try==0)
                    #   按下前先静置 TURN_ATK_LAG_MS: 起转那一帧(走下面"未在转向"段 return need=±1)主线已经把
                    #   关攻击模块/松攻击/松左右键/松巡路键做完(dt_main:43705-43713), 攻击后摇还在落, 立刻按
                    #   转身键会被吞(真机 17:56:55/17:57:30 两次连败5发报警, 脸分实测均 0.508 < 采信线 0.60)。
                    #   实现只借现成指令形态 need=0(=与检测段同一个"松转身键站定", 主线零改动), 【不新增第三
                    #   相位值】——仍两段制 'tap'/'detect', 靠 _turn_t0 差值判, turning() 谓词全程成对不破
                    #   (第3条巡路让位吃的就是这个谓词, 静置段巡路也不补按)。
                    #   切检测段的门槛 = 静置 + 一帧粒度(LOOP_MS) + 点按时长: 静置占掉的那一帧不能算进点按,
                    #   否则 50ms 从 70~90ms 里扣, 真按压只剩 50ms, 比改之前更短=把问题藏深一层。
                    #   只套第一发: 补发(:443)前头已松键站满检测窗≤100ms, 后摇早落, 再静置=每串白加 5×50ms。
                    _lag = TURN_ATK_LAG_MS if self._turn_try == 0 else 0.0
                    if _lag and now - self._turn_t0 <= TURN_ATK_LAG_MS:
                        return (ST_TURN, 0, "后摇静置段:站%dms再按" % TURN_ATK_LAG_MS)
                    if now - self._turn_t0 >= _lag + (LOOP_MS if _lag else 0.0) + self._turn_tap_ms:
                        # 点按满时长(70~90ms 随机) → 切检测段: 本帧起 need=0, 调用方松键站定
                        self._turn_phase = 'detect'
                        self._turn_t_release = now
                        return (ST_TURN, 0, "检测段:松键站定")
                    return (ST_TURN, self._turn_need, None)
                # 检测段: 人站定, 只认【松键之后到达】的合格新脸(分≥0.6 且方向=目标)。
                # 旧病根就在"按着键看脸"——跑动姿态脸分恒 0.43~0.48 永远够不到采信线(13:29 六发14秒)。
                if src == SRC_FACE and v == need and self._face_t >= self._turn_t_release:
                    self._turn_log("经检测 转身成功", now, tgt, self._turn_try + 1, 'ok')
                    self._turning = False
                    self._turn_phase = ''
                    self._turn_try = 0
                    if self._force:
                        self._turn_cool_until = now + TURN_COOL_MS
                    return (ST_OK, None, None)
                if now - self._turn_t_release >= TURN_DETECT_MS:
                    if not self._force:
                        # 非攻击触发(soft): 一发无确认即放手当已好——沿 11-11「非攻击超时放手」原语义, 不进报警计数
                        self._turn_log("非攻击软转 一发放手", now, tgt, 1)
                        self._turning = False
                        self._turn_phase = ''
                        self._turn_try = 0
                        return (ST_OK, None, "非攻击转身一放未确认放手")
                    self._turn_try += 1
                    if self._turn_try >= TURN_WAIT_LIMIT:
                        # ★用户 11-26 方案要求「转了五次没有成功就直接报异常，和报警」:
                        #   报警锁存——异常栏红字+行为栏+报警音(音在 dt 回调侧发, 本模块不碰声音), 不出手也不转身,
                        #   脚本继续跑(「不停止运行」); 换目标/清锁 abort_turn 自动解锁重数。
                        self._turn_log("连败报警 待人工", now, tgt, self._turn_try, 'alarm')
                        self._turning = False
                        self._turn_phase = ''
                        self._turn_alarm = True
                        return (ST_WAIT, None, "转身连败%d发已报异常栏, 停转待人工(换目标/清锁自动恢复)" % self._turn_try)
                    self._turn_log("经检测未确认 再转一次", now, tgt, self._turn_try, 'fail')
                    # 立即补下一发: 检测段松的键在本帧由调用方"换键边沿"重新按下, 点按计时从本帧起算
                    self._turn_phase = 'tap'
                    self._turn_t0 = now
                    self._turn_tap_ms = random.uniform(*TURN_TAP_RANGE)
                    self._turn_t_release = 0.0
                    return (ST_TURN, need, "retry")
                return (ST_TURN, 0, None)

        # ---- 未在转向 ----
        # ★[2026-11-21 用户「全部按方向模块输出的值来，不用管脸和记忆，只要看值」] 原来这句还先问
        #   "来源是不是脸/方向键", 不是就当没证据 → 不转也不打; 而转身键没人按, 脸就永远出不来 = 自锁
        #   (真机 16:52 那 15 秒 左/右键按下 0 次、「没脸没键」37 条)。改成只看值: 值=目标方向→出手,
        #   值≠目标方向→转身, 模块给不出值(0=未知)才等。
        if not v:
            return (ST_WAIT, None, "模块无值")
        if need == 0 or v == need:
            return (ST_OK, None, None)
        if self._turn_alarm:
            # ★[11-26 用户「等人工来处理」] 本目标已报警: 不再发转也不再出手, 脚本照跑; 解锁口唯一=换目标/清锁(abort_turn)
            return (ST_WAIT, None, "转身报警后停转待人工(换目标/清锁自动恢复)")
        # ★[2026-11-11 用户定稿] 只有攻击时才强制转向；别的时候只做普通转身(一发就放、不进报警计数)
        if not katk:
            self._turning = True
            self._force = False
            self._turn_need = need
            self._turn_phase = 'tap'
            self._turn_t0 = now
            self._turn_tap_ms = random.uniform(*TURN_TAP_RANGE)
            self._turn_t_release = 0.0
            self._turn_try = 0
            return (ST_TURN, need, "soft")
        if now < self._turn_cool_until:
            return (ST_OK, None, "冷却中不转")
        self._turning = True
        self._force = True
        self._turn_need = need
        self._turn_phase = 'tap'
        self._turn_t0 = now
        self._turn_tap_ms = random.uniform(*TURN_TAP_RANGE)
        self._turn_t_release = 0.0
        self._turn_try = 0
        return (ST_TURN, need, None)

    # ---------------- 线程 ----------------
    def _note_thread(self, what, tid=None):
        """[2026-11-20 F2 观测] 把"这根线程是怎么来的"落成一条痕: 新建/复用/失败/落地各一句,
        同种限频 5 秒, 换种类立即报。下次闪退现场可直接看清到底起了几根、谁复用了谁。
        观测绝不伤功能: 打点自身的异常只留一句原因, 不外抛、不影响判定。"""
        if not callable(self.debug_log):
            return
        _now = time.time()
        if what == self._uniq_last and _now - self._uniq_t < 5.0:
            return
        self._uniq_last = what
        self._uniq_t = _now
        try:
            _t = self._thread
            self.debug_log("[方向线程] %s tid=%s 本模块活=%s 进程线程数=%d" % (
                what, tid,
                (_t.is_alive() if _t is not None else False),
                threading.active_count()))
        except Exception as _e:
            try:
                self.debug_log("[方向线程] 打点异常(不影响判定): %r" % (_e,))
            except Exception:
                pass

    def start(self):
        """★[2026-11-20 F1·用户批准] 全进程唯一一根线程由【本模块】自守, 不再靠调用方自觉:
          先置 _live=True(还在跑的线程从此不会自行退出), 再看旧线程活不活——
            活 → 复用, 绝不造第二根(这就是"同刻挂着两根 _loop"被关死的点);
            死/没有 → 新建。
          旧版 `if self._live: return True` 只挡"本实例已启动过", 挡不住 stop→start 之间
          旧线程还在睡(LOOP_MS=50ms)时又造一根, 也管不了并发双实例(那由 get_shared 的锁管)。"""
        with self._own_lock:
            self._live = True
            _old = self._thread
            if _old is not None and _old.is_alive():
                self._note_thread("复用已有线程", _old.ident)
                return True
            try:
                self._thread = threading.Thread(target=self._loop, name=MODULE_NAME, daemon=True)
                self._thread.start()
                self._note_thread("新建线程", self._thread.ident)
                return True
            except Exception as _e:
                self._live = False
                self._note_thread("起线程失败:%r" % (_e,), None)
                return False

    def stop(self):
        """★[2026-11-20 F1] 置标志 + 有界等一帧落地: 停止=方向线程必须真停, 不许"停了还在算"。
        _loop 每轮只 sleep LOOP_MS(50ms)、判定是纯计算, 正常 55ms 内退出。
        预算 200ms(一帧+4倍余量); 三种落点各留一句痕:
          已落地 / 仍在(超预算, 不强杀——强杀不属本模块职责) / 等待期间有人又 start(懒启动), 不等了。
        实测教训(L2 6线程乱轰): 原来直接 join(1.0) 会在"边停边启"下每轮白等满 1 秒, 把停止路径拖死。"""
        self._live = False
        _t = self._thread
        if _t is None or _t is threading.current_thread() or not _t.is_alive():
            return
        _dl = time.time() + 0.2
        _requeued = False
        while _t.is_alive() and time.time() < _dl:
            if self._live:                 # 有人在等待期间又要求启动(_combat_tick 懒启动) → 不再等
                _requeued = True
                break
            time.sleep(0.005)
        if _requeued:
            self._note_thread("stop 中遇重启(懒启动), 未等落地", _t.ident)
        elif _t.is_alive():
            self._note_thread("stop 后线程仍在(超200ms预算)", _t.ident)
        else:
            self._note_thread("已落地", _t.ident)

    def _loop(self):
        while self._live:
            try:
                self._decide(time.time() * 1000.0)
                # ★★[2026-11-13 用户「右右右右右右 左左左左左 这二条删除掉」]
                #   这行 [角色方向] 值=右右右… 不再落盘; 朝向统一由状态栏
                #   「人物方向：向右」(1秒一条) 呈现, 判定用的 snapshot 一行未改。
            except Exception:
                pass
            time.sleep(LOOP_MS / 1000.0)

    def _log_tick(self):
        if not callable(self.debug_log):
            return
        now = time.time() * 1000.0
        if now - self._log_t >= 1000.0:
            self._log_t = now
            try:
                s = self.snapshot(now)
                fdir, fs, fage = s['face']
                kdir, kheld, katk = s['key']
                self.debug_log("[角色方向] 值=%s 来源=%s 脸=%s(分%.3f 龄%dms) 键=%s(按住%dms 攻击中=%s) 记忆=%s"
                               % (s['value_cn'], s['source'],
                                  _CN_DIR.get(fdir, "-"), fs, int(fage),
                                  _CN_DIR.get(kdir, "-"), int(kheld),
                                  "Y" if katk else "N",
                                  _CN_DIR.get(s['memory'], "无")))
            except Exception:
                pass

    # ---------------- 自测（L2 纯逻辑，不依赖 dt_main） ----------------
    def selftest(self, quiet=False):
        """跑 10 个场景，返回 (通过数, 总数)。任何一项不符即 FAIL 并打印。"""
        res = []

        def _new():
            return RoleDirection()

        def _chk(name, got, exp):
            ok = (got == exp)
            res.append(ok)
            if not ok or not quiet:
                print("%s %s  got=%r exp=%r" % ("PASS" if ok else "FAIL", name, got, exp))

        # 1 脸左0.80 无键 → 左/脸
        r = _new()
        r.feed_face(0.80, 'l', 1000.0)
        _chk("1 脸左→左/脸", r.snapshot(1100.0)['value_cn'] + "/" + r.snapshot(1100.0)['source'], _CN_DIR[-1] + "/脸")
        # 2 脸左 + 键左150 攻击中 → 左/方向键
        r = _new()
        r.feed_face(0.50, 'r', 1000.0)
        r.key_down(VK_LEFT, 1000.0)
        r.set_attacking(True)
        _chk("2 键左150攻击中→左/键", r.snapshot(1150.0)['value_cn'] + "/" + r.snapshot(1150.0)['source'], _CN_DIR[-1] + "/方向键")
        # 3 键右70 非攻击 → 右/方向键
        r = _new()
        r.key_down(VK_RIGHT, 1000.0)
        r.set_attacking(False)
        _chk("3 键右70非攻击→右/键", r.snapshot(1070.0)['value_cn'] + "/" + r.snapshot(1070.0)['source'], _CN_DIR[1] + "/方向键")
        # 4 键右70 攻击中 → 不到100ms不采纳
        r = _new()
        r.key_down(VK_RIGHT, 1000.0)
        r.set_attacking(True)
        _chk("4 键右70攻击中→不采纳", r.snapshot(1070.0)['source'], "无")
        # 5 脸0.58 且上一来源=脸 → 仍脸
        r = _new()
        r.feed_face(0.80, 'l', 1000.0)
        r.snapshot(1010.0)
        r.feed_face(0.58, 'l', 1020.0)
        _chk("5 脸0.58迟滞沿用", r.snapshot(1030.0)['source'], "脸")
        # 6 脸失(模块仍有值=左) 怪在右 → 该转身(旧实装在这报 wait, 即"锁了不打")
        r = _new()
        r.feed_face(0.80, 'l', 1000.0)
        r.snapshot(1010.0)
        r.set_target(900, 500)          # 怪在右
        _chk("6 脸失记忆在→turn", r.should_turn(3100.0)[0], "turn")
        # 7 脸/键/记忆全空(模块真给不出值) → wait
        r = _new()
        r.set_target(900, 500)
        _chk("7 无脸无键→wait", r.should_turn(1000.0)[0], "wait")
        # 8 转向后无新脸 → 连续 turn，try 不涨
        r = _new()
        r.feed_face(0.80, 'l', 1000.0)
        r.set_target(900, 500)
        r.set_attacking(True)
        st = r.should_turn(1000.0)
        st2 = r.should_turn(1010.0)
        _chk("8 转向中无新脸仍turn", (st[0], st2[0], r._turn_try), ("turn", "turn", 0))
        # 9 新脸方向对 → ok（起检延后 2 帧：转后第 3 帧才判）
        r = _new()
        r.feed_face(0.80, 'l', 1000.0)
        r.set_target(900, 500)
        r.set_attacking(True)
        r.should_turn(1000.0)
        # ★9 (11-26 两段制重写): 点按段到达的合格脸【不算】——只有松键后进检测段的才算。
        #   推进到 need=0(检测段)→喂合格新脸→当帧判成。
        t9, st9, rel9 = 1000.0, None, None
        for _i9 in range(20):
            t9 += 10.0
            st9 = r.should_turn(t9)
            if st9[0] == "turn" and st9[1] == 0:
                rel9 = t9
                break
        r.feed_face(0.80, 'r', rel9 + 5.0)
        _chk("9 检测段合格新脸当帧→ok", r.should_turn(rel9 + 10.0)[0], "ok")
        # 10 (11-26 重写)连败满 TURN_WAIT_LIMIT(5)发 → wait 报警锁存(用户「5次不成功就报警 等人工来处理」)
        #    ★循环长度按新节拍算: 每发=点按70~90 + 检测≤100 ≈ ≤190ms → 5发≤950ms, 每帧假20ms → 60帧封顶够。
        r = _new()
        r.feed_face(0.80, 'l', 1000.0)
        r.set_target(900, 500)
        r.set_attacking(True)
        t = 1000.0
        sts = []
        for _i in range(600):
            t += 20.0
            r.feed_face(0.80, 'l', t)      # 一直是反的
            sts.append(r.should_turn(t)[0])
            if sts[-1] == "wait":
                break
        _chk("10 连败5发→wait报警锁存", (sts[-1], r._turn_alarm, "stop" in sts, len(sts) < 600),
             ("wait", True, False, True))

        okn = sum(1 for x in res if x)
        print("[角色方向·自测] %d/%d 通过" % (okn, len(res)))
        return okn, len(res)


if __name__ == "__main__":
    RoleDirection().selftest()