# -*- coding: utf-8 -*-
import io, re

def L(p):
    return io.open(p, encoding='utf-8', errors='replace').read().splitlines()

m, d, r = L('combat_core.py'), L('dt_main.py'), L('roam_mod.py')

def where(lines, pat, lo=None, hi=None):
    rx = re.compile(pat)
    out = []
    for i, t in enumerate(lines):
        if lo is not None and not (lo <= i + 1 <= hi):
            continue
        if rx.search(t):
            out.append((i + 1, t.strip()[:78]))
    return out

print('== 1. 切下层: 真发起下跳的调用点 ==')
for ln, t in where(m, r'_descend_mod\(\)\.start'): print('   combat_core:%d %s' % (ln, t))
print('== 2. 是否还残留"只交坐标给切下层" ==')
res = where(m, u"feed\('巡坐标', .*切下层")
print('   残留: %s' % (res if res else '无(已全部收进 _feed_dest)'))
print('== 3. 两个切下层入口是否都走 _feed_dest ==')
for ln, t in where(m, r'_feed_dest\('): print('   combat_core:%d %s' % (ln, t))
print('== 4. 攻击模块开关全部接线点 ==')
for ln, t in where(d, r'_set_atk_mod\('): print('   dt_main:%d %s' % (ln, t))
print('== 5. clear_goal 收窄后的作废项 ==')
for ln, t in where(r, r'_roam_shadow_plan = None|_roam_p2_seg = -1|_roam_p2_ver = -1|_climb_state., .none', 120, 160):
    print('   roam_mod:%d %s' % (ln, t))
print('== 6. 落地新判据 ==')
for ln, t in where(d, r'_player_map_pos_snapped\(\)|_dot_on_any_platform\(_snapped\)', 13540, 13620):
    print('   dt_main:%d %s' % (ln, t))
print('== 7. 被引用的现成件确实存在 ==')
for fn, lines, pat in [('_descend_mod', d, r'def _descend_mod'), ('_player_map_pos_snapped', d, r'def _player_map_pos_snapped'),
                       ('_dot_on_any_platform', d, r'def _dot_on_any_platform'), ('_set_atk_mod', d, r'def _set_atk_mod'),
                       ('_roam_enemy_engaged', m, r'def _roam_enemy_engaged'), ('_roam_phase_log', d, r'def _roam_phase_log')]:
    print('   %s: %s' % (fn, 'OK ' + str(where(lines, pat)[:1]) if where(lines, pat) else '!! 缺'))
print('== 8. cross_down 阶段重入是否防重复发起 ==')
for ln, t in where(m, r"_climb_state', 'none. == 'descend'", 1540, 1600): print('   combat_core:%d %s' % (ln, t))
