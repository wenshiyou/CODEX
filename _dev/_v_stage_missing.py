# -*- coding: utf8 -*-
# 部分提交: 只摘取 _now_missing 判据hunk(35700-36400区间), 别人的22/1417行hunk留在工作区不动
import subprocess, sys, io, re

GIT = r'C:\Program Files\Git\cmd\git.exe'
CWD = r'G:\DeskTools_src'

def run(args):
    p = subprocess.run([GIT, '-C', CWD] + args, capture_output=True, shell=False)
    return p.returncode, p.stdout.decode('utf-8', 'replace'), p.stderr.decode('utf-8', 'replace')

rc, full, _ = run(['diff', '-U3', '--', 'dt_main.py'])
assert rc == 0
# 按文件头切,再按hunk切
m = re.match(r'(diff --git a/dt_main\.py b/dt_main\.py\n(?:index .*|--- .*|\+\+\+ .*)\n)', full)
assert m, 'patch header missing'
head = m.group(1)
body = full[m.end():]
hunks = re.split(r'(?=^@@ )', body, flags=re.M)
mine, other = [], []
for h in hunks:
    if not h.strip():
        continue
    if not h.startswith('@@ '):
        continue  # 杂项尾块(如\ No newline)不单独成hunk
    mm = re.match(r'^@@ -(\d+)', h)
    ln = int(mm.group(1))
    (mine if 35700 <= ln <= 36400 else other).append(h)
assert len(mine) == 1 and len(other) >= 0, 'hunk分桶异常 mine=%d other=%d' % (len(mine), len(other))
assert "_now_missing = (str(getattr(self, '_role_pos_src'" in mine[0], '我的hunk内容不符'
print('我的hunk: 起点%d 行数%d; 保留给别人: %d个(起点%s)' % (
    int(re.match(r'^@@ -(\d+)', mine[0]).group(1)), mine[0].count('\n'), len(other),
    [int(re.match(r'^@@ -(\d+)', o).group(1)) for o in other]))

patch = head + mine[0]
io.open(r'G:\DeskTools_src\_dev\_mine_missing.patch', 'w', encoding='utf-8', newline='').write(patch)
rc, out, err = run(['apply', '--cached', r'G:\DeskTools_src\_dev\_mine_missing.patch'])
print('apply --cached rc=%d %s' % (rc, err.strip()))
if rc:
    sys.exit(1)
rc, out, _ = run(['status', '--porcelain', '--', 'dt_main.py'])
print('暂存后状态行:', out.strip())
rc, out, err = run(['diff', '--cached', '--stat'])
print('入库存档:'); print(out)
