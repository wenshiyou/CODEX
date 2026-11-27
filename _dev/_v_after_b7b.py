# -*- coding: utf-8 -*-
"""批7b 收尾核验(不再提交): 
  1. 我这两笔(5c1ef878 代码 / 37cbd29e 文档)各自是否只动该动的文件(用 core.quotepath=false 解中文名);
  2. ★对方新笔 baf1fb2 改了哪些文件 —— 有没有碰我改过的 home.py / fight.py, 有没有把我那段冲掉;
  3. 现行 HEAD 里我的显示代码 6 项特征、后端红线 4 条、批5 what 四类是否都还在;
  4. 对方/我自己的未提交资产原样状态。
"""
import difflib
import os
import subprocess

REPO = r'G:\DeskTools_src'
HOME = 'ui_pages/home.py'
FIGHT = 'ui_pages/fight.py'
DOC = '视野窗显示同步方案_出手对象上屏_2026-11-23.md'


def git(*a):
    r = subprocess.run(['git', '-c', 'core.quotepath=false'] + list(a),
                       cwd=REPO, capture_output=True)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s: %s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout.decode('utf-8', 'replace')


print('--- 提交链(最新 6 笔, 带作者) ---')
print(git('log', '-6', '--pretty=%h %an %ad %s', '--date=format:%H:%M').rstrip())

print('\n--- 各笔涉及文件 ---')
for c, label in (('5c1ef878', '我的批7b 代码'), ('37cbd29e', '我的批7b 文档')):
    names = [x for x in git('show', '--name-only', '--pretty=', c).split() if x]
    print('  %s %-14s -> %s' % (c, label, names))
    assert len(names) in (2, 1), '中止: %s 涉及文件数异常' % c

print('\n--- ★对方新笔的涉及文件, 以及有没有碰我的两个文件 ---')
mid = git('log', '--pretty=%h', '5c1ef878..HEAD').split()
for c in mid:
    names = [x for x in git('show', '--name-only', '--pretty=', c).split() if x]
    print('  %s -> %s' % (c, names))
    for mine in (HOME, FIGHT):
        if mine in names:
            print('     ⚠ 对方改了 %s —— 需检查是否覆盖我的代码' % mine)

print('\n--- 现行 HEAD 里我的实装是否完好 ---')
h = git('show', 'HEAD:%s' % HOME)
f = git('show', 'HEAD:%s' % FIGHT)
d = git('show', 'HEAD:%s' % DOC)
mine_checks = [
    ('home 占位 label', 'lab_atk = label(u"攻击结算 -", "label")' in h),
    ('home 布局流插入', 'body.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)' in h),
    ('home 闭包节流变量', '_line_t = [0.0]' in h),
    ('home 0.5 秒门', '_now7 - _line_t[0] >= 0.5' in h),
    ('home 读现成结算文案', "behavior_logs', None) or []" in h),
    ('home 空打次数现成属性', "'_whiff_streak', 0) or 0)" in h),
    ('home 血伤次数现成窗', "_aw7.get('hit', 0) or 0" in h),
    ('home 未新增 logger_hub 依赖', 'import logger_hub' not in h),
    ('fight 视觉窗无出手框绘制', 'p.get("atk_mark")' not in f),
    ('fight 撤框注释在', '批7 用户「有个绿框一直显示' in f),
    ('fight 注释口径同步', '内容=后端攻击结算的现成面板文案(_atk_parts_ui' in f),
    ('fight 原有锁框仍在(未被顺手删)', '_lk' in f),
    ('文档批7b 节在', '批7b 一行字（现行）' in d),
    ('文档记了我犯的错', '错 1：为了补字段' in d),
]
dt = git('show', 'HEAD:dt_main.py')
redline = [
    ('红线 发键注入', 'self._inject_key(_avk, up=False, ext=_ext)' in dt),
    ('红线 出手留痕调用', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)' in dt),
    ('红线 判死锚', 'self._target_state.note_strike(' in dt),
    ('红线 起手门', 'return _h.can_strike(' in dt),
    ('批5 what 四类未被动', '_what5 = u"其他·容差外"' in dt),
    ('后端无我本轮自造字段', '_wf7' not in dt and "'dir_rel': str(_amk2" not in dt),
]
for name, ok in mine_checks + redline:
    print('  %-30s %s' % (name, ok))
    assert ok, '中止: %s' % name

print('\n--- 工作区未提交资产 ---')
st = git('status', '--short')
print(st.rstrip())
for path in ('dt_main.py', HOME, FIGHT):
    wb = open(os.path.join(REPO, path.replace('/', os.sep)), 'rb').read().decode('utf-8')
    hb = git('show', 'HEAD:%s' % path)
    n = len([op for op in difflib.SequenceMatcher(None, hb.splitlines(), wb.splitlines(),
                                                  autojunk=False).get_opcodes() if op[0] != 'equal'])
    print('  %-18s 工作区相对 HEAD 未提交块数 = %d' % (path, n))
print('\n核验完成: 现行 HEAD 已含我的批7b, 对方新笔未冲掉我的显示代码。')
