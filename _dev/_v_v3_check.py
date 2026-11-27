# -*- coding: utf-8 -*-
"""v3方案核验: 新引用行号+D1拆血条续命的真实波及面。"""
import io, re
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
M = read('dt_main.py'); C = read('combat_core.py'); T = read('target_state.py'); G = read('strike_gate.py'); H = read('monster_hub.py')
def at(f, ln, kw, tag):
    s = f[ln-1]
    print('%s %s [%s]' % ('✓' if kw in s else '✗', tag, s.strip()[:100]))
at(M, 4188, '_atk_hold_target', 'M:4188 锚槽定义')
at(M, 44881, '_atk_hold_target', 'M:44881 起手钉锚')
at(M, 9641, '_atk_hold_target', 'M:9641 清槽')
at(M, 40770, '_drop_skip_pos', 'M:40770 让位设置点')
at(M, 1790, '100', 'M:1790 血伤X+100')
at(M, 44609, '_has_vital', 'M:44609 血伤续打')
at(M, 44686, 'vital', 'M:44686 续打分支')
at(M, 44808, '起手', 'M:44808 起手条件')
at(M, 44839, 'note_strike', 'M:44839 主攻note_strike')
at(M, 43774, '放弃', 'M:43774 放弃当前怪块')
at(M, 44868, 'atk1_hold', 'M:44868 主攻持续窗')
at(M, 43057, 'round_dmg', 'M:43057 巡游门只读dmg')
at(M, 44688, '假血条', 'M:44688 假血条注释')
at(T, 302, '_in_band', 'T:302 带子放行')
at(C, 261, '_cand', 'C:261 候选=merged')
at(C, 521, 'nearest_first', 'C:521 纯最近')
at(C, 458, '1' , 'C:458 1秒节流=日志?')
print()
print('--- D1波及面: 谁在读"血条续命"信号 ---')
for tag, f in [('dt_main', M), ('combat_core', C), ('target_state', T)]:
    for i, s in enumerate(f):
        if re.search(r'round_hp|has_hp|_ever_hp|_r_hp\b|vitals_hp', s) and 'def ' not in s and not s.strip().startswith('#'):
            print(' %s:%d %s' % (tag, i+1, s.strip()[:120]))
print()
print('--- monster_hub 70-81 (match_tol 载体) ---')
for i in range(66, 84): print(' %5d %s' % (i+1, H[i][:120]))
