# -*- coding: utf-8 -*-
# 批9 自核验: render 逻辑须与 home.py 实装完全一致(读 _atk_win/_run/_whiff_streak)。
PH = u"攻击结算 -"
def render(aw, run, streak):
    if isinstance(aw, dict) and run:
        if streak > 0:
            return u"攻击结算  空打 %d 次" % streak
        return u"攻击结算  伤害 %d 次" % int(aw.get('hit', 0) or 0)
    return PH

# 正1 攻击中·空打
assert render({'hit': 0}, True, 3) == u"攻击结算  空打 3 次"
print("正1 空打 OK:", render({'hit': 0}, True, 3))
# 正2 攻击中·命中(hit=本窗见血伤帧数)
assert render({'hit': 5}, True, 0) == u"攻击结算  伤害 5 次"
print("正2 伤害 OK:", render({'hit': 5}, True, 0))
# 正3 刚开窗还没见血(在打, hit=0, streak=0) → 伤害0次(表示正在打、本窗暂未见伤)
assert render({'hit': 0}, True, 0) == u"攻击结算  伤害 0 次"
print("正3 开窗瞬时 OK:", render({'hit': 0}, True, 0))
# 反1 停手: 窗归 None → 占位(「不攻击就不用显示」)
assert render(None, True, 0) == PH
print("反1 停手清占位 OK")
# 反2 后端未run但窗残留 → 占位(兜底 _run)
assert render({'hit': 9}, False, 2) == PH
print("反2 未run兜底 OK")
# 反3 后端未加载(_lh7=None → aw=None) → 占位不崩
assert render(None, False, 0) == PH
print("反3 未加载安全 OK")
# 反4 窗是垃圾值(非dict) → 占位
assert render("x", True, 1) == PH
print("反4 脏值不误显 OK")
# 反5 空打窗 hit 被别的分支塞了脏 key → int(...or 0) 兜底不崩
assert render({'hit': None}, True, 0) == u"攻击结算  伤害 0 次"
print("反5 hit缺失兜底 OK")
print("ALL PASS")
