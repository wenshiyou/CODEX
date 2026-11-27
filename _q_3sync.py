# -*- coding: utf-8 -*-
import io, re
D = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8', errors='ignore').read().split('\n')
print('===== ① 面板上「白框宽/白框高」这两行的原文 =====')
for i, s in enumerate(D, 1):
    t = s.strip()
    if '白框宽' in t or '白框高' in t:
        print('%6d| %s' % (i, t[:140]))
print('\n===== ② 默认表 rx/ry 原文(含注释) =====')
for j in range(1255, 1266):
    t = D[j].rstrip()
    if t.strip():
        print('%6d| %s' % (j + 1, t.strip()[:120]))
print('\n===== ③ 白框被画出来的地方(读 _tp_predict_box 后画矩形) =====')
n = 0
for i, s in enumerate(D, 1):
    t = s.strip()
    if re.search(r'rectangle', t) and re.search(r'白框|predict_box|_tpb|_frw|_rx', t):
        print('%6d| %s' % (i, t[:132])); n += 1
k = [i for i, s in enumerate(D) if '白框' in s and ('rect' in s.lower() or 'x1' in s or 'tl' in s)]
if not n:
    for i in k[:6]:
        print('%6d| %s' % (i + 1, D[i].strip()[:132]))
print('\n===== ④ _tp_predict_box 5元组被读取的所有地方 =====')
for i, s in enumerate(D, 1):
    t = s.strip()
    if re.search(r'_tp_predict_box|_last_pred_box|_pred_box', t) and not t.startswith('#'):
        print('%6d| %s' % (i, t[:126]))
