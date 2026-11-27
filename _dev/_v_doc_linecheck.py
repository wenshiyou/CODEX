# -*- coding: utf-8 -*-
"""对比方案文档引用行号二次扫行核验(规则18)。"""
import io
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
M = read('dt_main.py'); C = read('combat_core.py'); L = read('combat_logic.py'); T = read('target_state.py'); G = read('strike_gate.py'); P = read('monster_pipeline.py')
CK = [
 (M, 41475, '_lock_frozen'), (M, 40866, '_now_feed'), (M, 40692, '半边扫描'),
 (M, 43630, '直打模式已删除'), (M, 40716, '怪物源'), (M, 44527, 'in_range >= 3'),
 (M, 44540, 'note_attack'), (M, 44420, 'note_attack'), (M, 44380, '_strike_target_in_frame'),
 (M, 43708, '_dt_force_tgt'), (M, 10463, 'match_tol'),
 (C, 657, '刀1'), (C, 635, '_lock_frozen'), (C, 682, '_b_lock = _tgt'),
 (C, 160, '_lost_lock_side_t'), (C, 732, "'t': time.time()"), (C, 125, '盲打禁令'),
 (C, 427, '同一个方向'), (C, 165, '锚留原地'), (C, 681, '存活记忆'), (C, 741, '拆掉'),
 (L, 414, '_old_is_inr'), (L, 64, 'lock_tol'),
 (T, 227, '风暴根洞'), (T, 265, '_within_strike_win'), (T, 203, '重大重定义'), (T, 216, '同一刻钉'),
 (G, 57, '对不上就是别的怪'), (G, 69, '旁边另一个框'),
 (P, 125, '两贞准入'),
]
bad = 0
for f, ln, kw in CK:
    line = f[ln-1]
    ok = kw in line
    if not ok: bad += 1
    print('%s %s:%d [%s] %s' % ('✓' if ok else '✗', 'F', ln, kw, line.strip()[:80]))
print('核验 %d 处, 不符 %d' % (len(CK), bad))
