# -*- coding: utf-8 -*-
"""只读探针(跨台链路 + 攻击不松): 不改任何产品代码, 只做两件事
  A. 真机 debug.log 统计: 把「放大 → 锁怪 → 跨层」这条设计链路的每一环数一遍, 看断在第几环;
     同时数每秒【攻击按下】与【松开攻击】的次数对比(报障1「攻击不松」)。
  B. 真函数 L2: 把 dt_main 的真实 _roam_enemy_engaged / _far_range_expand_on / _home_has_any
     绑到桩对象上, 喂真面板值(atk1_distance=350)与真机实测坐标, 量出「放大」这道门到底被谁顶住。

跑法: E:\\conda\\envs\\yolo26\\python.exe _dev\\_probe_cross_chain_now.py
"""
import io
import re
import sys

sys.path.insert(0, r"C:\DeskTools_src")

LOG = r"C:\DeskTools_src\debug.log"
ENC = "utf-8"

# ───────────────────────── 真面板值(实测来源) ─────────────────────────
# atk1_distance=350 / atk1_hold=2000 / vital_miss_max=3  ← data/fight_potion_config.json
# 生效寻怪范围: 常规(500,100,20) 放大(1000,300,20)      ← debug.log [紫点] 行 + 面板第二套
# 台间距 route_022: 台2 y82 与 台3 y67 = 15 小地图px; k=16.424 → 246 屏幕px
DT_RNG = 350
K = 16.424
GAP_SCREEN = 15.0 * K

lines = io.open(LOG, encoding=ENC, errors="replace").read().splitlines()
text = "\n".join(lines[-6000:])

print("=" * 78)
print("A. 真机日志: 「放大 → 锁怪 → 跨层」逐环计数 (最后 6000 行)")
print("=" * 78)

ring = [
    ("① 判死+0.5~1.0s无怪→巡游出发(to_opposite)", text.count("阶段=to_opposite")),
    ("② 巡游走到对面(已到对面→放大)", text.count("已到对面")),
    ("③ 放大真的生效(变大/放大并保持)", text.count("放大并保持") + text.count("变大")),
    ("④ 向下/向上切层(cross_down)", text.count("cross_down") + text.count("切下层")),
    ("⑤ 锁到别台怪(状态=cross)", len(re.findall(r"状态=cross", text))),
    ("⑥ 平台复核把坐标交巡路", text.count("[平台复核]")),
    ("⑦ 坐标巡路接目标(巡坐标)", len(re.findall(r"巡坐标", text))),
    ("⑧ 巡游被复位(见怪进攻击范围)", text.count("见怪进攻击范围→巡游复位")),
    ("⑨ 掉台归位接管复位", text.count("掉台归位接管→巡游复位")),
]
for name, n in ring:
    print("  %-42s %d" % (name, n))

print("\n  寻怪范围实际出现过: %s   (台间距换算 %.0f 屏幕px)" % (
    sorted(set(re.findall(r"打怪范围内显示:屏幕 X±(\d+) Y上(\d+)下(\d+)", text))), GAP_SCREEN))

print("\n" + "=" * 78)
print("A2. 每次「巡游出发」之后发生了什么(找复位触发者)")
print("=" * 78)
idx = [i for i, L in enumerate(lines) if "阶段=to_opposite" in L]
for i in idx[-6:]:
    ts = re.match(r"\[(\d\d:\d\d:\d\d)\]", lines[i])
    ts = ts.group(1) if ts else "?"
    nxt = ""
    for j in range(i + 1, min(i + 400, len(lines))):
        if "巡游复位" in lines[j]:
            m2 = re.match(r"\[(\d\d:\d\d:\d\d)\]", lines[j])
            nxt = "复位@%s" % (m2.group(1) if m2 else "?")
            break
    # 复位前最后一条打怪决策(=复位那只怪的身份证据)
    dec = ""
    for j in range(i, max(i - 400, 0), -1):
        if "[打怪决策]" in lines[j]:
            dec = lines[j].split("] ", 1)[-1]
            break
    hit = len(re.findall(r"\[空打\]", "\n".join(lines[i:i + 400])))
    spot = len(re.findall(r"\[空打点\]", "\n".join(lines[i:i + 400])))
    print("  出发@%s %s → %s | 同窗口 空打%d 空打点%d" % (ts, lines[i].split("目标")[-1], nxt, hit, spot))
    if dec:
        print("      复位前最后决策: %s" % dec)

print("\n" + "=" * 78)
print("A3. 报障1「攻击不松」: 每秒【攻击按下】vs【松开】vs dead 输出")
print("=" * 78)
press, rel, ids, deads = {}, {}, {}, {}
for L in lines:
    m = re.match(r"\[(\d\d:\d\d:\d\d)\]", L)
    if not m:
        continue
    s = m.group(1)
    if "[动作] 攻击" in L:
        press[s] = press.get(s, 0) + 1
    if "松攻击" in L or "停攻" in L:
        rel[s] = rel.get(s, 0) + 1
    for i in re.findall(r"编号#(\d+)", L):
        ids.setdefault(s, set()).add(i)
    d = re.search(r"dead=(\d) is_empty=(\d).*?held=(\w+)", L)
    if d:
        deads[s] = (d.group(1), d.group(2), d.group(3))
ks = sorted(press)
print("  时刻        按下  松开  该秒怪编号数  dead/is_empty/held")
for s in ks[-12:]:
    dd = deads.get(s, ("-", "-", "-"))
    print("  %s   %2d    %2d      %2d          %s/%s/%s" % (
        s, press[s], rel.get(s, 0), len(ids.get(s, ())), dd[0], dd[1], dd[2]))
print("  合计: 按下%d次, 松开%d次, held=True 采样次数=%d" % (
    sum(press.values()), sum(rel.values()),
    sum(1 for v in deads.values() if v[2] == "True")))

# ─────────────────────── B. 真函数 L2: 放大这道门 ───────────────────────
print("\n" + "=" * 78)
print("B. 真函数 L2: 顶住「放大」的是哪一道门 (import 真实 dt_main 方法)")
print("=" * 78)
from dt_main import MinimapRouteRecorder as M  # noqa: E402
import combat_logic  # noqa: E402

class B(object):
    pass


def mk(pkt_target, dist, pool_view, round_dmg):
    b = B()
    b._combat_decision_packet = {"target": pkt_target, "dist": dist}
    b._raw_char_pos = (672.0, 508.0)
    b._player_screen_pos = (672.0, 508.0)
    b._pool_view = pool_view
    b._far_persist_expand = False
    b._target_state = type("TS", (), {"round_dmg": round_dmg,
                                      "round_hp": round_dmg})()
    b._get_fight_config = lambda: {"atk1_distance": DT_RNG}
    for n in ("_roam_enemy_engaged", "_home_has_any", "_dt_rng",
              "_far_range_expand_on"):
        setattr(b, n, getattr(M, n).__get__(b))
    return b


CASES = [
    # 真机 23:00:00 复位那一帧: 锁定(535,496) 人物(672,508) dist=137 Y差=12
    ("A 打不到的假怪(无血无伤, 池里没有它)", (535.0, 496.0), 137, [], 0),
    ("B 真怪(本轮有过伤害)",                (535.0, 496.0), 137, [(535, 496)], 1),
    ("C 别层怪(上层 y 差 246px)",            (535.0, 262.0), 300, [(535, 262)], 0),
    ("D 没锁到怪",                            None,           0,  [], 0),
]
print("  %-30s %-9s %-9s %-9s %s" % ("场景", "engaged", "home_has", "放大门", "后果"))
for name, tgt, dist, pool, dmg in CASES:
    b = mk(tgt, dist, pool, dmg)
    eng = b._roam_enemy_engaged()
    home = b._home_has_any()
    exp = b._far_range_expand_on()
    print("  %-30s %-9s %-9s %-9s %s" % (
        name, eng, home, exp,
        "巡游复位+范围回常规" if eng else ("家里有人→不放大" if home else "允许放大(仍需 persist 置位)")))

print("\n  放大唯一开关 _far_range_expand_on = not engaged and _far_persist_expand (dt_main:34157)")
print("  _far_persist_expand=True 只在 到对面/wait_expand/cross_down 里置位 (dt_main:13977/13934/13911)")
print("  → 走不到② 就永远没有③, 没有③ 就锁不到⑤, 锁不到⑤ 就永不触发⑥ —— 闭环在第一环。")
print("  PLATFORM_Y_UP/DOWN=%s/%s  面板攻击距离=%d  台间距=%.0f屏幕px" % (
    combat_logic.PLATFORM_Y_UP, combat_logic.PLATFORM_Y_DOWN, DT_RNG, GAP_SCREEN))
