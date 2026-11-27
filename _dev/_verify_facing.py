# -*- coding: utf-8 -*-
"""L2(朝向对): 真 role_direction.RoleDirection —— 有脸数据时, 怪在左必须转向左, 怪在右转向右,
已在同向不转(不抢键), 无脸不盲转(wait)。should_turn 返回 (state, need, why): need=+1右/-1左。
"""
import sys

sys.path.insert(0, r"G:\DeskTools_src")   # 存量笔误修(11-26): 原硬写 C:\DeskTools_src, 仓库在 G 盘(11-24 搬家定稿)
import role_direction as rd

P = F = 0


def chk(name, ok, info=""):
    global P, F
    print(("PASS  " if ok else "FAIL  ") + name + ("  " + str(info) if info else ""))
    P += ok
    F += (not ok)


def facing(dir_ch):
    """造一个「已经看出朝向」的角色: dir_ch='l' 面左 / 'r' 面右。"""
    d = rd.RoleDirection()
    d.feed_face(0.85, dir_ch, 1000.0)
    d.snapshot(1010.0)          # 让 _decide 认下这帧脸
    return d


# 1) 面左, 怪在右 60px → need=+1(右)
d = facing('l')
d.set_target(1060, 1000)
st, need, why = d.should_turn(1100.0)
chk("面左+怪在右60px → 转右(need=+1)", need == 1, (st, need, why))

# 2) 面右, 怪在左 60px → need=-1(左)
d = facing('r')
d.set_target(940, 1000)
st, need, why = d.should_turn(1100.0)
chk("面右+怪在左60px → 转左(need=-1)", need == -1, (st, need, why))

# 3) 面左, 怪也在左 → 已对, 不转
d = facing('l')
d.set_target(940, 1000)
st, need, why = d.should_turn(1100.0)
chk("面左+怪在左 → 不转(state=ok)", st == 'ok', (st, need, why))

# 4) 面右, 怪也在右 → 已对, 不转
d = facing('r')
d.set_target(1060, 1000)
st, need, why = d.should_turn(1100.0)
chk("面右+怪在右 → 不转(state=ok)", st == 'ok', (st, need, why))

# 5) 怪在脚下(死区内) → 不转
d = facing('l')
d.set_target(1002, 1000)
st, need, why = d.should_turn(1100.0)
chk("怪在脚下(X差2px) → 不转(state=ok)", st == 'ok', (st, need, why))

# 6) 完全没脸数据 → 不盲转(wait)
d = rd.RoleDirection()
d.set_target(940, 1000)
st, need, why = d.should_turn(1100.0)
chk("无脸数据 → wait 不盲转", st == 'wait', (st, need, why))

# 7) need → 按键映射
chk("need=-1 → 左键 0x25", rd.RoleDirection.vk_of(-1) == 0x25, hex(rd.RoleDirection.vk_of(-1)))
chk("need=+1 → 右键 0x27", rd.RoleDirection.vk_of(1) == 0x27, hex(rd.RoleDirection.vk_of(1)))

# 8) 内置自测
try:
    rd.RoleDirection().selftest(quiet=True)
    chk("内置自测 10/10 全过", True)
except AssertionError as e:
    chk("内置自测 10/10 全过", False, e)

print("\n==== %s ====" % ("ALL PASS" if F == 0 else "%d FAIL" % F))
sys.exit(0 if F == 0 else 1)
