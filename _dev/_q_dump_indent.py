# -*- coding: utf-8 -*-
import io
L = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read().split('\n')
for n in (45313, 45327, 45328, 45329, 45330, 45331, 45346, 45347, 45356, 45357, 45368, 45375, 45376):
    s = L[n-1]
    ind = len(s) - len(s.lstrip(' '))
    print(n, 'IND=%d' % ind, repr(s.strip())[:72])
