# -*- coding: utf-8 -*-
import io
M = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()
for i in range(40700, 40724): print(' %5d %s' % (i+1, M[i][:150]))
