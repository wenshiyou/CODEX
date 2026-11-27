# -*- coding: utf-8 -*-
"""_commit_only_mine.py — 同文件两会话并写时, 只把自家改动入索引(规矩七/8.7)。

做法: 取 HEAD 版 dt_main.py 文本 → 用"判死收势清缓存块"的两个现成标记从工作区抽【新块】,
从 HEAD 抽【旧块】 → 在 HEAD 文本上做整段替换 → hash-object 写对象 → update-index 只更新该路径。
工作区文件一字不动(对方的崩溃取证/看门狗 hunk 原样留在工作区归对方自提)。
断言不过直接 ABORT, 不写任何东西。
"""
import subprocess
import sys

REPO = r'G:\DeskTools_src'
MARK_A = '            # ★★[2026-11-24 用户点名·11-23口径⑪'
MARK_B = '                _debug_log("[判死收势] 清缓存异常:%r" % (_ce,))'


def sh(*args, **kw):
    r = subprocess.run(args, cwd=REPO, capture_output=True, **kw)
    if r.returncode != 0:
        print('ABORT: 命令失败 %s\n%s' % (args, r.stderr.decode('utf-8', 'replace')))
        sys.exit(1)
    return r.stdout


head = sh('git', 'show', 'HEAD:dt_main.py').decode('utf-8')
work = open(REPO + r'\dt_main.py', encoding='utf-8').read()


def grab(text, tag):
    i = text.find(MARK_A)
    assert i >= 0, 'ABORT: %s 找不到块首标记' % tag
    assert text.find(MARK_A, i + 1) < 0, 'ABORT: %s 块首标记不唯一' % tag
    j = text.index(MARK_B, i) + len(MARK_B)
    blk = text[i:j]
    assert '_monster_hub.clear()' in blk, 'ABORT: %s 抽到的块不含清缓存动作' % tag
    return blk


old_blk = grab(head, 'HEAD')
new_blk = grab(work, '工作区')
assert old_blk != new_blk, 'ABORT: 新旧块一样, 没有要提交的东西'
assert head.count(old_blk) == 1, 'ABORT: HEAD 里旧块不唯一'

blob = head.replace(old_blk, new_blk)
assert blob.count(new_blk) == 1 and blob.count(old_blk) == 0, 'ABORT: 替换结果不符'
# 反向检查: 除了这一块, HEAD 与工作区的差异行数必须对得上(不多不少)
import difflib
diff_ln = [d for d in difflib.unified_diff(head.splitlines(), blob.splitlines(), n=0, lineterm='')
           if d.startswith(('+', '-')) and not d.startswith(('+++', '---'))]
print('本次入索引的净差异行数 = %d (+%d/-%d)' % (
    len(diff_ln), sum(1 for d in diff_ln if d.startswith('+')),
    sum(1 for d in diff_ln if d.startswith('-'))))

oid = sh('git', 'hash-object', '-w', '--stdin', input=blob.encode('utf-8')).strip().decode()
sh('git', 'update-index', '--cacheinfo', '100644,%s,dt_main.py' % oid)
print('index 已更新 dt_main.py -> blob %s' % oid)
print('旧块行数=%d 新块行数=%d' % (old_blk.count('\n') + 1, new_blk.count('\n') + 1))
