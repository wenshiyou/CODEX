# -*- coding: utf-8 -*-
"""主套回归批跑: 逐卷 exit code 汇总, RED 清单非空即本笔带崩了东西。
跑法: & G:\\conda\\envs\\yolo26\\python.exe -X utf8 _dev\\_sweep_main.py"""
import io
import os
import subprocess
import sys

ROOT = r'G:\DeskTools_src'
PY = r'G:\conda\envs\yolo26\python.exe'
# 史红勿归因的卷不列进来(见台账); _v_turn_exclusive_l2 已整卷封存(默认 exit0)
MAIN = ['_v_atk_turn_once_l2', '_v_turn_lag_l2', '_v_face_fix_l2', '_v_reanchor_l2',
        '_v_potion_gate_l2', '_v_lockwin_single_ruler_l2', '_v_state_msg_contract_l2',
        '_v_atk_dual_l2', '_v_redlock_ruler_l2', '_v_dead_flush_oneframe_l2',
        '_v_cross_feed_l2', '_v_chain_assert_l2', '_v_dir_ruler_l2', '_v_pkt_target_lock_l2',
        '_v_meet_l2', '_v_pool_l2', '_v_p02_flush_gate', '_v_dead_cache_l2',
        '_v_turn_exclusive_l2']
out = io.open(os.path.join(ROOT, '_dev', '_sweep_face_fix.txt'), 'w', encoding='utf-8')
red = []
for n in MAIN:
    p = os.path.join(ROOT, '_dev', n + '.py')
    if not os.path.exists(p):
        print('%-34s MISS' % n)
        red.append(n + '(缺文件)')
        continue
    r = subprocess.run([PY, '-X', 'utf8', p], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=600)
    tail = [x for x in (r.stdout or '').strip().splitlines() if x.strip()]
    one = tail[-1][:110] if tail else (r.stderr or '').strip().splitlines()[-1][:110] if r.stderr else ''
    ck = len([x for x in (r.stdout or '').splitlines() if '[OK]' in x or x.strip().startswith('ok ')])
    print('%-34s exit=%d  %-72s ck~%d' % (n, r.returncode, one, ck), flush=True)
    out.write('%s exit=%d :: %s :: %s\n' % (n, r.returncode, one, (r.stderr or '')[-400:]))
    if r.returncode != 0:
        red.append(n)
print('\nRED=%d %s' % (len(red), red))
out.write('\nRED=%d %s\n' % (len(red), red))
out.close()
sys.exit(1 if red else 0)
