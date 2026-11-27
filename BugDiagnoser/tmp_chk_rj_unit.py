# -*- coding: utf-8 -*-
import io, re
L = io.open('dt_main.py', encoding='utf-8').read().splitlines()
print('== 面板弹窗标题 8898-8908 ==')
for k in range(8897, 8909):
    s = L[k].rstrip()
    if s.strip():
        print(k + 1, '|', s[:150])
print('== rj_l/rj 读写点 + screen vs minimap 默认常量 ==')
pat = re.compile(r"LADDER_RUNJUMP_DX_DEFAULT|LADDER_MM_RUNJUMP_DEFAULT|rj_l|rj_r|\['rj|\.get\(.rj|跑跳")
for i, l in enumerate(L, 1):
    if pat.search(l):
        s = l.strip()
        if s and not s.startswith('#'):
            print(i, '|', s[:135])
