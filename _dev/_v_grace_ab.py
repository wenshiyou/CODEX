# -*- coding: utf-8 -*-
"""A/B 对照: 同一批卷, 基线树(b5820acc, 改动前) vs 现树(三笔已入库) 各跑一遍
   只有 基线GREEN → 现树RED 才是"本次改动翻红", 需要判定是口径同步(改期望) 还是真坏事
"""
import os
import re
import subprocess
import sys

PY = r'G:\conda\envs\yolo26\python.exe'
CUR = r'G:\DeskTools_src'
BASE = os.path.join(os.environ['TEMP'], 'dtbase_b5820acc')

NAMES = ['_test_target_state_l2.py', '_test_target_state.py', '_test_target_state_dock.py',
         '_target_state_dead_test.py', '_verify_dead_three.py', '_verify_dead_three_src.py',
         '_verify_dead_kind_sync.py', '_verify_dead_side.py', '_verify_attacking_20261121.py',
         '_v_J_dead.py', '_t_stopwindow_round.py', '_chk_dead_gate.py', '_dead_root_test.py',
         '_v_far_scan.py']


def run(root, n):
    p = os.path.join(root, '_dev', n)
    if not os.path.exists(p):
        return 'NOFILE', ''
    try:
        r = subprocess.run([PY, '-X', 'utf8', p], cwd=root, capture_output=True, timeout=180)
        out = ((r.stdout or b'').decode('utf-8', 'ignore')
               + (r.stderr or b'').decode('utf-8', 'ignore'))
    except Exception as e:
        return 'ERR', repr(e)
    if 'ModuleNotFoundError' in out:
        return 'B类依赖', ''
    if 'Traceback' in out and re.search(r'line \d+, in', out):
        first = [l.strip() for l in out.split('\n') if re.match(r'^\s*(AssertionError|TypeError|AttributeError|KeyError|IndexError|NameError|RuntimeError)', l.strip())]
        return '抛异常', (first[0][:80] if first else '')
    nf = len(re.findall(r'^\s*FAIL\b', out, re.M))
    np_ = len(re.findall(r'^\s*PASS\b', out, re.M))
    if nf == 0 and np_ == 0:
        m = re.findall(r'(\d+)\s*PASS\s*/\s*(\d+)\s*FAIL', out)
        if m:
            np_, nf = int(m[-1][0]), int(m[-1][1])
    if r.returncode == 0 and nf == 0:
        return 'GREEN', '%d项' % np_
    return 'RED', '%d/%d红' % (nf, nf + np_)


print('%-34s %-12s %-12s %s' % ('卷', '基线(改前)', '现树(改后)', '判定'))
print('-' * 96)
flipped = []
for n in NAMES:
    b, bd = run(BASE, n)
    c, cd = run(CUR, n)
    if b == 'GREEN' and c in ('RED', '抛异常'):
        verdict = '★本次翻红→需判定'
        flipped.append(n)
    elif b in ('RED', '抛异常') and c in ('RED', '抛异常'):
        verdict = '改前就红(与本次无关)'
    elif b == 'GREEN' and c == 'GREEN':
        verdict = '两遍都绿'
    else:
        verdict = '改前就红, 现仍红' if c != 'GREEN' else '改前红→现绿'
    print('%-34s %-12s %-12s %s' % (n, b + (' ' + bd if bd else ''), c + (' ' + cd if cd else ''), verdict))

print('\n本次改动翻红的卷: %s' % (flipped or '无'))
