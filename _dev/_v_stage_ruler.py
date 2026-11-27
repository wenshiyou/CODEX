# -*- coding: utf8 -*-
# [部分暂存] 只把名字认人刀(行区间[1255,1330]+[8600,8870])的hunk暂存进主线, 并行会话的走路hunk(23k/24k/25k)一概不进。
import subprocess, sys

GIT = r'C:\Program Files\Git\cmd\git.exe'
REPO = r'G:\DeskTools_src'
RANGES = [(1255, 1330), (8600, 8870)]

d = subprocess.run([GIT, '-C', REPO, 'diff', '-U3', '--', 'dt_main.py'], capture_output=True).stdout
# 按hunk切: 头部到第一个@@前为文件头, 之后每个@@段独立
lines = d.split(b'\n')
hdr, hunks, cur = [], [], None
started = False
for ln in lines:
    if ln.startswith(b'@@'):
        if not started:
            started = True
        elif cur is not None:
            hunks.append(cur)
        cur = [ln]
        continue
    if started:
        cur.append(ln)
    else:
        hdr.append(ln)
if cur:
    hunks.append(cur)

def newstart(hunk):
    import re
    m = re.match(rb'@@ -\d+(?:,\d+)? \+(\d+)', hunk[0])
    return int(m.group(1))

keep, drop = [], []
for h in hunks:
    s = newstart(h)
    if any(a <= s <= b for a, b in RANGES):
        keep.append(h)
    else:
        drop.append(s)
out = b'\n'.join(hdr + [l for h in keep for l in h]).rstrip(b'\n') + b'\n'
open(REPO + r'\_dev\_p_name_ruler.patch', 'wb').write(out)
print('keep=%d drop=%d dropped_newstarts=%s' % (len(keep), len(drop), drop))
r = subprocess.run([GIT, '-C', REPO, 'apply', '--cached', REPO + r'\_dev\_p_name_ruler.patch'], capture_output=True)
print('apply rc=%s %s' % (r.returncode, r.stderr.decode('utf8', 'replace')[:300]))
st = subprocess.run([GIT, '-C', REPO, 'diff', '--cached', '--stat'], capture_output=True)
print(st.stdout.decode('utf8', 'replace'))
# 校验暂存内容行区间: 再列cached的@@头
hc = subprocess.run([GIT, '-C', REPO, 'diff', '--cached', '-U3', '--', 'dt_main.py'], capture_output=True).stdout
import re
print('cached starts:', [int(m.group(1)) for m in re.finditer(rb'@@ -\d+(?:,\d+)? \+(\d+)', hc)])
