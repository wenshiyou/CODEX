# combat_logic.py 三分支决策问题与修复方案

> 分析范围：combat_logic.py 全文（610 行），只分析不动
> 决策分支：build_buckets（三档分桶）→ select_combat_target（锁怪续判）→ pick_from_buckets（新怪选择）
> 结论先出：问题1（主 bug）必须修；问题2（match_x_only 风险）建议修；问题3（minor）择时统一

---

## 问题1（主 bug）：同层 plane 锁怪出射程时范围内有新怪，bot 不换目标

### 现象

锁定目标是同层 plane 怪，已走出技能射程，但同层内又有范围内的新怪。代码 fall through 到 `else` 分支，永远选不到范围内的新怪。

### 复现路径

```
锁定 plane 怪 A → A 走出 cast_range → plane 内出现 plane 怪 B（cast_range 内）
→ 代码 fall through → 返回 cast 在 A 上（dist>cast_range → decide_attack 返回 none → bot 站死）
```

### 代码位置

`select_combat_target` L372-378：

```python
        if ld <= cast_range:
            # 【plane·in】本帧确在技能范围内：钉死站定打
            return _mk('cast', (lx, ly), _dir_to(lx, px), ld, tier='in')
        # 【plane·out】走近段锁死：同层档近身（技能范围内）没怪就不换方向
        if not plane_in_range:
            return _mk('pursue', (lx, ly), _dir_to(lx, px), ld, tier='out')
        # ← bug：ld>cast_range 但 plane_in_range 有怪 → 直接 fall through 到 else
```

### 根因

只有 `not plane_in_range`（范围内无新怪）时才 pursues 旧锁；范围内有新怪时没有触发 `pick`，逻辑缺口。

### 修法

在 `if not plane_in_range:` 之后、`else:` 之前，增加一个分支：当 `plane_in_range` 非空时，调用 `pick_from_buckets` 选范围内最优新怪返回。

### 修改后代码

```python
        if ld <= cast_range:
            # 【plane·in】本帧确在技能范围内：钉死站定打
            return _mk('cast', (lx, ly), _dir_to(lx, px), ld, tier='in')
        # 【plane·out】范围内无新怪 → 续追旧锁
        if not plane_in_range:
            return _mk('pursue', (lx, ly), _dir_to(lx, px), ld, tier='out')
        # 【plane·out·范围内有新怪】→ 换目标，只选范围内 plane 怪
        return pick_from_buckets(px, py, cand, cross, cast_range,
                                 group_priority, group_radius, aoe_dual, cur_cross,
                                 slope_rows=slope_rows, skill_range=skill_range,
                                 side_anchor_x=_anchor_x,
                                 nearest_first=nearest_first,
                                 allow_switch=(_anchor_x is None or lock_grace_ms >= _gl))
```

说明：这行把原来的 `else:` 缩进层级也一并清理，`else:` 仍保留用于 `locked_cross` 分支。缩进对齐会自动处理。

### 影响

- 修复后：plane 锁怪出射程，同层范围内有新怪时立即换目标，不再空站
- 行为：旧锁延长走路（pursue）的逻辑不变；范围内换目标是新的，由 pick_from_buckets 决定优先级
- 与 `nearest_first`/`group_priority`：pick 调用时传入同一参数，行为不变

---

## 问题2（次要）：match_x_only=True 会把 slope 行误匹配成 plane 行

### 现象

直打模式（match_x_only=True）只看 X，slope 行的坐标也可能落在 ±40 X 内，被当成 plane 目标续锁，导致跳打被打断。

### 代码位置

`select_combat_target` L347-351：

```python
        if match_x_only:
            # 直打锁定后只按 X 找
            for row in list(cand) + list(cross):
                if abs(row[1] - target_cx) <= 40:
                    locked_in = row
                    locked_is_slope = False   # slope 行也匹配了，标记成 plane！
                    break
```

### 根因

匹配循环遍历 `cand + cross`，slope 行（cand 的子集）被包含在内。`locked_is_slope` 标记是错的（被设成 False），导致后续 L366 `if locked_is_slope:` 走入 plane 分支而不是 slope 分支。

### 修法

匹配循环中，跳过 slope 行（`(row[1], row[2]) in _skeys`）。

### 修改后代码

```python
        if match_x_only:
            for row in list(cand) + list(cross):
                if abs(row[1] - target_cx) <= 40:
                    if (row[1], row[2]) in _skeys:
                        continue              # skip slope rows
                    locked_in = row
                    locked_is_slope = False
                    break
```

### 影响

- 修复后：match_x_only 模式只匹配 plane 行，slope 行不参与续锁
- 行为：跳打阶段不会被误续锁，jump 打断问题消除
- 边界：若锁目标是 slope 行，match_x_only 分支会找不到 → fall through 到 `else`（L386）走 pick_from_buckets，正常行为，无副作用

---

## 问题3（minor）：cross 分支不遵守 nearest_first 和 group_priority

### 现象

| 分支 | nearest_first | group_priority |
|------|--------------|----------------|
| plane | ✅ | ✅ |
| slope | ✅ | — |
| cross | ❌ 固定 Y 优先 | ❌ 不生效 |

cross 选怪固定按 `(abs(r[2] - py), r[0])` 排序，无视 `nearest_first`；群窗最优在 cross 层不生效。

### 修法（择时统一）

在 `pick_from_buckets` L286 cross 分支增加排序参数透传：

```python
    cross.sort(key=lambda r: (abs(r[2] - py), r[0]) if not nearest_first
               else (r[0], abs(r[2] - py)))
```

群窗逻辑（`best_group_window`）同理，为 cross 也传入 `group_radius` 并复用群窗排序。

### 影响

- 小：cross 层通常是单怪，群窗在 cross 层不常用
- 风险：仅当跨层选怪时需要最优位置时才影响行为
- 建议：不急修，等出问题再动，避免破坏跨层稳定性

---

## 修改顺序建议

1. **先修问题1**（必须修，主 bug）
2. **再修问题2**（风险已识别，修成本低）
3. **问题3 择时**，不动现状

修完问题1 和 2 后跑一轮合成数据单测验证，重点覆盖：
- plane 锁怪出射程 + 范围内有新怪 → 应换目标
- plane 锁怪出射程 + 范围内无新怪 → 应 pursues 旧锁
- match_x_only + slope 行续锁 → 不续锁
- 常规同层/跳高/跨层路径不变