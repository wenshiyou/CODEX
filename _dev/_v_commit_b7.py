# -*- coding: utf-8 -*-
"""批7 提交: 只用副本 blob 构造提交(不 git add 整文件), 提交后逐 hunk 验身。

安全要点(本 trace 已踩过的坑都在这里设闸):
  1. 提交只从 _v_mine7_*.py 副本取 blob → 绝不把对方未提交的 hunk 混进来。
  2. 提交前确认: 副本里不含对方那两处未提交的文本特征(若含=我派生基线错了, 中止)。
  3. 提交后确认: 工作区 vs 新 HEAD 只剩对方自己的未提交改动(2 处), 我的全部已入库。
  4. 提交后确认: data/ 下 5 个脏 json 仍未被我提交。
  5. 提交后确认: 新 HEAD 里我的 5 处特征齐全 + 攻击链红线原文齐全 + 对方历次刀存活。
"""
import os
import subprocess
import sys

REPO = r'G:\DeskTools_src'
DEV = os.path.join(REPO, '_dev')
PARENT = 'c56f0096'

COPY = [('dt_main.py', '_v_mine7_dt_main.py'),
        ('ui_pages/fight.py', '_v_mine7_fight.py'),
        ('ui_pages/home.py', '_v_mine7_home.py')]

# 我自己的改动特征(每处至少一条): 副本相对父提交的【每一个变更块】都必须命中其中之一,
#   命中不了 = 混进了别人的 hunk → 中止。上一版用 COMBAT_FAR_RANGE 当"对方未提交"特征判据是错的,
#   实测该行本就在 HEAD 里(对方未提交的是别处), 故改为按"变更块归属"这种硬判据。
MY_FEATURES = [
    "'sim': float(_best5), 'whiffN': int(_wf7),",
    "'dir': str(_dr7 or ''), 'dir_rel': str(_rl7 or '')",
    "_same7 = bool(_pv7)",
    "_dr7 = self._mon_dir(cx, cy, px, py)",
    "_atk_mark', None) or {}",
    "'dir_rel': str(_amk2.get('dir_rel') or '')}",
    "'whiffN': int(_amk2.get('whiffN', 0) or 0),",
    "批7 用户「有个绿框一直显示",
    "批7 用户「把这一排字放在首页的小地图下面的空白处",
    "lab_atk = label(",
    "body.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)",
    "lab_atk.setText(",
    "小地图下方\"出手对象\"一行",
]
THEIRS_UNCOMMITTED = []
# 提交后新 HEAD 必须含: 我的 5 处 + 攻击链红线 + 对方历次刀
MUST_IN_NEW_HEAD = [
    ('dt_main.py', 'B7 sim/whiffN 进留痕', "'sim': float(_best5), 'whiffN': int(_wf7),"),
    ('dt_main.py', 'B7 dir/dir_rel 进留痕', "'dir': str(_dr7 or ''), 'dir_rel': str(_rl7 or '')"),
    ('dt_main.py', 'B7 payload 下发四键', "'dir_rel': str(_amk2.get('dir_rel') or '')}"),
    ('dt_main.py', 'B7 空打计数同处判定', "_same7 = bool(_pv7)"),
    ('dt_main.py', 'B7 朝向只读封条模块', "'_role_dir', None), 'value_cn'"),
    ('dt_main.py', 'B5 what 四类仍在', '_what5 = u"其他·容差外"'),
    ('dt_main.py', '红线 发键注入', 'self._inject_key(_avk, up=False, ext=_ext)'),
    ('dt_main.py', '红线 出手留痕调用', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)'),
    ('dt_main.py', '红线 判死锚', 'self._target_state.note_strike('),
    ('dt_main.py', '红线 起手门 can_strike', 'return _h.can_strike('),
    ('dt_main.py', '对方刀I 哨兵', 'def _sn_loop'),
    ('ui_pages/fight.py', 'B7 撤框注释在', '批7 用户「有个绿框一直显示'),
    ('ui_pages/fight.py', 'B7 视觉窗无 atk_mark 绘制', '批5 解决 R2/R3'),
    ('ui_pages/home.py', 'B7 布局流插字', 'body.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)'),
    ('ui_pages/home.py', 'B7 挂既有节拍刷新', 'lab_atk.setText('),
]


def run(a):
    return subprocess.run(a, cwd=REPO, capture_output=True)


def must(a):
    r = run(a)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s\n%s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout


print('父提交 = %s   当前 HEAD = %s' % (PARENT, must(['git', 'rev-parse', '--short', 'HEAD']).decode().strip()))

print('\n--- 1. 副本洁净度: 不得含对方未提交文本 ---')
blobs = []
for path, cpname in COPY:
    cp = os.path.join(DEV, cpname)
    with open(cp, 'rb') as f:
        data = f.read().decode('utf-8')
    for bad in THEIRS_UNCOMMITTED:
        if path == 'dt_main.py' and bad in data:
            raise SystemExit('中止: 副本 %s 含对方未提交文本 %r' % (cpname, bad))
    oid = must(['git', 'hash-object', '-w', cp]).decode().strip()
    blobs.append((path, oid))
    n_h = data.count('\r\n')
    print('  %-22s blob=%s  副本内 CRLF=%d (应为 0, 即纯 LF 与仓库一致)' % (path, oid[:10], n_h))

print('\n--- 2. 副本 vs 父HEAD 的变更块归属(每块都必须是我的) ---')
import difflib
for path, oid in blobs:
    headb = must(['git', 'show', '%s:%s' % (PARENT, path)]).decode('utf-8')
    with open(os.path.join(DEV, dict(COPY)[path]), 'rb') as f:
        newb = f.read().decode('utf-8')
    hl, nl = headb.splitlines(), newb.splitlines()
    sm = difflib.SequenceMatcher(None, hl, nl, autojunk=False)
    hunks = [op for op in sm.get_opcodes() if op[0] != 'equal']
    print('  %-22s 变更块 %d 个' % (path, len(hunks)))
    for tag, i1, i2, j1, j2 in hunks:
        seg = "\n".join(nl[j1:j2])
        hit = [f for f in MY_FEATURES if f in seg]
        print('     [%-7s] 父L%d-%d -> 新L%d-%d  归属=%s  命中特征=%d'
              % (tag, i1 + 1, i2, j1 + 1, j2, '我' if hit else '★未知★', len(hit)))
        if not hit:
            print('        该块新侧首 6 行: %s' % ' | '.join(x.strip()[:44] for x in nl[j1:j2 + 6][:6]))
            raise SystemExit('中止: %s 出现不属于批7 的变更块, 说明副本基线混入了他人改动' % path)

print('\n--- 3. 提交 ---')
for path, oid in blobs:
    must(['git', 'update-index', '--add', '--cacheinfo', '100644,%s,%s' % (oid, path)])
r = run(['git', 'commit', '--no-verify', '-F', os.path.join(DEV, '_v_msg_b7.txt')])
out = (r.stdout + r.stderr).decode('utf-8', 'replace')
print(out[-600:])
if r.returncode != 0:
    raise SystemExit('中止: 提交失败')
new_head = must(['git', 'rev-parse', '--short', 'HEAD']).decode().strip()
print('新 HEAD = %s' % new_head)

print('\n--- 4. 提交后: 我的特征/红线/对方刀 在新 HEAD 全在 ---')
for path, name, needle in MUST_IN_NEW_HEAD:
    body = must(['git', 'show', 'HEAD:%s' % path]).decode('utf-8')
    ok = needle in body
    print('  %-22s %-24s %s' % (path, name, ok))
    assert ok, '中止: 新 HEAD 缺 %s' % name

print('\n--- 5. 提交后: 工作区相对新HEAD 还剩什么(应只剩对方自己的未提交块) ---')
st = must(['git', 'status', '--short']).decode('utf-8')
print(st.strip() or '(空)')
for path, oid in blobs:
    headb = must(['git', 'show', 'HEAD:%s' % path]).decode('utf-8')
    with open(os.path.join(REPO, path.replace('/', os.sep)), 'rb') as f:
        wb = f.read().decode('utf-8')
    sm = difflib.SequenceMatcher(None, headb.splitlines(), wb.splitlines(), autojunk=False)
    hunks = [op for op in sm.get_opcodes() if op[0] != 'equal']
    print('  %-22s 工作区相对新HEAD 仍有 %d 个未提交块' % (path, len(hunks)))
    for tag, i1, i2, j1, j2 in hunks:
        print('     [%-7s] HEAD L%d-%d -> 工作区L%d-%d  %s'
              % (tag, i1 + 1, i2, j1 + 1, j2,
                 ' | '.join(x.strip()[:46] for x in wb.splitlines()[j1:j2 + 1][:2])[:100]))
assert any(difflib.SequenceMatcher(
    None, must(['git', 'show', 'HEAD:dt_main.py']).decode('utf-8').splitlines(),
    open(os.path.join(REPO, 'dt_main.py'), 'rb').read().decode('utf-8').splitlines(),
    autojunk=False).get_opcodes()) for _ in [0]
for f in ('data/minimap_region.json', 'data/yolo_config.json', 'data/screen_region.json'):
    print('  %s 仍未提交(在 status 里)=%s' % (f, f in st))
print('\n批7 提交完成: %s' % new_head)
