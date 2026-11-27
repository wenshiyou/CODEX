# -*- coding: utf-8 -*-
"""删字段后的收口: ①L0编译 ②真跑一次新格式串(防占位符错) ③点清 value_cn/word_of 在活文件的剩余用处
   (只报不动, 用户没让改状态栏那条)."""
import io, re, os, sys, py_compile
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

py_compile.compile('dt_main.py', doraise=True)
py_compile.compile('role_direction.py', doraise=True)
print('L0: dt_main.py / role_direction.py 编译通过')

LIVE = ['dt_main.py', 'combat_core.py', 'roam_mod.py', 'roam_legacy.py',
        'unstick_mod.py', 'combat_logic.py', 'roam.py', 'role_direction.py',
        'logger_hub.py', 'ui_common.py']
LIVE = [f for f in LIVE if os.path.exists(f)]

print('\n=== ② 新①格式串真格式化 ===')
DT = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()
for i, t in enumerate(DT):
    if u'[面向] 因攻击方向不一致' in t:
        blk = '\n'.join(x.strip() for x in DT[i:i + 3])
        print('  原文: %s' % blk.replace('\n', ' ⏎ ')[:190])
        fmt = re.search(r'"(\[[^"]+)"', blk).group(1)
        import role_direction as R
        out = fmt % (R.RoleDirection().dir_word(700, 500), '脸', 700, 500, 200)
        print('  实打: %s' % out)
        assert u'左左' not in out and u'右右' not in out, '*** 仍有八字形 ***'
        print('  校验: 本条已无八字重形 ✓')
        break

print('\n=== ③ value_cn / word_of 在活文件的剩余落点(只报不动) ===')
for f in LIVE:
    L = io.open(f, encoding='utf-8', errors='replace').read().splitlines()
    for i, t in enumerate(L):
        if 'value_cn' in t or 'word_of(' in t:
            print('  %-16s %6d| %s' % (f, i + 1, t.strip()[:120]))

print('\n=== ④ ②那条(转身结果)复核: 用的必须还是单字 dir_word ===')
RD = io.open('role_direction.py', encoding='utf-8', errors='replace').read().splitlines()
for i, t in enumerate(RD):
    if u'[转身结果]' in t:
        print('  role_direction:%d| %s' % (i + 1, ' '.join(x.strip() for x in RD[i:i + 4])[:200]))
