# -*- coding: utf-8 -*-
# 三查:
# (1) 巡路梯段能否"下行" —— _enter_to_ladder_up / 12759 选梯 cdir 来源 / 规划器 ladder vs descend 边
# (2) 方式二与坐标巡路是否重复 —— _enter_desc_mm_ladder 调用点 / 横跳实装位置
# (3) "清路径"的机制唯一性 —— clear_goal 定义 + 全部写点 + 停止(F12/面板)清不清
import io, os, re

ROOT = r'G:\DeskTools_src'
LIVE = ['dt_main.py', 'combat_core.py', 'roam_mod.py', 'unstick_mod.py', 'roam_legacy.py', 'roam.py']

def load(n):
    p = os.path.join(ROOT, n)
    if not os.path.exists(p):
        return None
    return io.open(p, encoding='utf-8', errors='replace').read().splitlines()

FILES = {n: load(n) for n in LIVE}

def scan(pat, label, limit=80, only=None):
    print('  -- %s :: %s --' % (label, pat))
    tot = 0
    for n, ls in FILES.items():
        if not ls or (only and n not in only): continue
        rx = re.compile(pat)
        for i, t in enumerate(ls):
            if rx.search(t):
                tot += 1
                if tot <= limit:
                    print('   %s:%6d %s' % (n, i + 1, t.strip()[:132]))
    print('   (共 %d)\n' % tot)

print('########## (1) 巡路梯段方向 ##########')
scan(r'def _enter_to_ladder_up|_enter_to_ladder_up\(', '上梯发起(ACT_LADDER 用哪个入口)', only=['dt_main.py', 'roam_mod.py'])
scan(r'_pick_ladder_minimap\(', '选梯调用(看 cdir 实参)', only=['dt_main.py', 'roam_mod.py'])
M = FILES['dt_main.py']
for i, t in enumerate(M):
    if re.search(r'self\._pick_ladder_minimap\(', t):
        for k in range(max(0, i - 10), min(len(M), i + 6)):
            print('   %6d %s' % (k + 1, M[k][:142]))
        print('   -----')
R = FILES.get('roam.py')
if R:
    print('  -- roam.py 边造价/类型 --')
    for i, t in enumerate(R):
        if re.search(r'(DESCEND_COST|LADDER_COST|ACT_LADDER|ACT_DESCEND|def .*edge|descend)', t):
            print('   %6d %s' % (i + 1, t.strip()[:132]))

print('########## (2) 方式二重复度 ##########')
scan(r'_enter_desc_mm_ladder\(|_descend_mod\(\)\.start\(', '方式二入口 与 下跳发起点')
scan(r'lad_fall_wait|_pick_desc_side|_desc_side_leap_n', '横跳实装位置', limit=40)

print('########## (3) 清路径机制 ##########')
scan(r'def clear_goal|def _roam_exec_release|def _roam_drop_seg', '清路径相关函数定义')
scan(r'clear_goal\(', 'clear_goal 调用点', limit=60)
scan(r'(_roam_shadow_plan\s*=|_roam_seg\s*=|_roam_p2_seg\s*=|_roam_goal_ext\s*=|_roam_plan_ver\s*=)', '路径状态裸写点', limit=70)
print('  -- 停止/面板/F12 收摊是否清路径 --')
scan(r'(def stop|def _stop|_running\s*=\s*False|running=False|def on_stop|停止)', '停止入口', limit=50, only=['dt_main.py'])
