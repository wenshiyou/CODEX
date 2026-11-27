# -*- coding: utf-8 -*-
"""怪物总入口（MonsterHub）—— 入池→当贞怪表→判死喂数→能不能打 的【统一门面】。

★[2026-11-18 A5 删编号/旧怪冷却] 原门面里的框身份(tid_at)、旧怪冷却表(old)、note_strike/cool_left
  整套删除: 拆池后编号每帧变、冷却永不命中=死逻辑; "打不到的怪"改由判死(target_state)单一权威处理。
  本门面只剩: 当贞怪表缓存与读口(targets/feed/use_table) + 判死喂数(feed_*) + 出手结论(can_strike) + 全清。

【数据流（串行，单向）】
  dt_main 检测线程每贞一次：
      feed(识别结果, ...) → MonsterPool.update(当贞聚类)
      → dt_main._same_layer_apply(同层过滤, 池出口唯一过滤点, 不属本模块职责)
      → use_table(过滤后的当贞怪表)   ← 门面缓存的就是【权威当贞表】
      → feed_monsters()/feed_hp()/feed_dmg() 喂判死证据
  主线/打怪侧只读结论：can_strike() / targets()；判死读数走 target_state.dead()/is_empty。

【职责边界】
  ✓ 管：当贞怪表缓存与读口、"能不能打"的结论、判死证据【喂入】、全清。
  ✗ 不管：判死【读数】(归 target_state)、发键、截图、坐标拉黑(已废)、框身份/旧怪冷却(A5 已删)、
          同层过滤(dt_main._same_layer_apply)、锁怪/换锁(dt_main B线 + combat_logic 决策)。
"""

import strike_gate


class MonsterHub(object):
    """怪物链路门面。注入【已有的两个】纯逻辑件(池 + 判死状态)；自身不碰游戏对象、不 import dt_main。"""

    MATCH_TOL = (40, 50)   # 怪框/血伤与目标点的对齐容差(默认值, 调用方可传锁容差覆盖)

    def __init__(self, pool, state):
        self.pool = pool           # MonsterPool 实例（当贞聚类）
        self.state = state         # TargetState 实例（判死唯一出口）
        self._last_table = []      # 当贞怪表
        self._now_ms = 0

    # ---------------- ① 喂数据（检测线程每贞一次） ----------------
    def feed(self, dets, now_ms, **kw):
        """把当贞识别结果喂进池，并缓存当贞怪表供后续判定。
        kw 透传给 MonsterPool.update(tags/px/py 等)；返回池输出的【当贞怪表】。
        ★池出口在 dt_main 还要过同层过滤，过滤后的权威表须用 use_table() 交回来。"""
        self._now_ms = int(now_ms)
        table = self.pool.update(dets, now_ms, **kw)
        self._last_table = list(table or [])
        return self._last_table

    def use_table(self, table, now_ms=None):
        """检测线程专用: 把【同层过滤后的权威当贞怪表】交回门面缓存。"""
        if now_ms is not None:
            self._now_ms = int(now_ms)
        self._last_table = list(table or [])
        return self._last_table

    # 判死侧喂数转发（证据只有 target_state 一份）
    def feed_monsters(self, table=None, now_ms=None):
        self.state.feed_monsters(table if table is not None else self._last_table,
                                 now_ms=now_ms)

    def feed_hp(self, boxes, now_ms=None):
        self.state.feed_hp(boxes, now_ms=now_ms)

    def feed_dmg(self, now_ms=None, hit=False, dmg_boxes=None):
        self.state.feed_dmg(now_ms=now_ms, hit=hit, dmg_boxes=dmg_boxes)

    # ---------------- ② 当贞怪表读口 ----------------
    def targets(self):
        """【当贞怪表】的正式读口 = use_table() 交回来的那份(池出口 + 同层过滤后的真检出)。"""
        return list(self._last_table)

    # ---------------- ③ 能不能打（结论，发给打怪模块） ----------------
    def can_strike(self, char, target, now_ms=None, atk_box=None,
                   match_tol=None, monsters=None):
        """这一贞能不能对 target 起手打 → (ok, 原因)。
        判据全在 strike_gate: 【起手只认当贞怪框】(攻击范围内有怪物框且与目标对齐)。
        ★A5: 无编号、无旧怪冷却。★[2026-11-22 用户口径"起手只按怪"]: 血伤第二腿已从 strike_gate
          整条拆除(血伤的唯一权力在判死), 本门面不再收 vitals/vital_box 参数。
          怪表默认用 self._last_table(当贞真检出; 11-25 起两贞准入已撤, 当贞检出当贞即在表)。"""
        return strike_gate.can_strike(
            char, target,
            monsters=(self._last_table if monsters is None else monsters),
            atk_box=atk_box,
            match_tol=match_tol or self.MATCH_TOL)

    # ---------------- ④ 全清 ----------------
    def clear(self):
        """停/启动/切方案时的唯一全清口: 清池 + 当贞怪表。"""
        try:
            self.pool.clear()
        except Exception:
            pass
        self._last_table = []
