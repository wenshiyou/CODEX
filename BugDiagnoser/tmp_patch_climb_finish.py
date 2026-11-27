# -*- coding: utf-8 -*-
"""#2/#3 同根修复: 归位到达后 goal 被清 None, 但爬梯接管还挂身上 → 执行器提前松键 return,
   既不驱动 _climb_state_machine 收尾、也够不到 15 秒超时 → 永远卡在 climbing。

证据(代码 + 真机, 不是猜):
- 真机 09:07:17→09:07:49(≈32 秒): 到顶后 goal 变 None, 却 `climb=climbing p2=4 seg=4` 每帧一字不变,
  dot 停 y≈91、cost=13/ver=32 冻结; [巡游]=0 [攻击 来源=打怪]=0。这就是用户 #2「路径没被吃掉、
  全部显示」与 #3「不打怪就发呆」的同一现场。
- 代码: _roam_tick 自己写「无目标但接管未完→用最后那份规划把状态机走完」(rm:411-422), 把这种情况
  交给 _roam_exec_tick; 但 _roam_exec_tick 顶部 863「_ge is None→松键 return」和 931「seg越界→到达松键
  return」都在【收尾驱动块 957-996 之前】, 于是接管根本没被走 → 卡死。两处结论打架(第八节第4条反例)。

修法(一处、自限): 在执行器最前面加一条「接管在身 且 目标已空」的优先收尾 —— 先把状态机走完/超时复位,
  再谈到达/松键。目标还在的常规爬梯不受影响(条件要求 goal 为 None)。收尾完 climb→none 就松键 return,
  下一帧 _roam_tick 见「无目标+非接管」恢复正常, 巡游/打怪照常接管; 走不完则 15 秒强制 _reset_climb。
"""
import io

PATH = "roam_mod.py"
src = io.open(PATH, encoding="utf-8").read()

OLD = (
    "            plan = getattr(self, '_roam_shadow_plan', None)\n"
    "            pm = getattr(self, '_player_map_pos', None)\n"
    "            # ★★[2026-11-13 用户「按原来的原理来…补齐上去」·P1 根因]\n"
)
NEW = (
    "            plan = getattr(self, '_roam_shadow_plan', None)\n"
    "            pm = getattr(self, '_player_map_pos', None)\n"
    "            # ★★[2026-11-15 #2/#3 同根修复·接管收尾优先] 归位到达后 goal 已清 None, 但爬梯/下跳接管\n"
    "            #   还挂身上(_climb_state!=none 或 _roam_p2_seg>=0)。此时下面 863「目标没了→松键return」与\n"
    "            #   931「seg越界→到达松键return」都抢在收尾驱动(957-996)之前 return → 既没人走完状态机、\n"
    "            #   也够不到 15 秒超时 = 永远卡在 climbing(dots 停、巡游/打怪回不来)。_roam_tick 那句\n"
    "            #   「无目标但接管未完→用最后那份规划把状态机走完」(rm:411-422) 在这里才真正兑现。\n"
    "            if pm is not None and getattr(self, '_roam_goal_ext', None) is None and _climb_in_progress(self):\n"
    "                _p2h = int(getattr(self, '_roam_p2_seg', -1) or -1)\n"
    "                if _p2h < 0:\n"
    "                    _p2h = int(getattr(self, '_roam_seg', 1) or 1)\n"
    "                    self._roam_p2_seg = _p2h\n"
    "                    self._roam_p2_t = now\n"
    "                    self._roam_p2_ver = int(getattr(self, '_roam_plan_ver', 0) or 0)\n"
    "                _actsH = list(getattr(plan, 'acts', None) or []) if plan is not None else []\n"
    "                _p2actH = _actsH[_p2h] if _p2h < len(_actsH) else None\n"
    "                if _p2actH == _rm.ACT_DESCEND:\n"
    "                    _dstH = self._descend_mod().tick(float(pm[0]), float(pm[1]), now)\n"
    "                    if _dstH == _dm_desc_running:\n"
    "                        return True\n"
    "                    self._roam_p2_seg = -1\n"
    "                    return False\n"
    "                self._climb_state_machine(float(pm[0]), float(pm[1]), now)\n"
    "                if getattr(self, '_climb_state', 'none') == 'none':\n"
    "                    self._roam_p2_seg = -1\n"
    "                    self._roam_exec_release(\"接管收尾\")   # 走完: 松键, 下一帧巡游/打怪照常接管\n"
    "                    return False\n"
    "                if now - float(getattr(self, '_roam_p2_t', 0) or 0) > 15000:\n"
    "                    self._reset_climb()\n"
    "                    self._roam_p2_seg = -1\n"
    "                    self._roam_exec_release(\"接管15秒超时复位\")\n"
    "                    _debug_log(\"[巡路执行] 接管(爬梯/下跳)挂身>15秒没收尾: 强制 _reset_climb 交回主线\")\n"
    "                    return False\n"
    "                return True\n"
    "            # ★★[2026-11-13 用户「按原来的原理来…补齐上去」·P1 根因]\n"
)

n = src.count(OLD)
assert n == 1, "执行器头部锚点命中 %d 次(应为 1), 中止不写文件" % n
src = src.replace(OLD, NEW)

# 反证: 收尾优先块确实插在了 863 的"目标没了"release 之前
assert src.index("if pm is not None and getattr(self, '_roam_goal_ext', None) is None and _climb_in_progress(self):") \
    < src.index('self._roam_exec_release("目标没了")')

io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK #2/#3: 执行器加『接管收尾优先』——无目标但爬梯/下跳挂身时先走完/超时复位, 不再提前松键卡死")
