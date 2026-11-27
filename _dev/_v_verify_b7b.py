# -*- coding: utf-8 -*-
"""批7b 自核验(L2 局部): 真机 GUI 我跑不了, 但显示逻辑可以脱离 PyQt 单独验。

做三件事:
  1. 用真实模块 logger_hub 的现成函数 _atk_parts_ui 构造两种真实场景(对象=怪物 / 对象=血条),
     看它产出的字符串到底长什么样、开头是不是「空打/正常攻击」(我的筛选靠 startswith)。
  2. 把 home.py 里那段提取逻辑【逐字照搬】到本脚本, 喂进假的 behavior_logs/_atk_win/_whiff_streak,
     验证最终那一行字的拼装结果(含 空打N次 / 血伤N次 两个分支)。
  3. 反证两个失效应显示的场景: 一条结算都没有 → 保持占位 "-"; 行为栏里混着别的日志 → 只挑结算行。
说明: 本脚本不启动 GUI、不发键、不碰后端实例, 只验显示侧字符串装配。
"""
import io
import os
import sys

REPO = r'G:\DeskTools_src'
sys.path.insert(0, REPO)

import logger_hub as lh  # 真实模块(纯标准库, 可脱离 GUI 导入)

print('logger_hub 导入 OK; ATK_WIN_MS =', getattr(lh.LoggerHub, 'ATK_WIN_MS', 'n/a'))

# ---- 1. 现成函数真实产出 ----
print('\n--- 1. _atk_parts_ui 现成产出(与 debug.log 同一函数族) ---')
cases = [
    ('空打·对象怪物', ("空打", "怪物", (742, 268), 538, 275, "右边", "右", "0.90", "", "")),
    ('空打·对象血条', ("空打", "血条", (700, 260), 538, 275, "左上角", "右", "无", "", "")),
    ('正常攻击·怪物', ("正常攻击", "怪物", (805, 270), 538, 275, "右边", "右", "0.88", "", "")),
    ('空打·超出范围', ("空打", "伤害", (900, 271), 538, 275, "下边", "左", "无", "", "超出范围攻击")),
]
made = []
for name, args in cases:
    s = lh._atk_parts_ui(*args)
    made.append(s)
    print('  %-14s -> %s' % (name, s))
    assert s.startswith(u'空打') or s.startswith(u'正常攻击'), '中止: 开头不是结算词, 我的筛选会失效'

# ---- 2. 照搬 home.py 的提取逻辑 ----
print('\n--- 2. 照搬 home 提取逻辑后的最终一行 ---')


def render(behavior_logs, whiff_streak, atk_win):
    """与 ui_pages/home.py _tick 内那段一一对应(时间门略去, 只验装配)。"""
    lab = u'攻击结算 -'
    _bh7 = list(behavior_logs or [])
    _txt7 = u''
    for _e7 in reversed(_bh7[-12:]):
        _m7 = str(_e7.get('msg') or '') if isinstance(_e7, dict) else ''
        if _m7.startswith(u'空打') or _m7.startswith(u'正常攻击'):
            _txt7 = _m7
            break
    if _txt7:
        _st7 = int(whiff_streak or 0)
        if _st7 > 0:
            _txt7 += u"  空打 %d 次" % _st7
        else:
            _aw7 = atk_win or {}
            _txt7 += u"  血伤 %d 次" % int(_aw7.get('hit', 0) or 0)
        lab = _txt7
    return lab


def mk(msg):
    return [{"t": "17:07:03", "msg": msg, "color": (40, 40, 40)}]


tests = [
    ('连续空打中(第3窗)', mk(made[0]), 3, {'hit': 0}, True),
    ('刚见血伤(streak=0)', mk(made[2]), 0, {'hit': 17, 'n': 21}, True),
    ('空打但对象是血条', mk(made[1]), 5, {'hit': 0}, True),
    ('超出范围空打', mk(made[3]), 2, {'hit': 0}, True),
    ('一条结算都没有', [], 0, None, False),
    ('行为栏混别的日志', [{"t": "1", "msg": "走到目标台 右边", "color": (0, 0, 0)}] + mk(made[2]),
     0, {'hit': 8}, True),
]
ok = True
for name, bh, st, win, should in tests:
    line = render(bh, st, win)
    exp = should
    got = line != u'攻击结算 -'
    print('  %-18s %s | %s' % (name, ('出字' if got else '占位-'), line.replace('\n', ' ')))
    if got != exp:
        ok = False
        print('     ★ 与预期不符(预期 %s)' % exp)
assert ok, '中止: 装配结果与预期不符'

# ---- 3. 定点检查 ----
print('\n--- 3. 定点检查 ---')
r1 = render(mk(made[0]), 3, {'hit': 0})
r2 = render(mk(made[2]), 0, {'hit': 17, 'n': 21})
checks = [
    ('空打分支出现「空打 3 次」', '空打 3 次' in r1),
    ('空打分支不含「血伤」', '血伤' not in r1),
    ('血伤分支出现「血伤 17 次」', '血伤 17 次' in r2),
    ('血伤分支不含「空打 次」字样', '空打 0 次' not in r2),
    ('五个字段齐(对象/似/方位/向一致/次数)',
     all(k in r2 for k in (u'怪', u'似0.88', u'右', u'向一致', u'血伤 17 次'))),
    ('无结算时保持占位不编造', render([], 0, None) == u'攻击结算 -'),
    ('只挑结算行(忽略别的日志)', render(
        [{"t": "1", "msg": "巡游 走到目标台", "color": (0, 0, 0)}] + mk(made[0]), 1, None).startswith(u'空打')),
]
for name, good in checks:
    print('  %-34s %s' % (name, good))
    assert good, '中止: %s' % name

# ---- 4. 从 home.py 实文件里把那段抠出来对一遍(防逻辑抄漏) ----
print('\n--- 4. 与 home.py 实文件文本比对 ---')
p = os.path.join(REPO, 'ui_pages', 'home.py')
with io.open(p, encoding='utf-8') as f:
    src = f.read()
for frag in ("_lh7 = getattr(rec, '_loghub', None)",
             "for _e7 in reversed(_bh7[-12:]):",
             "if _m7.startswith(u'空打') or _m7.startswith(u'正常攻击'):",
             "_txt7 += u\"  空打 %d 次\" % _st7",
             "_txt7 += u\"  血伤 %d 次\" % int(_aw7.get('hit', 0) or 0)",
             "lab_atk.setText(_txt7)",
             "if _now7 - _line_t[0] >= 0.5:"):
    assert frag in src.replace('\r\n', '\n'), '中止: home.py 里找不到 %s' % frag
    print('  实文件含: %s' % frag[:60])
print('\n批7b 自核验通过 —— 显示逻辑在真实函数产出下装配正确。')
