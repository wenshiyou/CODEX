# -*- coding: utf-8 -*-
import io
T = io.open('target_state.py', encoding='utf-8', errors='replace').read().splitlines()
M = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()
print('--- ts 490-530 (_r_hp 另两处读点上下文) ---')
for i in range(488, 530): print(' %5d %s' % (i+1, T[i][:130]))
print('--- M 26472-26508 (血伤带Y上口径) ---')
for i in range(26471, 26508): print(' %5d %s' % (i+1, M[i][:130]))
