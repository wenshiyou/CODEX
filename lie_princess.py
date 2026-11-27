# -*- coding: utf-8 -*-
"""蘑菇公主测谎自动处理模块（经典世界 CW，独立功能模块）[2026-10-28]

机制（4 视频逐帧分析定稿，详见 蘑菇公主测谎自动处理方案.md）：
  打怪中弹 LIE DETECTOR 小游戏 = 4 轮独立小局。每轮：
    标识期 3~4s：4 蘑菇正面亮脸，真身三信号=红箭头悬顶+白色光圈+化妆脸(蓝眼影睫毛)
    移动期 6~10s：全体半透明，横向滑动交叉换位（无挤团、无旋转）
    停稳期：全部转身露背面（脸不可见）→ 点底部 1/2/3/4 号码按钮
  4 轮全对→SUCCESS→系统弹窗 OK。未通过→Truth Booth 罚时。

【离线实测依据（_dev/test_lp_offline.py，真实视频帧）】
  · 标识期"米黄脸带"色阈 → 恰好 4 团等距(x=564/661/763/866, 面积683~755) = 4 灯位，零误检
  · 蓝眼像素计数 → 真身=32、其余=0/0/0 → 一条规则判真身
  · 红箭头悬顶 → 与蓝眼双信号互投
  · 移动期脸淡出、颜色锚点失效 → 改用【舞台内帧差】：窗口内只有蘑菇在动，
    幕布/灯锥/地板静止，与颜色/透明度/缩放无关

设计原则：
  · 纯 OpenCV，不用 YOLO（CW 每轮重标识+无融合，弱信号互投足够；社区实测 YOLO 图样泛化差）
  · 几何运行时自标定：白地板块→舞台框，4 脸团→灯位，不依赖固定像素坐标
  · 三档模式：0 关 / 1 只识别（报答案不点击）/ 2 自动点击。默认 0，实机标定后先跑 1
  · 任何环节置信度不足 → LOWCONF：不点击 + 报警叫人；点错绝不重试
  · tick() 整体兜底，模块内部异常绝不打死宿主主循环

宿主接口(rec=MinimapRouteRecorder)：只用现成口子，不改宿主逻辑——
  _latest_frame(客户区BGR帧) / window_rect / _add_log / _debug_log /
  _play_alert / _show_lost_banner；点击用本模块自备 user32(同自动登录口径)
"""
import os
import json
import time
import random
import itertools

import numpy as np
import cv2

LP_DIR = os.path.join("data", "lie_princess")          # 调试图/标定 目录
LP_FILE = os.path.join("data", "lie_princess.json")    # 模式+统计持久化

# ==================== 判别参数（集中在此，实机标定只动这里） ====================
# —— 舞台白地板：高亮低饱和大块（用于定位舞台框，天空白云按"起始y太靠上"排除）——
FLOOR_V_MIN = 200
FLOOR_S_MAX = 60
FLOOR_MIN_AREA = 6000
FLOOR_MIN_W, FLOOR_MIN_H = 200, 60
FLOOR_MAX_H = 200               # ★真机实测地板 h≈125；不加上限会把上方白色文字带一起吞进来
FLOOR_MIN_RATIO = 1.6           # 宽高比下限（真机 412/125=3.3）
FLOOR_TOP_SKIP = 0.25          # 顶边在画面上 1/4 以内的不算地板

# —— 标识期主锚点：米黄脸带（实测 4 团等距、零误检）——
FACE_H = (12, 32)
FACE_S = (25, 110)
FACE_V_MIN = 170
FACE_AREA = (150, 4000)
FACE_ROW_TOL = 45              # 4 脸中心 y 最大离散（共线）
FACE_DX_MAX = 260              # 相邻灯位最大间距（防把背景当灯位）

# —— 真身信号 A：红箭头（帽沿之上悬停的正红块）——
RED_H = ((0, 8), (172, 180))
RED_S_MIN, RED_V_MIN = 140, 130
RED_AREA = (50, 3000)

# —— 真身信号 B：蓝眼妆（脸带内 B 显著大于 R；实测真身32/其余0）——
EYE_B_GT_R = 25
EYE_B_MIN = 100
EYE_MIN_PX = 12
EYE_RATIO = 2.0

# —— 移动期观测 ——
BG_DIFF_THR = 60            # 中值背景减除阈值(三通道绝对差之和)
TPL_THR = 0.40                 # 模板匹配阈值(半透明期相关性下降,取低值;0.45会漏检)
TRACK_GATE = 0.34              # 局部搜索门限(×槽距)：只在自己这一小块里找，别把邻居框进来
TPL_LOCAL_THR = 0.42           # 局部匹配接受阈值，低于它就外推不硬纠
TPL_ROLL = 0.15                # 滚动模板混入比例(慢更新，适应半透明/灯光变化)
MERGE_FREEZE_MAX = 12          # 交错冻结最多持续这么多帧，超时强制恢复识别(防永久锁死)
REACQ_LOST = 12                # 丢这么多帧就放大搜索窗口去重捕获
TPL_ADAPT_DROP = 0.12            # 半透明帧(全体分数都低)时阈值自动下调量
DIFF_THR = 22                  # 灰度差阈值(兜底用)
DIFF_MIN_AREA = 250            # 运动团最小面积
DIFF_MAX_AREA = 25000

# —— 跟踪 ——
TRACK_DT = 0.1                 # 100ms 一帧
K_OBS, K_VEL = 0.6, 0.8        # 位置/速度增益(vx 单位 px/帧,不除 dt;噪声实测下这组最稳)
VX_MAX = 40.0                  # 速度限幅 px/帧(舞台宽~400,40px/帧已远超游戏最快滑动)
STOP_V = 2.5                   # px/帧 视为静止
SWAP_MIN_FRAMES = 5          # 中点连续几帧有团=这一对确实在交换(真机一次换位约0.3~0.9秒)
MOVED_PX = 30.0                  # 位移超过该值=本轮真的开始换位(之前不许判停稳)
STOP_FRAMES = 5                # 连续静止帧数(≈500ms)→停稳
DWELL_FRAMES = 8                 # 同一槽连续停留帧数 → 该只落点锁定（候选线只剩一条）
COAST_MAX = 45                 # 连续无观测帧上限(≈4.5s)→LOWCONF(宁可叫人不多点)
COAST_DAMP = 0.85                # 外推期速度衰减系数
COAST_STOP = 6                   # 外推超过该帧数直接把速度清零(别拿错速度瞎飞)
# ★交叉歧义阈值：最优与次优关联代价差 < 该值(px)时,两目标几乎重叠、身份本质有歧义,
#   纯位置关联无法保证不串 → 本轮标记"歧义",自动档也拒绝点击、叫人(诚实兜底)。
AMBIG_MARGIN = 25.0
MERGE_FRAC = 0.62                  # 两轨迹预测差 < 槽距×该系数 = 正在重叠/超车

# —— 时限 ——
MARK_TIMEOUT = 6.0
NO_ROUND_TIMEOUT = 2.5         # 第2轮起：这么久都没见新箭头淡入=本局已结束(单轮结构)
REFRESH_DT = 0.7               # WATCH 静止期红带基准滚动周期(比它短的漂移不算箭头)
WATCH_MAX = 75.0               # 一个测谎窗最多守 75 秒(真机:演示轮+4真问轮≈36秒)
CLOSE_GRACE = 3.0              # 连续这么久没有幕布/标题=窗口真关了,收场回 IDLE
TRACK_TIMEOUT = 25.0
CYCLE_TIMEOUT = 12.0           # 两题之间的静止空档上限(真机题间隔 5~7 秒,放宽到12)
IDLE_SCAN_DT = 0.4             # IDLE 态入场扫描节奏(省 CPU)
ENTRY_STABLE = 3                 # 连续几次位置一致才入场(防弹窗插画/背景杂物骗入场)
TITLE_NAVY_MIN = 140             # 标题条：一行里深蓝像素下限
ARROW_BAND_H = 40               # 箭头带高度（帽顶上方）
ARROW_BAND_W = 440              # 箭头带宽度（覆盖舞台内沿）
ARROW_DIFF_MIN = 6              # 红掩膜时间差分峰值下限(降级为辅助信号)
# ★箭头绝对检测(真机 148~188s 零误报)：色相 H≤14 橙红，幕布 H≈172~175 品红被甩掉
ARROW_H_MAX = 14
ARROW_S_MIN = 140
ARROW_V_MIN = 130
ARROW_AREA_MIN = 200            # 箭头实心块面积(真机 413~447)
ARROW_SLOT_TOL = 40             # 箭头中心离槽心容差(真机 795 vs 槽 788 = 7px)
ARROW_BAND_TOP = 147            # 搜索带上沿 = 槽y - 147(真机 392→245)
ARROW_BAND_BOT = 42             # 搜索带下沿 = 槽y - 42 (真机 392→350)
ARROW_TPL_THR = 0.72            # 箭头自学习模板匹配分下限(静止期实测≈1.0)
TITLE_YEL_MIN = 15               # 标题条附近黄色字像素下限
REENTER_CD = 20.0                # 一次处理结束/失败后冷却，别在同画面反复入场(实机曾32次误触发)
ROUND_GAP = 1.2

# —— 点击 ——
CLICK_DELAY = (0.3, 0.9)
CLICK_JIT = 3
# ★号码按钮位置=真机录屏逐帧量出来的(1280x720 原生局,地板(435,330,847,455))：
#   按钮中心 y=476、x=[484,588,692,797]、w=98 h=28；灯位 y=391、x=[477,580,684,788]。
#   → 按钮在灯位正下方 85px = 0.68×地板高，横向右偏 8px = 0.019×地板宽。
#   (之前拍的 BTN_BELOW_FACE=115 是错的：391+115=506 已在按钮下沿490之外,点到木板)
BTN_DY_FRAC = 0.68             # 按钮y = 灯位y + 0.68×地板高
BTN_DX_FRAC = 0.019            # 按钮x = 灯位x + 0.019×地板宽
BTN_BELOW_FACE = 85            # 兜底：无地板框时按 1280x720 实测像素偏移
EYE_FALLBACK_DELAY = 1.2       # 蓝妆兜底至少要等这么久(让箭头先说话)
HI_CONF = 0.45                # 关联阶段1的高置信框下限；低于它的只用来给轨迹续命


def _stage_band_ok(cy, floor):
    """候选中心 y 是否落在舞台带（地板上下沿附近）"""
    x0, y0, x1, y1 = floor
    return (y0 - (y1 - y0) * 1.3) <= cy <= (y1 + 40)


def _stage_box_ok(cx, cy, floor, mx=60):
    """候选中心是否落在舞台框内（横向地板±mx，纵向地板上方一带）。
    必须同时限 x——否则游戏背景里的黄色元素(向日葵/角色/聊天条)会混进脸团候选。"""
    x0, y0, x1, y1 = floor
    if not (x0 - mx <= cx <= x1 + mx):
        return False
    return (y0 - (y1 - y0) * 1.3) <= cy <= (y1 + 40)


class _Track(object):
    """一维常速跟踪 + 自带模板（局部搜索跟踪）。
    ★用户定的做法：框在自己那一小块里【逐帧识别纠正位置】，同时预测速度方向；
      搜索门限要收紧，别把邻居框进来（只有交错那一秒除外）；
      每次找到后用当前这帧的块滚动更新模板，适应半透明/光照变化。
    minx/maxx 记录走过的区间——用来收缩"可能落在哪个槽"的候选集。"""
    __slots__ = ("x", "vx", "lost", "obs", "minx", "maxx", "lo", "hi", "tpl", "score")

    def __init__(self, x, lo=-1e9, hi=1e9, tpl=None):
        self.x = float(max(lo, min(hi, x)))
        self.vx = 0.0
        self.lost = 0
        self.obs = 0
        self.minx = self.maxx = self.x
        self.lo, self.hi = float(lo), float(hi)
        self.tpl = None if tpl is None else tpl.astype(np.float32)   # 自己的模板(可滚动更新)
        self.score = 0.0

    def predict(self):
        self.x = max(self.lo, min(self.hi, self.x + self.vx))

    def update(self, z):
        z = max(self.lo, min(self.hi, z))
        r = z - self.x
        self.x += K_OBS * r
        self.vx += K_VEL * r                    # px/帧 单位,不除 dt
        if self.vx > VX_MAX:                    # 速度限幅,防关联错乱时爆炸
            self.vx = VX_MAX
        elif self.vx < -VX_MAX:
            self.vx = -VX_MAX
        self.x = max(self.lo, min(self.hi, self.x))
        self.lost = 0
        self.obs += 1
        self._span()

    def coast(self):
        """跟丢也【不停】：继续按速度外推，只让速度缓慢衰减，等重新看见再收。"""
        self.x = max(self.lo, min(self.hi, self.x + self.vx))
        self.vx *= COAST_DAMP
        if self.lost > COAST_STOP:
            self.vx *= 0.9                      # 丢太久也只是趋于稳定，不清零罢工
        self.lost += 1
        self._span()

    def roll_tpl(self, patch):
        """滚动模板：新帧块按 TPL_ROLL 比例混入，慢慢适应外观变化(半透明/灯光)。"""
        p = patch.astype(np.float32)
        if p.shape != self.tpl.shape:
            return
        self.tpl = (1.0 - TPL_ROLL) * self.tpl + TPL_ROLL * p

    def _span(self):
        self.minx = min(self.minx, self.x)
        self.maxx = max(self.maxx, self.x)


class LiePrincess(object):
    """宿主主循环每帧调 tick()；UI 置 _mode_req 切档。"""

    def __init__(self, rec):
        self.rec = rec
        self.mode = 0                      # 0关/1只识别/2自动点击
        self._mode_req = None
        self.status = "待机"
        self.stats = {"triggers": 0, "rounds_ok": 0, "lowconf": 0}
        self._load_cfg()
        self._st = "IDLE"
        self._st_t = 0.0
        self._last = 0.0
        self._prev_fr = None               # 上一帧(帧差用)
        self._tracks = []
        self._real_i = None
        self._slots = []                   # [(x,y)] 4 灯位(标识期定标)
        self._floor = None
        self._votes_arrow, self._votes_eye = [], []
        self._votes_abs = []                   # ★箭头绝对检出票(主信号)
        self._votes_adj = []                   # 箭头相邻帧差分票(兜底通道,单独计票)
        self._red_base = None                  # 标识期第一帧红带=箭头差分基准
        self._red_prev = None                  # 上一帧红带(相邻差分用)
        self._band_set = False                 # 箭头搜索带是否已按本轮槽位算好
        self._btns = []                        # 最近一次检出的号码按钮中心(缓存,单帧漏检不影响)
        self._det = None                       # 外部观测源(YOLO)：set_detector() 挂上
        self._dir_map = {}                     # 每只本趟方向(1右/-1左/0未定)——只许停和向前
        self._anchor_map = {}                  # 每只本趟起点x
        self._arrow_tpl = None                 # ★箭头自学习模板(第一次绝对检出时裁下)
        self._arrow_score = 0.0                # 最近一次箭头模板匹配分(画蒙板用)
        self._arrow_seen = False               # 本轮是否见过新箭头淡入(自动档定身份硬门槛)
        self._round_no = 0
        self._ans = None
        self._answers = []                   # 本局逐轮答案(演示轮也算一轮),供UI/测试核对
        self._ambig = False                  # 本轮是否出现过关联歧义(交叉)
        self._no_obs = 0                     # 连续无观测帧(触发ROI放宽)
        self._roi = None                     # 跟踪ROI(标识期灯位算出,比白地板稳定)
        self._tpl0 = None                    # 蘑菇模板(4灯位平均)
        self._gap = 100.0                    # 槽距(标识期实测,运行时算)
        self._bg = None                      # 标识期静止帧中值背景(移动期减除用)
        self._cand = []                      # 每只的落点候选槽集合(排列排除)
        self._tw = self._th = 0
        self._click_t = 0.0
        self._stop_cnt = 0
        self._dbg_n = 0
        self._calib = self._load_calib()
        self._time_fn = time.time          # 可被回放替换成视频时钟
        try:
            os.makedirs(LP_DIR, exist_ok=True)
        except Exception:
            pass
        import ctypes
        self._u32 = ctypes.windll.user32

    # ---------------- 配置/标定 ----------------
    def _load_cfg(self):
        try:
            if os.path.exists(LP_FILE):
                d = json.load(open(LP_FILE, encoding="utf-8"))
                self.mode = int(d.get("mode", 0))
                self.stats.update(d.get("stats", {}))
        except Exception:
            pass

    def _save_cfg(self):
        try:
            json.dump({"mode": self.mode, "stats": self.stats},
                      open(LP_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        except Exception:
            pass

    @staticmethod
    def _load_calib():
        """可选实机标定覆盖：data/lie_princess/calib.json
        形如 {"btn_y": 645, "face_dy": 25}；没有就用默认推算值。"""
        try:
            p = os.path.join(LP_DIR, "calib.json")
            if os.path.exists(p):
                return json.load(open(p, encoding="utf-8"))
        except Exception:
            pass
        return None

    # ---------------- 宿主小工具 ----------------
    def _log(self, msg):
        try:
            self.rec._add_log(msg)
        except Exception:
            pass

    def _dbg(self, msg):
        try:
            self.rec._debug_log("[测谎公主] " + msg)
        except Exception:
            pass

    def _frame(self):
        f = getattr(self.rec, "_latest_frame", None)
        if not (isinstance(f, np.ndarray) and f.size):
            return None
        # ★[2026-10-28 用户实锤"检测画面要检测游戏窗口中的,不是桌面上的范围,现在是全屏的都在报警"]
        #   ①帧新鲜度:_latest_frame_t 超过2秒=截图线程已停(游戏没开/最小化/画面闸关),旧帧作废——
        #     否则拿游戏关掉前的最后一帧继续检测,把桌面上的画面当测谎小游戏乱报警。
        #   ②窗口有效性:游戏窗口不在/最小化(=-32000)→不检测。
        try:
            _ft = float(getattr(self.rec, "_latest_frame_t", 0.0) or 0.0)
            if _ft and (time.time() - _ft) > 2.0:
                return None
        except Exception:
            pass
        try:
            if not getattr(self.rec, "_game_window_ok", lambda: True)():
                return None
        except Exception:
            pass
        # ③防御性钳制:宿主帧理论上已是游戏窗口rect,但万一rect异常给大了,只取合理范围,
        #   且绝不把超出窗口的部分(桌面)带进检测。
        try:
            wr = getattr(self.rec, "window_rect", None)
            if wr and int(wr.get("width", 0)) >= 100 and int(wr.get("height", 0)) >= 100:
                H, W = f.shape[:2]
                if W > int(wr["width"]) + 80 or H > int(wr["height"]) + 80:
                    f = f[:int(wr["height"]), :int(wr["width"])]
        except Exception:
            pass
        return f

    def _lowconf(self, why):
        self.stats["lowconf"] += 1
        self._save_cfg()
        # 只识别档：即使判定失败也把"当前最佳猜测"报出来供人工参考(反正不点击,无风险);
        # 自动档：只报警不猜(猜错就是点错)。
        if self.mode == 1 and self._real_i is not None and self._slots:
            try:
                rx = self._tracks[self._real_i].x
                g = int(np.argmin([abs(rx - s[0]) for s in self._slots])) + 1
                self._log("【测谎-蘑菇公主】%s；参考猜测=%d号(不可靠,请自己盯)" % (why, g))
            except Exception:
                pass
        self._st = "IDLE"
        self._prev_fr = None
        self._reenter_at = self._now() + REENTER_CD   # 冷却，避免同一画面反复入场
        self.status = "需人工! %s" % why
        self._dbg("LOWCONF: %s" % why)
        # ★舞台框还锁着=窗口还开着：本轮交人工，但下一轮还得继续守
        #   (回 IDLE 就再也进不来了——后续轮地板被彩灯染色，白地板检测必然失败)
        if getattr(self, "_floor_locked", None):
            self._arm_watch(self._now())
            self.status = "需人工! %s(继续守下一轮)" % why

        if self.mode != 1:
            self._log("【测谎-蘑菇公主】%s → 不点击，请人工处理" % why)
        # ★[2026-10-28 用户实锤"这个关了还是响"] 报警音/横幅原来不看档位,"关闭"档也响。
        #   修:只有 只识别(1)/自动点击(2) 才响;关闭(0)完全静默(状态栏文字照旧)。
        if self.mode != 0:
            try:
                self.rec._play_alert(4)
            except Exception:
                pass
            try:
                self.rec._show_lost_banner("测谎小游戏：%s，请人工处理" % why)
            except Exception:
                pass

    # ---------------- 检测器 ----------------
    # 真机实测：4 槽在舞台地板内的相对位置（等距，间距 25.2%），纯几何不靠颜色
    SLOT_FRACS = (0.102, 0.354, 0.606, 0.858)
    SLOT_Y_FRAC = 0.49                # 脸中心在地板内的纵向比例（真机 392 / 地板332~455）

    def slots_from_floor(self, floor):
        """★槽位用几何先验算出来，不靠颜色检测。
        真机实测：脸色/帽色都被彩灯染色（2、3号脸被照成青绿色），色阈检测在真机上
        只能捞到 1 只；而 4 个槽在地板内是等距固定的 → 几何先验最稳。"""
        x0, y0, x1, y1 = floor
        w, h = (x1 - x0), (y1 - y0)
        if w < 120 or h < 40:
            return []
        y = int(y0 + h * self.SLOT_Y_FRAC)
        return [(int(x0 + w * f), y) for f in self.SLOT_FRACS]

    def find_arrow(self, fr):
        """★★定身份主信号=红箭头的【绝对色相+形状】检测（真机 148~188s 零误报）。
        旧版以为"幕布也是红的、和箭头横向重叠，单帧分不开"，才退而求其次做时间差分；
        实际量出来的色相是分开的：
            红箭头   H≈5~12   橙红
            两侧幕布 H≈172~175 品红   ← 旧 RED_H 把 172~180 也算"红"，于是混进来了
            SUCCESS字 H≈177~178 粉红
        所以 H≤14 一步就同时甩掉幕布和结束文案，再叠形状门(箭头是个 28x28 上宽下尖的
        实心块：面积≥200、宽16~46、高20~62)和"必须贴在某个槽上方±40"，
        真机 150.0~153.5s 每帧都稳定给出 4 号 x=795，其余 33 秒一帧不误报。
        返回 (槽序号, 中心x)；没有箭头返回 (None, None)。"""
    def _arrow_mask_band(self, fr):
        """箭头搜索带 + 橙红掩膜（H≤14 一步甩开 H≈172~175 的幕布和 177~178 的结束文案）。
        返回 (掩膜, 全图偏移x0, 全图y0, 槽心x列表)；画面太小返回 (None,...)。"""
        ys = [sl[1] for sl in self._slots]
        xs = [sl[0] for sl in self._slots]
        fh, fw = fr.shape[:2]
        y0 = max(0, min(ys) - ARROW_BAND_TOP)
        y1 = min(fh, min(ys) - ARROW_BAND_BOT)
        x0 = max(0, min(xs) - 50)
        x1 = min(fw, max(xs) + 75)
        if y1 - y0 < 20 or x1 - x0 < 40:
            return None, 0, 0, xs
        hsv = cv2.cvtColor(fr[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
        h, s, v = cv2.split(hsv)
        m = ((h <= ARROW_H_MAX) & (s >= ARROW_S_MIN) & (v >= ARROW_V_MIN)).astype(np.uint8)
        return m * 255, x0, y0, xs

    def find_arrow(self, fr):
        """★定身份=红箭头（整局只出现一次那支，用户口径："直接取样做图片模板识别，
        它不动的时候百分百测得到"）。两条通道：
          ①色相+形状：H≤14 掩膜里找 28x28 上宽下尖的实心块、中心贴某槽心±40
            ——真机 148~188s 全时间线零误报（_dev/diag_arrow3.py）
          ②模板匹配：①第一次命中就把那块裁下来存成模板，之后每帧拿模板在掩膜上匹配
            ——箭头不动时 100% 命中，且比色相门更抗聚光灯染色
        返回 (槽序号, 中心x)；没有箭头返回 (None, None)。"""
        if fr is None or not self._slots:
            return None, None
        m, x0, y0, xs = self._arrow_mask_band(fr)
        if m is None:
            return None, None
        # ①色相+形状（同时负责"第一次学模板"）
        n, _lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
        best, best_a, best_box = None, 0, None
        for i in range(1, n):
            bx, by, w, hh, a = st[i]
            if a < ARROW_AREA_MIN or not (16 <= w <= 46) or not (20 <= hh <= 62):
                continue
            cx = float(cen[i][0]) + x0
            j = int(np.argmin([abs(cx - sx) for sx in xs]))
            if abs(cx - xs[j]) > ARROW_SLOT_TOL:
                continue
            if a > best_a:
                best, best_a, best_box = (j, int(cx)), a, (int(bx), int(by), int(w), int(hh))
        if best is not None and best_box is not None:
            bx, by, w, hh = best_box
            if getattr(self, "_arrow_tpl", None) is None:
                pad = 4
                self._arrow_tpl = m[max(0, by - pad):by + hh + pad,
                                    max(0, bx - pad):bx + w + pad].copy()
                self._dbg("箭头模板已自学习 %dx%d(槽%d号)"
                          % (self._arrow_tpl.shape[1], self._arrow_tpl.shape[0], best[0] + 1))
            return best
        # ②模板匹配（已学过模板才走；箭头静止期百分百命中）
        tpl = getattr(self, "_arrow_tpl", None)
        if tpl is None or tpl.shape[0] + 4 >= m.shape[0] or tpl.shape[1] + 4 >= m.shape[1]:
            return None, None
        r = cv2.matchTemplate(m, tpl, cv2.TM_CCOEFF_NORMED)
        _mn, mx, _mnl, mxl = cv2.minMaxLoc(r)
        if mx < ARROW_TPL_THR:
            return None, None
        cx = float(mxl[0] + tpl.shape[1] / 2.0) + x0
        j = int(np.argmin([abs(cx - sx) for sx in xs]))
        self._arrow_score = float(mx)
        return (j, int(cx)) if abs(cx - xs[j]) <= ARROW_SLOT_TOL else (None, None)

    def _arrow_slot(self, fr):
        """★定身份主信号=红箭头差分，双通道。
        幕布也是红的、且横向与箭头重叠，单帧色块分不开，必须靠时间差分。实机诊断
        (_dev/diag_arrow2.py 全标识期逐帧)：
          · 基准差分(与入场第一帧比)  353 帧全指 4 号，错 1 帧 → 99.7%
          · 相邻帧差分(脉动)          只有 32 帧有信号，且 11 帧误指 1 号 → 26% 错
        所以【基准差分为主、相邻差分只在基准无信号时兜底】。
        返回 (槽序号, 通道名)；无信号返回 (None, "")。"""
        cur = self._red_band(fr)
        prev = getattr(self, "_red_prev", None)
        base = getattr(self, "_red_base", None)
        self._red_prev = cur
        if base is None:                       # 标识期第一帧=基准(箭头尚未淡入)
            self._red_base = cur.copy()
            return None, ""
        xs = [sl[0] for sl in self._slots]
        gap = getattr(self, "_gap", 100.0) * 0.5
        for ref, tag in ((self._red_base, "基准"),
                         (prev if (prev is not None and prev.shape == cur.shape) else None, "相邻")):
            if ref is None or ref.shape != cur.shape:
                continue
            if tag == "基准":
                # ★只认"变亮"：箭头淡出(上一轮结束)也会产生差分,但那是变暗,必须排除
                col = np.maximum(cur.astype(np.int16) - ref.astype(np.int16), 0).sum(axis=0)
            else:
                col = cv2.absdiff(cur, ref).sum(axis=0)
            mm = getattr(self, "_band_mask", None)
            if mm is not None and len(mm) == len(col):
                col = col * mm
            if col.max() < (ARROW_DIFF_MIN if tag == "基准" else ARROW_DIFF_MIN * 3):
                continue                       # 相邻通道噪声大，门槛抬高 3 倍
            x = int(np.argmax(col)) + self._band_x0
            j = int(np.argmin([abs(x - sx) for sx in xs]))
            if abs(x - xs[j]) < gap:
                return j, tag
        return None, ""

    def _red_band(self, fr):
        """帽顶上方窄带内的正红掩膜（箭头所在带），记录横向起点供反算全图坐标。"""
        hsv = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)
        h, sv, v = cv2.split(hsv)
        m = ((((h <= 10) | (h >= 170)) & (sv >= 150) & (v >= 150))).astype(np.uint8)
        y0 = getattr(self, "_band_y0", 0)
        x0 = getattr(self, "_band_x0", 0)
        fh, fw = m.shape
        return m[y0:min(fh, y0 + ARROW_BAND_H), x0:min(fw, x0 + ARROW_BAND_W)]

    def _set_band(self):
        """按当前槽位算箭头搜索带：箭头中心实测在"脸y-101"附近(真机 y=291 vs 脸 y=392)，
        带高 45 覆盖整个箭头；横向从最左槽外扩 45 起，宽度覆盖到最右槽外扩 45。
        ★同时生成"允许列"掩码：箭头只会指在某个槽上方(实测偏离槽心 ≤35px)，
          把幕布所在的带两端抹掉，彩灯把幕布照亮点时就不会在两端产生假峰。"""
        ys = [sl[1] for sl in self._slots]
        xs = [sl[0] for sl in self._slots]
        self._band_y0 = max(0, min(ys) - 118)
        self._band_x0 = max(0, min(xs) - 45)
        self._band_w = (max(xs) - min(xs)) + 90
        w = min(ARROW_BAND_W, max(1, int(self._band_w)))
        mask = np.zeros(w, np.uint8)
        half = max(18, int(getattr(self, "_gap", 103.0) * 0.36))
        for sx in xs:
            a = int(sx - self._band_x0 - half)
            b = int(sx - self._band_x0 + half + 1)
            mask[max(0, a):min(w, b)] = 1
        self._band_mask = mask

    def _arrow_watch(self, fr):
        """★跨整局常驻的"新箭头淡入"探测器（新一轮开始的唯一标志）。
        静止期每 REFRESH_DT 把红带基准换一次；一旦出现相对基准的红色增量(箭头淡入)，
        就停止换基准并持续投票——这样每一轮(演示轮+4个真问轮)都能各自抓到自己的箭头，
        而不是像旧版只在入场那一瞬比一次。列掩码保证峰值一定落在某个槽上方。
        返回 (槽序号, 通道名)；无信号 (None, "")。"""
        cur = self._red_band(fr)
        ref = getattr(self, "_red_ref", None)
        now = time.time()
        if ref is None or ref.shape != cur.shape:
            self._red_ref = cur.copy()
            self._ref_t = now
            return None, ""
        col = np.maximum(cur.astype(np.int16) - ref.astype(np.int16), 0).sum(axis=0)
        m = getattr(self, "_band_mask", None)
        if m is not None and len(m) == len(col):
            col = col * m
        if int(col.max()) < ARROW_DIFF_MIN:
            if now - getattr(self, "_ref_t", 0.0) >= REFRESH_DT:
                self._red_ref = cur.copy()     # 静止→滚动基准,下一轮的增量才看得出来
                self._ref_t = now
            return None, ""
        x = int(np.argmax(col)) + self._band_x0
        xs = [sl[0] for sl in self._slots]
        return int(np.argmin([abs(x - sx) for sx in xs])), "基准"

    def _has_title_band(self, hsv):
        """入场证据①：LIE DETECTOR 标题条=一长行深蓝带 + 其附近有黄色字。
        单独用不够（游戏里深蓝+黄字到处都是），只作为四证之一的门槛。"""
        h, sv, v = cv2.split(hsv)
        navy = ((h >= 100) & (h <= 130) & (sv >= 50) & (v >= 25) & (v <= 130))
        yel = ((h >= 18) & (h <= 40) & (sv >= 140) & (v >= 150))
        rn = navy.sum(axis=1)
        ry = yel.sum(axis=1)
        rows = np.where(rn > TITLE_NAVY_MIN)[0]
        if len(rows) == 0:
            return False
        for y in rows:
            a, b = max(0, y - 8), min(len(ry), y + 8)
            if ry[a:b].max() > TITLE_YEL_MIN:
                return True
        return False

    def _stage_alive(self, fr):
        """测谎窗还开着吗？两条独立硬证据，任一成立即算活着：
        ①锁定舞台框两侧的红幕布；②地板下方那 4 个号码按钮还在。
        ★真机实锤：提问期聚光灯把幕布染色，只靠①会在题间空档误判"窗口关闭"
          而整局才 36 秒、误结束就等于把后面 3 题全丢掉。按钮是窗口自带 UI，
          153~184s 每帧都能检出 4 个，是最稳的存活信号。"""
        fl = getattr(self, "_floor_locked", None) or getattr(self, "_floor", None)
        if not fl or fr is None:
            return False
        try:
            if len(self.find_buttons(fr)) >= 4:
                return True
            return self._has_curtains(cv2.cvtColor(fr, cv2.COLOR_BGR2HSV), fl)
        except Exception:
            return False

    def _has_curtains(self, hsv, floor):
        """★入场硬门槛：舞台左右两侧必须有红幕布。
        普通游戏画面里也有"白亮块+等距黄色小东西"(云/花/蜗牛壳)，只靠地板+脸团
        会疯狂误触发(实机调试图实测把黄花当成4只蘑菇)。红幕布是小游戏窗独有特征。"""
        x0, y0, x1, y1 = floor
        h, s, v = cv2.split(hsv)
        red = ((((h <= 12) | (h >= 165)) & (s >= 120) & (v >= 90)))
        fh, fw = hsv.shape[:2]
        top = max(0, y0 - int((y1 - y0) * 0.6))
        w = max(10, int((x1 - x0) * 0.07))
        if top >= y1 or x0 < 0 or x1 > fw:
            return False
        # 幕布在地板框【内侧两端】（实测：外侧是棕色木框 H≈23，内侧才是品红幕布 H≈175）
        L = red[top:y1, x0:min(fw, x0 + w)].mean()
        R = red[top:y1, max(0, x1 - w):x1].mean()
        return L > 0.25 and R > 0.25

    def find_floor(self, hsv):
        """白地板=高亮低饱和最大块 → 舞台框。"""
        fh, fw = hsv.shape[:2]
        m = ((hsv[:, :, 1] <= FLOOR_S_MAX) & (hsv[:, :, 2] >= FLOOR_V_MIN)).astype(np.uint8) * 255
        n, _lab, st, _c = cv2.connectedComponentsWithStats(m, 8)
        best, area = None, 0
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if a < FLOOR_MIN_AREA or w < FLOOR_MIN_W or not (FLOOR_MIN_H <= h <= FLOOR_MAX_H):
                continue
            if w / float(h) < FLOOR_MIN_RATIO:
                continue
            if y < fh * FLOOR_TOP_SKIP:      # 排除天空/白云
                continue
            if a > area:
                best, area = (x, y, x + w, y + h), a
        return best

    def find_faces(self, fr, floor):
        """标识期主锚点：4 个米黄脸团 → 灯位（实测零误检）。返回按 x 排序 [(cx,cy,area)]。"""
        hsv = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)
        h, s, v = cv2.split(hsv)
        m = ((h >= FACE_H[0]) & (h <= FACE_H[1]) &
             (s >= FACE_S[0]) & (s <= FACE_S[1]) & (v >= FACE_V_MIN)).astype(np.uint8) * 255
        n, _lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
        cands = []
        for i in range(1, n):
            a = st[i][4]
            if not (FACE_AREA[0] <= a <= FACE_AREA[1]):
                continue
            cx, cy = cen[i]
            if not _stage_box_ok(cx, cy, floor):
                continue
            cands.append((int(cx), int(cy), int(a)))
        if len(cands) < 4:
            return []
        cands.sort(key=lambda c: c[1])
        base = cands[0][1]
        row = [c for c in cands if abs(c[1] - base) <= FACE_ROW_TOL]
        row.sort(key=lambda c: c[0])
        if len(row) > 4:                     # 取最等距的 4 个(滑窗找间距一致组)
            row = self._pick_even4(row)
        if len(row) != 4:
            return []
        dxs = [row[i + 1][0] - row[i][0] for i in range(3)]
        if min(dxs) < 20:
            return []
        # 灯位必须大致等距：标识期 4 只是均分站位(dx 差异<25%)。
        # 不等距=蘑菇已在移动中,此时定标会把 ROI/模板取错(未剪辑视频实测 t=11s dx=71/65/51 就是移动中)
        if (max(dxs) - min(dxs)) > 0.25 * float(np.mean(dxs)):
            return []
        return row

    @staticmethod
    def _pick_even4(row):
        best, best_e = None, 1e18
        import itertools
        for combo in itertools.combinations(row, 4):
            dxs = [combo[i + 1][0] - combo[i][0] for i in range(3)]
            e = (max(dxs) - min(dxs)) / max(1.0, np.mean(dxs))
            if e < best_e:
                best_e, best = e, combo
        return list(best) if best else row[:4]

    def find_arrow_slot(self, hsv, faces):
        """红箭头：帽沿上方一带的正红块。实测箭头宽高比≈1.2(宽>高)、面积≈400；
        两侧红幕布宽高比≈0.8(高>宽)、面积≈1650 → 用形状+面积剔除幕布，取离灯位最近者。"""
        if not faces:
            return None
        h, s, v = cv2.split(hsv)
        red = (((h >= RED_H[0][0]) & (h <= RED_H[0][1])) |
               ((h >= RED_H[1][0]) & (h <= RED_H[1][1]))) & (s >= RED_S_MIN) & (v >= RED_V_MIN)
        n, _lab, st, cen = cv2.connectedComponentsWithStats(red.astype(np.uint8) * 255, 8)
        cap_top = min(f[1] for f in faces) - 60
        slot_xs = [f[0] for f in faces]
        best, best_d = None, 1e18
        for i in range(1, n):
            x, y, w, hh, a = st[i]
            if not (100 <= a <= 900):                    # 幕布1650+被剔
                continue
            if w < hh:                                   # 箭头宽>高,幕布高>宽
                continue
            cx, cy = cen[i]
            if cy > cap_top + 90:                        # 必须在帽沿上方一带
                continue
            if self._floor and not _stage_box_ok(cx, cy, self._floor, mx=90):
                continue
            d = min(abs(cx - sx) for sx in slot_xs)
            if d < best_d:
                best_d, best = d, int(np.argmin([abs(cx - sx) for sx in slot_xs]))
        return best if best_d <= 45 else None

    def eye_scores(self, fr, faces):
        """每灯位脸带内蓝眼像素计数（真身显著高，实测 32 vs 0）。"""
        dy = int((self._calib or {}).get("face_dy", 16))
        out = []
        for f in faces:                       # 兼容 (x,y) 与 (x,y,area)
            cx, cy = int(f[0]), int(f[1])
            x0, x1 = max(0, cx - 26), min(fr.shape[1], cx + 26)
            y0, y1 = max(0, cy - dy), min(fr.shape[0], cy + 30)
            face = fr[y0:y1, x0:x1].astype(np.int16)
            if face.size == 0:
                out.append(0)
                continue
            b, g, r = face[:, :, 0], face[:, :, 1], face[:, :, 2]
            out.append(int(((b > r + EYE_B_GT_R) & (b > EYE_B_MIN)).sum()))
        return out

    def eye_slot(self, scores):
        if not scores:
            return None
        s = sorted(scores, reverse=True)
        if s[0] >= EYE_MIN_PX and s[0] >= EYE_RATIO * max(1, s[1]):
            return int(np.argmax(scores))
        return None

    def motion_blobs(self, fr, floor=None):
        """移动期锚点：舞台内帧差运动团（只有蘑菇在动，与颜色/透明度无关）。
        ★ROI 优先用【标识期 4 灯位算出的稳定框】(_roi)——白地板亮度受灯光影响会跳,
          拿它当跟踪范围会整段跟丢(未剪辑视频实测暴露)。没有 _roi 才退回地板框。"""
        if self._prev_fr is None:
            return None
        fh, fw = fr.shape[:2]
        if getattr(self, "_roi", None):
            x0, y0, x1, y1 = self._roi
        else:
            if not floor:
                return None
            x0, y0, x1, y1 = floor
        if getattr(self, "_no_obs", 0) > 8:            # 连续 8 帧没观测 → 放宽
            ex, ey = int((x1 - x0) * 0.15), int((y1 - y0) * 0.3)
            x0, y0, x1, y1 = x0 - ex, y0 - ey, x1 + ex, y1 + ey
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(fw, x1), min(fh, y1)
        a = self._prev_fr[y0:y1, x0:x1]
        b = fr[y0:y1, x0:x1]
        if a.shape != b.shape or a.size == 0:
            return None
        g = cv2.cvtColor(cv2.absdiff(a, b), cv2.COLOR_BGR2GRAY)
        _, m = cv2.threshold(g, DIFF_THR, 255, cv2.THRESH_BINARY)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        m = cv2.dilate(m, np.ones((7, 7), np.uint8))
        n, _lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
        out = []
        for i in range(1, n):
            ar = st[i][4]
            if not (DIFF_MIN_AREA <= ar <= DIFF_MAX_AREA):
                continue
            out.append((float(cen[i][0]) + x0, float(cen[i][1]) + y0, ar))
        self._no_obs = 0 if out else getattr(self, "_no_obs", 0) + 1
        return out

    def _grab_templates(self, fr):
        """标识期从各灯位裁一张蘑菇模板(帽+脸),跟踪期用它定位。
        实测(未剪辑视频)：模板匹配比帧差干净得多——帧差被游戏背景动画/舞台闪光粒子
        污染(每100ms全帧差10~28万像素)，模板匹配能稳定出 4 个等距位置。"""
        th, tw = 90, 76
        tpls = []
        for cx, cy in self._slots:
            x0, x1 = cx - tw // 2, cx + tw // 2
            y0, y1 = cy - 52, cy + 38
            if x0 < 0 or y0 < 0 or x1 > fr.shape[1] or y1 > fr.shape[0]:
                continue
            tpls.append(fr[y0:y1, x0:x1].astype(np.float32))
        if not tpls:
            self._tpl0 = None
            return
        self._tpl0 = np.mean(tpls, axis=0).astype(np.uint8)   # 4 张平均=去单只妆容差异
        self._tw, self._th = tw, th

    def _template_obs(self, fr):
        """舞台 ROI 内模板匹配 → 观测 x 列表（阈值+NMS）。"""
        tpl = getattr(self, "_tpl0", None)
        if tpl is None or not getattr(self, "_roi", None):
            return []
        x0, y0, x1, y1 = self._roi
        x0, y0 = max(0, x0), max(0, y0)
        x1 = min(fr.shape[1], x1)
        y1 = min(fr.shape[0], y1)
        roi = fr[y0:y1, x0:x1]
        if roi.shape[0] <= tpl.shape[0] or roi.shape[1] <= tpl.shape[1]:
            return []
        res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(res >= TPL_THR)
        if len(xs) == 0:
            return []
        order = np.argsort(-res[ys, xs])
        picked = []
        for i in order:
            cx = float(xs[i]) + x0 + self._tw / 2.0
            if all(abs(cx - p) > self._tw * 0.6 for p in picked):
                picked.append(cx)
            if len(picked) >= 6:
                break
        return picked

    def _motion_obs(self, fr):
        """★移动期主观测=舞台内帧差：只回答"哪里有东西在动"，与静态内容无关。
        （中值背景减除不可用作主观测：背景是蘑菇还在场时建的，蘑菇本身就在背景里，
          减出来只剩闪光圈——实机视频诊断实锤）
        ★★必须先做"同体合并"：帧差打的是运动边缘，一只蘑菇会被拆成 2~3 个紧挨着的团
          （_dev/diag_swap.py 真机实测：154.27s 那帧的 636/638 就是同一只的两条边）。
          不合并的话 4 条轨迹配 6~9 个观测一定配错，交换次数也就数错了——
          这正是四个答案全输出 4 的直接原因。合并半径取 0.55×槽距(≈57px)：
          同一只蘑菇的碎片远小于它，而相邻两槽中心相距 103px 不会被误并。"""
        mo = self.motion_blobs(fr) or []
        if getattr(self, "_roi", None):
            rx0, rx1 = self._roi[0], self._roi[2]
            mo = [z for z in mo if rx0 + 12 < z[0] < rx1 - 12]   # 贴边=幕布闪动，丢
        if not mo:
            return []
        mo.sort(key=lambda z: -z[2])
        mo = mo[:8]                                              # 先放宽，合并后再取 4
        gap = getattr(self, "_gap", 103.0)
        merged = []                                              # [x, 面积和, 权重]
        for x, _y, a in sorted(mo, key=lambda z: z[0]):
            if merged and x - merged[-1][0] / merged[-1][1] < gap * 0.55:
                m = merged[-1]
                m[0] += x * a
                m[1] += a
                m[2] += 1
            else:
                merged.append([x * a, a, 1])
        out = [m[0] / m[1] for m in merged]
        sizes = sorted((m[1] for m in merged), reverse=True)
        keep = set(sorted(range(len(merged)),
                          key=lambda i: -merged[i][1])[:4])     # 只留最大的 4 个合体
        return sorted(float(out[i]) for i in range(len(out)) if i in keep)

    def _grab_own_tpls(self, fr):
        """标识期给每只蘑菇各裁一份模板：局部跟踪时各用各的，滚动更新。"""
        th, tw = 90, 76
        for i, (cx, cy) in enumerate(self._slots):
            x0, x1 = cx - tw // 2, cx + tw // 2
            y0, y1 = cy - 52, cy + 38
            if x0 < 0 or y0 < 0 or x1 > fr.shape[1] or y1 > fr.shape[0]:
                continue
            self._tracks[i].tpl = fr[y0:y1, x0:x1].astype(np.float32)

    def _bg_obs(self, fr):
        """★移动期主观测=中值背景减除：舞台内背景(幕布/灯束/地板)静止，只有蘑菇在动，
        拿标识期(蘑菇静止)几帧的中值当背景，逐帧相减就得到"哪里有东西"——
        完全不看身份、不怕半透明，正是用户说的"不用看清他"。"""
        bg = getattr(self, "_bg", None)
        if bg is None or not getattr(self, "_roi", None):
            return []
        x0, y0, x1, y1 = self._roi
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(fr.shape[1], x1), min(fr.shape[0], y1)
        cur = fr[y0:y1, x0:x1].astype(np.float32)
        b = bg[y0:y1, x0:x1]
        if cur.shape != b.shape or cur.size == 0:
            return []
        d = np.abs(cur - b).sum(axis=2)
        m = (d > BG_DIFF_THR).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        m = cv2.dilate(m, np.ones((9, 9), np.uint8))
        col = m.sum(axis=0)
        if col.max() < 5:
            return []
        on = col > max(5, int(col.max()) * 0.30)
        segs, st = [], None
        for j, o in enumerate(on):
            if o and st is None:
                st = j
            elif not o and st is not None:
                if j - st >= 10:
                    segs.append(((st + j) // 2, j - st))
                st = None
        if st is not None:
            segs.append(((st + len(on)) // 2, len(on) - st))
        # ★只取最宽的 4 个团：蘑菇是舞台里最大的运动块，闪光粒子/灯芯抖动都是小团，
        #   不筛的话 9 个观测配 4 条轨迹必然配错(实机视频诊断实锤)
        segs.sort(key=lambda z: -z[1])
        segs = segs[:4]
        segs.sort(key=lambda z: z[0])
        return [float(x0 + c) for c, _w in segs]

    def _grab_bg(self, fr):
        """标识期攒几帧静止画面，取中值当背景（此时蘑菇还没动，最干净）。"""
        if not hasattr(self, "_bg_frames"):
            self._bg_frames = []
        self._bg_frames.append(fr.astype(np.float32))
        if len(self._bg_frames) >= 5:
            self._bg = np.median(np.stack(self._bg_frames), axis=0).astype(np.float32)
            self._bg_frames = []

    def _make_roi(self):
        """标识期锁定灯位后,用 4 个灯位算跟踪 ROI(横向含边缘,纵向含帽顶到按钮)。"""
        if not self._slots:
            self._roi = None
            return
        xs = [s[0] for s in self._slots]
        ys = [s[1] for s in self._slots]
        # ★ROI 只覆盖 4 个灯位一带(外扩 0.35 槽距)，不能把两侧红幕布圈进来——
        #   幕布边缘会闪动，被帧差当成"蘑菇团"会把轨迹拽到边界钉死(实机视频诊断实锤)
        m = int(getattr(self, "_gap", 100.0) * 0.35)
        self._roi = (min(xs) - m, min(ys) - 70, max(xs) + m, max(ys) + 90)

    # ---------------- 点击 ----------------
    def _click(self, x, y):
        """客户区坐标 → 屏幕坐标，前台真实点击（同自动登录口径）。"""
        wr = getattr(self.rec, "window_rect", None)
        if not wr:
            return False
        sx = int(wr["left"]) + int(x)
        sy = int(wr["top"]) + int(y)
        u = self._u32
        u.SetCursorPos(sx, sy)
        time.sleep(random.uniform(0.03, 0.08))
        u.mouse_event(0x0002, 0, 0, 0, 0)     # LEFTDOWN
        time.sleep(random.uniform(0.04, 0.11))
        u.mouse_event(0x0004, 0, 0, 0, 0)     # LEFTUP
        return True

    def question_open(self, fr):
        """★这一题正在作答中？=号码按钮由灰变【青】。
        真机实测（150~186s 逐帧）：整局只有 4 次青色窗口，且与答案槽逐个填入完全对齐
            Q1 162.93~164.63s → 答 2      Q2 169.70~170.60s → 答 3
            Q3 175.06~175.63s → 答 4      Q4 180.70~181.53s → 答 3
        青像素≈9200、非提问期=0，是个二值信号。用它当"出答案/点按钮"的发令枪，
        比靠轨迹停稳猜时机可靠得多（换位只有 0.3~0.9 秒，停稳判定经常被半透明帧打断）。"""
        fl = getattr(self, "_floor_locked", None) or getattr(self, "_floor", None)
        if fr is None or not fl:
            return False
        x0, y0, x1, y1 = [int(z) for z in fl]
        fh = max(20, y1 - y0)
        by0 = min(fr.shape[0] - 1, y1 + int(fh * 0.05))
        by1 = min(fr.shape[0], y1 + int(fh * 0.30))
        bx0 = max(0, x0 + int((x1 - x0) * 0.02))
        bx1 = min(fr.shape[1], x1 - int((x1 - x0) * 0.02))
        if by1 - by0 < 6 or bx1 - bx0 < 40:
            return False
        hsv = cv2.cvtColor(fr[by0:by1, bx0:bx1], cv2.COLOR_BGR2HSV)
        h, s, v = cv2.split(hsv)
        return int(((h >= 85) & (h <= 100) & (s >= 120) & (v >= 150)).sum()) >= 2000

    def find_buttons(self, fr):
        """★直接检出号码按钮本体（灰底圆角块），比"灯位+固定像素偏移"可靠：
        按钮才是真正的点击目标，窗口缩放/移动都跟着变。
        真机实测：153~157s（含整个可点击窗口）每帧都稳定检出 4 个，
        中心 y=476、x=[484,588,692,797]、w=98 h=28。只在地板下沿附近那条带里找，
        避免把游戏右侧 UI（1061,300）/（1195,308）之类灰块当成按钮。"""
        fl = getattr(self, "_floor_locked", None) or getattr(self, "_floor", None)
        if fr is None or not fl:
            return []
        x0, y0, x1, y1 = [int(z) for z in fl]
        fw, fh = x1 - x0, max(20, y1 - y0)
        hsv = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)
        s, v = hsv[:, :, 1], hsv[:, :, 2]
        m = ((s <= 45) & (v >= 95) & (v <= 190)).astype(np.uint8)
        ty0 = max(0, y1 - int(fh * 0.20))
        ty1 = min(m.shape[0], y1 + int(fh * 1.0))
        tx0 = max(0, x0 - int(fw * 0.12))
        tx1 = min(m.shape[1], x1 + int(fw * 0.12))
        if ty1 - ty0 < 10 or tx1 - tx0 < 20:
            return []
        band = cv2.morphologyEx(m[ty0:ty1, tx0:tx1], cv2.MORPH_OPEN,
                                np.ones((3, 3), np.uint8))
        n, _lab, stats, cen = cv2.connectedComponentsWithStats(band, 8)
        out = []
        for i in range(1, n):
            bx, by, bw, bh, ba = stats[i]
            if ba < 900 or bw < 40 or not (16 <= bh <= int(fh * 0.9)):
                continue
            out.append((float(cen[i][0]) + tx0, float(cen[i][1]) + ty0))
        out.sort()
        return out

    def _button_pos(self, slot_i, fr=None):
        """号码按钮中心：①calib 绝对标定 ②当帧检出按钮 ③上一帧缓存
        ④几何先验（灯位x+0.019×地板宽，灯位y+0.68×地板高，真机量出来的）。"""
        cal = self._calib or {}
        sx, sy = self._slots[slot_i][0], self._slots[slot_i][1]
        if "btn_y" in cal:
            return int(sx + cal.get("btn_dx", 0)), int(cal["btn_y"])
        gap = getattr(self, "_gap", 100.0)
        bs = self.find_buttons(fr)
        if bs:
            self._btns = bs                      # 检出成功就缓存，单帧漏检不影响
        else:
            bs = getattr(self, "_btns", None) or []
        for cand in bs:
            if abs(cand[0] - sx) < gap * 0.45:
                return int(cand[0]), int(cand[1])
        fl = getattr(self, "_floor_locked", None) or getattr(self, "_floor", None)
        if fl:
            fw, fh = (fl[2] - fl[0]), (fl[3] - fl[1])
            return int(sx + fw * BTN_DX_FRAC), int(sy + fh * BTN_DY_FRAC)
        return int(sx), int(sy + BTN_BELOW_FACE)

    # ---------------- 状态机 ----------------
    def _now(self):
        """时间源。实机=墙钟；独立回放可注入视频时钟（set_time_fn），
        否则回放里所有超时(CYCLE_TIMEOUT/MARK_TIMEOUT/WATCH_MAX)都会失真——
        解码比实时快好几倍，12 秒墙钟只覆盖 8 秒视频，真机录屏上就表现为
        '第1题还没到就判定本局结束'（今天多次被这个坑到）。"""
        return self._time_fn()

    def set_time_fn(self, fn):
        self._time_fn = fn

    def tick(self):
        """主循环每帧调。整体兜底：任何异常只记日志并复位，绝不打死宿主。"""
        try:
            self._tick_inner()
        except Exception as e:
            self._dbg("tick异常(自动复位): %r" % e)
            self._st = "IDLE"
            self.status = "待机(模块异常已复位)"

    def _tick_inner(self):
        if self._mode_req is not None:            # UI 档位请求
            self.mode = int(self._mode_req)
            self._mode_req = None
            self._save_cfg()
            if self.mode == 0:
                self._st = "IDLE"
                self.status = "待机(关)"
        if self.mode == 0:
            return
        now = self._now()
        dt_min = IDLE_SCAN_DT if self._st == "IDLE" else TRACK_DT
        if now - self._last < dt_min:
            return
        self._last = now
        fr = self._frame()
        if fr is None:
            return
        st = self._st
        if st == "IDLE":
            self._idle(fr, now)
        elif st == "MARK":
            self._mark(fr, now)
        elif st == "WATCH":
            self._watch(fr, now)
        elif st == "TRACK":
            self._track(fr, now)
        elif st == "SETTLE":
            self._settle(fr, now)
        elif st == "CLICK":
            self._click_tick(fr, now)
        elif st == "WAIT_NEXT":
            if now - self._st_t > ROUND_GAP:
                self._st = "IDLE"                  # 下一轮由 IDLE 重新入场(重新定灯位)
                self._prev_fr = None
        self._prev_fr = fr

    # ---- IDLE：发现小游戏即入场（三道硬门槛：白地板 + 两侧红幕布 + 4等距脸团） ----
    def _idle(self, fr, now):
        if now < getattr(self, "_reenter_at", 0.0):
            return                                   # 冷却期内不再重复入场
        # ★舞台框还锁着=这一局还没结束(后续轮地板被彩灯染色S≈71超白阈,现找必然失败)
        #   → 直接沿用第1轮的几何，转 WATCH 等下一轮箭头淡入。
        if getattr(self, "_floor_locked", None):
            slots = self.slots_from_floor(self._floor_locked)
            if slots:
                self._slots = slots
                self._arm_watch(now)
                self._log("【测谎-蘑菇公主】沿用第1轮舞台框，守第%d轮箭头" % (self._round_no + 1))
            return
        hsv = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)
        floor = self.find_floor(hsv)
        if floor is None:
            return
        # 四证齐全才入场：①标题深蓝带+黄字 ②两侧品红幕布 ③4个等距脸团 ④连续位置一致
        if not self._has_title_band(hsv):
            return
        if not self._has_curtains(hsv, floor):      # 没有红幕布=不是小游戏窗，是普通画面
            return
        # 槽位用几何先验（真机上脸色被彩灯染色，色阈只能捞到 1 只，几何最稳）
        faces = self.slots_from_floor(floor)
        if not faces:
            self._pre = None
            return
        # ★连看 3 次位置一致才入场：标识期 4 只是静止站定的，位置必然稳定；
        #   倒计时弹窗/背景杂物不会连续给出同一组等距位置(实机视频上就是过早入场,
        #   模板从弹窗插画上裁的,匹配分只有0.16~0.38,永远更新不了)
        key = tuple(int(round(f[0] / 12.0)) for f in faces)
        pre = getattr(self, "_pre", None)
        if pre is None or pre[0] != key:
            self._pre = (key, 1)
            return
        self._pre = (key, pre[1] + 1)
        if self._pre[1] < ENTRY_STABLE:
            return
        self._pre = None
        self._floor = floor
        self._floor_locked = floor          # ★整局锁定舞台框(4轮共用,后续轮不再现找)
        self.stats["triggers"] += 1
        self._save_cfg()
        self._round_no = 1
        self._answers = []
        self._enter_mark(faces, now)
        self._log("【测谎-蘑菇公主】发现小游戏，模式=%s" % ("只识别" if self.mode == 1 else "自动点击"))

    def _enter_mark(self, faces, now):
        self._st = "MARK"
        self._st_t = now
        self._slots = [(f[0], f[1]) for f in faces]
        self._votes_arrow, self._votes_eye = [], []
        self._votes_abs = []                       # ★绝对检出(色相+形状)=主信号
        self._votes_adj = []                       # 相邻帧差分=兜底通道，单独计票
        self._red_base = self._red_prev = None     # ★每轮重建基准(箭头本轮才淡入)
        self._arrow_tpl = None                     # 每局重新学箭头模板(位置随窗口变)
        self._arrow_seen = False                   # 本轮是否见过新箭头淡入(自动档硬门槛)
        self._band_set = False                     # 箭头搜索带按本轮槽位重算
        self._tracks = []
        self._real_i = None
        self._stop_cnt = 0
        self._no_obs = 0
        self.status = "第%d题·识别真身中" % self._round_no

    # ---- MARK：定身份（箭头绝对检出=主，时间差分/蓝眼妆=佐证） ----
    def _mark(self, fr, now):
        self._grab_bg(fr)                          # 攒静止帧做背景(移动期减除用)
        if not getattr(self, "_band_set", False):
            self._set_band()
            self._band_set = True
        ab, _cx = self.find_arrow(fr)              # ★主信号：整局只出现一次的那支红箭头
        if ab is not None:
            self._votes_abs.append(ab)
            self._arrow_seen = True
        a, ch = self._arrow_slot(fr)               # 辅助：幕布静止、箭头相对基准变亮
        if a is not None:
            self._arrow_seen = True                # 本轮确实出现过新箭头=新的一局标识期
            (self._votes_arrow if ch == "基准" else self._votes_adj).append(a)
        e = self.eye_slot(self.eye_scores(fr, self._slots))
        if e is not None:
            self._votes_eye.append(e)
        rabs, ra, readj, re_ = (self._majority(self._votes_abs),
                                self._majority(self._votes_arrow),
                                self._majority(self._votes_adj),
                                self._majority(self._votes_eye))
        # ★只有"绝对检出"敢单独定身份：时间差分通道在真机上被 SUCCESS 文案骗过
        #   (182s 基准差分投出 2 号，而那一帧根本没有箭头)。差分/蓝妆只作为佐证。
        pick = None
        if rabs is not None:
            pick = (rabs, "箭头绝对检出" + ("+蓝妆一致" if re_ == rabs else "(单信号)"))
        elif (re_ is not None and len(self._votes_eye) >= 4
              and now - self._st_t >= EYE_FALLBACK_DELAY):
            # 自动档绝不只靠蓝妆定身份：蓝妆是"上一轮真身"的残留特征，
            #   答完后的静止画面里它还在，会让模块反复锁同一只、重复点同一个号。
            if self.mode == 2 and not getattr(self, "_arrow_seen", False):
                pass
            else:
                pick = (re_, "蓝妆(箭头未捕获)")

        if pick is not None:
            if re_ is not None and re_ != pick[0] and pick[1].startswith("箭头"):
                self._lowconf("第%d轮箭头(%d号)与蓝妆(%d号)冲突"
                              % (self._round_no, pick[0] + 1, re_ + 1))
            else:
                self._lock(int(pick[0]), pick[1], fr)
        elif now - self._st_t > (MARK_TIMEOUT if self._round_no <= 1 else NO_ROUND_TIMEOUT):
            # 标识期到点没锁到身份：舞台框还锁着=窗口还开着，多半是这一轮还没开始
            # (真机演示轮与真问轮之间隔了 6 秒)，静默转 WATCH 继续守，绝不叫人工。
            if self._round_no > 1 or getattr(self, "_floor_locked", None):
                self._arm_watch(now)
            else:
                self._lowconf("第%d轮标识期未锁到真身(箭头/蓝妆都无)" % self._round_no)

    @staticmethod
    def _majority(votes):
        """★票数门槛+余量：最多者≥3 票，且不少于第二名的 1.5 倍才敢定标。
        (实机视频上出现过"先锁2号、随后帧又投1号"的翻覆；相邻差分通道更是
         32 票对 11 票混着错票——纯"过半"太脆。)"""
        if len(votes) < 3:
            return None
        vals, cnts = np.unique(np.array(votes), return_counts=True)
        i = int(np.argmax(cnts))
        second = int(np.max(np.delete(cnts, i))) if len(cnts) > 1 else 0
        return int(vals[i]) if cnts[i] >= 3 and cnts[i] >= second * 1.5 else None

    def _lock(self, slot_i, how, fr=None):
        self._real_i = slot_i
        self._gap = max(60.0, (max(z[0] for z in self._slots) - min(z[0] for z in self._slots)) / 3.0)
        # 轨迹必须钳在舞台内：先算范围再建轨迹（顺序反了=钳制不生效，实测轨迹飞到 x=1978）
        # ★钳制只能给 ±20px，不能给 ±0.6 槽距：按用户机制，蘑菇停稳必在四格内、
        #   位移中最多在两格之间穿过，永远不可能跑到 slot1 左边/slot4 右边。
        #   旧值给了 62px 余量，等于专门留了一条"被误配后拖出舞台并卡死"的路
        #   （交叉图实测真身被顶在 x=415=旧下界 上再也回不来）。
        lo = min(z[0] for z in self._slots) - 20.0
        hi = max(z[0] for z in self._slots) + 20.0
        self._tracks = [_Track(s[0], lo, hi) for s in self._slots]
        self._cand = [set(range(len(self._slots))) for _ in self._slots]  # 每只落点候选槽集合
        self._side = {}                          # (编号,槽) → 上次在该槽的左/右侧：越过即消除
        self._dwell = {}                         # (编号,槽) → 连续停留帧数：停留即锁定
        self._perm = list(range(len(self._slots)))   # 槽j上站着的是编号perm[j]
        self._pending = set()                    # 进行中的相邻交换(旧路径,保留)
        self._moved_pairs = set()                # 本轮检测到在动的相邻对(下标k=槽k与槽k+1)
        self._mid_cnt = []                       # 每对中点连续有团的帧数
        self._still = 0                          # 连续无运动团帧数(=停稳)
        self._degraded = False                   # 每轮重置跟丢标记
        self._swaps = 0                          # 本轮已确认交换次数
        self._make_roi()                       # 用灯位生成稳定跟踪ROI
        if fr is not None:
            self._grab_templates(fr)           # 全局模板(兜底观测用)
            self._grab_own_tpls(fr)            # ★每只一份自己的模板，供局部逐帧纠正
        self._st = "TRACK"
        self._st_t = self._now()
        self._prev_fr = None
        self._ambig = False                  # 每轮重置交叉歧义标记
        self.begin_phase()               # ★必须建每只的方向/起点表，否则 assoc_obs 直接抛异常
        self._phase_obs = []                  # 本趟扫到的检测框(整趟批量解排列用)
        self._phase_start_perm = list(range(len(self._slots)))   # 锁身份那一刻：编号i站在槽i
        self._t_dir = 0                      # 本趟移动方向(0=未定,一旦定了不许反)
        self._t_front = float(self._slots[slot_i][0])   # 本趟最前点
        self._t_anchor = float(slot_i and self._slots[slot_i][0] or self._slots[slot_i][0])
        self._moved = False                    # 每轮重置:是否已观察到真实移动
        self._settled = False                  # 轨迹是否已停稳(仅记录,答案看按钮变青)
        self._q_open = False                   # 按钮青色状态(发令枪沿检测)
        self.status = "第%d题·真身=%d号(%s)·跟踪中" % (self._round_no, slot_i + 1, how)
        self._dbg(self.status)

    # ---- WATCH：守着已锁定的舞台，等"下一轮的新箭头淡入" ----
    def _arm_watch(self, now):
        """一轮答完不退场：舞台框/灯位/按钮整局不变，就守着这套几何等下一次箭头淡入。
        真机实测整局结构 = 演示轮(150s) + 4 个真问轮(163/170/176/181s)，
        轮间隔 6~7 秒；旧版答完一轮就回 IDLE 重新找白地板，而后续轮地板被彩灯
        染色(S≈71)根本找不到 → 4 个真问轮一个都没处理(158~182s 全程 IDLE)。"""
        self._st = "WATCH"
        self._st_t = now
        self._watch_t = now
        self._votes_arrow, self._votes_adj, self._votes_eye = [], [], []
        self._votes_abs = []
        self._red_ref = self._red_base = None
        self._arrow_seen = False
        self._band_set = False
        self._dead_since = None
        self._tracks = []
        self._real_i = None
        self._prev_fr = None
        self.status = "守着舞台等第%d轮箭头" % (self._round_no + 1)

    def _next_cycle(self, now):
        """★答完一轮：不退场、也不重新定身份。
        真机实测（_dev/diag_arrow 时间线）：红箭头整局只出现一次（150.0~153.5s 指 4 号），
        4 个真问轮里根本没有箭头——游戏是"演示时告诉你哪只有妆，之后连续换位每次点它现在在哪"。
        所以身份只定一次，轨迹/编号/perm 全部延续，只清"本轮排除状态"，等下一次换位。"""
        if not self._tracks:
            self._arm_watch(now)
            return
        self._st = "TRACK"
        self._st_t = now
        self._cycle_t = now
        self._moved = False
        self._stop_cnt = 0
        self._no_obs = 0
        self._ambig = False
        self._swaps = 0
        self._degraded = False
        self._cand = [set(range(len(self._slots))) for _ in self._tracks]
        self._side, self._dwell = {}, {}
        self._pending = set()
        # ★每一趟都要重开方向锁：铁律是"这一趟只许停和向前"，不是"整局只朝一个方向"。
        #   之前只在 _lock 调过一次 begin_phase，四道题共用一份方向，第1趟把某只锁成
        #   向左后，第2趟它向右就被自己判成倒退永久否掉 → 轨迹冻死、答案只在1/4之间跳。
        self.begin_phase()
        bp = getattr(self, "_phase_best", None)
        if bp:
            self._phase_start_perm = list(bp)   # 上一趟的解=这一趟的起点排列
        self._phase_obs = []
        self._moved_pairs = set()
        self._mid_cnt = [0] * max(0, len(self._slots) - 1)
        self._still = 0
        self._reset_follow()
        self._round_no += 1
        self.status = "第%d题·真身=%d号·等下一次换位" % (self._round_no, self._real_i + 1)
        self._dbg(self.status)

    def _watch(self, fr, now):
        if now - getattr(self, "_watch_t", now) > WATCH_MAX:
            self._end_session("守满 %d 秒没有新一轮，本局结束" % int(WATCH_MAX))
            return
        if not getattr(self, "_band_set", False):
            if not self._slots:
                self._end_session("舞台灯位丢失，本局结束")
                return
            self._set_band()
            self._band_set = True
        # 窗口还在不在：幕布是整局都有的硬特征，连续 CLOSE_GRACE 没有=真关了
        if self._stage_alive(fr):
            self._dead_since = None
        else:
            if self._dead_since is None:
                self._dead_since = now
            elif now - self._dead_since >= CLOSE_GRACE:
                self._end_session("测谎窗已关闭，本局结束")
                return
        a, _cx = self.find_arrow(fr)               # ★主信号：绝对色相+形状(整局唯一那支)
        if a is None:
            b, _ch = self._arrow_watch(fr)         # 辅助：相对滚动基准"变亮"=淡入
            if b is not None:
                self._votes_arrow.append(b)
                self._arrow_seen = True
                self.status = "第%d题·箭头淡入中(%d号)" % (self._round_no, b + 1)
        else:
            self._votes_abs.append(a)
            self._arrow_seen = True
            self.status = "第%d题·看到箭头(%d号)" % (self._round_no, a + 1)
        rmaj, how = self._majority(self._votes_abs), "箭头绝对检出"
        if rmaj is None and self._arrow_seen and self._votes_arrow:
            # 差分通道单独不定身份(真机上被 SUCCESS 文案骗过)，只在已经绝对见过
            # 箭头之后当补充票用。
            rmaj, how = self._majority(self._votes_arrow), "箭头淡入差分"
        if rmaj is not None:
            self._lock(int(rmaj), how, fr)
            return
        if self._votes_arrow and now - self._st_t > NO_ROUND_TIMEOUT:
            # 抓到过箭头但票数不集中(两轮箭头重叠/彩灯干扰) → 放弃这次,继续守
            self._votes_arrow = []
            self._st_t = now

    def _end_session(self, why):
        """★静默收场（绝不叫人）：整局结束是正常事件，不是看不清。"""
        self._st = "IDLE"
        self._prev_fr = None
        self._floor_locked = None
        self._floor = None
        self._tracks = []
        self._real_i = None
        self._round_no = 0
        self._reenter_at = self._now() + 5.0      # 小冷却：别把下一局第一题也冷却掉
        self.status = "待机(本局结束)"
        self._dbg(why)
        self._log("【测谎-蘑菇公主】%s" % why)

    # ---- TRACK：帧差运动团 + 一维卡尔曼 + 全排列关联 ----
    # ---- 换位事件模型（比自由点跟踪稳：蘑菇只会占这4个槽） ----
    def _follow_target(self, fr, xs=None):
        """★★只跟我自己标的那一只，而且【不看长相，只看运动】。
        用户 2026-10-28 两条纠正合起来才是正解：
          ①换位不限相邻，1 号可以去 2/3/4 任意一格 → "数相邻交换次数"是错的模型；
          ②对向交汇必定交叉穿过、不会撞回来 → 一趟移动里真身【方向不会反】。
        而四只蘑菇外观完全一致（真机 182s 无聚光灯下逐只比对过），所以模板匹配在这里
        是有害的：我那只的模板会去匹配"恰好站在原来那格上的别人"，把轨迹一次次拽回
        起始槽——这就是之前四个答案全输出 4 的根因。
        正确做法：在合并后的运动团里，挑【与本趟方向一致且离预测位置最近】的那个团
        当成它；团糊在一起/看不见就按速度外推，绝不停。"""
        if self._real_i is None or not self._tracks or not self._slots:
            return
        t = self._tracks[self._real_i]
        t.predict()
        if xs is None:
            xs = self._motion_obs(fr)
        gp = getattr(self, "_gap", 103.0)
        anchor = getattr(self, "_t_anchor", t.x)
        self._t_anchor = anchor
        # ★只信【孤立团】：两只糊在一起时团心落在两之间，拿它当位置本身就错
        #   （真机交叉图里真身线乱跳的第二个病根）。所以先滤掉"旁边 0.75 槽距内
        #   还有别的团"的观测，剩下的才是某一只蘑菇的真实中心。
        iso = [x for x in xs
               if all(abs(x - y) >= gp * 0.75 for y in xs if y != x)]
        best, bd = None, 1e9
        for x in (iso or []):
            d = x - t.x
            if self._t_dir and (x - anchor) * self._t_dir < -gp * 0.35:
                continue                       # 明显往回走 = 不是它（它这趟不会反）
            if abs(d) < bd and abs(d) < gp * 1.25:
                best, bd = x, abs(d)
        if best is not None:
            if self._t_dir == 0 and abs(best - anchor) > 22.0:
                self._t_dir = 1 if best > anchor else -1     # 本趟方向定了就不许反
            if self._t_dir:
                # ★用户铁律：移动只有【停】和【向前】，绝不后退。所以做成硬钳制而不是
                #   "判后退就丢"：只许 >= 最前点(向右)或 <= 最前点(向左)，回退在物理上
                #   不可能发生，噪声也就没法再把线拽来拽去(交叉图里绿线上下乱窜几百次
                #   就是因为只做了软拒绝，36px 以内的小步后退可以反复累积)。
                front = getattr(self, "_t_front", anchor)
                best = max(best, front) if self._t_dir > 0 else min(best, front)
                self._t_front = best
            t.update(best)
            return
        # 糊在一起/看不见 → 按本趟方向匀速外推，同样只许前进或原地，绝不停
        t.coast()
        if self._t_dir:
            front = getattr(self, "_t_front", t.x)
            if self._t_dir > 0:
                t.x = max(t.x, front)
            else:
                t.x = min(t.x, front)
            self._t_front = t.x

    def _reset_follow(self):
        """每趟移动开始前重置：起点=当前所在槽，方向未知。"""
        self._t_anchor = self._tracks[self._real_i].x if (self._tracks and self._real_i is not None) else 0.0
        self._t_front = self._t_anchor          # 本趟最前点(硬钳制的下界/上界)
        self._t_dir = 0

    def _local_track(self, fr):
        """★用户定的跟踪方式：每只在自己的紧门限窗口里逐帧识别纠正位置，
        同时预测速度方向；找到后用这帧的块滚动更新模板；交错那一秒除外（冻结，靠速度穿过去）。
        跟丢也【不停】：只外推，等重新看见再收，绝不因为丢几帧就罢工。
        返回是否全部稳定贴槽（供停稳判定用）。"""
        gp = getattr(self, "_gap", 100.0)
        busy = self._merge_busy()               # 交错中的那几只：不识别、纯速度外推
        fh, fw = fr.shape[:2]
        self._translucency = False              # 本帧是否为半透明帧(分数集体低于上一帧)
        y0 = int(np.median([s[1] for s in self._slots])) if self._slots else fh // 2
        # ★两遍法：若【全部四只的分数都低】说明进入半透明移动期(真机实测分数从 0.99
        #   瞬间跌到 0.37~0.68)，自动把阈值降 TPL_ADAPT_DROP 再收，并置 _translucency=True：
        #   停稳判定在半透明期一律不认账(下一帧往往就是答案揭晓前的静止假象)。
        for i, t in enumerate(self._tracks):
            if t.tpl is None or i in busy:
                t.coast()
                continue
            th, tw = t.tpl.shape[:2]
            gate = gp * (TRACK_GATE * 2.6 if t.lost > REACQ_LOST else TRACK_GATE)
            cx = int(t.x)
            x0 = max(0, cx - int(gate + tw / 2.0))
            x1 = min(fw, cx + int(gate + tw / 2.0))
            yy0 = max(0, y0 - th // 2 - 16)
            yy1 = min(fh, y0 + th // 2 + 16)
            roi = fr[yy0:yy1, x0:x1]
            if roi.shape[0] <= th or roi.shape[1] <= tw:
                t.coast()
                continue
            res = cv2.matchTemplate(roi, t.tpl.astype(np.uint8), cv2.TM_CCOEFF_NORMED)
            _mn, mx, _ml, ml = cv2.minMaxLoc(res)
            t.score = float(mx)
            thr = TPL_LOCAL_THR
            prevs = getattr(self, "_prev_scores", None) or [1.0] * 4
            # ★分数相对上一帧集体下跌=换位/半透明开始(真机:0.99→0.5 就在这一两帧)
            if mx < thr or (t.score < prevs[i] - 0.15 and t.score < 0.85):
                self._translucency = True
            if mx >= thr:
                z = float(x0 + ml[0] + tw / 2.0)
                t.update(z)
                try:
                    patch = fr[yy0 + ml[1]: yy0 + ml[1] + th, x0 + ml[0]: x0 + ml[0] + tw]
                    t.roll_tpl(patch)
                except Exception:
                    pass
            else:
                # ★半透明谷底:观测不可信,不更新位置不滚模板,只外推——
                #   移动前的高分速度还在 vx 里,常速外推会精确落在换位终点,
                #   比在谷底收"错位置"可靠得多(真机谷底只有0.9秒)
                t.coast()
        self._prev_scores = [t.score for t in self._tracks]
        near = 0
        for i, t in enumerate(self._tracks):
            if min(abs(t.x - s[0]) for s in self._slots) < gp * 0.34:
                near += 1
        return near >= 4

    def _swap_track(self, fr):
        """★用户定稿的机制：移动是【相邻两只一组】交换（可能两组同时，如 1↔2 且 3↔4），
        同时开始、同时停。所以不必连续跟每一只，只要回答两件事：
          ①这一轮【哪几对】动了 —— 有团停在某对槽的中点、且连续若干帧
          ②停稳之后 —— 动过的那几对各交换一次，排列叠上去
        ★旧写法错在拿"槽上没团"当"槽空了"：静止的蘑菇在帧差里【根本不产生信号】，
          没观测≠空槽，判据永远对不上，交换次数数错 → 四个答案全落在 4 号上。
        perm[j] = 当前站在槽 j 上的是编号 perm[j]（编号=箭头定身份那次的槽位，跟人走）。"""
        xs = getattr(self, "_obs_xs", None)
        if xs is None:
            xs = self._motion_obs(fr)
        gp = getattr(self, "_gap", 100.0)
        slots = [s[0] for s in self._slots]
        n = len(slots)
        mid_hit = set()
        for x in xs:
            for k in range(n - 1):
                if abs(x - (slots[k] + slots[k + 1]) / 2.0) < gp * 0.30:
                    mid_hit.add(k)
        cnt = getattr(self, "_mid_cnt", None)
        if cnt is None or len(cnt) != n - 1:
            cnt = [0] * (n - 1)
        for k in range(n - 1):
            if k in mid_hit:
                cnt[k] += 1
                if cnt[k] >= SWAP_MIN_FRAMES and k not in self._moved_pairs:
                    self._moved_pairs.add(k)
                    self._dbg("第%d题 检测到 %d<->%d 这一对在动" % (self._round_no, k + 1, k + 2))
            else:
                cnt[k] = 0
        self._mid_cnt = cnt
        # ★"停稳"= 中点没有团了（蘑菇各自回到槽上），不是"画面完全不动"——
        #   舞台上的闪光粒子/呼吸灯一直在动，用"零运动团"当停稳永远等不到
        #   （真机实测：_moved_pairs 正常累积到 3 对，但 _apply_swaps 一次都没触发）。
        stable = not mid_hit
        self._still = getattr(self, "_still", 0) + 1 if stable else 0
        if stable and self._still >= STOP_FRAMES and self._moved_pairs:
            self._apply_swaps()
        return stable

    def _apply_swaps(self):
        """把这一轮动过的相邻对各自交换一次；两对共用一个槽=重叠交换，不敢猜，标歧义。"""
        cnt = list(getattr(self, "_mid_cnt", []) or [])
        # ★冲突消解：一只蘑菇跨两格跑会把相邻两个中点都点亮，真机制里同时换的
        #   两对必然不相邻(如 1↔2 且 3↔4)。所以按"中点连续有团帧数"从强到弱取，
        #   共用槽的后来者丢掉并标歧义(自动档就不点，只识别档照报)。
        pairs = sorted(self._moved_pairs, key=lambda k: -(cnt[k] if k < len(cnt) else 0))
        self._moved_pairs = set()
        self._still = 0
        self._mid_cnt = [0] * max(0, len(self._slots) - 1)
        used = set()
        for k in pairs:
            if k in used or (k + 1) in used or k + 1 >= len(self._perm):
                self._ambig = True
                continue
            used.add(k)
            self._perm[k], self._perm[k + 1] = self._perm[k + 1], self._perm[k]
            self._swaps += 1
            a = self._answer_by_perm()
            self._dbg("第%d题 %d<->%d 交换成立(累计%d) perm=%s 真身现在%d号"
                      % (self._round_no, k + 1, k + 2, self._swaps, self._perm,
                         (a + 1) if a is not None else 0))

    def _answer_by_perm(self):
        """真身编号=开局它站的那个槽号；现在它在哪个槽 → 答案。"""
        if self._real_i is None:
            return None
        for j, ident in enumerate(self._perm):
            if ident == self._real_i:
                return j
        return None

    def _track(self, fr, now):
        # ★超时分三种，处置完全不同（真机实锤：答完题画面静止，一律叫人是误报）
        #   ①还没动过就超时 = 两题之间的空档 → 窗口还在就继续等，不叫人不退场
        #   ②动过之后超时    = 真的跟丢 → 叫人工
        #   ③窗口本身没了    = 本局结束 → 静默收场
        moved = getattr(self, "_moved", False)
        if now - self._st_t > (TRACK_TIMEOUT if moved else CYCLE_TIMEOUT):
            if not moved:
                if self._stage_alive(fr):
                    self._st_t = now
                    self.status = "第%d题·等待换位中" % self._round_no
                else:
                    self._end_session("测谎窗已关闭，本局结束")
                return
            scores = [t.score for t in self._tracks]
            if scores and max(scores) < 0.15:
                self._end_session("测谎窗已关闭，本局结束")
                return
            self._lowconf("第%d题移动超时" % self._round_no)
            return
        # ★发令枪：按钮变青=这一题开始作答（真机整局恰好 4 次，与答案槽一一对齐）。
        #   上升沿立刻出答案，不再靠"猜它停稳了没"——换位只有 0.3~0.9 秒，停稳判定
        #   经常被半透明帧打断，而倒计时只给 4 秒。
        q = self.question_open(fr)
        if q and not getattr(self, "_q_open", False):
            self._q_open = True
            self._st = "SETTLE"
            self._st_t = now
            self._dbg("第%d题按钮变青(发令枪)" % self._round_no)
            return
        self._q_open = q
        # 跟踪 ROI 用【标识期灯位算出的 _roi】(在 _lock 里生成),不再每帧重取白地板——
        # 白地板亮度受聚光灯影响会跳(未剪辑视频实测 383→442→290),拿它当范围会整段跟丢。
        for t in self._tracks:
            t.predict()
        # ★还没开始动之前一直攒背景（MARK 锁得太快攒不满 5 帧，实测背景建不出来）
        if not getattr(self, "_moved", False):
            self._grab_bg(fr)
        # ★主观测=局部模板跟踪：每只在自己紧门限窗口里逐帧纠正位置 + 滚动更新模板；
        #   交错那一秒冻结识别、纯速度外推；跟丢不停（只外推，等重新看见再收）
        # ★真身单独再跟一遍：宽窗口(±1.7槽距)+本趟单向约束。
        #   _local_track 的紧窗口(±35px)等于"盯槽不盯人"，蘑菇换到邻槽就掉出窗口，
        #   所以四只轨迹整局不动、答案永远是定身份那一格。
        self._obs_xs = self._motion_obs(fr)
        self._follow_target(fr, self._obs_xs)
        det_on = getattr(self, "_det", None) is not None
        if det_on:
            # ★正路：外部检测器(YOLO)出框 → 两阶段全局最优配对 → 没配上的靠预测外推续命。
            #   注意不能再落到下面 has_tpl/帧差分支，否则 assoc_obs 的成果会被旧路径覆盖
            #   （真踩过：接线写错导致换了检测器行为完全没变、后来干脆一个答案都不出）。
            pairs = self._obs_pairs(fr)
            self.assoc_obs(pairs)
            stable_local = all(t.lost == 0 for t in self._tracks)
            po = getattr(self, "_phase_obs", None)
            xs_now = sorted(x for x, _c in pairs)
            if po is not None and xs_now and (
                    not po or max(abs(x - z) for x in xs_now for z in po[-1]) > 2):
                po.append(xs_now)
        else:
            has_tpl = any(t.tpl is not None for t in self._tracks)
            if has_tpl:
                stable_local = self._local_track(fr)      # 逐槽模板跟踪（无检测器时的老路）
            else:
                stable_local = False
                xs = self._motion_obs(fr)
                if len(xs) < 3:
                    for x in self._bg_obs(fr):
                        if all(abs(x - o) > 30 for o in xs):
                            xs.append(x)
                xs = sorted(xs)
                if xs:
                    self._assign_update(xs)
                else:
                    for t in self._tracks:
                        t.coast()
        # ★跟丢不停(用户要求)：丢几帧只降置信度继续外推，靠排列约束找回；
        #   只有整轮超时才叫人——中途罢工等于把一次正常换位白白让给人工
        if any(t.lost > COAST_MAX for t in self._tracks):
            self._degraded = True
        if not getattr(self, "_translucency", False):
            self._narrow_cand()
        # ★先确认真的动过，才允许进停稳判定：标识期 4 只本来静止站立，不加这道门会在
        #   移动开始前就判"停稳"，拿原地位置当答案(未剪辑视频实测：锁对4号却答4号,真答案是2号)
        if not getattr(self, "_moved", False):
            disp = max(abs(t.x - self._slots[i][0]) for i, t in enumerate(self._tracks))
            if disp > MOVED_PX or any(abs(t.vx) > STOP_V * 2 for t in self._tracks):
                self._moved = True
            self._stop_cnt = 0
            self._swap_track(fr)                 # 动之前只走一遍(建立基线)，不判停稳
            return
        # 换位事件模型（主）：数相邻交换 + 稳定判定，比连续跟点抗噪
        stable = self._swap_track(fr)
        # 停稳=两种证据任一,且必须:①动过 ②不在半透明帧 ③连续稳定的帧数加倍
        #   (半透明期第一帧静止是假象,真机155.5s分数崩到0.37后立刻误判停稳)
        # ★半透明/换位进行中(分数集体下跌)一律不许判停稳——
        #   真机换位只有 0.3 秒,移动中被灌满停稳计数就等于没跟
        if getattr(self, "_translucency", False):
            self._stop_cnt = 0
        elif (getattr(self, "_moved", False)
                and (stable_local or stable) and all(t.lost == 0 for t in self._tracks)):
            self._stop_cnt += 1
            # ★停稳不再直接当"该答题了"：真机停稳后还要等 6~7 秒按钮才变青，
            #   而半透明/重叠期停稳计数会反复清零，靠它出答案既晚又不稳。
            #   答案只由"按钮变青"这一条发令枪触发（见 _track 里的 question_open）。
            self._settled = self._stop_cnt >= STOP_FRAMES * 2
        else:
            self._stop_cnt = 0
            self._settled = False

    def _merge_busy(self):
        """预测位置相差不到一个身位=正在重叠/超车 → 冻结这几只的更新。
        ★用户指出的关键：此时观测只剩一个"合并团"（中心在两者之间），拿它更新会把
          两只速度拉平、身份立刻错。冻结后纯靠速度外推，两种情况自动正确：
            · 对向交错：向右的穿到右、向左的穿到左
            · 同向超车：快的跑到前面(右)、慢的落在后面(左)
          都不需要看清谁是谁，速度差本身就给出答案。"""
        busy = set()
        n = len(self._tracks)
        md = getattr(self, '_gap', 100.0) * MERGE_FRAC
        for i in range(n):
            for j in range(i + 1, n):
                if abs(self._tracks[i].x - self._tracks[j].x) < md:
                    # ★冻结必须限时：只冻"最近才开始重叠"的。不加时限会出现
                    #   一条轨迹被坏观测钉到边界后，与邻居永远距离很近 → 永久冻结、
                    #   再也恢复不了(实机视频诊断实锤：lost 一路涨到 364)
                    if self._tracks[i].lost < MERGE_FREEZE_MAX and self._tracks[j].lost < MERGE_FREEZE_MAX:
                        busy.add(i)
                        busy.add(j)
        return busy

    def assoc_obs(self, obs):
        """★★轨迹预测给身份，检测只负责"这一帧有什么"（用户口径：计算+预判为主，视觉为辅）。
        obs = [(x, conf)]，来自 YOLO 或帧差团。分两阶段认领（ByteTrack 的核心思想）：
          阶段1 高置信框 → 按【预测位置】最近认领，并受"本趟只许向前"钳制；
          阶段2 还没认领上的轨迹 → 去捡【低置信框】。重叠期检测只给一个糊框或干脆漏检，
                 低置信框往往就是被压住的那只，捡回来就能续命，而不是判它丢了。
          两阶段都没份的轨迹 → 匀速外推，绝不静默删除、绝不停（用户："哪怕跟丢了也不会停下来"）。
        为什么不能"各找最近的框"：四只糊在一起时只有一个框，谁最近谁拿到，另外三条
        轨迹就被判丢失→重连时按槽位乱接，身份当场串。必须按预测位置抢，预测靠的是速度。
        返回：本轮被更新的轨迹下标集合。"""
        if not self._tracks or not obs:
            for t in self._tracks:
                t.coast()
            return set()
        hi = [o for o in obs if o[1] >= HI_CONF]
        lo = [o for o in obs if o[1] < HI_CONF]
        for t in self._tracks:
            t.predict()

        def match(pool, gate_frac):
            """★全局最优配对（穷举），不是"轮流抢最近的框"。
            贪心认领在重叠期必错：糊框只有 1 个，先轮到哪条轨迹就被哪条抢走，
            另一条只能空转 → 身份当场串（合成测试实测：真身 lost=8、误差最大 210px）。
            四只×四框最多 4!=24 种配法，直接穷举总距离最小的那种，并让"本趟倒退"
            的配法代价置为无穷大（用户铁律：只许停和向前）。"""
            # ★不能把"丢太久"的轨迹永久踢出配对：真机踩过的大坑——一旦 lost 超过
            #   COAST_MAX 就再也回不来，三条轨迹从第150秒起冻死在开局槽位(lost涨到902)，
            #   于是 Q1 明明有4个干净框[485,594,692,794]却只有真身有资格认领，
            #   一一对应只能把它塞进剩下的极端格 → 答案在1/4之间跳。
            #   正确做法：永远允许重认领，只是丢得越久门限放得越宽。
            ti = [i for i, t in enumerate(self._tracks) if i not in used]
            if not ti or not pool:
                return []
            g0 = getattr(self, "_gap", 103.0) * gate_frac
            # 丢得越久，允许的重认领范围越大（最多盖住整条舞台），保证死轨迹能复活
            gates = [min(g0 * 3.0, g0 * (1.0 + self._tracks[i].lost / 60.0)) for i in ti]
            cost = [[abs(pool[j][0] - self._tracks[i].x) for j in range(len(pool))] for i in ti]
            for a, i in enumerate(ti):
                for b in range(len(pool)):
                    if cost[a][b] > gates[a] or self._is_backward(i, pool[b][0]):
                        cost[a][b] = float("inf")
            best, bc, pick = None, float("inf"), None
            m = min(len(ti), len(pool))
            for perm in itertools.permutations(range(len(pool)), m):
                c = sum(cost[a][perm[a]] for a in range(m))
                if c < bc:
                    bc, best = c, perm
            if best is None or bc >= float("inf"):
                return []
            return [(ti[a], pool[best[a]][0]) for a in range(m)]

        used, upd = set(), set()
        for i, x in match(hi, 0.62):                    # 阶段1：高置信框
            used.add(i)
            self._update_track(i, x)
            upd.add(i)
        rest = [j for j in range(len(lo)) if j not in used]
        for i, x in match(lo, 1.15):                    # 阶段2：低置信框只用来续命
            used.add(i)
            self._update_track(i, x)
            upd.add(i)
        for i, t in enumerate(self._tracks):
            if i not in upd:
                t.coast()                              # 跟丢不停：纯外推，绝不删轨迹
        return upd

    def _is_backward(self, i, x):
        """用户铁律：移动只有【停】和【向前】，绝不后退。
        每只蘑菇各自记本趟起点和方向（_dir_map/_anchor_map），方向一旦确立就硬拒倒退观测。"""
        d = self._dir_map.get(i, 0)
        if not d:
            return False
        a = self._anchor_map.get(i, x)
        return (x - a) * d < -getattr(self, "_gap", 103.0) * 0.2

    def _update_track(self, i, x):
        t = self._tracks[i]
        t.update(x)
        a = self._anchor_map.setdefault(i, x)
        if self._dir_map.get(i, 0) == 0 and abs(x - a) > 22.0:
            self._dir_map[i] = 1 if x > a else -1      # 本趟方向定了就不许反

    def begin_phase(self):
        """每趟移动开始：把方向和起点清空（方向只能在新的这趟里重新确立）。"""
        self._dir_map = {}
        self._anchor_map = {i: t.x for i, t in enumerate(self._tracks)}

    def _assign_update(self, xs):
        """匿名观测团 ↔ 编号轨迹：全排列最小代价关联。重叠中的轨迹只外推不更新。
        ★编号 1~4 跟人走：外观一样也强行区分，这样每只的落点候选才能单独算。"""
        import itertools
        busy = self._merge_busy()
        free = [i for i in range(len(self._tracks)) if i not in busy]
        used = set(busy)
        # 观测数 < 自由轨迹数 = 有目标重叠或被遮，此时那个"合并团"不属于任何一只，
        # 硬分给谁都会把它拽偏 → 一律不外接，全部靠速度外推（"看不清也没关系"）
        if free and xs and len(xs) >= len(free):
            m, f = len(xs), len(free)
            best, bc = None, 1e18
            second = 1e18
            for perm in itertools.permutations(range(m), min(m, f)):
                c = sum(abs(xs[perm[i]] - self._tracks[free[i]].x) for i in range(len(perm)))
                if c < bc:
                    second, bc, best = bc, c, perm
                elif c < second:
                    second = c
            gp = getattr(self, '_gap', 100.0)
            if best is not None and bc < gp * 1.2 * max(1, f) / 4.0:
                # 关联余量过小=身份本质有歧义 → 打标记(自动档拒点叫人)
                if (second - bc) < AMBIG_MARGIN and len(best) > 1:
                    self._ambig = True
                for k in range(len(best)):        # best 长度=min(自由数,观测数)
                    # 逐对体检：单对偏差超过 0.6 槽距就是错配，宁可不更新也别拽偏
                    if abs(xs[best[k]] - self._tracks[free[k]].x) < gp * 0.6:
                        self._tracks[free[k]].update(xs[best[k]])
                        used.add(free[k])
        for i, t in enumerate(self._tracks):
            if i not in used:
                t.coast()
        # ★排列约束传播：某只落点候选唯一 → 从其余划掉该槽（一一对应）。
        #   跟丢一只不要紧，另外三只定了，第四只由排除法算回。
        self._propagate()

    def _narrow_cand(self):
        """★用户定的"候选线 + 越过即消除"：
        每只出发时向其余三槽各画一条候选线；它【穿过】某个槽而没停 → 划掉那个槽；
        在某个槽上【停留】不动 → 候选直接锁成那一个。四个都这么算，线越画越少。
        判"越过/停留"都是离散事件，比连续跟点抗噪得多。"""
        if not self._cand or len(self._cand) != len(self._tracks):
            self._cand = [set(range(len(self._slots))) for _ in self._tracks]
            self._side, self._dwell = {}, {}
        gp = getattr(self, "_gap", 100.0)
        dead = gp * 0.25                         # 槽两侧死区：进出死区才算"越过/停留"
        for i, t in enumerate(self._tracks):
            for j, s in enumerate(self._slots):
                if j >= len(self._cand[i]):
                    continue
                side = -1 if t.x < s[0] - dead else (1 if t.x > s[0] + dead else 0)
                key = (i, j)
                prev = self._side.get(key)
                if side == 0:                    # 正压在该槽上 → 累计停留
                    self._dwell[key] = self._dwell.get(key, 0) + 1
                    if self._dwell[key] >= DWELL_FRAMES:
                        self._cand[i] = {j}      # 停稳在这 → 锁定
                else:
                    self._dwell[key] = 0
                    if prev is not None and prev != side:
                        self._cand[i].discard(j)  # 从一侧穿到另一侧=路过没停 → 划掉
                    self._side[key] = side
            if not self._cand[i]:                # 全被划掉=判读异常，保守退回全集
                self._cand[i] = set(range(len(self._slots)))
                self._ambig = True
        self._propagate()

    def _propagate(self):
        """排列约束传播：某只落点唯一 → 从其余划掉该槽（一一对应）。
        跟丢一只也不致命：另外三只定了，第四只由排除法算回。"""
        n = len(self._cand)
        if n != len(self._tracks):
            return
        for _ in range(n):
            changed = False
            for i in range(n):
                if len(self._cand[i]) == 1:
                    s = next(iter(self._cand[i]))
                    for j in range(n):
                        if j != i and s in self._cand[j] and len(self._cand[j]) > 1:
                            self._cand[j].discard(s)
                            changed = True
            if not changed:
                break

    # ---- SETTLE：真身 x → 最近灯位 = 答案 ----
    @staticmethod
    def assign_perm(xs, slots):
        """★停稳时的决定性一步：四只必然【各占一格、一一对应】，所以把四条轨迹的 x
        分给四个槽不能各自找最近（两只挤在同一格附近时会都判到同一格），而是求
        全局最优的一一对应。槽只有 4 个 → 4! = 24 种排列直接穷举，比匈牙利算法省事且零歧义。
        这一步能吃掉半格级的漂移误差：哪怕我那只的 x 估偏了 40px，只要整体分配仍是
        唯一最优，它落在哪一格照样判对。返回 tracks[i] → 槽下标 的列表。"""
        n = len(xs)
        if not n or not slots or n > len(slots):
            return []
        best, bc = None, float("inf")
        for perm in itertools.permutations(range(len(slots)), n):
            c = sum(abs(float(xs[i]) - slots[perm[i]][0]) for i in range(n))
            if c < bc:
                best, bc = perm, c
        return list(best)

    def set_detector(self, fn):
        """挂一个外部观测源 fn(frame) -> [(中心x, 置信度), ...]。
        挂了它，跟踪就吃这个（例如 YOLO 检出的四只蘑菇）；不挂就仍吃帧差运动团。
        ★为什么做成插拔：YOLO 要导成 ONNX 用 cv2.dnn 跑（宿主环境 yolo26 的
        torch1.11 + numpy2.0.2 互转是坏的，运行时不能依赖 torch），
        而独立评测可以直接用 ultralytics——同一套跟踪/预测代码两边都能验。"""
        self._det = fn

    def _obs_pairs(self, fr):
        """当前帧的观测 [(x, conf)]：优先外部检测器，退回帧差运动团(置信按面积给)。"""
        det = getattr(self, "_det", None)
        if det is not None:
            try:
                return [(float(x), float(c)) for x, c in det(fr)]
            except Exception:
                pass
        return [(x, 0.9) for x in self._motion_obs(fr)]

    def solve_phase(self):
        """★★整趟批量解排列（换层次的正解，替代"在交错瞬间认出谁是谁"）。
        一趟移动的头尾都是干净状态（四只各占一格），中间再乱也无所谓：
          · 起点 = 上一趟停稳时的排列（已知）
          · 终点 = 本趟停稳时的四个框（都在格上，很干净）
          · 候选 = 4! = 24 种终点排列
          · 打分 = 假设每只从起点格【匀速单调】走到终点格（用户铁律：只许停和向前、
                   一趟最多挪3格、停稳必落格），这条路径族在每一帧给出4个预测位置，
                   与该帧实际检到的框做一次最优一一对应，距离和累加
          · 取总分最小的排列，答案 = 真身在该排列下的终点格
        为什么必须换：四只一个模子，逐帧在线关联在交错那一瞬【必然】分不清谁是谁
        （真机实测 Q1 就错：编号1被认成原地没动，实际它与真身对调），错一次全程错；
        而批量解只需要头尾各认一次，中间用整体一致性挑排列——问题规模就是 24 个候选。
        这也正是那位作者"融合后再分离搞了两周"的环节：他还在逐帧跟。"""
        obs = getattr(self, "_phase_obs", []) or []
        start = getattr(self, "_phase_start_perm", None)
        n = len(self._slots)
        if not obs or not start or n != 4:
            return None
        if len(obs) > 60:                       # 帧太多就抽稀，24×60×24 规模刚好
            step = -(-len(obs) // 60)
            obs = obs[::step]
        K = len(obs)
        sx = [self._slots[start[i]][0] for i in range(n)]
        best, bc = None, float("inf")
        for perm in itertools.permutations(range(n)):
            ex = [self._slots[perm[i]][0] for i in range(n)]
            total = 0.0
            for k, boxes in enumerate(obs):
                f = k / float(max(1, K - 1))
                pred = [sx[i] + (ex[i] - sx[i]) * f for i in range(n)]
                m = min(len(boxes), n)
                b2 = float("inf")
                for pa in itertools.permutations(range(n), m):
                    c = sum(abs(boxes[a] - pred[pa[a]]) for a in range(m)) / float(m)
                    if c < b2:
                        b2 = c
                total += b2
            if total < bc:
                bc, best = total, list(perm)
        return best

    def _settle(self, fr, now):
        if self._real_i is None or not self._tracks:
            self._lowconf("停稳但无真身ID")
            return
        # ★答案以"数交换叠排列"为准（用户机制：相邻两只一组交换，同时开始同时停），
        #   其次才用候选集唯一值，最后退回轨迹 x 最近槽。
        # ★答案=停稳时四条轨迹→四格的全局最优一一对应里，真身拿到的那一格。
        #   比"各自找最近"稳：重叠后两条轨迹的 x 可能都偏向同一格，各自最近会撞格；
        #   一一对应强制四只各归一格，把这种错误纠正掉。
        # ★答案优先用【整趟批量解排列】：头尾各认一次，中间用整体一致性挑排列。
        try:
            bp = self.solve_phase() if getattr(self, "_det", None) is not None else None
        except Exception as e:
            self._dbg("solve_phase异常: %r" % e)
            bp = None
        self._phase_best = bp
        xs = [t.x for t in self._tracks]
        ap = self.assign_perm(xs, self._slots)
        # ★停稳后把四条轨迹【吸附到各自被分配的那一格】：清零累积漂移。
        #   不吸的话外推误差一路背着跑——真机实测第2题时四条轨迹变成
        #   [457,457,808,808]，全挤在钳制边界上顶死，之后再也解不出来。
        #   吸附之后，每一趟只需要解"这一次换了谁"，不必承担前几趟的误差。
        if ap and len(ap) == len(self._tracks):
            for i, j in enumerate(ap):
                t = self._tracks[i]
                t.x = float(self._slots[j][0])
                t.vx = 0.0
                t.lost = 0
            self.begin_phase()      # 新的一趟：方向和起点重新确立
        pa = self._answer_by_perm()
        cd = getattr(self, "_cand", None)
        if bp is not None and self._real_i < len(bp):
            self._ans = bp[self._real_i]          # 批量解优先
        elif ap and self._real_i < len(ap):
            self._ans = ap[self._real_i]
        elif pa is not None:
            self._ans = pa
        elif cd and len(cd[self._real_i]) == 1:
            self._ans = next(iter(cd[self._real_i]))
        else:
            rx = self._tracks[self._real_i].x
            self._ans = int(np.argmin([abs(rx - s[0]) for s in self._slots]))
        self._answers.append(self._ans + 1)      # 整局逐轮答案留痕(UI/测试都看这个)
        self._save_dbg(fr)
        if self.mode == 1:
            _tag = "(有交叉歧义,仅参考)" if getattr(self, "_ambig", False) else ""
            self.status = "第%d轮·答案=%d号%s(只识别未点击,请人工)" % (
                self._round_no, self._ans + 1, _tag)
            self._log("【测谎-蘑菇公主】%s" % self.status)
            self._next_cycle(now)               # ★身份只有一个：继续跟下一题的换位
            return
        if getattr(self, "_ambig", False):
            # 自动档遇到本轮有交叉歧义 → 拒绝点击叫人(点错=白送一次风控,绝不赌)
            self._lowconf("第%d轮出现过交叉歧义,不点击" % self._round_no)
            return
        self._st = "CLICK"
        self._click_t = now + random.uniform(*CLICK_DELAY)
        self.status = "第%d轮·停稳·准备点%d号" % (self._round_no, self._ans + 1)

    # ---- CLICK：随机延时后点号码按钮 ----
    def _click_tick(self, fr, now):
        if now < self._click_t:
            return
        bx, by = self._button_pos(self._ans, fr)
        ok = self._click(bx + random.randint(-CLICK_JIT, CLICK_JIT),
                         by + random.randint(-2, 2))
        self.stats["rounds_ok"] += 1
        self._save_cfg()
        self._dbg("第%d轮点%d号(%d,%d) ok=%s" % (self._round_no, self._ans + 1, bx, by, ok))
        self.status = "第%d轮已点%d号" % (self._round_no, self._ans + 1)
        if self._round_no >= 8:                  # 保险丝：真机一局最多演示轮+4轮
            self._end_session("已答 %d 题，本局结束" % self._round_no)
        else:
            self._next_cycle(now)                # ★不退场：接着跟下一题的换位

    # ---- 调试存图（带灯位/真身标注，便于实机核对与标定） ----
    def _save_dbg(self, fr):
        try:
            if self._dbg_n >= 20:
                return
            self._dbg_n += 1
            img = fr.copy()
            # ★候选线：每只从自己的框向"还可能落在哪些槽"各画一条线，
            #   穿过一个槽就把那条线划掉、只剩一条时即答案——用户要的可视化推理。
            y0 = self._slots[0][1] if self._slots else 400
            for i, t in enumerate(self._tracks):
                x = int(t.x)
                col = (0, 0, 255) if i == self._real_i else (0, 200, 0)
                for j in (self._cand[i] if i < len(self._cand) else set()):
                    cv2.line(img, (x, y0), (int(self._slots[j][0]), y0 + 70),
                             (0, 160, 255) if i == self._real_i else (180, 180, 180), 1)
                cv2.rectangle(img, (x - 30, y0 - 40), (x + 30, y0 + 40), col, 2)
                cv2.putText(img, str(i + 1), (x - 8, y0 - 46), 0, 0.9, col, 2)
                cs = sorted(z + 1 for z in (self._cand[i] if i < len(self._cand) else set()))
                if cs:
                    txt = str(cs[0]) if len(cs) == 1 else "?".join(map(str, cs))
                    cv2.putText(img, txt, (x - 16, y0 + 62), 0, 0.62, (255, 120, 0), 2)
            if getattr(self, "_ans", None) is not None:
                cv2.putText(img, "ANS=%d" % (self._ans + 1), (20, 40), 0, 1.1, (0, 255, 255), 3)
            cv2.imwrite(os.path.join(LP_DIR, "dbg_%d_%d.png" % (int(time.time()) % 100000, self._dbg_n)), img)
        except Exception:
            pass
