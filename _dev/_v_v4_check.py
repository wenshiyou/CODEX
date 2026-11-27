# -*- coding: utf-8 -*-
"""v4 新增引用核验。"""
import io
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
M = read('dt_main.py'); C = read('combat_core.py'); L = read('combat_logic.py'); T = read('target_state.py')
def rng(tag, f, a, b):
    print('--- %s (%d-%d) ---' % (tag, a, b))
    for i in range(a-1, min(b, len(f))): print(' %5d %s' % (i+1, f[i][:120]))
rng('M 41517-41534 B视角每帧?', M, 41517, 41534)
rng('M 43710-43712 force_tgt无节流注?', M, 43709, 43714)
rng('C 395-447 同侧包段', C, 395, 447)
rng('C 456-462 1秒节流', C, 456, 463)
rng('C 116-137 冻结执行', C, 116, 137)
rng('L 610-641 lock_status', L, 610, 641)
rng('T 222 _ever_dmg', T, 220, 224)
