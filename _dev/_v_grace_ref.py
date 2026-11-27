# -*- coding: utf-8 -*-
"""按用户口径扫引用面: 没引用就删, 有引用就合并
   扫三样: ① [新怪宽限] 日志串  ② ever_hp 快照键(11-24支线唯一的判据来源)
           ③ _vital_miss_max(两把尺共用的面板值) 的读写全貌
"""
import io
import os
import re

SKIP = ('_dev/_pre_', '.git', '__pycache__', '_docs')
files = []
for root, dirs, names in os.walk('.'):
    dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__')]
    for n in names:
        if n.endswith(('.py', '.md', '.bat')):
            p = os.path.join(root, n).replace('\\', '/')
            if any(s in p for s in SKIP):
                continue
            files.append(p)

for key, pat in (('[新怪宽限]日志串', r'新怪宽限'),
                 ('ever_hp 键', r'ever_hp'),
                 ('_vital_miss_max 面板值', r'_vital_miss_max'),
                 ('attacked 旧标志', r'\battacked\b')):
    print('\n========== %s 全仓引用 ==========' % key)
    tot = 0
    for p in files:
        try:
            L = io.open(p, encoding='utf-8', errors='ignore').read().split('\n')
        except Exception:
            continue
        for i, l in enumerate(L):
            if re.search(pat, l):
                tot += 1
                tag = '注释' if l.strip().startswith('#') else '代码 '
                print('  %s %s:%d| %s' % (tag, p, i + 1, l.strip()[:118]))
    print('  —— 合计 %d 处' % tot)

print('\n\n========== _vital_boxes 的三个读点(决定撤+1后谁还吃这根尺) ==========')
for p in files:
    try:
        L = io.open(p, encoding='utf-8', errors='ignore').read().split('\n')
    except Exception:
        continue
    for i, l in enumerate(L):
        if '_vital_boxes' in l and 'def ' not in l:
            print('  %s:%d| %s' % (p, i + 1, l.strip()[:118]))
