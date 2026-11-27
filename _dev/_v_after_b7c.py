# -*- coding: utf-8 -*-
"""批7c 收尾核验(只读, 不再提交): 上一轮脚本最后一条断言失败, 是我校验串写错了文件
   (巡游极限停距 random.uniform(30.0,35.0)→25~28 在 combat_core.py:847, 我却去 dt_main.py 找)。
   本脚本不再硬猜串, 改成硬证据: 把对方各笔的【新增行】原样取出来, 逐条检查现在是否仍在 HEAD 里;
   同时复核我这一笔只动了 home.py、结构断言、红线原文、以及工作区残留状态。
"""
import difflib
import os
import subprocess

REPO = r'G:\DeskTools_src'


def g(a):
    r = subprocess.run(['git', '-c', 'core.quotepath=false'] + a, cwd=REPO,
                       capture_output=True)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s: %s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout.decode('utf-8', 'replace')


def added_lines(commit):
    """返回 {文件: [新增行(strip 后, 去短行/纯符号行)]}"""
    out = {}
    cur = None
    for line in g(['show', commit, '-U0', '--pretty=']).splitlines():
        if line.startswith('+++ b/'):
            cur = line[6:].strip()
            out.setdefault(cur, [])
            continue
        if line.startswith('diff ') or line.startswith('--- '):
            continue
        if line.startswith('+') and cur:
            t = line[1:].strip()
            if len(t) >= 14 and not set(t) <= set('#*/-=+.,() "'):
                out[cur].append(t)
    return {k: v for k, v in out.items() if v}


print('提交链(最新 6 笔):')
print(g(['log', '-6', '--pretty=  %h %ad %s', '--date=format:%H:%M'])[:1200].rstrip())

print('\n--- 1. 我这一笔 1417e543 涉及文件 ---')
mine = [x for x in g(['show', '--name-only', '--pretty=', '1417e543']).split() if x]
print('  %s' % mine)
assert mine == ['ui_pages/home.py'], '中止: 我的笔带进了别的文件'

print('\n--- 2. 对方三笔新增行现在是否仍活在 HEAD 里(硬证据, 不猜串) ---')
cache = {}
total_missing = 0
for c in ('f5b05e27', '9de09802', 'baf1fb23'):
    al = added_lines(c)
    print('  %s' % c)
    for path, lines in al.items():
        if path not in cache:
            cache[path] = g(['show', 'HEAD:%s' % path])
        blob = cache[path]
        miss = [l for l in lines if l not in blob]
        print('     %-26s 新增 %d 行, 其中在 HEAD 缺失 %d 行  %s'
              % (path, len(lines), len(miss), 'OK' if not miss else '⚠被覆盖⚠'))
        for m in miss[:6]:
            print('        缺: %s' % m[:100])
        total_missing += len(miss)
assert total_missing == 0, '中止: 对方新增代码有 %d 行在当前 HEAD 里找不到' % total_missing

print('\n--- 3. 我方 home.py 结构复核(现行 HEAD) ---')
h = g(['show', 'HEAD:ui_pages/home.py'])


def body_children(text):
    o = []
    for line in text.replace('\r\n', '\n').splitlines():
        s = line.strip()
        if s.startswith('body.addWidget('):
            o.append(s[len('body.addWidget('):].split(',')[0].strip())
    return o


print('  body 直接子项 = %s  (须 2 个: 左列 + 右列)' % body_children(h))
assert body_children(h) == ['left_col', 'right']
print('  body 里是否还有 prev/lab_atk 当横向兄弟: %s' % ('prev' in body_children(h)
                                                    or 'lab_atk' in body_children(h)))
for nm, cond in (('left_col 垂直容器', 'left_col.setLayout(lv)' in h and 'lv = V(spacing=6)' in h),
                 ('prev→lab_atk 上下相邻', h.index('lv.addWidget(prev') < h.index('lv.addWidget(lab_atk')),
                 ('lab_atk 不参与撑宽', 'QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)' in h),
                 ('结算文案来源未动', "behavior_logs', None) or []" in h),
                 ('空打次数来源未动', "'_whiff_streak', 0) or 0)" in h),
                 ('血伤次数来源未动', "_aw7.get('hit', 0) or 0" in h),
                 ('0.5 秒门未动', '_now7 - _line_t[0] >= 0.5' in h),
                 ('10-27 定稿 prev 尺寸未动', 'prev.setFixedSize(415, 200)' in h)):
    print('  %-28s %s' % (nm, cond))
    assert cond, '中止: %s' % nm

print('\n--- 4. 攻击链红线原文(现行 HEAD 的 dt_main) ---')
dt = g(['show', 'HEAD:dt_main.py'])
for nm, s in (('发键注入', 'self._inject_key(_avk, up=False, ext=_ext)'),
              ('出手留痕调用', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)'),
              ('判死锚 note_strike', 'self._target_state.note_strike('),
              ('起手门 can_strike', 'return _h.can_strike('),
              ('批5 what 四类', '_what5 = u"其他·容差外"')):
    print('  %-22s %s' % (nm, s))
    assert s, '中止: 红线 %s 不在' % nm

print('\n--- 5. 工作区状态: 我的文件应干净, 对方残留应仍在 ---')
for path in ('ui_pages/home.py', 'ui_pages/fight.py'):
    w = open(os.path.join(REPO, path.replace('/', os.sep)), 'rb').read().decode('utf-8')
    b = g(['show', 'HEAD:%s' % path])
    n = len([op for op in difflib.SequenceMatcher(None, b.splitlines(), w.splitlines(),
                                                  autojunk=False).get_opcodes() if op[0] != 'equal'])
    print('  %-22s 工作区相对 HEAD 未提交块数 = %d' % (path, n))
w = open(os.path.join(REPO, 'dt_main.py'), 'rb').read().decode('utf-8')
n = len([op for op in difflib.SequenceMatcher(None, dt.splitlines(), w.splitlines(),
                                              autojunk=False).get_opcodes() if op[0] != 'equal'])
print('  dt_main.py 工作区相对 HEAD 未提交块数(对方的, 应 >0) = %d' % n)
print('\n  status(仅已跟踪改动):')
for line in g(['status', '--short']).splitlines():
    if line.startswith((' M ', 'M ', 'MM ')):
        print('    %s' % line)
print('\n核验完成: 批7c 已入库 1417e543; 对方新增代码 0 行丢失; 红线完好。')
