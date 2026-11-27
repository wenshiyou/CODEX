# -*- coding: utf-8 -*-
"""片区化v4开工前: 全部改动现场一次dump。"""
import io, re, glob, os
def read(p): return io.open(p, encoding='utf-8', errors='replace').read().splitlines()
def dump(tag, f, a, b):
    L = read(f)
    print('\n===== %s (%s %d-%d) =====' % (tag, f, a, b))
    for i in range(a-1, min(b, len(L))): print('%5d| %s' % (i+1, L[i][:150]))
dump('冻结门+清锁出口', 'dt_main.py', 41475, 41545)
dump('force_tgt区', 'dt_main.py', 43690, 43730)
dump('按住松手续打区', 'dt_main.py', 44595, 44700)
dump('起手区', 'dt_main.py', 44760, 44900)
dump('LOCK_TTL默认', 'dt_main.py', 1640, 1660)
dump('面板默认', 'dt_main.py', 3780, 3800)
dump('锚包_bleed', 'combat_core.py', 116, 190)
dump('选怪同侧包', 'combat_core.py', 448, 540)
dump('锁维持核心', 'combat_core.py', 595, 700)
dump('note_strike', 'target_state.py', 204, 245)
dump('_roll_round', 'target_state.py', 368, 400)
dump('feed_hp/feed_dmg', 'target_state.py', 417, 500)
dump('hit_this_round', 'target_state.py', 515, 545)
dump('_settle_dead分类', 'target_state.py', 615, 650)
dump('snapshot_get', 'target_state.py', 655, 700)
dump('strike_gate全文', 'strike_gate.py', 1, 110)
dump('monster_hub can_strike', 'monster_hub.py', 60, 90)
dump('roam门ever族', 'roam_universal.py', 55, 95)
print('\n===== 牵连面清点 =====')
for f in ['dt_main.py','combat_core.py','combat_logic.py','strike_gate.py','monster_hub.py','roam_mod.py','roam_universal.py']:
    L = read(f)
    n = sum(1 for s in L if re.search(r'\b_b_lock\b|_b_lock_time|_b_hp_confirmed|_flat_lock_miss|_locked_entry_miss', s))
    print('%s: 身份字段引用 %d 行' % (f, n))
M = read('dt_main.py'); T = read('target_state.py')
print('\n--ever_hp 读点--')
for tag,f in [('dt_main',M),('target_state',T)]:
    for i,s in enumerate(f):
        if '_ever_hp' in s or 'ever_hp' in s: print(' %s:%d %s' % (tag,i+1,s.strip()[:120]))
print('\n--_dev回归卷--')
for p in sorted(glob.glob('_dev/_v_*.py')): print(' %s %d bytes %s' % (p, os.path.getsize(p), time.ctime(os.path.getmtime(p)) if (time:=__import__('time')) else ''))
