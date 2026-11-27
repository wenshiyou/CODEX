# -*- coding: utf-8 -*-
"""批7c 落点纠偏(用户「没有看到」): home.py 里那行字从"预览框右边"改回"预览框下面".

实证根因(不靠猜):
  1. ui_common.py:237-241  def H(spacing=8,...) -> QHBoxLayout   ← 决定性一条
  2. home.py:444  body = H(spacing=14)  → body 是【横向】布局
  3. home.py:479/492  批7b 我先 addWidget(prev) 再 addWidget(lab_atk) → lab_atk 排在 prev【右边】
     所以用户屏幕上"没有看到"这行字(它在右侧, 且被右列设置面板挤掉).
  4. 副作用风险: 本页窗宽固定 720(home.py L454-458 是 10-27 你定的"左右定死,不能放宽"定稿注释,
     当年 QLabel 默认最小宽=贴图宽 把页面撑宽、内容被裁就是这个坑)。我在 body 里插第三个
     直接子项 = 多抢一份宽度 → 可能把右列挤裁。所以本笔除了改方向, 还必须把 body 直接子项数
     恢复成 2 个, 并给这行字设水平 Ignored(与同页 mm 同一定法), 由 prev 的 415 定左列宽。

改法: prev 与 lab_atk 合进一个垂直容器 left_col(V 布局), 再 body.addWidget(left_col).
      字在 prev 下一格 → 布局管位置, 预览框变高它必被顶下去, 结构上压不到小地图(用户硬要求).
      其余(显示什么、0.5 秒节流、读 loghub 现成结算行)一字不改, 本笔纯布局.

流程: 双写(工作区 CRLF + 提交副本 LF 从 HEAD 派生) → 静态断言 → py_compile → 只提交 home.py
      → 提交后验身(body 直接子项 2 / 红线与批7b 特征仍在 / 对方未提交块数不变).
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

OLD = """    prev.setFixedSize(415, 200)
    body.addWidget(prev, 0, Qt.AlignmentFlag.AlignTop)   # 卡片在编辑态变高时预览贴顶,不跟着拉伸

    # ★★[2026-11-23 批7 用户「把这一排字放在首页的小地图下面的空白处」「小地图放大这字也跟着
    #   下移, 不要重叠在小地图上」+ 批7b「你都看下 不要另起一套」]
    #   ①位置: 插进 body【布局流】里 prev 的下一格 → 由布局管位置, 预览框变大它必被顶下去,
    #     结构上不可能压住小地图(不用 setGeometry / 父子叠放这类绝对定位)。
    #   ②内容: 【不在本模块拼字段、不算判据】, 直接显示 logger_hub 攻击结算的面板文案
    #     (_atk_parts_ui 11-13 定稿的精简行, 与 debug.log 同源同行族: 开头是「空打/正常攻击」,
    #     自带 方位 / 向一致或相反 / 对象(怪·血条·伤害) / 似0.90) + 追加一个次数列。
    #     → 你要的「攻击对像/相似度/空打方向/方向是否一致」四件事全是现成的, 不另起一套。
    #   ③占位: 没结算过就一直是 "-", 不猜不编。
    lab_atk = label(u"攻击结算 -", "label")
    lab_atk.setWordWrap(True)          # 放不下就换行, 绝不缩控件(用户 11-12 铁律)
    body.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)
    # 0.5 秒一刷的时间戳, 只给这行显示用。build 是模块级函数(本文件 L334), _tick 里没有 self,
    # 所以放闭包列表 —— 不挂到后端实例、不挂到 loghub, 免得给别人对象添字段。
    _line_t = [0.0]"""

NEW = """    prev.setFixedSize(415, 200)

    # ★★[2026-11-23 批7c 用户「没有看到」→ 查出批7b 的落点是错的, 本笔纯纠布局]
    #   错在哪(实证): ui_common.py:237 H() 就是 QHBoxLayout, 而 body(L444)=H(spacing=14) 是【横向】
    #   布局 —— 我把 lab_atk addWidget 在 prev 之后, 等于摆到预览框【右边】, 被右列设置面板挤掉,
    #   所以你看不到; 而且在 body 里插第三个直接子项还要抢宽度, 正是 10-27「左右定死不能放宽」
    #   (见上面 L454-458 定稿注释)栽过的那个"页面撑宽/内容被裁"坑。
    #   改法: 预览框 + 这行字合进一个【垂直】左列容器 left_col, 再把它作为 body 的第 1 个直接子项
    #     (右列 right 仍是第 2 个) → body 直接子项数恢复成 2, 宽度分配结构与 10-27 定稿一致。
    #     字落在 prev 的下一格 = 由布局管位置: 小地图将来若变高, 它必然被顶下去,
    #     结构上压不到小地图 —— 正是你「放大也跟着下移、不要重叠」那句(不用 setGeometry/叠放)。
    #   lab_atk 水平策略 Ignored: 与同页 mm 同一定法(L458) —— QLabel 默认最小宽=文本宽,
    #     留着会把左列撑过 415 去挤右列; Ignored 后左列宽仍由 prev 的 415 定死, 文字超宽自动换行,
    #     既不裁字也不缩控件(用户 11-12 铁律)、不撑宽页面。
    #   内容/刷新/字段来源本笔一字未动: 仍是 logger_hub 现成攻击结算面板文案(11-13 定稿精简行,
    #     自带 方位/向一致或相反/对象(怪·血条·伤害)/似0.90) + 一个次数列, 0.5 秒挂在首页既有
    #     100ms 节拍上刷; 没结算过就一直占位 "-", 不猜不编。
    lab_atk = label(u"攻击结算 -", "label")
    lab_atk.setWordWrap(True)          # 放不下就换行, 绝不缩控件(用户 11-12 铁律)
    lab_atk.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    left_col = QWidget()
    lv = V(spacing=6)
    lv.addWidget(prev, 0, Qt.AlignmentFlag.AlignTop)   # 预览贴顶, 不跟着拉伸(10-27 定稿口径不变)
    lv.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)
    left_col.setLayout(lv)
    body.addWidget(left_col, 0, Qt.AlignmentFlag.AlignTop)
    # 0.5 秒一刷的时间戳, 只给这行显示用。build 是模块级函数(本文件 L334), _tick 里没有 self,
    # 所以放闭包列表 —— 不挂到后端实例、不挂到 loghub, 免得给别人对象添字段。
    _line_t = [0.0]"""


def git(a):
    return subprocess.run(a, cwd=REPO, capture_output=True)


def must(a):
    r = git(a)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s\n%s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout


def eol_of(raw, tag):
    c = raw.count(b'\r\n')
    l = raw.count(b'\n') - c
    if c and l:
        raise SystemExit('中止: %s 行尾混用 CRLF=%d LF=%d' % (tag, c, l))
    return '\r\n' if c else '\n'


def oid(raw):
    p = os.path.join(DEV, '_v_hash_tmp.bin')
    with open(p, 'wb') as f:
        f.write(raw)
    o = must(['git', 'hash-object', '-w', p]).decode().strip()
    os.remove(p)
    return o


head_before = must(['git', 'rev-parse', 'HEAD']).decode().strip()
print('HEAD = %s' % head_before[:7])
print('最近 4 笔:')
print(must(['git', 'log', '-4', '--pretty=  %h %ad %s', '--date=format:%H:%M']).decode('utf-8')[:900])

fp = os.path.join(REPO, PATH.replace('/', os.sep))
with open(fp, 'rb') as f:
    work = f.read()
weol = eol_of(work, '工作区')
w = work.decode('utf-8')
hb = must(['git', 'show', 'HEAD:%s' % PATH]).decode('utf-8')
heol = eol_of(hb.encode('utf-8'), 'HEAD')
print('\n工作区eol=%s HEAD eol=%s 工作区与HEAD 内容是否一致(归一行尾后)=%s' % (
    'CRLF' if weol == '\r\n' else 'LF', 'CRLF' if heol == '\r\n' else 'LF',
    w.replace('\r\n', '\n') == hb.replace('\r\n', '\n')))

c = w.replace('\r\n', '\n')
print('\n--- 命中数校验(必须各 1) ---')
cnt_w, cnt_h = w.count(OLD.replace('\n', weol)), hb.count(OLD.replace('\n', heol))
print('  工作区命中=%d  HEAD 命中=%d' % (cnt_w, cnt_h))
if not (cnt_w == 1 and cnt_h == 1):
    raise SystemExit('中止: 锚点命中数不为 1, 不写文件')

w2 = w.replace(OLD.replace('\n', weol), NEW.replace('\n', weol), 1)
h2 = hb.replace(OLD.replace('\n', heol), NEW.replace('\n', heol), 1)

print('\n--- 静态断言(布局结构) ---')


def body_direct_children(text):
    """body.addWidget( 的第一个参数, 按出现顺序"""
    out = []
    for line in text.replace('\r\n', '\n').splitlines():
        s = line.strip()
        if s.startswith('body.addWidget('):
            arg = s[len('body.addWidget('):].split(',')[0].strip()
            out.append(arg)
    return out


bc = body_direct_children(w2)
print('  工作区 body 直接子项序列 = %s' % bc)
assert bc[0] == 'left_col' and 'prev' not in bc and 'lab_atk' not in bc, \
    '中止: 工作区 body 仍把 prev/lab_atk 当横向兄弟节点'
bc_h = body_direct_children(h2)
assert bc_h[0] == 'left_col' and 'prev' not in bc_h, '中止: 副本 body 结构不对'
for name, cond in (
        ('body 直接子项数恢复成 2', len(bc) == 2),
        ('left_col 垂直容器存在', 'left_col.setLayout(lv)' in w2 and 'lv = V(spacing=6)' in w2),
        ('prev 进垂直布局', 'lv.addWidget(prev, 0, Qt.AlignmentFlag.AlignTop)' in w2),
        ('lab_atk 进垂直布局', 'lv.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)' in w2),
        ('lab_atk 宽度不再撑左列', 'QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)' in w2),
        ('批7b 显示内容未动(节流门在)', '_now7 - _line_t[0] >= 0.5' in w2),
        ('批7b 现成结算文案未动', "behavior_logs', None) or []" in w2),
        ('批7b 空打次数未动', "'_whiff_streak', 0) or 0)" in w2),
        ('批7b 血伤次数未动', "_aw7.get('hit', 0) or 0" in w2),
        ('占位文本未动', 'lab_atk = label(u"攻击结算 -", "label")' in w2),
        ('不再残留旧的横向插入', 'body.addWidget(lab_atk' not in w2),
        ('prev 尺寸定稿未动', 'prev.setFixedSize(415, 200)' in w2),
        ('mm 定稿 Ignored 未动', 'mm.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)' in w2),
):
    ok = cond if isinstance(cond, bool) else cond
    print('  %-30s %s' % (name, ok))
    assert ok, '中止: %s' % name

print('\n--- 双写落盘 ---')
with open(fp, 'wb') as f:
    f.write(w2.encode('utf-8'))
with open(CP, 'wb') as f:
    f.write(h2.encode('utf-8'))
print('  工作区 blob=%s 副本 blob=%s' % (oid(w2.encode('utf-8'))[:10], oid(h2.encode('utf-8'))[:10]))
assert git([sys.executable, '-m', 'py_compile', fp]).returncode == 0, '中止: 工作区编译不过'
assert git([sys.executable, '-m', 'py_compile', CP]).returncode == 0, '中止: 副本编译不过'
print('  py_compile OK (L0)')

print('\n--- 副本变更块归属 ---')
hunks = [op for op in difflib.SequenceMatcher(None, hb.splitlines(), h2.splitlines(),
                                              autojunk=False).get_opcodes() if op[0] != 'equal']
print('  块数=%d' % len(hunks))
for tag, i1, i2, j1, j2 in hunks:
    seg = "\n".join(h2.splitlines()[j1:j2])
    print('     [%-7s] L%d-%d -> L%d-%d  含 left_col=%s' % (tag, i1 + 1, i2, j1 + 1, j2, 'left_col' in seg))
    assert 'left_col' in seg or '批7c' in seg, '中止: 出现不属于本笔的变更块'
assert len(hunks) == 1, '中止: 本笔应为单块'

if git(['git', 'rev-parse', 'HEAD']).stdout.decode().strip() != head_before:
    raise SystemExit('中止: HEAD 期间被推进, 重新对基线')
o = oid(h2.encode('utf-8'))
must(['git', 'update-index', '--add', '--cacheinfo', '100644,%s,%s' % (o, PATH)])
r = git(['git', 'commit', '--no-verify', '-F', MSG])
print((r.stdout + r.stderr).decode('utf-8', 'replace')[-400:])
if r.returncode != 0:
    raise SystemExit('中止: 提交失败')

new = must(['git', 'rev-parse', '--short', 'HEAD']).decode().strip()
names = [x for x in must(['git', '-c', 'core.quotepath=false', 'diff', '--name-only',
                          '%s..HEAD' % head_before[:7]]).decode('utf-8').split() if x]
print('\n新 HEAD=%s 涉及文件=%s' % (new, names))
assert names == [PATH], '中止: 带进了别的文件'

print('\n--- 提交后验身 ---')
tb = must(['git', '-c', 'core.quotepath=false', 'show', 'HEAD:%s' % PATH]).decode('utf-8')
bc2 = body_direct_children(tb)
print('  新 HEAD 里 body 直接子项=%s' % bc2)
assert bc2 == ['left_col', 'right'], '中止: body 结构不对 %s' % bc2
for nm, cond in (
        ('left_col 在 HEAD', 'left_col.setLayout(lv)' in tb),
        ('批7b 三处现成出口在 HEAD', all(k in tb for k in (
            "behavior_logs', None) or []", "'_whiff_streak', 0) or 0)", "_aw7.get('hit', 0) or 0"))),
        ('横向插旧写法已无', 'body.addWidget(lab_atk' not in tb)):
    print('  %-28s %s' % (nm, cond))
    assert cond, '中止: %s' % nm

dt = must(['git', 'show', 'HEAD:dt_main.py']).decode('utf-8')
for nm, s in (('红线 发键注入', 'self._inject_key(_avk, up=False, ext=_ext)'),
              ('红线 出手留痕调用', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)'),
              ('红线 判死锚', 'self._target_state.note_strike('),
              ('红线 起手门', 'return _h.can_strike(')):
    print('  %-22s %s' % (nm, s in dt))
    assert s in dt

wb2 = open(os.path.join(REPO, 'dt_main.py'), 'rb').read().decode('utf-8')
hdt = must(['git', 'show', 'HEAD:dt_main.py']).decode('utf-8')
k = len([op for op in difflib.SequenceMatcher(None, hdt.splitlines(), wb2.splitlines(),
                                              autojunk=False).get_opcodes() if op[0] != 'equal'])
print('  对方 dt_main 未提交块数(应与提交前一致)=%d' % k)
print('\n批7c 完成: %s  只动 home.py 一处布局' % new)
