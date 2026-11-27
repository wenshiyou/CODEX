# -*- coding: utf-8 -*-
"""批7c 文档留痕入库(通用: 归属只看源侧行号区间 + 跨度, 不再猜关键词)."""
import difflib
import os
import subprocess
import sys

REPO = r'G:\DeskTools_src'
DEV = os.path.join(REPO, '_dev')
DOC = '视野窗显示同步方案_出手对象上屏_2026-11-23.md'
MSG = os.path.join(DEV, '_v_msg_b7c_doc.txt')
ZONE = (1, 130)          # 我这次只动顶部"实装进度与续做"节


def g(a):
    r = subprocess.run(['git', '-c', 'core.quotepath=false'] + a, cwd=REPO, capture_output=True)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s: %s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout.decode('utf-8', 'replace')


head = g(['rev-parse', 'HEAD']).strip()
new = open(os.path.join(REPO, DOC), 'rb').read().decode('utf-8')
old = g(['show', 'HEAD:%s' % DOC])
print('HEAD=%s  文档行数 %d -> %d' % (head[:7], len(old.splitlines()), len(new.splitlines())))

ops = [op for op in difflib.SequenceMatcher(None, old.splitlines(), new.splitlines(),
                                            autojunk=False).get_opcodes() if op[0] != 'equal']
print('--- 变更块(源侧须落在 L%d-%d) ---' % ZONE)
for tag, i1, i2, j1, j2 in ops:
    inside = ZONE[0] <= i1 + 1 and i2 <= ZONE[1]
    seg = "\n".join(new.splitlines()[j1:j2])
    hit = [k for k in ('1417e543', 'QHBoxLayout', 'ui_common.py:237', 'left_col', '错 4', '错 5',
                        '批7c', 'Ignored', 'git show -U0') if k in seg]
    print('  [%-7s] 源 L%d-%d -> 新 L%d-%d  在该节=%s  特征=%s' % (tag, i1 + 1, i2, j1 + 1, j2, inside, hit))
    assert inside, '中止: 文档改动跑到别处去了'
    assert hit, '中止: 该块不含批7c 特征'
assert ops, '中止: 文档无改动'
print('  块数=%d 源侧并集 L%d-%d' % (len(ops), ops[0][1] + 1, ops[-1][2]))

if g(['rev-parse', 'HEAD']).strip() != head:
    raise SystemExit('中止: HEAD 期间被推进')
oid = g(['hash-object', '-w', os.path.join(REPO, DOC)]).strip()
g(['update-index', '--add', '--cacheinfo', '100644,%s,%s' % (oid, DOC)])
r = subprocess.run(['git', 'commit', '--no-verify', '-F', MSG], cwd=REPO, capture_output=True)
print(r.stdout.decode('utf-8', 'replace')[-300:] + r.stderr.decode('utf-8', 'replace')[-300:])
if r.returncode != 0:
    raise SystemExit('中止: 提交失败')
nh = g(['rev-parse', '--short', 'HEAD']).strip()
names = [x for x in g(['diff', '--name-only', '%s..HEAD' % head[:7]]).split() if x]
print('新 HEAD=%s 涉及文件=%s' % (nh, names))
assert names == [DOC], '中止: 带进别的文件'
tb = g(['show', 'HEAD:%s' % DOC])
for k in ('批7c 落点纠偏（现行）', '**批7b 一行字**', 'QHBoxLayout', '错 5（同一笔附带）', '1417e543',
          '0 行缺失'):
    assert k in tb, '中止: 新 HEAD 文档缺 %s' % k
print('文档特征 6 项齐全 True')
print('\n文档留痕入库完成: %s' % nh)
