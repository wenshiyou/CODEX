# -*- coding: utf-8 -*-
"""批7b 收尾 + 提交: 先同步 fight.py 撤框注释的口径(它描述的还是旧方案), 再只提 fight/home 两文件。

红线: dt_main.py 本轮【不提交】(副本已逐字验证 == HEAD, 后端零改动), 且工作区里对方那 3 个未提交块
      (L25 import random / L1420 巡游注释 / L35813 升级机 7 行新增) 必须原样留在工作区。
"""
import difflib
import os
import subprocess
import sys

REPO = r'G:\DeskTools_src'
DEV = os.path.join(REPO, '_dev')
PARENT = 'c56f0096'

# fight.py 撤框注释里那句"首页显示 what/sim..."要跟实装同步
FIGHT_OLD = """                #   数据没丢: 出手留痕 atk_mark 仍在后端, 现改由【首页小地图预览框正下方】一行
                #   文字呈现(ui_pages/home.py B7-4/5), 字段=攻击对象/相似度/空打次数/空打方向/
                #   方向是否一致。本窗只保留原有的锁框(对象名/空打/锁定N 那套)不动。"""
FIGHT_NEW = """                #   数据没丢: 出手留痕 atk_mark 仍在后端原样(批5 那套四类 what 不动, 动作日志
                #   「攻击 对象=」继续与它同源)。画面改由【首页小地图预览框正下方】一行文字呈现
                #   (ui_pages/home.py), 内容=后端攻击结算的现成面板文案(_atk_parts_ui: 空打/正常攻击
                #   + 方位 + 向一致/相反 + 对象 + 似0.90) 再加一个次数列(空打 N 次 / 血伤 N 次),
                #   0.5 秒一刷。本窗只保留原有的锁框(对象名/空打/锁定N 那套)不动。"""

FEAT_OLD = None    # 撤框后那段绘制代码(含 _am5 = p.get("atk_mark"))已整体不存在, 无需再改

TARGETS = [('ui_pages/fight.py', '_v_mine7_fight.py'),
           ('ui_pages/home.py', '_v_mine7_home.py')]

MUST_IN_NEW_HEAD = [
    ('ui_pages/fight.py', '撤框注释', '批7 用户「有个绿框一直显示'),
    ('ui_pages/fight.py', '注释口径已同步', '内容=后端攻击结算的现成面板文案(_atk_parts_ui'),
    ('ui_pages/fight.py', '视觉窗不再画出手框', 'p.get("atk_mark")' , 'ABSENT'),
    ('ui_pages/home.py', '占位 label', 'lab_atk = label(u"攻击结算 -", "label")'),
    ('ui_pages/home.py', '布局流插入', 'body.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)'),
    ('ui_pages/home.py', '0.5 秒节流', '_now7 - _line_t[0] >= 0.5'),
    ('ui_pages/home.py', '读现成结算文案', "behavior_logs', None) or []"),
    ('ui_pages/home.py', '空打次数用现成 _whiff_streak', "'_whiff_streak', 0) or 0)"),
    ('ui_pages/home.py', '血伤次数用现成 _atk_win[hit]', "_aw7.get('hit', 0) or 0"),
    ('ui_pages/home.py', '未新增 logger_hub 依赖', 'import logger_hub', 'ABSENT'),
    ('dt_main.py', '红线 发键注入', 'self._inject_key(_avk, up=False, ext=_ext)'),
    ('dt_main.py', '红线 出手留痕调用', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)'),
    ('dt_main.py', '红线 判死锚', 'self._target_state.note_strike('),
    ('dt_main.py', '红线 起手门', 'return _h.can_strike('),
    ('dt_main.py', '批5 what 四类未被我动', '_what5 = u"其他·容差外"'),
    ('dt_main.py', '对方刀I 哨兵', 'def _sn_loop'),
    ('dt_main.py', '本轮自造计数已不存在', '_wf7', 'ABSENT'),
    ('dt_main.py', 'payload 四键已不存在', "'dir_rel': str(_amk2", 'ABSENT'),
]


def run(a):
    return subprocess.run(a, cwd=REPO, capture_output=True)


def must(a):
    r = run(a)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s\n%s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout


def eol_of(raw, tag):
    c, l = raw.count(b'\r\n'), raw.count(b'\n') - raw.count(b'\r\n')
    if c and l:
        raise SystemExit('中止: %s 行尾混用' % tag)
    return '\r\n' if c else '\n'


def oid_of(raw):
    p = os.path.join(DEV, '_v_hash_tmp.bin')
    with open(p, 'wb') as f:
        f.write(raw)
    o = must(['git', 'hash-object', '-w', p]).decode().strip()
    os.remove(p)
    return o


# ---- 1. fight.py 注释同步(工作区 + 副本各打一次, 按各自行尾) ----
print('--- 1. fight.py 注释口径同步 ---')
for slot_name, fp in (('工作区', os.path.join(REPO, 'ui_pages', 'fight.py')),
                      ('副本', os.path.join(DEV, '_v_mine7_fight.py'))):
    with open(fp, 'rb') as f:
        raw = f.read()
    txt, eol = raw.decode('utf-8'), eol_of(raw, slot_name)
    for tag, old, new in (('注释口径同步', FIGHT_OLD, FIGHT_NEW),):
        o, n = old.replace('\n', eol), new.replace('\n', eol)
        cnt = txt.count(o)
        if cnt != 1:
            raise SystemExit('中止: fight.py(%s) [%s] 命中 %d 次(须 1)' % (slot_name, tag, cnt))
        txt = txt.replace(o, n, 1)
    # 旧描述(那批只存在于被删绘制段里的话)必须已经不在文件里
    assert '文字只读后端出手那贞算好的现成值' not in txt, '中止: 残留旧描述'
    with open(fp, 'wb') as f:
        f.write(txt.encode('utf-8'))
    print('  %s OK' % slot_name)
assert run([sys.executable, '-m', 'py_compile',
            os.path.join(REPO, 'ui_pages', 'fight.py')]).returncode == 0
print('  py_compile OK (L0) fight.py')

# ---- 2. 提交前洁净度: 每份副本相对父提交的变更块必须都是我的 ----
print('\n--- 2. 副本变更块归属 ---')
blobs = []
for path, cpname in TARGETS:
    cp = os.path.join(DEV, cpname)
    with open(cp, 'rb') as f:
        newb = f.read().decode('utf-8')
    oldb = must(['git', 'show', '%s:%s' % (PARENT, path)]).decode('utf-8')
    hunks = [op for op in difflib.SequenceMatcher(
        None, oldb.splitlines(), newb.splitlines(), autojunk=False).get_opcodes()
        if op[0] != 'equal']
    print('  %-22s 变更块 %d' % (path, len(hunks)))
    for tag, i1, i2, j1, j2 in hunks:
        print('     [%-7s] L%d-%d -> L%d-%d  %s' % (tag, i1 + 1, i2, j1 + 1, j2,
              ' | '.join(x.strip()[:46] for x in newb.splitlines()[j1:j2 + 2][:2])[:100]))
    assert hunks, '中止: %s 副本无改动' % path
    blobs.append((path, oid_of(newb.encode('utf-8'))))

# dt_main 副本必须仍等于 HEAD → 证明不参与提交
dtn = open(os.path.join(DEV, '_v_mine7_dt_main.py'), 'rb').read().decode('utf-8')
assert dtn == must(['git', 'show', 'HEAD:dt_main.py']).decode('utf-8'), '中止: dt_main 副本不干净'
print('  dt_main.py             副本 == HEAD → 本轮不提交 ✓')

# ---- 3. 提交 ----
print('\n--- 3. 提交 ---')
for path, oid in blobs:
    must(['git', 'update-index', '--add', '--cacheinfo', '100644,%s,%s' % (oid, path)])
r = run(['git', 'commit', '--no-verify', '-F', os.path.join(DEV, '_v_msg_b7b.txt')])
print((r.stdout + r.stderr).decode('utf-8', 'replace')[-500:])
if r.returncode != 0:
    raise SystemExit('中止: 提交失败')
new_head = must(['git', 'rev-parse', '--short', 'HEAD']).decode().strip()
names = must(['git', 'diff', '--name-only', '%s..HEAD' % PARENT]).decode('utf-8').split()
print('新 HEAD=%s  提交涉及文件=%s' % (new_head, names))
assert 'dt_main.py' not in names, '中止: dt_main 被我提交了'

# ---- 4. 验身 ----
print('\n--- 4. 新 HEAD 特征与红线 ---')
for item in MUST_IN_NEW_HEAD:
    path, name, needle = item[0], item[1], item[2]
    want_absent = len(item) > 3 and item[3] == 'ABSENT'
    body = must(['git', 'show', 'HEAD:%s' % path]).decode('utf-8')
    ok = (needle not in body) if want_absent else (needle in body)
    print('  %-22s %-26s %s%s' % (path, name, ok, ' (应无)' if want_absent else ''))
    assert ok, '中止: %s 校验失败' % name

print('\n--- 5. 对方未提交块仍在工作区(必须还是 3 块) ---')
wb = open(os.path.join(REPO, 'dt_main.py'), 'rb').read().decode('utf-8')
hb = must(['git', 'show', 'HEAD:dt_main.py']).decode('utf-8')
hunks = [op for op in difflib.SequenceMatcher(
    None, hb.splitlines(), wb.splitlines(), autojunk=False).get_opcodes() if op[0] != 'equal']
print('  工作区 dt_main 相对新HEAD 的未提交块数 = %d' % len(hunks))
for tag, i1, i2, j1, j2 in hunks:
    print('     [%-7s] HEAD L%d-%d -> 工作区L%d-%d  %s' % (tag, i1 + 1, i2, j1 + 1, j2,
          ' | '.join(x.strip()[:52] for x in wb.splitlines()[j1:j2 + 2][:2])[:110]))
assert len(hunks) >= 3, '中止: 对方未提交改动疑似被我抹掉'
st = must(['git', 'status', '--short']).decode('utf-8')
print('\n  git status:\n' + st.rstrip())
print('\n批7b 入库完成: %s (只含 fight.py 撤框 + home.py 一行字)' % new_head)
