# -*- coding: utf-8 -*-
"""片区化方案第三轮取证: 关键判据全文。"""
import io
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
M = read('dt_main.py'); C = read('combat_core.py'); G = read('strike_gate.py'); T = read('target_state.py'); L = read('combat_logic.py')
def seg(f, a, b, tag):
    print('===== %s %d-%d =====' % (tag, a, b))
    for i in range(a-1, min(b, len(f))): print(' %5d %s' % (i+1, f[i][:155]))
seg(C, 605, 634, 'combat_core 换手擦账雷区(20:43风暴)')
seg(C, 649, 692, 'combat_core 接管/冻结/销账全腿')
seg(M, 41481, 41513, 'dt_main _lock_frozen 本体')
seg(M, 41616, 41640, 'dt_main _strike_target_in_frame 本体')
seg(G, 50, 112, 'strike_gate can_strike 全文')
seg(T, 196, 262, 'target_state note_strike 本体')
seg(T, 340, 395, 'target_state _roll_round')
seg(M, 43625, 43695, 'dt_main 主线无目标分支')
seg(M, 40693, 40716, 'dt_main 直打半边扫描')
seg(L, 605, 645, 'combat_logic B侧判活对照')
seg(C, 717, 733, 'combat_core 决策包发布')
