# 主线模块 设计 + 全量清理分析 2026-11-18

> 用户定名: 这 8 件事统一收进【主线模块】。代码文件名建议 `mainline.py`(ASCII, 模块名不能中文;
> 文档/显示一律称"主线模块")。目标: 一套逻辑、不堆补丁、按今天定的规范。

## 一、主线模块职责(8 件事)

| 职责 | 现在散在 | 今天定的规范 |
|---|---|---|
| 识怪/选怪 | monster_pipeline(当帧聚类) + combat_logic(选怪排序) | 当帧聚类(碎片合并/1vs2/离人最近)→射程内优先取当帧最近 |
| 锁怪 | dt_main `_b_lock`/`_publish_combat_decision` + combat_logic | 只锁当帧新怪; 已出手不再重锁; 单一 N 帧防抖清锁 |
| 打怪(出手门) | strike_gate + dt_main `_strike_target_in_frame` | 当帧射程内有对齐框 或 血伤范围内有血/伤 → 能打 |
| 判死 | target_state | 怪框+血条+伤害 三源皆无连续 vital_miss_max 轮 → 死(刀2) |
| 巡路 | roam_mod + dt_main `_roam_*` | 无怪→出发巡游 |
| 左右巡游 | dt_main 清台一轮相位机 | 来回折返, 停点离远端 20~30%(固定) |
| 变大(放大寻怪) | `_far_persist_expand`/`_far_range_expand_on` | 巡游 3~4s 随机到点才放大(刀3) |
| 跨台(跨层触发) | roam_mod wait_expand/cross_down | 放大后交现有跨层机制(跨层本身不重写) |

## 二、全量分析: 进 / 删 / 留

### 【删】今天逻辑下冗余/用不上, 不搬进主线模块
- **怪编号 + 旧怪冷却整套**: `tid/id/_next_id/tid_at/old/note_strike/cool_left/mark_old/WHY_OLD/WHY_NO_ID`
  (用户: 编号没用; 冷却拆池已废)。⚠ 原地打怪(inplace)用"池编号变化"判新怪 → 主线模块外用"当帧有无怪/位置变化"替代。
- **脱检宽限**: `lock_grace_ms/_b_lock_last_seen_ms/_grace_ms` —— 与单一 N 帧防抖功能重叠。
- **`_lost_lock_side` 同方向优先重锁** —— 今天口径只"锁当帧最近怪", 这条额外规则不要。
- **"池空立马清锁"绕过路径**(dt_main 42811) —— 1 帧清锁绕过刀1防抖, 合并进单一 N 帧防抖。
- **两套丢帧计数并存** —— 主线模块只留【一套】逐锁 N 帧防抖(表空/表非空同一判据)。
- **`roam_legacy.py`(1163 行)** —— 旧巡路实现, 确认无引用后删。
- 死定时器 `_far_kill_ms/_far_expand_at`(A1 已删)、`cached()`/`_far_should_expand`(已退场, 清残留注释)。

### 【留 dt_main, 不进主线模块】(非战斗/巡路本体)
- YOLO 抓屏识别(产出原始 dets)、发键(HID/`_inject_key`/`_atk_hold`/`_release`)、面板 UI、登录、吃药、捡物。
- `inplace_mode.py`(原地打怪)、`unstick_mod.py`(卡住自救) —— 独立模式, 主线模块不吞并(但删编号后要保住 inplace 的"新怪到达"判据)。

### 【取代】旧模块 → 主线模块后作废并删除
- `combat_logic.py / target_state.py / roam_mod.py / roam.py / roam_legacy.py / monster_pipeline.py / monster_hub.py / strike_gate.py`
  的功能被主线模块一套接管; dt_main 内 `_publish_combat_decision/_combat_tick/_roam_feed_goal/_strike_target_in_frame/_locked_entry_miss/_b_lock*` 等迁入。

## 三、接口(主线模块 ↔ dt_main 唯一接缝)

```
每检测帧 dt_main 调用:
  mainline.step(dets, vitals_hp, vitals_dmg, char_xy, platform, panel, now_ms) -> packet

packet(决策包, dt_main 只读执行):
  lock:(x,y)|None        # 当前锁
  can_strike:bool        # 能不能起手(出手门)
  reason:str             # 能打/不能打原因(诊断)
  dead:0|1, dead_kind    # 判死
  roam_goal:(x,y)|None   # 巡路目标(左右折返停点)
  expand:bool            # 是否放大寻怪(3~4s 到点)
  cross_req:str|None     # 交现有跨层机制的请求

dt_main 侧(不动): 据 packet 发键(按住/松手/方向)、画框、把"已出手"事实回灌 mainline.note_strike/attack。
```

## 四、分阶段迁移(每阶段离线验 + 真机检查点 + 可回滚)

- M0 建 `mainline.py` 骨架 + 接口 + 桩喂数据自测(不接线)。
- M1 识怪+锁怪+单一防抖+出手门 迁入(吸收刀1; 删编号/冷却/绕过/宽限/`_lost_lock_side`)。
- M2 判死三源 迁入(吸收刀2)。
- M3 巡路+左右折返+变大+跨台触发 迁入(吸收刀3)。
- M4 dt_main 检测线程/战斗 tick 调用点切到 mainline.step; 旧模块变未引用。
- M5 删旧模块 + 清死引用 + 全量 py_compile + 回归; inplace 新怪判据改位置/有无。

## 五、风险与前提
- 核心大改, 建议 M1~M3 用【现有 _verify_* 用例】当规格锁行为, M4 才接线, M5 才删旧, 全程留旧路可回滚。
- 真机验证是关键闸: M4 接线后先测一局, 通过再 M5 删旧。
- 待确认: ①文件名 mainline.py 可否; ②inplace(原地打怪)是否也要并入主线模块, 还是留在外面只换"新怪到达"判据; ③跨层机制本身确认不动(只接触发口)。
