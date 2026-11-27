# -*- coding: utf-8 -*-
import io
M = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()
for a,b,tag in [(43090, 43110, 'v2称刀①看门狗43093-43106'), (44625, 44636, 'v2称见1松手44629'), (44650, 44660, 'v2称按住条件44653起')]:
    print('--- %s ---' % tag)
    for i in range(a-1, b): print(' %5d %s' % (i+1, M[i][:132]))
