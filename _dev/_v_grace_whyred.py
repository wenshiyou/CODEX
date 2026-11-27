# -*- coding: utf-8 -*-
"""把每个红卷的真实原因抓出来, 分三类:
   A类=旧卷断言写死"面板N贞就出1", 本次口径(新怪N+1贞)合理把它变红 → 要同步期望值
   B类=与本次无关(脚本自己没插 sys.path / 历史一次性脚本 / 依赖已退役)
   C类=真被本次改动弄坏(必须回滚或改产品码)
"""
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = r'G:\conda\envs\yolo26\python.exe'
NAMES = ['_test_target_state_l2.py', '_test_target_state.py', '_test_target_state_dock.py',
         '_target_state_dead_test.py', '_verify_dead_three.py', '_verify_dead_three_src.py',
         '_verify_dead_kind_sync.py', '_verify_dead_side.py', '_verify_attacking_20261121.py',
         '_v_J_dead.py', '_t_stopwindow_round.py', '_chk_dead_gate.py', '_dead_root_test.py',
         '_v_far_scan.py']

KEY = re.compile(r'(miss_max|失帧|满\s*\d|第\s*\d\s*贞|== *5|>= *5|/5|is_empty|empty_gate|新怪|空帧)')

for n in NAMES:
    p = os.path.join(ROOT, '_dev', n)
    if not os.path.exists(p):
        print('\n##### %s  文件不存在' % n)
        continue
    env = dict(os.environ)
    r = subprocess.run([PY, '-X', 'utf8', p], cwd=ROOT, capture_output=True, env=env, timeout=180)
    out = ((r.stdout or b'').decode('utf-8', 'ignore')
            + (r.stderr or b'').decode('utf-8', 'ignore'))
    print('\n##### %s  exit=%d' % (n, r.returncode))
    if 'ModuleNotFoundError' in out:
        bad = [l for l in out.split('\n') if 'ModuleNotFoundError' in l]
        print('   B类 跑法/依赖: %s' % (bad[0].strip()[:110] if bad else ''))
        continue
    if r.returncode == 0:
        m = re.search(r'(\d+) *PASS\s*/\s*(\d+) *FAIL', out)
        print('   exit0 但汇总=%s' % (m.group(0) if m else '无'))
    fails = [l.strip() for l in out.split('\n') if l.strip().startswith(('FAIL', 'AssertionError'))]
    tb = [l.strip() for l in out.split('\n') if l.strip().startswith(('File "', 'assert', 'Assertion'))]
    shown = fails[:5] or tb[:4]
    print('   失败行: %s' % (shown if shown else '无(需看全文)'))
    if fails:
        cat = 'A类(与满贞/门限有关)' if any(KEY.search(f) for f in fails) else '待人工判'
        print('   分类: %s' % cat)
    # 直接把可疑断言从源码里挖出来
    src = io.open(p, encoding='utf-8').read().split('\n')
    hits = [(i + 1, l.strip()[:112]) for i, l in enumerate(src)
            if re.search(r'(miss_max|== *5\b|>= *5\b|第5贞|满5贞|/5\b)', l)
            and not l.strip().startswith('#')]
    if hits:
        print('   源码里写死门限的行:')
        for a, b in hits[:6]:
            print('     %4d| %s' % (a, b))
