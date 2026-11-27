# -*- coding: utf-8 -*-
# 批7d 自核验: 把新读法(遍历 rec._behavior_logs, 取最近一条以'空打'/'正常攻击'开头的 msg)
# 抽成纯逻辑, 用假宿主列表跑正反双证。逻辑须与 home.py _tick 内 L1397-1411 一致。
def pick(behavior_logs, whiff_streak, atk_win_hit):
    _bh7 = list(behavior_logs or [])
    _txt7 = u''
    for _e7 in reversed(_bh7[-12:]):
        _m7 = str(_e7.get('msg') or '') if isinstance(_e7, dict) else ''
        if _m7.startswith(u'空打') or _m7.startswith(u'正常攻击'):
            _txt7 = _m7
            break
    if _txt7:
        if whiff_streak > 0:
            _txt7 += u"  空打 %d 次" % whiff_streak
        else:
            _txt7 += u"  血伤 %d 次" % atk_win_hit
    return _txt7

# 正证1: 正常攻击在列 -> 应取到, 无空打走血伤列
logs1 = [
    {"msg": u"清空跳跃标记 3 个"},
    {"msg": u"正常攻击 右边 向一致 怪 x=+44 y=-10 #7 似0.75"},
    {"msg": u"开始录制平台(F5)"},
]
r1 = pick(logs1, 0, 4)
assert r1.startswith(u"正常攻击 右边") and r1.endswith(u"血伤 4 次"), r1
print("正1 OK:", r1)

# 正证2: 列表末尾是空打 -> 取空打, streak>0 走空打次数列
logs2 = [
    {"msg": u"正常攻击 左边 向一致 怪 x=-94 y=-19 似0.91"},
    {"msg": u"空打 右边 向一致 怪 x=+27 y=-16 似0.77"},
]
r2 = pick(logs2, 6, 0)
assert r2.startswith(u"空打 右边") and r2.endswith(u"空打 6 次"), r2
print("正2 OK:", r2)

# 反证: 列表里全是非攻击行为日志 -> 空串, 不改占位(保持'攻击结算 -')
logs3 = [{"msg": u"清空梯子 2 条"}, {"msg": u"吃药"}, "脏数据非dict"]
r3 = pick(logs3, 2, 1)
assert r3 == u'', repr(r3)
print("反证 OK: 无攻击条目不误捞 ->", repr(r3))

# 反证2: 空列表 -> 空串
assert pick([], 0, 0) == u''
print("反证2 OK: 空列表安全")
print("ALL PASS")
