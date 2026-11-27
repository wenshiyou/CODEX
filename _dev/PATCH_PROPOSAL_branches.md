# 改动方案 · 第 1 步：三支线目标「算不出」不再静默（红字 + 兜底）

> 状态：**未执行 · 等用户「可以」**。
> 只改 `dt_main.py` 三处出口 + 两个目标点函数各加一个兜底；不动 `monster_pipeline.py`（幽灵怪按用户指示搁置）。

## 为什么是这三处（原文）

1. `dt_main.py:13569`
```python
                if _lp is None or _arrived_at(_lp):
                    self._clear_phase = 'wait_expand'
```
→ 「下方没有台」和「已到下层目标」走同一条路，**换层被静默跳过，无任何日志**。

2. `dt_main.py:13609-13612`
```python
                if _dest is None:
                    if g is not None:
                        m.clear_goal('无空间巡游')
                    return
```
→ 巡游目标算不出，直接丢目标返回，无日志、无兜底。

3. `dt_main.py:13655-13658`（首次进入 to_opposite 处，同上文案）

## 前置依赖的真实风险

两个目标点函数都以 `_get_current_manual_platform()` 开头（`13357`、`13398`），它 `14543-14545` 是「光点离所有台线 >15px → **返回 None**」。掉台、跳跃中、台线没对准都会触发 → 巡游与换层同时变 None → 人站着不动。

## 改动 1 · `_clear_opposite_half_point` 兜底（`13349` 起）

在 `cur` 为 None 的分支后追加兜底，取「离光点最近的台的 X 范围中点」，并记一次原因：

```python
            cur = self._get_current_manual_platform()
            if not isinstance(cur, dict):
                _fb = self._nearest_platform_by_dot()          # 新增小helper: 距离最近的台(不限15px)
                if _fb is None:
                    self._rlog("巡游目标算不出: 没有可用的台线数据", LOG_RED, log='exception')
                    return None
                _lo, _hi = self._platform_x_range(_fb)
                _tx = (_lo + _hi) / 2.0
                _dot = getattr(self, '_player_map_pos', None) or (0.0, 0.0)
                _y = self._snap_map_y_to_greenline(_tx, float(_dot[1]))
                self._rlog("巡游目标改用最近台中心(当前台未识别)", LOG_RED, log='exception')
                return (float(_tx), float(_y if _y is not None else _dot[1]))
```

> 红字只在「算不出/改用兜底」时写，不每帧刷；用 `_clear_phase` 变化做去重（进 to_opposite 一次只写一次）。

## 改动 2 · `_clear_lower_platform_point` 报原因（`13393` 起）

`_lower` 为空或 `cur` 不是 dict 时，各加一条红字（换层是「能不能下去」的硬判定，必须有原因）：

```python
            if not _lower:
                self._rlog("换层不成立: 当前台下方没有台(或未识别当前台), 停在放大等刷", LOG_RED, log='exception')
                return None
```

## 改动 3 · `13569` 分清「到点了」与「算不出」

```python
                _lp = self._clear_lower_platform_point()
                if _lp is None:
                    # 换层不成立(原因已由 _clear_lower_platform_point 红字报过) → 停在放大等刷
                    self._clear_phase = 'wait_expand'
                    self._clear_dest = None
                    self._clear_expand_t = float(now_ms) if now_ms is not None else time.time() * 1000.0
                    return
                if _arrived_at(_lp):
                    self._clear_phase = 'wait_expand'
                    ...
```

## 改动 4 · 新增小 helper `_nearest_platform_by_dot`

放在 `_get_current_manual_platform`（14524）下：

```python
    def _nearest_platform_by_dot(self):
        """兜底用: 返回离光点最近的台(不限 15px 门槛), 无台/无光点 → None。"""
        if not self.platforms or not self._player_map_pos:
            return None
        mx, my = self._player_map_pos
        best, best_d = None, 1e9
        for pf in self.platforms:
            d = self._point_to_polyline_dist(mx, my, self._platform_points(pf))
            if d < best_d:
                best, best_d = pf, d
        return best
```

## 验收

1. `python -m py_compile dt_main.py` → 0
2. 新增 L2 `_dev/_verify_branch_fail_log.py`：桩 bot 令 `_get_current_manual_platform` 返回 None、`platforms` 正常 →
   - `_clear_opposite_half_point()` 必须**非 None**（兜底生效），且 `_rlog` 收到一条红色日志（字含「巡游目标改用最近台中心」）；
   - `_clear_lower_platform_point()` 返回 None 且 `_rlog` 收到红字（字含「换层不成立」）。
3. `_dev/_evidence_sweep.py` 29 条 0 失败。
4. 真机（L3）看异常栏：无怪 0.5s 后要么出现巡游目标，要么出现上面两条红字之一——不再无声站着。

## 风险 / 反向检查

- `_rlog` 用 BGR 颜色（`LOG_RED=(0,0,220)`），颜色不要另造。
- 红字频率：只在阶段切换那一帧写一次（靠 `_clear_phase` 变化去重），不进入每帧循环。
- 不改 `_roam_feed_goal` 的分支结构，不改巡路算路，不碰怪池。
