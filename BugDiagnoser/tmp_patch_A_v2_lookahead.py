# -*- coding: utf-8 -*-
# A-v2: 把浅层"下一步是ladder且|dx|<=6"的提前交棒, 换成"前瞻最近ladder(中间只允许walk=同台),
# 用【到梯底节点X距离】判定 <=6px(还在跑跳带[4,5]之外)就交棒", 让成熟 goto_tick 从 ad≈6 接管、
# 自己走完 6→5→4→跑跳。命中唯一处才改, 否则中止; 幂等(已改过则跳过)。
import io

F = 'roam_mod.py'
L = io.open(F, encoding='utf-8').read().split('\n')

# 幂等护栏: 若已是新版(含前瞻锚点串), 直接退出
if any('前瞻离梯底' in l for l in L):
    print('SKIP: 已是 A-v2 前瞻版, 未改动')
    raise SystemExit(0)

# 1) 定位旧块的注释首行 (唯一)
starts = [i for i, l in enumerate(L) if '下一步是 ladder 且已接近(<=6px)→提前交棒上梯' in l]
assert len(starts) == 1, '注释首行命中数=%d(应为1)' % len(starts)
start = starts[0]
assert L[start].lstrip().startswith('#'), '首行应是注释'
indent = L[start][:len(L[start]) - len(L[start].lstrip())]

# 2) 旧块结束 = 那条过程日志行的下一行必须是 return True
logs = [i for i in range(start, len(L)) if '提前交棒上梯(让4~5跑跳带可触发)' in L[i]]
assert len(logs) == 1, '日志行命中数=%d(应为1)' % len(logs)
log_i = logs[0]
assert log_i + 1 < len(L) and L[log_i + 1].strip() == 'return True', '日志后一行应为 return True'
end = log_i + 1

# 3) 校验旧块里的 if 结构确实存在(防被别的编辑动过)
old_block = '\n'.join(L[start:end + 1])
assert "getattr(self, '_use_ladder_early_arm', True)" in old_block, '旧块缺开关判定'
assert 'plan.acts[seg + 1] == _rm.ACT_LADDER' in old_block, '旧块缺 acts[seg+1]==ACT_LADDER'

new_block = '\n'.join([
    indent + '# ★[2026-11-15 A-v2·看模块合并前跨台] 旧 _try_platform_transition 上行=决策时刻直接 _enter_to_ladder_up,',
    indent + '#   由成熟 goto_tick 负责全程(朝梯走 ad>5→跑跳 ad∈[4,5]→直跳 ad≤1), 故跑跳一直正常。',
    indent + '#   现点阵先把人 walk 到"梯底节点"(录点~2px 间距→交棒时 ad 只剩2~3)才进 ladder, goto_tick 只在直跳带醒来=跑跳空。',
    indent + '#   修: 前瞻找最近 ladder(中间只允许 walk=同台), 用【到梯底节点 plan.pts[j-1] 的X距离】判, <=6px(还在跑跳带外)',
    indent + '#   就交棒, 让 goto_tick 从 ad≈6 自己走完 6→5→4→跑跳。开关关=回到旧"只走到1.5px才交棒"(ad≈0 才判)。',
    indent + "if getattr(self, '_use_ladder_early_arm', True):",
    indent + "    _arm_j = -1",
    indent + "    for _j in range(seg + 1, min(len(plan.acts), seg + 4)):",
    indent + "        if plan.acts[_j] == _rm.ACT_LADDER and all(",
    indent + "                plan.acts[_k] == _rm.ACT_WALK for _k in range(seg, _j)):",
    indent + "            _arm_j = _j",
    indent + "            break",
    indent + "        if plan.acts[_j] != _rm.ACT_WALK:",
    indent + "            break",
    indent + "    if _arm_j >= 0:",
    indent + "        _base_x = float(plan.pts[_arm_j - 1][0]) if 0 <= _arm_j - 1 < len(plan.pts) else float(tx)",
    indent + "        _ad_base = abs(_base_x - float(pm[0]))",
    indent + "        if _ad_base <= 6.0:",
    indent + "            self._roam_seg = _arm_j",
    indent + "            self._roam_exec_release()",
    indent + "            _debug_log('[巡路] 前瞻离梯底%.1fpx→提前交棒上梯(交成熟状态机让4~5跑跳带可触发)' % _ad_base)",
    indent + "            return True",
])

L2 = L[:start] + new_block.split('\n') + L[end + 1:]
io.open(F, 'w', encoding='utf-8', newline='\n').write('\n'.join(L2))
print('OK: 提前交棒改为前瞻到梯底X距离<=6 (行 %d..%d 被替换)' % (start + 1, end + 1))
