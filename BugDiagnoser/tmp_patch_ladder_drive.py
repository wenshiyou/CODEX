# -*- coding: utf-8 -*-
"""
对接修复: 掉台归位/跨台腿挂着 to_ladder 时, 主循环必须每帧驱动【唯一】爬梯执行器,
不再光 return 把状态机饿死。

依据(全部来自真实代码/日志, 不是猜):
- 真机 08:46:43 这一段 debug.log: [巡路TRACE] 4-本段 seg=4 act=ladder tgt=(100,82) →
  [动作] 上梯 / climb_state=to_ladder(08:46:43) → 之后 0-feed/1-tick/2-算路/4-本段 全线静默,
  [动作时间线] 上梯0.0s 全 0、跳0次 = "跳一下就停了"(跳是掉台归位在平线上的 gap-jump, 梯没起)。
- 合并后 _climb_state_machine 全项目【唯一每帧驱动点】= roam_mod.py:976(在 _roam_exec_tick 里),
  只有经 _roam_tick / _roam_mod().tick 才走到; dt_main 主循环里没有任何直接调用。
- 同一作者的 11-14 修复只补了"锁怪/跨台腿"那一支(dt_main:43951-43969: to_ladder 且 state!=cast
  时 self._roam_mod().tick(now) 然后 return), 漏掉了另两支同样 to_ladder 的分支:
  ① not has_target(当帧完全没怪) —— 本次真机正是走这里(怪0/IDLE);
  ② has_target 但 B 无锁(有怪池但没锁到)。两支都【光 return、不叫执行器】= 同一种饿死。
- 安全性: 补的是"驱动", 不是"喂目标"。喂目标仍由 _roam_feed_goal 一处出口做, 且它在
  _climb_state!='none' 时自守(dt_main:13866 return), 所以驱动执行器绝不会触发巡游,
  与那两句 to_ladder 注释原本的"不巡游"意图一致。

落地方式(项目硬规则第1/5条): 不按行号盲改, 用带特征锚点的整段替换, 每处替换前 assert 命中且唯一,
不符就整体中止、不写文件。
"""
import io, sys

PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()

# ── 处①: not has_target 分支的 to_ladder 光 return ──────────────────────────
OLD1 = (
    "            _cs0 = getattr(self, '_climb_state', 'none')\n"
    "            if _cs0 == 'to_ladder':\n"
    "                # 软态跨层路(走向梯子未起跳/走台子):没锁到怪也一心继续走,不巡游(用户2026-09-23删保护窗)\n"
    "                return\n"
)
NEW1 = (
    "            _cs0 = getattr(self, '_climb_state', 'none')\n"
    "            if _cs0 == 'to_ladder':\n"
    "                # 软态跨层路(走向梯子未起跳/走台子):没锁到怪也一心继续走,不巡游(用户2026-09-23删保护窗)\n"
    "                # ★★[2026-11-15 对接修复] 这里原来光 return、【不叫执行器】: 挂着 to_ladder 却没人每帧驱动\n"
    "                #   状态机(合并后全项目唯一驱动点=roam_mod.py:976, 只有经 tick 才走到) → 人在梯下发呆。\n"
    "                #   真机 08:46:43 掉台归位 seg4 act=ladder→进 to_ladder 后 [巡路TRACE] 全线静默、上梯0.0s 全0。\n"
    "                #   与已修好的兄弟分支(本函数锁怪/跨台腿那支: to_ladder 且 state!=cast → tick 后 return)同口径:\n"
    "                #   这里【只驱动、不改喂目标】—— 喂目标仍由 _roam_feed_goal 一处做, 且它在 climb!=none 时自守(13866),\n"
    "                #   所以绝不会触发巡游, 与本行原注释\"不巡游\"一致。\n"
    "                self._roam_mod().tick(now)\n"
    "                return\n"
)

# ── 处②: has_target 但 B 无锁 分支的 to_ladder 光 return ────────────────────
OLD2 = (
    "            _cs1 = getattr(self, '_climb_state', 'none')\n"
    "            if _cs1 == 'to_ladder':\n"
    "                return\n"
)
NEW2 = (
    "            _cs1 = getattr(self, '_climb_state', 'none')\n"
    "            if _cs1 == 'to_ladder':\n"
    "                # ★★[2026-11-15 对接修复] 与 not has_target 那支同一个病: 有怪池但 B 当帧没锁到,\n"
    "                #   却挂着 to_ladder → 光 return 把唯一爬梯驱动饿死。补驱动(同样只 tick 不喂目标)。\n"
    "                self._roam_mod().tick(now)\n"
    "                return\n"
)

for tag, old, new in (("①not_has_target", OLD1, NEW1), ("②has_target_no_lock", OLD2, NEW2)):
    n = src.count(old)
    assert n == 1, "特征锚点 %s 命中 %d 次(应为 1), 中止不写文件" % (tag, n)
    src = src.replace(old, new)

# 反证: 改完后, dt_main 里 to_ladder 三处都必须在 return 前有 tick(不再有两处裸 return)
assert "                self._roam_mod().tick(now)\n                return\n" in src
# 处③(锁怪/跨台腿)原本就有 tick, 保持不动
assert src.count("self._roam_mod().tick(now)") >= 3, "三处 to_ladder 驱动点未全部到位"

io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK: 两处 to_ladder 饿死分支已补 self._roam_mod().tick(now) 驱动 (与锁怪/跨台腿兄弟分支同口径)")
