# -*- coding: utf-8 -*-
# 批8 自核验: 抽出的逻辑须与 home.py _tick 内实装一致(新鲜度门槛 + else 清占位)。
PLACEHOLDER = u"攻击结算 -"

def render(behavior_logs, now, whiff_streak, atk_win_hit):
    _bh7 = list(behavior_logs or [])
    _txt7 = u''
    _ts7 = 0.0
    for _e7 in reversed(_bh7[-12:]):
        _m7 = str(_e7.get('msg') or '') if isinstance(_e7, dict) else ''
        if _m7.startswith(u'空打') or _m7.startswith(u'正常攻击'):
            _txt7 = _m7
            try:
                _ts7 = float(_e7.get('ts') or 0.0)
            except Exception:
                _ts7 = 0.0
            break
    if _txt7 and (now - _ts7) <= 2.0:
        if whiff_streak > 0:
            _txt7 += u"  空打 %d 次" % whiff_streak
        else:
            _txt7 += u"  血伤 %d 次" % atk_win_hit
        return _txt7
    else:
        return PLACEHOLDER

N = 1000.0
# 正1: 刚出过正常攻击(1秒前) + 无空打 → 显示, 走血伤列
r = render([{"msg": u"正常攻击 右边 向一致 怪 x=+44 y=-10 #7 似0.75", "ts": N - 1.0}], N, 0, 4)
assert r.startswith(u"正常攻击 右边") and r.endswith(u"血伤 4 次"), r
print("正1 新攻击显示 OK:", r)

# 正2: 刚空打(0.5秒前) streak6 → 显示, 走空打列
r = render([{"msg": u"空打 右边 向一致 怪 x=+27 y=-16 似0.77", "ts": N - 0.5}], N, 6, 0)
assert r.startswith(u"空打 右边") and r.endswith(u"空打 6 次"), r
print("正2 空打显示 OK:", r)

# 反1: 攻击记录是 5 秒前(停止出手) → 退回占位, 不挂旧记录
r = render([{"msg": u"正常攻击 左边 向一致 怪 x=-94 y=-19 似0.91", "ts": N - 5.0}], N, 0, 9)
assert r == PLACEHOLDER, repr(r)
print("反1 旧记录清占位 OK:", repr(r))

# 反2: 列表只有非攻击日志 → 占位
r = render([{"msg": u"清空梯子 2 条", "ts": N - 0.1}], N, 3, 3)
assert r == PLACEHOLDER, repr(r)
print("反2 无攻击清占位 OK:", repr(r))

# 反3: 空列表 → 占位
assert render([], N, 0, 0) == PLACEHOLDER
print("反3 空列表 OK")

# 反4: 攻击记录但 ts 缺失 → 不误判为在打, 退回占位
r = render([{"msg": u"正常攻击 右边 怪"}], N, 0, 5)
assert r == PLACEHOLDER, repr(r)
print("反4 ts缺失不误显 OK:", repr(r))

# 边界: 恰好 2.0 秒 → 仍显示(<=)
r = render([{"msg": u"正常攻击 右边 怪 x=+1 y=-1 似0.9", "ts": N - 2.0}], N, 0, 2)
assert r.startswith(u"正常攻击"), repr(r)
print("边界 2.0s 仍显示 OK")
print("ALL PASS")
