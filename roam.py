# -*- coding: utf-8 -*-
"""巡路(roam)内核 —— 点级绿线图 + 代价寻路 + 蛇形点列 + 失败拉黑重算。

用户2026-11-11定稿(原话):
  「归位直接被巡路取代」「巡路分二部分,一部分找怪,第二部分找位置坐标」
  「不再计算人物和怪之间的距离差,直接算路径,不需要算是不是同一层」
  「绿线相连的直走,绿线有间隔的跳」「上下绿线直接上跳,左右绿线就横线」
  「能走就走,走不了就跳,能跳就跳,跳不了就上下梯子」「要用最近的距离,能不用梯子就不用」
  「向下不用算是不是能过去,都能过,都能下跳;下跳不了就走梯子」
  「到那里尝试三次后过不去,换一条路」
  「打怪只管攻击范围内有没有怪,身体由巡路带着跑;打怪时巡路把主权给他,不再移动」

本模块只做几何+决策, 不碰界面/键鼠/截图(纯逻辑, 可 L2 单测):
  · 图: 节点=绿线原始点(route_022_platforms.json 的 platforms[].points) + 梯子两端
  · 边: walk(同线相邻) / jump(任意两点最近且 ≤ 跳跃容差) / ladder(梯子两端) / descend(向下, 一律可过)
  · 搜索: Dijkstra, 代价 walk<ladder<descend, jump 带起跳惩罚 → 「能走就走,走不了跳,跳不了梯」
  · 失败: 同一条边 3 次过不去 → 拉黑(死边)并重算次优; 无替代 → 报不可达原因
  · 蛇形: 路径=点序列, 每走到一个点前进一格(点消失), 支持只重算尾段(目标移动时)

坐标口径: 全部是【小地图 px】(绿线/梯子/人物光点/怪映射点同一坐标系)。
跳跃容差 jump_d 也是小地图 px = 面板『跳跃距离(游戏px)』÷ 倍率 k(见 dt_main._gap_jump_map_d)。
"""

import json
import math
import os

# ===== 代价与门槛(单位: 小地图 px / 抽象代价) =====
WALK_MAX_PX = 3.5        # 同线相邻点最大间距(route_022 实测 ≤3.2), 超过=断口, 不算 walk
JUMP_PENALTY = 40.0      # 起跳风险惩罚(跳一次比走同距离贵, 但比绕梯便宜)
WALK_PER_PX = 1.0        # 走路每 px 代价
JUMP_PER_PX = 1.5        # 跳越每 px 代价
LADDER_FIXED = 30.0      # 上下一次梯的固定代价
LADDER_PER_SEC = 20.0    # 梯子每秒攀爬代价(duration_sec)
DESCEND_COST = 200.0     # 下跳固定代价(落点不精准, 比梯子贵: 能梯就梯)
DESCEND_MAX_DY = 120.0   # 下跳允许的最大落差(小地图 px); 向下不判能否过, 只防跨半张图乱掉
DESCEND_MAX_DX = 80.0    # 下跳允许的最大水平偏移(要落在下方台上, 不是飞出去)
LADDER_SNAP_PX = 10.0    # 梯端点吸附半径(route_022 实测 0~8.1px; 层间距约 16px, 不能再放大)
# ★[2026-11-14] 这里原来有个 JUMP_UP_LADDER_MIN_DY = 10.0「向上Y差>=10 一律不建跳边、必须上梯」,
#   按用户当日口径整条删除(「没有跨层这个事了…不用分说超过10PX不能跳或一定要上梯这样的事,
#   最终要用哪一种要通过路径的计算来」)。"能不能跳"只由下面这两个能力值决定:
#   jump_d(跳远)/jump_high(跳高) —— 同源于面板"跳跃距离"与学习生效值, 不再叠第二套高度规则。
GOAL_SNAP_PX = 25.0      # 目标点吸附到最近图节点的半径(超出=直线走过去后离线)
START_SNAP_PX = 6.0      # ★起点(人)吸附半径: 人离绿线超过 6px 就不接管, 不硬吸过去走(防横穿缺口)

ACT_WALK = "walk"
ACT_JUMP = "jump"
ACT_LADDER = "ladder"
ACT_DESCEND = "descend"
# ★[2026-11-13 用户「把旧的去掉只留一套,归进巡路模块」] 瞬移跨缺口 = 巡路的一种边:
#   同层两台的边缘空档 > 跳远、<= 瞬移距离且配了瞬移键时建边; 执行侧按瞬移键跨过去。
ACT_TELEPORT = "teleport"
TELEPORT_COST = 45.0      # 瞬移固定代价(比跳便宜一点, 但必须配键才建边)


# ===== 数据装载 =====
def load_lines(path):
    """读 route_022_platforms.json → [(pf_id, [(x,y), ...]), ...]"""
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    out = []
    for pf in d.get("platforms") or []:
        pts = [(float(p[0]), float(p[1])) for p in (pf.get("points") or [])]
        if pts:
            out.append((int(pf.get("id", len(out))), pts))
    return out


def load_ladders(path):
    """读 route_022_ladders.json → [{'id','x','y_top','y_bottom','duration_sec'}, ...]"""
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    out = []
    for ld in d.get("ladders") or []:
        try:
            out.append({
                "id": int(ld.get("id", len(out))),
                "x": float(ld["x"]),
                "y_top": float(ld["y_top"]),
                "y_bottom": float(ld["y_bottom"]),
                "duration_sec": float(ld.get("duration_sec") or 1.0),
            })
        except (KeyError, TypeError, ValueError):
            continue
    return out


# ===== 死边(3 次过不去永久避让) =====
def dead_key(a, b):
    """死边键: 两端点四舍五入坐标(不依赖数组下标, 重录绿线后仍可比)。"""
    (ax, ay), (bx, by) = a, b
    ka = (int(round(ax)), int(round(ay)))
    kb = (int(round(bx)), int(round(by)))
    return (ka, kb) if ka <= kb else (kb, ka)


# ===== 路径结果 =====
class Plan(object):
    """一条规划好的路: 点序列 + 每段动作 + 总代价。"""

    __slots__ = ("pts", "acts", "cost", "reason", "costs")

    def __init__(self, pts, acts, cost, reason="", costs=None):
        self.pts = pts          # [(x,y), ...] 含起点(离人最近的节点)
        self.acts = acts        # [ACT_*, ...] 长度 = len(pts); acts[i] = 从 pts[i-1] 到 pts[i] 的动作
        self.cost = cost
        self.reason = reason    # 不可达原因(仅失败时有值)
        # ★[2026-11-12 用户「replan_tail 别重复计」] 每段代价, 与 acts 等长且同义(costs[0]=0 占位)。
        #   有了它, 只重算尾段时总代价 = 前缀各段之和 + 新尾段代价, 不再 plan.cost + sub.cost。
        self.costs = list(costs) if costs else [0.0] * len(acts)

    def __repr__(self):
        return "<Plan n=%d cost=%.1f %s>" % (len(self.pts), self.cost, self.reason)

    # ★[2026-11-14 拨乱反正] 原有 action_at(i)(取第 i 段动作, 越界回 walk) —— 全项目零调用:
    #   执行器与显示层都直接读 plan.acts[i] 自己判边界, 这个"第三种取动作的方式"若留着,
    #   将来很可能被当成标准入口用上, 又变成"一件事两处算"(第八节第4条)。旧实现查 git 历史。


# ===== 图 =====
class Roam(object):
    def __init__(self, lines, ladders, jump_d, jump_high=None, teleport_d=None):
        """lines: [(pf_id, [(x,y)...])]; ladders: load_ladders() 结果;
        jump_d: 小地图 px【跳远】(能跳多远, X方向); jump_high: 小地图 px【跳高】(能升多高, 向上Y方向)。
        teleport_d: 小地图 px【瞬移距离】; 0/None=没配瞬移键 → 不建瞬移边(用户2026-11-13「有新的只留新的」)。
        ★[2026-11-12 用户定稿]跳边判据分轴: |dx|<=跳远 且 向上dy<=跳高; 两值都来自学习到的跳(没学=5)。"""
        self.lines = list(lines or [])
        self.ladders = list(ladders or [])
        self.jump_d = max(1.0, float(jump_d or 1.0))
        self.jump_high = max(1.0, float(jump_high if jump_high is not None else (jump_d or 1.0)))
        self.teleport_d = max(0.0, float(teleport_d or 0.0))
        self.nodes = []                 # [(x,y)]
        self.adj = {}                   # i -> [(j, act, cost)]
        self.dead = set()
        self._build()

    # ---- 建图 ----
    def _add_node(self, pt):
        self.nodes.append(pt)
        self.adj[len(self.nodes) - 1] = []
        return len(self.nodes) - 1

    def _add_edge(self, i, j, act, cost):
        if i == j:
            return
        self.adj[i].append((j, act, cost))

    def _build(self):
        # ① 绿线点(按文件顺序, 同一平台相邻点连 walk)
        self.breaks = []          # ★同线相邻点间距过大(绿线断口) [(p1,p2,d)]
        self.line_nodes = []      # ★每条绿线的节点下标(瞬移边只在两台边缘端点之间建)
        for pf_id, pts in self.lines:
            idxs = [self._add_node(p) for p in pts]
            self._walk_chain(idxs)
            self.line_nodes.append(idxs)

        # ② 梯子端点: 吸附到最近绿线点(上下各一), 两节点之间 = ladder 边
        #   ★[2026-11-12] 吸附失败的梯不再静默消失 → 记进 self.bad_ladders, 上层建图日志一条打出来。
        #   实测 route_022(4 层绿线) 3 条梯吸附距离 0~8.1px → 本方法可用;
        #   route_001 只有 1 条绿线(单层)+8 条梯, 梯顶梯底会吸附到同一层 → 本就该丢弃(数据问题)。
        self.bad_ladders = []
        for ld in self.ladders:
            top = self._nearest_node((ld["x"], ld["y_top"]))
            bot = self._nearest_node((ld["x"], ld["y_bottom"]))
            if top is None or bot is None or top == bot:
                _why = ("梯顶梯底吸附到同一层绿线(该梯不跨层或绿线没录全)"
                        if (top is not None and top == bot)
                        else "端点 %.0fpx 内没有绿线落脚点" % LADDER_SNAP_PX)
                self.bad_ladders.append({'id': ld.get('id'), 'x': ld.get('x'),
                                         'reason': _why})
                continue
            c = LADDER_FIXED + LADDER_PER_SEC * float(ld["duration_sec"])
            self._add_edge(top, bot, ACT_LADDER, c)
            self._add_edge(bot, top, ACT_LADDER, c)

        # ③ jump: 只按【能力】建边 —— |dx|<=跳远 且 向上dy<=跳高, 两个能力值同源于面板/学习值
        #   (类头第21行: 面板"跳跃距离"÷倍率k; 跳高见 dt_main._gap_jump_high_map_d)。
        #   ★★[2026-11-14 用户「没有跨层这个事了…不用分说超过10PX不能跳或一定要上梯这样的事,
        #     最终要用哪一种, 要通过路径的计算来」] 删掉原第1条「向上Y差>=JUMP_UP_LADDER_MIN_DY(10)
        #     一律不建跳边, 那一层只能走梯」, 三条理由:
        #       ① 它是同一个"能不能跳"问题的【第二套判据】且写死10px —— 能力门槛 jump_high 本来就
        #          在管这件事(面板学5就只能跳5, 学40就能跳40), 两套并存必然互相矛盾;
        #       ② 台阶式绿线每层只差约4px, 按绝对高度一刀切会把"其实跳得上去"的段全推给梯子,
        #          图上那位置又没有梯 → 无路可走(真机表现=人在梯下来回走不起跳);
        #       ③ 删掉后由 Dijkstra 在 walk/jump/ladder/teleport 之间【按代价自己选】, 才是用户要的
        #          "由路径计算决定用哪一种"。
        #   下面第2条(同线且间距<=WALK_MAX_PX 走得到 → 不建跳)保留: 它管的不是高度能力,
        #   而是"别把平地走成蹦", 与本刀无关。
        n = len(self.nodes)
        for i in range(n):
            for j in range(i + 1, n):
                _p, _q = self.nodes[i], self.nodes[j]
                d = math.dist(_p, _q)
                _dx = abs(float(_q[0]) - float(_p[0]))
                _dy_up = float(_p[1]) - float(_q[1])      # i→j 的升高(正=要往上跳;小地图Y向下增)
                _same = self._same_line(i, j)
                if _same and d <= WALK_MAX_PX:
                    continue                # 同线走得到: 不建跳(端点也不跳)
                if _dx > self.jump_d:
                    continue                # 水平超出跳远能力: 两个方向都不许
                if self._chain_neighbors(i, j):
                    continue                # 已由 walk 覆盖(相邻点别再建跳边)
                # ★[2026-11-14 根治·跳高能力必须【分方向】判] 原来这里是
                #   `if _dx <= jump_d and _dy_up <= jump_high:` 然后【双向】_add_edge →
                #   当 q 在 p 下方很远(_dy_up 为大负值)时判据当然通过, 于是把
                #   "j→i 那个远超能力的向上大跳"也一起建了出来(实测 high=5 的图上
                #   有 111 条 向上dy>5 的跳边 = 人照着走就会往跳不上的地方跳, 跳过去就是摔)。
                #   旧的 JUMP_UP_LADDER_MIN_DY 也只看正方向, 遮住了它但没修它。
                #   现在: 每个方向各判各的升高, 允许才建该方向的单向边。
                # ★★★[2026-11-17 用户定稿·jump 只建【真向上】] 原判据 `_dy_up <= jump_high` 在
                #   _dy_up 为大负值(向下)时恒成立 → 向下的边被建成 ACT_JUMP, 且 jump 代价
                #   (1.5*d+40) 远低于 DESCEND_COST=200 → Dijkstra 必选 jump; 执行器把 jump
                #   一律按"上跳"做 → 归位/跨层要下去、人反而往上跳 = 用户看到的"方向反"
                #   (真机 20:12:36 act=jump dy=+15 dot 67→62 实锤; 引擎复现 start=(104,67)
                #   →(103,82) acts=walk,walk,jump 同型)。现在: 只有【升高为正且在跳高能力内】
                #   才建该方向的 jump 单向边; 向下一律交给 ④ 的 descend(下跳)边, 由代价竞争选路。
                c = JUMP_PER_PX * d + JUMP_PENALTY
                if 0.0 < _dy_up <= self.jump_high:
                    self._add_edge(i, j, ACT_JUMP, c)      # i→j 真向上且能力内
                if 0.0 < -_dy_up <= self.jump_high:
                    self._add_edge(j, i, ACT_JUMP, c)      # j→i 真向上且能力内

        # ④b teleport: 两台【边缘端点】之间空档 > 跳远、<= 瞬移距离 → 建瞬移边(配了瞬移键才建)。
        #   只在每台最靠对方的那对端点之间建, 避免"台中间的点也连瞬移"把图连成一团。
        if self.teleport_d > 0.0:
            for _a in range(len(self.line_nodes)):
                for _b in range(_a + 1, len(self.line_nodes)):
                    _na, _nb = self.line_nodes[_a], self.line_nodes[_b]
                    if not _na or not _nb:
                        continue
                    _best = None
                    for _i in (_na[0], _na[-1]):
                        for _j in (_nb[0], _nb[-1]):
                            _p, _q = self.nodes[_i], self.nodes[_j]
                            _dx = abs(float(_q[0]) - float(_p[0]))
                            _dy = abs(float(_q[1]) - float(_p[1]))
                            if _dy > 8.0:
                                continue
                            if _best is None or _dx < _best[0]:
                                _best = (_dx, _i, _j)
                    if _best is None:
                        continue
                    _dx, _i, _j = _best
                    if _dx <= self.jump_d or _dx > self.teleport_d:
                        continue
                    self._add_edge(_i, _j, ACT_TELEPORT, TELEPORT_COST)
                    self._add_edge(_j, _i, ACT_TELEPORT, TELEPORT_COST)

        # ④ descend: 向下不判能否过(用户定), 只限落差/水平幅度; 真的下跳不成由执行侧改走梯子
        for i in range(n):
            xi, yi = self.nodes[i]
            for j in range(n):
                if i == j:
                    continue
                xj, yj = self.nodes[j]
                dy = yj - yi
                if dy <= 1.0:
                    continue                      # 只向下
                if dy > DESCEND_MAX_DY or abs(xj - xi) > DESCEND_MAX_DX:
                    continue
                # ★[2026-11-12 用户「别规划出跳下去没路走的点」] 落点必须能【走】:
                #   只有 jump/descend 边(孤立在台中间/断口端点)的节点不接下跳, 否则跳下去没路走。
                if not any(_a == ACT_WALK for _t2, _a, _c2 in (self.adj.get(j) or [])):
                    continue
                self._add_edge(i, j, ACT_DESCEND, DESCEND_COST)

    def _walk_chain(self, idxs):
        prev = None
        for k in idxs:
            if prev is not None:
                d = math.dist(self.nodes[prev], self.nodes[k])
                # ★★★[2026-11-17 用户实锤修复] route_022 y=101 线 x=75~79 相邻点距 4.1px,
                #   旧阈值 WALK_MAX_PX=3.5 把这段【同一层平地】判成断口 → walk 链断、只能跳/下跳跨;
                #   跳远学习值=0 时(_gap_jump_map_d→1)跳边全灭 → 整条线断成两半 → 归位无路/绕远路
                #   (用户"为什么还要找梯子的位置")。现在: 同线相邻点【|dy|≤2(同一层平地)且 d≤6px】
                #   仍算 walk —— 4px 的平地间隔本来就能走过来。
                _dyab = abs(float(self.nodes[prev][1]) - float(self.nodes[k][1]))
                if d <= WALK_MAX_PX or (_dyab <= 2.0 and d <= 6.0):
                    self._add_edge(prev, k, ACT_WALK, WALK_PER_PX * d)
                    self._add_edge(k, prev, ACT_WALK, WALK_PER_PX * d)
                else:
                    # ★[2026-11-12] 同线相邻点间距过大 = 绿线断口: 不连 walk,
                    #   只能靠 jump/descend 跨。记下来供上层日志(原来是静默的)。
                    self.breaks.append((self.nodes[prev], self.nodes[k], d))
            prev = k

    def _chain_neighbors(self, i, j):
        """i,j 是否已在 walk 边里(同平台相邻点)。"""
        for t, act, _c in self.adj.get(i, []):
            if t == j and act == ACT_WALK:
                return True
        return False

    def _same_line(self, i, j):
        """i,j 是否在同一条绿线上。判据用:「同线走得到就不建跳(端点也不跳)」。"""
        for idxs in (getattr(self, 'line_nodes', None) or []):
            if i in idxs and j in idxs:
                return True
        return False

    def _nearest_node(self, pt):
        best, bd = None, 1e18
        for i, p in enumerate(self.nodes):
            d = math.dist(p, pt)
            if d < bd:
                best, bd = i, d
        return best if bd <= LADDER_SNAP_PX else None
    def ladder_band(self, base_x, base_y):
        """[2026-11-15 B·进梯子区交棒] 给定梯边底端点(map px), 返回 (真梯X, 自动夹取的±半宽)。
        纯只读: 只用 self.ladders / self.nodes, 不改任何建边或寻路代价。
        半宽 = min(8, 同台该层绿线X跨度*0.45, 同台相邻梯间距*0.5), 下限 3.0 ——
          · 宽台尽量留满 8, 让 goto_tick 从 ad≈8 接管、自己走完 8→5→4→跑跳[4,5];
          · 窄台(实测 台4/5/6 X跨度仅 8/10/6px)自动缩, 不吃穿整条线, 两侧仍留走路余量。
        找不到梯返回 (None, 8.0) 由调用方按旧逻辑兜底。"""
        best, bd = None, 1e18
        for ld in self.ladders:
            d = math.dist((float(ld["x"]), float(ld["y_bottom"])), (float(base_x), float(base_y)))
            if d < bd:
                bd, best = d, ld
        if best is None:
            return None, 8.0
        lx = float(best["x"])
        _y0 = float(best["y_bottom"])
        band = 8.0
        # 同台相邻梯(底端同高、顶端同高) → 半间距夹取, 避免两把梯的区重叠互相吞标签
        _gaps = [abs(lx - float(o["x"])) for o in self.ladders
                 if o is not best
                 and abs(float(o["y_bottom"]) - _y0) <= 3.0
                 and abs(float(o["y_top"]) - float(best["y_top"])) <= 3.0]
        if _gaps:
            band = min(band, max(3.0, min(_gaps) * 0.5))
        # 该层绿线(X/Y 落在底端 Y±3 的节点)宽度 → 半宽不吃穿整条线
        _xs = [float(p[0]) for p in self.nodes if abs(float(p[1]) - _y0) <= 3.0]
        if _xs:
            band = min(band, max(3.0, (max(_xs) - min(_xs)) * 0.45))
        return lx, max(3.0, band)

    def _project(self, pt, max_d):
        """★[2026-11-13 用户「为什么算不出路径」/旧归位口径] 把点垂直投影到最近绿线【线段】上。
        旧归位(_fall_jump_gap/_polyline_y_at)一直是「落线即可走」, 不靠节点吸附半径;
        这里补同一口径: 人/怪离绿线几 px 属正常误差, 投影后必落在段内, 再吸附就不会因半径边界间歇失败。"""
        best = None
        bd = 1e18
        for idxs in (getattr(self, 'line_nodes', None) or []):
            for a, b in zip(idxs, idxs[1:]):
                p, q = self.nodes[a], self.nodes[b]
                vx, vy = float(q[0]) - float(p[0]), float(q[1]) - float(p[1])
                l2 = vx * vx + vy * vy
                if l2 <= 1e-9:
                    continue
                t = ((float(pt[0]) - float(p[0])) * vx
                     + (float(pt[1]) - float(p[1])) * vy) / l2
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                fx, fy = float(p[0]) + t * vx, float(p[1]) + t * vy
                d = math.hypot(float(pt[0]) - fx, float(pt[1]) - fy)
                if d < bd:
                    bd = d
                    best = (fx, fy)
        return best if (best is not None and bd <= max_d) else None

    # ---- 搜索 ----
    def plan(self, start, goal):
        """start/goal 小地图坐标 → Plan。不可达返回 reason 的 Plan(pts 为空)。"""
        si = self._snap(start, START_SNAP_PX, toward=goal)
        if si is None:
            # ★[2026-11-13 用户「为什么算不出路径」] 人光点离绿线几 px 是常态(实测10.0px, 半径6),
            #   原来直接判「离线」→ 松键 → 下一帧又贴回来 → 走路一阵阵。先投影到绿线段上再吸附。
            _sp = self._project(start, GOAL_SNAP_PX)
            if _sp is not None:
                si = self._snap(_sp, START_SNAP_PX, toward=goal)
        gi = self._snap(goal, GOAL_SNAP_PX)
        if gi is None:
            _gp = self._project(goal, GOAL_SNAP_PX)
            if _gp is not None:
                gi = self._snap(_gp, GOAL_SNAP_PX)
        if si is None:
            return Plan([], [], 0.0, "起点不在任何绿线上(离线)")
        if gi is None:
            return Plan([], [], 0.0, "目标离绿线太远, 无图节点")
        pts, acts, cost, costs = self._dijkstra(si, gi)
        if not pts:
            return Plan([], [], 0.0, "无连通路径(缺绿线/梯子/跳不过)")
        # 起点/终点补齐真实坐标(人可能不在节点上; 目标可能在节点外一点)
        if math.dist(pts[0], start) > 0.6:
            pts.insert(0, (float(start[0]), float(start[1])))
            acts.insert(0, ACT_WALK)
            _c0 = WALK_PER_PX * math.dist(pts[0], pts[1])
            costs.insert(1, _c0)      # 新首段(pts[0]→pts[1])是 acts[1], 故插在下标 1
            cost += _c0
        if math.dist(pts[-1], goal) > 0.6:
            pts.append((float(goal[0]), float(goal[1])))
            acts.append(ACT_WALK)
            _c1 = WALK_PER_PX * math.dist(pts[-2], pts[-1])
            costs.append(_c1)
            cost += _c1
        return Plan(pts, acts, cost, costs=costs)

    def _snap(self, pt, r, toward=None):
        """吸附最近节点。★★[2026-11-17] 等距平手时选【离 toward(=目标)更近】的那个:
        原实现先到先得=恒取左侧节点 → 归位起步第一段总是先向目标反方向挪一下
        (模拟实测 start=(72,101) 首段 72→71 向左, 然后 73→75 再折回 = 起步反抖)。"""
        best, bd, bt = None, 1e18, 0.0
        for i, p in enumerate(self.nodes):
            d = math.dist(p, pt)
            if best is None or d < bd - 1e-9:
                best, bd = i, d
                bt = math.dist(p, toward) if toward is not None else 0.0
            elif toward is not None and d <= bd + 1e-9:
                dt2 = math.dist(p, toward)
                if dt2 < bt - 1e-9:
                    best, bd, bt = i, d, dt2
        return best if (best is not None and bd <= r) else None

    def _dijkstra(self, si, gi):
        import heapq
        INF = float("inf")
        dist = {si: 0.0}
        prev = {}
        h = [(0.0, si)]
        seen = set()
        while h:
            d, u = heapq.heappop(h)
            if u in seen:
                continue
            seen.add(u)
            if u == gi:
                break
            for v, act, c in self.adj.get(u, []):
                if self.dead and dead_key(self.nodes[u], self.nodes[v]) in self.dead:
                    continue
                nd = d + c
                if nd < dist.get(v, INF):
                    dist[v] = nd
                    prev[v] = (u, act)
                    heapq.heappush(h, (nd, v))
        if gi not in dist:
            return [], [], 0.0, []
        pts, acts = [], []
        cur = gi
        while True:
            pts.append(self.nodes[cur])
            if cur == si:
                break
            u, act = prev[cur]
            acts.append(act)
            cur = u
        pts.reverse()
        acts.reverse()
        # ★每段代价: 沿 prev 链回取真实边代价(与 acts 同序), 再补 0 占位对齐 acts[0]
        costs = []
        cur = gi
        while cur != si:
            u, act = prev[cur]
            for v, _a, _c in self.adj.get(u, []):
                if v == cur:
                    costs.append(_c)
                    break
            else:
                costs.append(0.0)
            cur = u
        costs.reverse()
        # acts[k] 对应 pts[k-1]→pts[k]; 补一个首元素占位(acts[0]=walk, costs[0]=0)
        acts.insert(0, ACT_WALK)
        costs.insert(0, 0.0)
        return pts, acts, dist[gi], costs

    # ---- 死边 ----
    def mark_dead(self, a, b):
        self.dead.add(dead_key(a, b))

    # ---- 2026-11-14 拨乱反正: 原来这里有个 replan_tail(目标移动时只重算尾段), 全项目零调用 ----
    #   影子规划每次都是全量 plan(人当前位置→目标), 实测更稳(节点数百级, 单次 ~1.3ms);
    #   留着它只会让人以为"尾段重算在生效"。旧实现要看就查 git 历史, 不在代码里留尸体。


# ===== 起跳段识别(录制端·用户2026-11-14定稿) =====
# 跳跃整段记下来(起跳点→落点), 中间不加点; 起跳点绑方向, 方向不匹配就不跳(只走)。
# 纯逻辑, 不碰界面/键鼠, 可离线 L2 单测。
JUMP_RISE_CONFIRM_N = 2      # 连续2帧上升才算起跳(用户2026-11-14「兜底加上」)
JUMP_MIN_RISE_PX = 1.5       # 累计上升≥1.5px 才认(小地图px)
JUMP_FLAT_EPS_PX = 0.5       # 单帧|dy|≤0.5 = 平稳(落地判据)
JUMP_LAND_CONFIRM_N = 2      # 连续2帧平稳 = 落地
JUMP_MAX_AIR_MS = 3000       # 一段跳最长3s, 超时丢弃(防上坡误判/爬梯)
JUMP_DIR_WIN_MS = 200        # 起跳方向 = 起跳前200ms光点X的移动方向


class JumpTrackRecorder(object):
    """录制时喂光点(x, y, t_ms), 自动切出「起跳点→落点」整段。

    判据:
      · 起跳: 连续 JUMP_RISE_CONFIRM_N 帧 dy<=-0.5 且累计上升>=1.5px;
              起跳点取【上升开始前一帧】的位置(脚真正站的地方);
              方向取起跳前 200ms 的 X 位移(+1右/-1左/0原地直跳)。
      · 落地: 起跳后连续 2 帧 |dy|<=0.5(平稳) → 落点=当前点, 产出一整段。
      · 上坡走路是单调上升、不会"平稳" → 永远不产出(超时丢弃), 与跳跃天然分开。
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self._segs = []
        self._state = 'flat'
        self._x1 = self._y1 = self._t1 = None
        self._cand = None
        self._peak = None
        self._dir = 0
        self._rise = 0.0
        self._up_n = 0
        self._flat_n = 0
        self._prev = None
        self._hist = []

    def _dir_at(self, t):
        win = [h for h in self._hist if t - h[0] <= JUMP_DIR_WIN_MS]
        if len(win) < 2:
            return 0
        dx = win[-1][1] - win[0][1]
        if abs(dx) < 1.0:
            return 0
        return 1 if dx > 0 else -1

    def _back_to_flat(self):
        self._state = 'flat'
        self._x1 = self._y1 = self._t1 = None
        self._cand = None
        self._peak = None
        self._dir = 0
        self._rise = 0.0
        self._up_n = 0
        self._flat_n = 0

    def feed(self, x, y, t):
        try:
            x, y, t = float(x), float(y), float(t)
        except Exception:
            return
        self._hist.append((t, x))
        self._hist = [h for h in self._hist if t - h[0] <= JUMP_DIR_WIN_MS * 2]
        if self._prev is None:
            self._prev = (x, y, t)
            return
        px, py, pt = self._prev
        self._prev = (x, y, t)
        dy = y - py                     # 负=上升(小地图Y向下增)
        if self._state == 'flat':
            if dy <= -JUMP_FLAT_EPS_PX:
                if self._up_n == 0:
                    self._cand = (px, py, pt)      # 第一次上升的【前一帧】=候选起跳点
                self._up_n += 1
                self._rise += -dy
                if self._up_n >= JUMP_RISE_CONFIRM_N and self._rise >= JUMP_MIN_RISE_PX:
                    self._state = 'air'
                    self._x1, self._y1, self._t1 = self._cand   # 用候选点(不是上升后的位置)
                    self._peak = (self._x1, self._y1)
                    self._dir = self._dir_at(self._t1)
                    self._flat_n = 0
            else:
                self._up_n = 0
                self._rise = 0.0
            return
        # air: 记录弧顶 + 等平稳落地
        if self._peak is None or y < self._peak[1]:
            self._peak = (x, y)
        if t - self._t1 > JUMP_MAX_AIR_MS:
            self._back_to_flat()
            return
        if abs(dy) <= JUMP_FLAT_EPS_PX:
            self._flat_n += 1
        else:
            self._flat_n = 0
        if self._flat_n >= JUMP_LAND_CONFIRM_N:
            self._segs.append({
                'x1': round(self._x1, 1), 'y1': round(self._y1, 1),
                'x2': round(x, 1), 'y2': round(y, 1),
                'dir': int(self._dir),
                'peak': [round(self._peak[0], 1), round(self._peak[1], 1)],
            })
            self._back_to_flat()

    def take(self):
        """取走已识别的跳段(录制结束时调用)。"""
        out = list(self._segs)
        self._segs = []
        return out
