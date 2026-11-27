# -*- coding: utf-8 -*-
"""重写节引用行号二次核验: 44527/strike_gate57,69/cc125/两贞125。"""
import io
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
M = read('dt_main.py'); G = read('strike_gate.py'); C = read('combat_core.py')
print('44527:', 'in_range >= 3' in M[44526])
print('sg57 :', '对不上就是别的怪' in G[56])
print('sg69 :', '旁边另一个框' in G[68])
print('cc125:', '盲打禁令' in C[124])
