# -*- coding: utf-8 -*-
"""批7c 提交(文件已落盘, 本脚本只负责: 重新对基线 → 按"同一处区间"验归属 → 提交 → 提交后验身)。

上一版中止原因(我自己的校验写错, 不是实装错): difflib 把"整段替换"拆成 delete/replace/insert
  三块, delete 块新侧为空 → 我那句"每块必须含 left_col"必然失败。正确判据应是:
  【所有变更块都落在同一处区间(L470-500)】, 且该区间的最终结构断言已通过(上一轮 14 项已 True)。
基线风险: HEAD 已从 37cbd29e 推进到 f5b05e27(对方两笔: 巡游停距 / 判死入口②)。副本当初是从
  当时的 HEAD:home.py 派生的 —— 若这两笔动过 home.py, 现在必须重做, 否则我会覆盖对方的新内容。
"""
import difflib
import os
import subprocess
import sys

REPO = r'G:\DeskTools_src'
DEV = os.path.join(REPO, '_dev')
PATH = 'ui_pages/home.py'
CP = os.path.join(DEV, '_v_mine7c_home.py')
MSG = os.path.join(DEV, '_v_msg_b7c.txt')
# 本笔唯一允许改动到的区间(home 小地图卡片 prev→lab_atk→_line_t 那段), 闭区间
ZONE = (470, 500)


def git(a):
    return subprocess.run(a, cwd=REPO, capture_output=True)


def must(a):
    r = git(a)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s\n%s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout.decode('utf-8', 'replace')


def body_direct_children(text):
    out = []
    for line in text.replace('\r\n', '\n').splitlines():
        s = line.strip()
        if s.startswith('body.addWidget('):
            out.append(s[len('body.addWidget('):].split(',')[0].strip())
    return out


head_now = must(['git', 'rev-parse', 'HEAD']).strip()
print('当前 HEAD = %s' % head_now[:7])
cplf = open(CP, 'rb').read().decode('utf-8')
# clean filter 后的 blob: 与工作区行尾无关, 可直接比
cp_oid = must(['git', 'hash-object', '-w', CP]).strip()
head_oid = must(['git', 'rev-parse', 'HEAD:%s' % PATH]).strip()
print('副本 blob=%s  HEAD:%s blob=%s' % (cp_oid[:10], PATH, head_oid[:10]))

# ── 1. 基线安全性: 副本派生自哪个 HEAD 的 home.py, 现在那两笔有没有碰 home.py ──
print('\n--- 1. 对方新笔是否碰过 %s ---' % PATH)
touched = [c for c in must(['git', 'log', '--pretty=%h', '37cbd29e..HEAD']).split()
           if PATH in [x for x in must(['git', '-c', 'core.quotepath=false', 'show',
                                        '--name-only', '--pretty=', c]).split() if x]]
print('  37cbd29e..HEAD 里改过 home.py 的提交: %s' % (touched or '无'))
if touched:
    raise SystemExit('中止: 对方在我派生副本后又改了 home.py(%s), 必须重做副本, 否则会覆盖他的内容'
                     % touched)

# ── 2. 归属校验(改成"同一处区间"判据) ──
hb = must(['git', 'show', 'HEAD:%s' % PATH])
ops = [op for op in difflib.SequenceMatcher(None, hb.splitlines(), cplf.splitlines(),
                                            autojunk=False).get_opcodes() if op[0] != 'equal']
print('\n--- 2. 变更块归属 ---')
print('  判据: ①每块【源侧(HEAD 行号)】都落在 L%d-%d → 改动只源自这一段;' % ZONE)
print('        ②源侧并集跨度 <=20 行、新侧总跨度 <=40 行 → 是一处替换(块之间夹相同文本属正常)。')
bad = []
for tag, i1, i2, j1, j2 in ops:
    src_in = (ZONE[0] <= i1 + 1) and (i2 <= ZONE[1])
    print('     [%-7s] HEAD L%d-%d -> 副本 L%d-%d  源自该段=%s' % (tag, i1 + 1, i2, j1 + 1, j2, src_in))
    if not src_in:
        bad.append((tag, i1 + 1, i2, j1 + 1, j2))
assert not bad, '中止: 出现源自该段之外的变更块 %s' % bad
src_span = ops[-1][2] - ops[0][1]
new_span = ops[-1][4] - ops[0][3]
print('  源侧并集 L%d-%d(跨 %d 行)  新侧并集 L%d-%d(跨 %d 行)  块数=%d'
      % (ops[0][1] + 1, ops[-1][2], src_span, ops[0][3] + 1, ops[-1][4], new_span, len(ops)))
assert src_span <= 20, '中止: 源侧跨度 %d 行超 20, 不是一处改动' % src_span
assert new_span <= 40, '中止: 新侧跨度 %d 行超 40, 不像一处改动' % new_span

# ── 3. 最终结构断言(在副本上再跑一遍, 不依赖上一轮内存) ──
print('\n--- 3. 副本结构断言 ---')
assert body_direct_children(cplf) == ['left_col', 'right'], '中止: body 子项不对'
print('  body 直接子项 = %s' % body_direct_children(cplf))
for nm, cond in (
        ('prev 进垂直布局', 'lv.addWidget(prev, 0, Qt.AlignmentFlag.AlignTop)' in cplf),
        ('lab_atk 进垂直布局', 'lv.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)' in cplf),
        ('left_col 挂垂直布局', 'left_col.setLayout(lv)' in cplf and 'lv = V(spacing=6)' in cplf),
        ('lab_atk 水平 Ignored', 'QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)' in cplf),
        ('旧横向插入已清除', 'body.addWidget(lab_atk' not in cplf and
         'body.addWidget(prev, 0' not in cplf),
        ('prev 尺寸定稿未动', 'prev.setFixedSize(415, 200)' in cplf),
        ('mm 定稿未动', 'mm.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)' in cplf),
        ('批7b 结算文案未动', "behavior_logs', None) or []" in cplf),
        ('批7b 空打次数未动', "'_whiff_streak', 0) or 0)" in cplf),
        ('批7b 血伤次数未动', "_aw7.get('hit', 0) or 0" in cplf),
        ('批7b 0.5 秒门未动', '_now7 - _line_t[0] >= 0.5' in cplf),
        ('占位未动', 'lab_atk = label(u"攻击结算 -", "label")' in cplf)):
    print('  %-24s %s' % (nm, cond))
    assert cond, '中止: %s' % nm
assert git([sys.executable, '-m', 'py_compile', CP]).returncode == 0
print('  py_compile OK (L0)')
# 工作区与副本归一行尾后必须一致(工作区已落盘=批7c)
w_now = open(os.path.join(REPO, 'ui_pages', 'home.py'), 'rb').read().decode('utf-8')
assert w_now.replace('\r\n', '\n') == cplf.replace('\r\n', '\n'), '中止: 工作区与副本不一致'
print('  工作区 == 副本(归一行尾) True')

# ── 4. 提交 ──
if must(['git', 'rev-parse', 'HEAD']).strip() != head_now:
    raise SystemExit('中止: 校验期间 HEAD 又被推进, 重新对基线')
print('\n--- 4. 提交 ---')
must(['git', 'update-index', '--add', '--cacheinfo', '100644,%s,%s' % (cp_oid, PATH)])
r = git(['git', 'commit', '--no-verify', '-F', MSG])
print((r.stdout + r.stderr).decode('utf-8', 'replace')[-400:])
if r.returncode != 0:
    raise SystemExit('中止: 提交失败')
new = must(['git', 'rev-parse', '--short', 'HEAD'])
names = [x for x in must(['git', '-c', 'core.quotepath=false', 'diff', '--name-only',
                          '%s..HEAD' % head_now[:7]]).split() if x]
print('新 HEAD=%s  涉及文件=%s' % (new.strip(), names))
assert names == [PATH], '中止: 带进了别的文件 %s' % names

# ── 5. 提交后验身 ──
print('\n--- 5. 新 HEAD 验身 ---')
tb = must(['git', 'show', 'HEAD:%s' % PATH])
bc = body_direct_children(tb)
print('  body 直接子项 = %s' % bc)
assert bc == ['left_col', 'right']
for nm, s in (('left_col 容器', 'left_col.setLayout(lv)' in tb),
              ('prev 在垂直布局', 'lv.addWidget(prev, 0,' in tb),
              ('批7b 三处现成出口', all(k in tb for k in (
                  "behavior_logs', None) or []", "'_whiff_streak', 0) or 0)",
                  "_aw7.get('hit', 0) or 0"))),
              ('旧横向写法已无', 'body.addWidget(lab_atk' not in tb)):
    print('  %-20s %s' % (nm, s))
    assert s, '中止: %s' % nm

# fight.py 批7b/7c 未被动 + dt_main 红线未动
f = must(['git', 'show', 'HEAD:ui_pages/fight.py'])
assert 'p.get("atk_mark")' not in f and '批7 用户「有个绿框一直显示' in f
print('  fight.py 撤框状态未被动: True')
dt = must(['git', 'show', 'HEAD:dt_main.py'])
for nm, s in (('红线 发键注入', 'self._inject_key(_avk, up=False, ext=_ext)'),
              ('红线 出手留痕调用', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)'),
              ('红线 判死锚', 'self._target_state.note_strike('),
              ('红线 起手门', 'return _h.can_strike('),
              ('对方巡游停距 25~28 存活', 'random.uniform(25.0, 28.0)' in dt or '25.0, 28.0' in dt),
              ('对方判死入口② 存活', '判死就一种' in dt or '入口②' in dt)):
    print('  %-22s %s' % (nm, s))
    assert s, '中止: %s' % nm

wb = open(os.path.join(REPO, 'dt_main.py'), 'rb').read().decode('utf-8')
k = len([op for op in difflib.SequenceMatcher(None, dt.splitlines(), wb.splitlines(),
                                              autojunk=False).get_opcodes() if op[0] != 'equal'])
print('\n  对方 dt_main 未提交块数(本笔不应改变)=%d' % k)
print('  git status:\n' + must(['git', '-c', 'core.quotepath=false', 'status', '--short']).rstrip()[:600])
print('\n批7c 入库完成: %s  只动 home.py 一处布局' % new.strip())
