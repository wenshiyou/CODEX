# -*- coding: utf-8 -*-
"""片区化方案第二轮取证: 拆除清单牵连面+关键腿现状。"""
import io, re
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
M = read('dt_main.py'); C = read('combat_core.py'); L = read('combat_logic.py'); G = read('strike_gate.py'); T = read('target_state.py')
def grepc(f, name, pat):
    hits = [i+1 for i, s in enumerate(f) if re.search(pat, s)]
    print('%s: %s → %d 处 %s' % (name, pat, len(hits), hits[:40]))
grepc(M, 'dt_main', r'_b_lock(?!_frozen)')
grepc(C, 'combat_core', r'_b_lock(?!_frozen)')
grepc(L, 'combat_logic', r'_b_lock|target_cx')
grepc(M, 'dt_main', r'_dt_force_tgt')
grepc(M, 'dt_main', r'_strike_target_in_frame|can_strike')
grepc(C, 'combat_core', r'packet\[.t.\]|_combat_decision_packet|_dlpkt')
grepc(M, 'dt_main', r"_dlpkt\.get\('t'\)|decision_packet")
grepc(T, 'target_state', r'clear_strike|_r_atk|round_n')
# 群攻腿完整条件
print('--- 群攻放行条件 44500-44537 ---')
for i in range(44500, 44538): print(' %5d %s' % (i+1, M[i][:125]))
print('--- 跳高落地刀 44385-44414 ---')
for i in range(44385, 44415): print(' %5d %s' % (i+1, M[i][:125]))
