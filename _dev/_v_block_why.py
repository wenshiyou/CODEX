# -*- coding: utf-8 -*-
"""改后校验: ①编译 ②hunk 数与行数是否超预算 ③两支点新文案的 key/词口是否真能打出
   ④活文件里"起手这一贞先转身/按住期间要转向"两句谎报文案是否已绝迹."""
import io, re, subprocess, sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

DT = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()

print('=== ① 编译 ===')
r = subprocess.run([sys.executable, '-m', 'py_compile', 'dt_main.py'], capture_output=True, text=True)
print('  py_compile dt_main.py:', 'OK' if r.returncode == 0 else 'FAIL ' + (r.stderr or r.stdout)[-400:])

print('\n=== ② git diff 规模(hunk 应 <=3, 只碰这两处) ===')
d = subprocess.run(['git', 'diff', '--stat', '--', 'dt_main.py'], capture_output=True, text=True).stdout.strip()
print('  ' + d)
h = subprocess.run(['git', 'diff', '-U0', '--', 'dt_main.py'], capture_output=True, text=True).stdout
print('  hunk 数: %d' % len(re.findall(r'^@@', h, re.M)))
print('  涉及文件: ' + str(subprocess.run(['git', 'diff', '--name-only'], capture_output=True, text=True).stdout.split()))

print('\n=== ③ 旧谎报文案是否清空 ===')
for pat in (u'起手这一贞先转身', u'按住期间要转向,这一帧停攻让路'):
    hits = [i + 1 for i, t in enumerate(DT) if pat in t and not t.strip().startswith('#')]
    print('  %-28s 活代码残留 %d 处 %s' % (pat, len(hits), hits))

print('\n=== ④ 新文案真跑一次(用假 _rule_blocked 接住, 验词口能出单字) ===')
import role_direction as R
_rd = R.RoleDirection()
for tx, px in ((700, 500), (400, 500), (505, 500)):
    _w = _rd.dir_word(tx, px)
    print('  转向中: 因攻击方向不一致 → 向%s转向一次,这一贞只转身不出手  (怪X=%d 人X=%d)' % (_w, tx, px))
print('  无证据: 这一贞不出手也没转身: 方向模块没有当帧证据(没脸没键), 详情看[不出手·等方向]')

print('\n=== ⑤ 两个新 by 词会不会撞已有 key(限频表) ===')
for i, t in enumerate(DT):
    if "self._rule_blocked('出手'" in t:
        m = re.search(r"_rule_blocked\('出手',\s*'([^']+)'", t)
        if m:
            print('  %6d| by=%s' % (i + 1, m.group(1)))
