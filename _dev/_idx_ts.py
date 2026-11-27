# -*- coding: utf-8 -*-
"""目标状态（TargetState）—— 独立功能模块·单一数据源（用户2026-11-10定稿）。

【这个模块干什么】只回答一个问题：现在【有没有目标】——怪、血条、伤害数字，
以及反过来的 is_empty（连续 N 个检测轮三者皆无=当前怪判死，应换怪）。
全项目"有没有怪/血伤/怪死没死"的判定只在这里算一遍，其它代码（has_target、
无怪分支、攻击松手、巡游门）只读结果，不再各自计算，保证同一功能只有一个口径、
不重复、好维护。

【判死口径（用户2026-11-10定稿）】按面板「失帧换怪」的【帧数】，不按固定毫秒：
  每个检测轮（怪/血/伤害三个 feed 落在同一轮）结算一次——当轮怪、血条、伤害
  三者都空 → 连续空帧 +1；任一非空 → 连续空帧清零。连续空帧达到 set_miss_max
  传入的面板帧数（vital_miss_max）→ is_empty=True，判定当前怪死、可换怪。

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
ROUND_FRESH_MS = 1500.0   # 本轮真命中的新鲜窗：超过这个时间没更新，round_* 不再当真
ROUND_TOL_MS = 50.0       # 同一检测轮内各 feed 的时间戳容差；超过=进入新一轮
# ★★[2026-11-11 用户定稿·根因] 原来是 200ms，而检测周期约 100ms → 三通道永远落在同一轮、
#   _empty_frames 只可能是 0/1，永远到不了「失帧换怪」5 → is_empty 恒 False → 打完不停。
#   改成 50ms：同一轮的三次 feed（几百微秒内）仍算一轮，下一轮（≈100ms 后）必然开新轮。


class TargetState(object):
    """目标状态判定器：外部喂数据，按检测轮统一结算，结果只读。"""

    def __init__(self):
        self._lock = threading.Lock()
        # 各通道最后一次"真命中"时刻（毫秒，0=从未）
        self._monster_t = 0.0
        self._hp_t = 0.0
        self._dmg_t = 0.0
        self._last_data_t = 0.0     # 最后一次喂入任何数据的时刻（判断检测是否还活着）
        self._running = False
        # 最近一次喂入的原始数量（诊断用）
        self._monster_n = 0
        self._hp_n = 0
        self._dmg_n = 0
        # ★★[2026-11-11 用户定稿·判死唯一出口] 关联窗 + 判死分类
        #   两个窗各管各的：怪用「怪物关联窗」、血条/伤害用「血伤关联窗」(含 Y 血伤带)。
        #   窗外的框/点不算这只怪的证据 → 别只怪的血条救不活当前目标。
        self._target_pos = None      # 判定对象位置 (x,y)；None=没有对象
        self._mon_win = 60           # 面板「怪物关联窗」mon_pool_win
        self._vital_win = 0          # 面板「血伤关联窗」vital_pool_win（0=不限）
        self._y_up = 150             # 血伤带 Y 上（基点上方 px）
        self._y_dn = 0               # 血伤带 Y 下（基点下方 px）
        self._ever_hp = False        # 曾见血伤（区分「打死」与「假怪」）
        self._attacked = False       # 已出手（未出手不判死）
        # 失帧换怪门限（面板帧数，默认5）；连续空帧计数
        self._miss_max = 5
        self._empty_frames = 0
        # 当前轮基准时间戳 + 当轮三通道非空标志
        self._round_t = 0.0
        self._r_mon = False
        self._r_hp = False
        self._r_dmg = False
        self._now_ms = 0.0         # 判定基准时间=最后一次feed的时间戳(数据驱动,可离线单测)
        self.debug_log = None       # 可选：外部传 _debug_log，打 1Hz 状态行
        self._log_t = 0.0

    # ---------------- 配置（外部面板传入）----------------
    def set_miss_max(self, n):
        """面板「失帧换怪」帧数（vital_miss_max，2-20）：血伤通道连续多少轮全空才判死。"""
        with self._lock:
            try:
                self._miss_max = max(1, int(n))
            except Exception:
                pass

    def set_win(self, mon_win=None, vital_win=None, y_up=None, y_dn=None):
        """面板两个关联窗 + 血伤带 Y（各管各的：怪用 mon_win，血条/伤害用 vital_win+Y）。"""
        with self._lock:
            if mon_win is not None:
                self._mon_win = max(0, int(mon_win))
            if vital_win is not None:
                self._vital_win = max(0, int(vital_win))
            if y_up is not None:
                self._y_up = max(0, int(y_up))
            if y_dn is not None:
                self._y_dn = max(0, int(y_dn))

    def set_target(self, pos):
        """判定对象位置 (x,y) 或 None。窗过滤以它为中心；换了对象就清「曾见血伤」和空帧计数。"""
        with self._lock:
            try:
                np_ = (int(pos[0]), int(pos[1])) if pos else None
            except Exception:
                np_ = None
            if np_ != self._target_pos:
                self._ever_hp = False
                self._empty_frames = 0
            self._target_pos = np_

    def set_attacked(self, flag):
        """已出手标志：出过手才允许判「假怪」；走近/转身/跳打过程不判死。"""
        with self._lock:
            self._attacked = bool(flag)

    def _in_band(self, cx, cy, vital=False):
        """点(框中心)是否在判定对象的关联窗内。vital=True 用血伤窗(含 Y 带)，否则怪物窗。
        对象为空 → 不算这只怪的证据。须持锁调用。"""
        t = self._target_pos
        if not t:
            return False
        try:
            dx = int(cx) - int(t[0])
            dy = int(cy) - int(t[1])
            if vital:
                w = int(self._vital_win or 0)
                if w > 0 and abs(dx) > w:
                    return False
                return (-int(self._y_up or 0)) <= dy <= int(self._y_dn or 0)
            w = int(self._mon_win or 0)
            if w <= 0:
                return True
            return (abs(dx) + abs(dy)) <= w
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
                self._ever_hp = False
                self._attacked = False
                self._target_pos = None

    def _roll_round(self, now):
        """若 now 已进入新检测轮：先结算上一轮空帧，再开新轮。须持锁调用。"""
        self._now_ms = now
        if self._round_t and (now - self._round_t) <= ROUND_TOL_MS:
            return  # 还是同一轮
        if self._round_t:
            # 结算上一轮：三通道皆空 → 空帧+1；任一非空 → 清零
            if not (self._r_mon or self._r_hp or self._r_dmg):
                self._empty_frames += 1
            else:
                self._empty_frames = 0
        self._round_t = now
        self._r_mon = self._r_hp = self._r_dmg = False

    def feed_monsters(self, monsters, now_ms=None):
        """怪表（YOLO 识别结果）。★只把「怪物关联窗」内的真检出记为当轮有怪证据；
        计数不参与判死（判死只在血伤通道），也不清零失帧计数。"""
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
                        if self._in_band((int(_b[0]) + int(_b[2])) // 2,
                                         (int(_b[1]) + int(_b[3])) // 2):
                            self._r_mon = True
                            break
                    except Exception:
                        continue

    def feed_hp(self, hp_boxes, now_ms=None):
        """血条命中框 (x,y,w,h)。★只有落在判定对象「血伤关联窗」（含 Y 带）内的命中才算
        这只怪的血伤证据——窗外的血条（别只怪/残影）不再延长当前目标的存活。"""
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
                    if self._in_band(int(_b[0]) + int(_b[2]) // 2,
                                     int(_b[1]) + int(_b[3]) // 2, vital=True):
                        nd += 1
                except Exception:
                    continue
            if nd > 0:
                self._hp_t = now
                self._r_hp = True
                self._ever_hp = True
                self._empty_frames = 0

    def feed_dmg(self, now_ms=None, hit=False, dmg_boxes=None):
        """伤害数字。给了 dmg_boxes 就按「血伤关联窗」过滤后判命中；没给沿用 hit（旧口径）。"""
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
                        if self._in_band(int(_b[0]) + int(_b[2]) // 2,
                                         int(_b[1]) + int(_b[3]) // 2, vital=True):
                            nd += 1
                    except Exception:
                        continue
                hit = nd > 0
            self._dmg_n = 1 if hit else 0
            if hit:
                self._dmg_t = now
                self._r_dmg = True
                self._ever_hp = True
                self._empty_frames = 0

    # ---------------- 判定（唯一口径，只在这里算）----------------
    def _read(self):
        with self._lock:
            now = self._now_ms
            return dict(run=self._running, now=now,
                        mt=self._monster_t, ht=self._hp_t, dt=self._dmg_t,
                        mn=self._monster_n, hn=self._hp_n, dn=self._dmg_n,
                        last=self._last_data_t, miss_max=self._miss_max,
                        empty=self._empty_frames)

    def _effective_empty(self):
        """已结算空帧 + 当前轮实时空帧（当前轮已开始且三通道全空=算1帧）。须持锁。"""
        e = int(self._empty_frames)
        if self._round_t and not (self._r_mon or self._r_hp or self._r_dmg):
            e += 1
        return e

    @staticmethod
    def _now(now_ms):
        return float(now_ms if now_ms is not None else time.time() * 1000.0)

    def _round_true(self, t, now):
        """本轮真命中：当帧/新鲜窗内有真命中。"""
        return bool(t) and 0 <= (now - t) <= ROUND_FRESH_MS

    # ---------------- 输出（别处只读）----------------
    @property
    def round_monster(self):
        d = self._read()
        return d["run"] and self._round_true(d["mt"], d["now"])

    @property
    def hit_this_round(self):
        """本轮「血伤关联窗」内是否有血伤证据（血条或伤害）。松手/继续攻击只看这个。"""
        with self._lock:
            return bool(self._running and (self._r_hp or self._r_dmg))

    @property
    def round_hp(self):
        d = self._read()
        return d["run"] and self._round_true(d["ht"], d["now"])

    @property
    def round_dmg(self):
        d = self._read()
        return d["run"] and self._round_true(d["dt"], d["now"])

    @property
    def has_monster(self):
        d = self._read()
        return d["run"] and self._round_true(d["mt"], d["now"])

    @property
    def has_hp(self):
        d = self._read()
        return d["run"] and self._round_true(d["ht"], d["now"])

    @property
    def has_dmg(self):
        d = self._read()
        return d["run"] and self._round_true(d["dt"], d["now"])

    @property
    def has_target(self):
        """怪/血条/伤害任一在新鲜窗内 = 还有目标。"""
        d = self._read()
        if not d["run"]:
            return False
        return self._round_true(d["mt"], d["now"]) or self._round_true(d["ht"], d["now"]) \
            or self._round_true(d["dt"], d["now"])

    @property
    def round_hit(self):
        """本轮任一通道真命中（不含保持），巡游门 fresh 口径用。"""
        d = self._read()
        if not d["run"]:
            return False
        return self._round_true(d["mt"], d["now"]) or self._round_true(d["ht"], d["now"]) \
            or self._round_true(d["dt"], d["now"])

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
    def is_empty(self):
        """★★[2026-11-11 用户定稿·判死唯一出口] 当前怪死没死，全项目只看这一个。
        口径：只数【血伤通道】（血条/伤害），只认落在判定对象「血伤关联窗」内的命中；
        连续 miss_max 个检测轮（面板「失帧换怪」=5）窗内无命中 = 判死。
        - 没有判定对象 → True（IDLE，没有可打的目标）
        - 未出手且从未见血伤 → False（走近/转身中不判死，防半路丢锁横跳）
        - 出过手 → 满 miss_max 轮即判死（打死或假怪，由 dead_kind 区分）
        怪通道（面板「失帧清怪」）只决定池里删不删条目，不参与这里的判死。"""
        d = self._read()
        if not d["run"]:
            return True
        with self._lock:
            if self._target_pos is None:
                return True
            if not self._attacked and not self._ever_hp:
                return False
            return self._effective_empty() >= int(self._miss_max)

    @property
    def dead_kind(self):
        """判死分类（只在 is_empty=True 时有意义）：
        KILL=曾见血伤→打死；PHANTOM=从未见血伤且已出手→空怪/假怪；
        LOST=从未见血伤且未出手→目标丢失；IDLE=没有判定对象。"""
        if not self.is_empty:
            return ''
        with self._lock:
            if self._target_pos is None:
                return 'IDLE'
            if self._ever_hp:
                return 'KILL'
            return 'PHANTOM' if self._attacked else 'LOST'

    def snapshot(self):
        """只读快照（诊断/日志用），不含可变引用。"""
        d = self._read()
        with self._lock:
            eff_empty = self._effective_empty()
        return {
            "running": d["run"],
            "has_monster": self._round_true(d["mt"], d["now"]),
            "has_hp": self._round_true(d["ht"], d["now"]),
            "has_dmg": self._round_true(d["dt"], d["now"]),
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
            self.debug_log("[目标状态] 有目标=%s 判死=%s 空帧=%d/%d 本轮命中=%s 怪%d 血条%d 伤害%d 数据龄=%d毫秒"
                           % (_cn(s["has_target"]), _cn(s["is_empty"]),
                              s["empty_frames"], s["miss_max"], _cn(s["round_hit"]),
                              int(_rn.get("monster", 0) or 0), int(_rn.get("hp", 0) or 0),
                              int(_rn.get("dmg", 0) or 0), s["data_age_ms"]))
        except Exception:
            pass
