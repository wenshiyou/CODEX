# -*- coding: utf-8 -*-
"""L1: 把改后的两条日志原文抽出来, 用假值真跑一次格式化 —— 防占位符与参数对不上(打不出来=白改)."""
import io, re, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

DT = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()
RD = io.open('role_direction.py', encoding='utf-8', errors='replace').read().splitlines()

lines = []
for i, t in enumerate(DT):
    if u'[面向] 因攻击方向不一致' in t:
        lines.append(('dt_main:%d' % (i + 1), '\n'.join(DT[i:i + 3])))
for i, t in enumerate(RD):
    if u'[转身结果] %s' in t:
        lines.append(('role_direction:%d' % (i + 1), '\n'.join(RD[i:i + 4])))

print('抓到 %d 处结果日志格式串\n' % len(lines))

import role_direction as R
r = R.RoleDirection()
r.set_target(700, 500)
print('dir_word 现成口径: 怪在人右=%r  人右怪左=%r  贴身=%r'
      % (r.dir_word(700, 500), r.dir_word(400, 500), r.dir_word(505, 500)))

for tag, blk in lines:
    fs = [l.strip() for l in blk.split('\n') if '%' in l or l.strip().startswith('%') or l.strip().startswith(')')]
    joined = ' '.join(fs)
    m = re.search(r'"(\[[^"]+")', joined)
    fmt = m.group(1).replace('\\n', '\n') if m else None
    _s = {'value_cn': '左左左左左左左左', 'source': '脸'}
    args1 = (R.RoleDirection().dir_word(700, 500), _s['value_cn'], _s['source'], 700, 500, 200)
    args2 = ('检测后转向成功', '右', 900, 1, 5, 'Y', 0.812, 30)
    for f, a, nm in ((fmt, args1, '①'), (fmt, args2, '②')):
        if not f:
            continue
        try:
            print('  %s %s 试打成功: %s' % (nm, tag, f % a))
            break
        except Exception as e:
            print('  %s %s 占位符不匹配(%s)' % (nm, tag, e))
