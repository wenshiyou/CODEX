# -*- coding: utf-8 -*-
import io, re, glob, json, os

L = io.open('dt_main.py', encoding='utf-8').read().splitlines()
for i, l in enumerate(L, 1):
    if 'def _jump_file' in l:
        for k in range(i - 1, i + 4):
            print(k + 1, '|', L[k].strip()[:130])

print('=== 磁盘 jump 标记文件 + jumps 内容 ===')
cands = sorted(glob.glob('data/*jump*') + glob.glob('data/*jmp*'))
if not cands:
    cands = sorted(glob.glob('data/*.json'))
for f in cands:
    if not f.lower().endswith('.json'):
        continue
    try:
        d = json.load(io.open(f, encoding='utf-8'))
    except Exception as e:
        continue
    if isinstance(d, dict) and ('jumps' in d or 'jump' in str(d.keys()).lower()):
        js = d.get('jumps')
        print(os.path.basename(f), 'count=', d.get('count'), 'n=', (len(js) if js else 0), 'sample=', (js[:3] if js else js))

print('=== data 目录含 jump 的文件名 ===')
for f in sorted(os.listdir('data')):
    if 'jump' in f.lower() or 'mark' in f.lower():
        print('  ', f)
