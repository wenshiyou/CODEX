# -*- coding: utf-8 -*-
import io, re, glob, os, json
# 1) 跳跃标记数据文件在哪、当前有没有
print('== data 里含 jump_mark 的文件 ==')
for f in glob.glob('data/*.json'):
    try:
        s = io.open(f, encoding='utf-8').read()
    except Exception:
        continue
    if 'jump_mark' in s.lower() or 'jump_marks' in s.lower():
        print('  ', os.path.basename(f))
# 2) debug.log 里跳跃标记触发痕迹 + climb_state 卡死迹象
if os.path.exists('debug.log'):
    txt = io.open('debug.log', encoding='utf-8', errors='replace').read()
    for pat in ['跳跃标记', '跑跳助跑', '直跳:到点', '跳标记', '_jump_marks']:
        print('  log含[%s] = %d 次' % (pat, txt.count(pat)))
    # 最后一段 climb_state / to_ladder 是否一直挂着
    last = txt.splitlines()[-400:]
    cs = re.findall(r'climb=(\w+)', '\n'.join(last))
    from collections import Counter
    print('  近400行 climb= 取值分布:', Counter(cs).most_common(5))
else:
    print('no debug.log')
