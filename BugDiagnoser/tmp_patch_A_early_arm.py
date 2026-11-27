# -*- coding: utf-8 -*-
"""A: 让"上梯接近"提前交棒, 使跑跳带[4~5]能被路过(用户: 本来就是离梯4~5就跳).
现状: 朝梯底的 walk 段走到 |dx|<=1.5 才把 seg 推进到 ladder → _enter_to_ladder_up 时 ad≈0
      → goto_tick 的跑跳带[4,5]从没被路过 → 跑跳永不触发(只有只直跳底版能跳)。
改: 若本段是 ACT_WALK 且【下一动作是 ACT_LADDER】, 且已接近到 <=6px → 提前把 seg 推进到 ladder 并松键,
    下一帧进 _enter_to_ladder_up 时 ad≈(4~6) → goto_tick 走"walk(>5)/跑跳(4~5)/精对(<=4)/直跳(<1)"全程。
可逆: 开关 self._use_ladder_early_arm(默认开); 关=完全回到现在行为。带断言。
"""
import io
PATH = "roam_mod.py"
src = io.open(PATH, encoding="utf-8").read()

OLD = "                _vk = _roam_walk_vk(self, dx, now)\n"
NEW = (
    "                # ★[2026-11-15 A·用户定稿] 下一步是 ladder 且已接近(<=6px)→提前交棒上梯, 让跑跳带[4,5]能被路过\n"
    "                #   (goto_tick 负责 walk/跑跳/精对/直跳全程); 开关关=回到'走到1.5px才交棒'(只到 ad≈0 才判)。\n"
    "                if (getattr(self, '_use_ladder_early_arm', True)\n"
    "                        and seg + 1 < len(plan.acts) and plan.acts[seg + 1] == _rm.ACT_LADDER\n"
    "                        and abs(dx) <= 6.0):\n"
    "                    self._roam_seg = seg + 1\n"
    "                    self._roam_exec_release()\n"
    "                    _debug_log('[巡路] 下一步是梯→离底%.1fpx提前交棒上梯(让4~5跑跳带可触发)' % abs(dx))\n"
    "                    return True\n"
    "                _vk = _roam_walk_vk(self, dx, now)\n"
)
n = src.count(OLD)
assert n == 1, "ACT_WALK _roam_walk_vk 锚点命中%d次(应1), 中止" % n
src = src.replace(OLD, NEW, 1)
assert "_use_ladder_early_arm" in src
io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK A: walk 下一步是 ladder 且<=6px → 提前交棒上梯, 跑跳带可被路过 (开关 _use_ladder_early_arm)")
