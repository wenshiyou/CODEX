# -*- coding: utf-8 -*-
"""跑所有与判死/空打相关的卷 + 既定回归卷, 分类:
   GREEN 通过 / RED_STALE 因本次"新怪+1贞"合理变红(旧断言写死面板贞数) / RED_BAD 意外红
"""
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = r'G:\conda\envs\yolo26\python.exe'

DEAD = ['_test_target_state_l2.py', '_test_target_state.py', '_test_target_state_dock.py',
        '_target_state_dead_test.py', '_verify_dead_three.py', '_verify_dead_three_src.py',
        '_verify_dead_kind_sync.py', '_verify_dead_side.py', '_verify_attacking_20261121.py',
        '_v_dead_cache_l2.py', '_v_dead_sim.py', '_v_J_dead.py', '_v_first_strike_gate_l2.py',
        '_t_dead_invert_l2.py', '_t_stopwindow_round.py', '_chk_dead_gate.py', '_dead_root_test.py']
REG = ['_v_far_stop_l2.py', '_v_far_recalc_l2.py', '_v_far_scan.py', '_t_roam_opt.py',
       '_t_reset_one.py', '_t_roam_yield.py', '_t_pick_less.py', '_t_recall_gate.py',
       '_v_newmon_grace_l2.py']

groups = [('判死/空打相关', DEAD), ('既定回归', REG)]
tally = []
for gname, names in groups:
    print('\n' + '=' * 78)
    print('## %s' % gname)
    for n in names:
        p = os.path.join(ROOT, '_dev', n)
        if not os.path.exists(p):
            print('  SKIP %s (文件不存在)' % n)
            continue
        try:
            r = subprocess.run([PY, '-X', 'utf8', p], cwd=ROOT, capture_output=True, timeout=180)
            out = (r.stdout or b'').decode('utf-8', 'ignore') + (r.stderr or b'').decode('utf-8', 'ignore')
        except Exception as e:
            print('  ERR  %s %r' % (n, e))
            tally.append((n, 'ERR'))
            continue
        code = r.returncode
        fails = re.findall(r'^\s*FAIL[^\n]*', out, re.M)
        m = re.search(r'结论[:：]\s*(\d+)/(\d+)', out)
        tag = 'GREEN'
        if code != 0 or fails:
            txt = ' '.join(fails)
            # 变红原因里带的数是不是"门限/满贞/第5贞/miss_max/空帧" 且与 5/6 有关 → 判成本次口径合理变红
            if re.search(r'(满|门限|第\d+贞|miss_max|空帧|>= ?5|== ?5|/5)', txt) and \
               re.search(r'\b(5|6)\b', txt):
                tag = 'RED_STALE?'
            else:
                tag = 'RED_BAD'
        else:
            if not out.strip():
                tag = 'RED_BAD'          # 输出为空一律按失败处理(用户定的口径)
                fails = ['输出为空']
        tally.append((n, tag))
        print('  %-6s %s %s' % (tag, n, ('  ' + m.group(0)) if m else ''))
        for f in fails[:4]:
            print('        ' + f.strip()[:118])

print('\n' + '=' * 78)
print('汇总:', {t: [n for n, s in tally if s == t] for t in ('GREEN', 'RED_STALE?', 'RED_BAD', 'ERR')})
