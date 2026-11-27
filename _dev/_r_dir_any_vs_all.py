# -*- coding: utf-8 -*-
"""反方取证: 复算 _v_dir_ruler_l2 第4节的 any 判据是否有区分力。只读，不改任何生产码。"""
import io, re, sys
sys.stdout.reconfigure(encoding='utf-8')

P = r'G:\DeskTools_src\dt_main.py'
L = io.open(P, encoding='utf-8').read().split('\n')

def code_lines(field):
    """照抄卷里的同名函数, 保证判据一致"""
    out = []
    for i, x in enumerate(L):
        t = x.strip()
        if not t or t.startswith('#'):
            continue
        if field not in t:
            continue
        for longer in ('_lost_lock_side', '_inplace_lock_side', '_last_lock_side'):
            t = t.replace(longer, '@')
        if field in t:
            out.append((i + 1, t))
    return out

print('== 全文件所有 move_dir 赋值行(非注释) ==')
mv = [(ln, t) for ln, t in code_lines('move_dir') if re.search(r'^move_dir\s*=', t)]
for ln, t in mv:
    eat_ruler = '_move_right' in t
    print('  dt_main:%-6d 吃唯一尺=%-5s | %s' % (ln, eat_ruler, t))

print('\n== 卷第4节的两条断言复算 ==')
a_any = any('_move_right' in t for _, t in mv)
a_all = all('_move_right' in t for _, t in mv)
b_nolock = not any('_lock_side' in t for _, t in mv)
print('  卷实际用的判据  any(吃唯一尺) = %s   -> 卷 PASS' % a_any)
print('  结论4应有的判据 all(吃唯一尺) = %s   -> 若按"一把尺算到底"应为 True' % a_all)
print('  not any(取 _lock_side)        = %s' % b_nolock)

print('\n== 每处 move_dir 赋值实际用的尺 ==')
for ln, t in mv:
    if '_move_right' in t:
        kind = '唯一尺 t_cx >= px (经 _move_right)'
    elif re.search(r't_cx\s*>\s*px', t):
        kind = '独立现算 t_cx > px  ← 严格大于, 与唯一尺在 t_cx==px 处反向'
    else:
        kind = '其它'
    print('  dt_main:%-6d %s' % (ln, kind))

print('\n== 同段 slope/进射程后 的第三方尺 ==')
for ln, t in code_lines('_hmove ='):
    print('  dt_main:%-6d %s' % (ln, t))

print('\n== 发键出口清单(_set_combat_move 调用点) ==')
for ln, t in code_lines('_set_combat_move('):
    print('  dt_main:%-6d %s' % (ln, t[:70]))

print('\n== 绕过 _set_combat_move 直接按水平键的落点 ==')
for ln, t in code_lines('_key_down(VK_'):
    if 'VK_LEFT' in t or 'VK_RIGHT' in t:
        print('  dt_main:%-6d %s' % (ln, t[:70]))

print('\n== 跨文件侧锚的等号口径 ==')
CL = io.open(r'G:\DeskTools_src\combat_logic.py', encoding='utf-8').read().split('\n')
for i, x in enumerate(CL):
    if '_want_right' in x and not x.strip().startswith('#'):
        print('  combat_logic:%-5d %s' % (i + 1, x.strip()))
