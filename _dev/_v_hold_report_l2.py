# -*- coding: utf8 -*-
# ★[2026-11-22 两刀·刀一 L2] 出手自报挂回按键状态(_combat_tick 入口看门狗)。
# 预期现象(动手前写的): 21:41 型现场(决策切走、出手段不执行、攻击键仍按住)下,
#   判死账不再断流, 无血伤满5贞当帧出1, 唯一出口抬键; 松手后不再刷账、不误出1。
# 本套=静态接线核(挂点在首return之前/旧刷账物理删/只认1不认别的) + 行为核(摘掉真模块跑)。
import io, sys
sys.path.insert(0, r'G:\DeskTools_src')
import target_state as TS

DT = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf8').read()
FAILS = []
def ck(name, cond):
    print(('OK   ' if cond else 'FAIL ') + name)
    if not cond:
        FAILS.append(name)

# --- 锚: 取 _combat_tick 函数体(边界=下一个"恰好4空格缩进的def"，不误撞函数内嵌def) ---
import re as _re
i = DT.index('    def _combat_tick(self):')
m_b = _re.search(r'\n    def ', DT[i + 10:])
FN = DT[i: i + 10 + m_b.start()]
# H1 看门狗四要素齐全: 按住态读自己账本→刷note_attack→问dead→走唯一抬键出口
seg = FN[FN.index("now = time.time() * 1000"):FN.index("2026-11-07 用户")]
ck('H1 入口看门狗四要素(按住账本→note_attack→dead→_release_all_attack_keys)',
   "if getattr(self, '_atk_hold_vk', None) is not None:" in seg
   and 'self._target_state.note_attack(now)' in seg
   and 'self._target_state.dead(now)' in seg
   and 'self._release_all_attack_keys(' in seg)
# H2 挂点在首条 return 之前(每贞必经, 后面无论从哪里return都已先记过账)
m_r = _re.search(r'\n {8,}return[ \n]', FN)
ck('H2 看门狗位于 _combat_tick 首条 return 之前(每贞必经)',
   m_r is not None and FN.index('note_attack(now)') < m_r.start())
# H3 只认1: 松手条件里不掺对象/锁/射程/别的键(出口调用行除kind文案外无条件后缀)
_rline = [ln for ln in FN.splitlines() if '_release_all_attack_keys(' in ln][0]
ck('H3 见1松手不带第二条件(只认1)',
   'if' not in _rline.replace('_target_state', '').split('_release_all_attack_keys(')[0][-6:])
# H4 旧刷账物理删除: 出手段按住段里不再出现那笔(全文件 note_attack(now) 恰4处: 入口/跳高打/群攻/起手)
ck('H4 出手段旧刷账已删, dt_main note_attack(now) 调用点=4',
   DT.count('self._target_state.note_attack(now)') == 4
   and '# ★[2026-11-12 血伤时间门] 按住攻击期间每帧刷新攻击时刻' not in DT)
# H5 异常不静默: 看门狗外面那层 except 带现场文案
ck('H5 看门狗异常留痕(不静默吞)', '[按住刷账]' in seg and 'except Exception' in seg)

# --- 行为核: 用真 target_state 复演"入口看门狗"这笔接线 ---
T0 = 1_700_000_000_000.0
# W1 按住态(模拟入口每帧刷账)+无血伤 → 满5贞当帧出1(接线后的现场走向)
ts = TS.TargetState(); ts.set_run(True); ts.set_miss_max(5)
t = T0; first1 = None
while t < T0 + 2000 and first1 is None:
    ts.note_attack(t)                        # = 入口看门狗: 键按住每帧刷
    ts.note_strike(t)                        # = 出手段首刀钉锚(已有锚自动no-op; 只有note_attack不开账)
    nt = t + 100.0
    ts.feed_monsters([], now_ms=nt); ts.feed_hp([], nt); ts.feed_dmg(now_ms=nt, dmg_boxes=[])
    if ts.dead(nt) == 1:
        first1 = int(nt - T0)
    t = nt
ck('W1 按住+无血伤: ≤700ms 内判死出1(真模块行为)', first1 is not None and first1 <= 700)
# W2 真实现场次序: 入口看门狗见1立刻松手=按住账本_atk_hold_vk清空, 之后不再刷账;
# 断刷>1秒后 _in_dead_watch 关死→is_empty=False→dead 收回 0(防"没按也喊停"误伤)。
# ★不在这里再 note_strike/note_attack——刷了就不是松手了。
while t < T0 + 2000:
    nt = t + 100.0
    ts.feed_monsters([], now_ms=nt); ts.feed_hp([], nt); ts.feed_dmg(now_ms=nt, dmg_boxes=[])
    t = nt
ck('W2 出1后松手(停止刷账)断满1秒 dead 收回=0', ts.dead(t + 100.0) == 0)
# W3 反向证据: 期间有血伤 → 续命不出1(接线不破坏"有血伤继续打")
ts3 = TS.TargetState(); ts3.set_run(True); ts3.set_miss_max(5)
t = T0; out1 = False
for k in range(8):
    ts3.note_attack(t)
    ts3.note_strike(t)                       # 开账(反证要有真计贞压力, 不是空账空转)
    nt = t + 100.0
    ts3.feed_monsters([], now_ms=nt)
    ts3.feed_hp([(100, 100, 30, 8)], nt)     # 当贞有血条(喂入处已筛过的口径)
    if ts3.dead(nt) == 1:
        out1 = True
    t = nt
ck('W3 有血伤续命: 8贞不出1(只治空打不误伤正打)', not out1)

print('---')
print('FAILS=%d' % len(FAILS))
sys.exit(1 if FAILS else 0)
