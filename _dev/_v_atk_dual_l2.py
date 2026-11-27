# -*- coding: utf-8 -*-
"""刀16-A 攻击双源(attacking = 自报账A ∧ 真实按键B) L2 验证卷。

抽盘上真实 target_state.TargetState 执行(非复刻), 纯逻辑用显式毫秒戳喂。
验收对齐用户两句原话:
  「锁了不打是打怪的事」→ 死锁场景(账本没清/键其实没按)必须让 attacking 落回假;
  「监控要稳和准, 不要正常打怪就去介入了」→ 正常点按/按住全程 0 次分歧, 一次都不许触发处置。
"""
import sys
import importlib

sys.path.insert(0, r'G:\DeskTools_src')
target_state = importlib.import_module('target_state')
SLOT = target_state.ATTACK_SLOT_MS

results = []


def chk(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print('[%s] %s %s' % ('PASS' if cond else 'FAIL', name, detail))


def mk():
    st = target_state.TargetState()
    st._running = True
    return st


def pair(st, t):
    """返回 (在打, A, B, 取源, 分歧ms)"""
    return st.attacking_pair(t)


# ============ A 外部没喂 B 的数据: 逐位等于旧口径, 不凭空收紧 ============
st = mk()
st.note_attack(5000.0)
_on, _a, _b, _src, _dg = pair(st, 5000.0)
chk('A1 无B数据→B=None 取源none', _b is None and _src == 'none', 'b=%s src=%s' % (_b, _src))
chk('A2 无B数据→_on 逐位等于 A', _on is True and _a is True, 'on=%s a=%s' % (_on, _a))
chk('A3 无B数据→不算分歧(不误介入)', _dg == 0.0, 'dg=%s' % _dg)
chk('A4 无B数据且没出手→假(同旧)', pair(mk(), 5000.0)[0] is False, '')

# ============ B 死锁场景(今天真机): 账本每帧空刷, 键其实早没按 ============
#   ★必须【每帧都读 pair】才攒得出分歧时长——_disagree_t 由连续读取推进,
#     真机正是这样: dt_main 44879 段每贞必过 attacking_pair()(若某帧不读, 计时就停)。
st = mk()
st.note_key(1000.0, up=False)              # 1000ms 前真按过一次(所以 hold 账本才非空)
st.note_attack(1000.0)
_last = None
_max_dg = 0.0
for t in range(1000, 5001, 20):            # 账本没清 → 每帧无条件刷 note_attack + 每帧对账
    st.note_attack(float(t))
    _last = pair(st, float(t))
    _max_dg = max(_max_dg, _last[4])
_on, _a, _b, _src, _dg = _last
chk('B1 脏账本→A 恒真(病根复现)', _a is True, 'a=%s' % _a)
chk('B2 真键早没按→B 假', _b is False and _src in ('inject', 'phys'), 'b=%s src=%s' % (_b, _src))
chk('B3 双源拉回→attacking 落假(解冻有腿可解)', _on is False, 'on=%s' % _on)
chk('B4 分歧连续攒满一整槽→够触发处置门槛', _max_dg >= SLOT and _dg >= SLOT,
    'max=%.0f last=%.0f slot=%.0f' % (_max_dg, _dg, SLOT))

# ============ C 正常点按打怪: 每刀都有真按键, 全程零分歧 ============
st = mk()
max_dg = 0.0
for base in range(0, 3000, 250):           # 250ms 一刀, 连打 3 秒
    tt = 5000.0 + base
    st.note_key(tt, up=False)              # _inject_key 真按下
    st.note_attack(tt)                     # 自报账同刻
    for k in range(0, 250, 20):            # 逐帧推进(含两刀之间的缝隙)
        tn = tt + k
        _on, _a, _b, _src, _dg = pair(st, tn)
        max_dg = max(max_dg, _dg)
        if _dg >= SLOT:
            break
chk('C1 正常点按3秒→分歧从未达一整槽(不误介入)', max_dg < SLOT, 'max_dg=%.0f' % max_dg)
chk('C2 正常点按→attacking 为真(没被打断)', _on is True, 'on=%s' % _on)

# ============ D 正常按住打怪: 物理档每帧压着 ============
st = mk()
st.note_attack(5000.0)
st.note_key(5000.0, up=False)              # 注入档按下
dg_d = []
for k in range(0, 1200, 20):               # 按住 1.2 秒, 每帧物理实扫都查到压着
    tn = 5000.0 + k
    st.note_key(tn, up=False, physical=True, trust=True)
    st.note_attack(tn)
    _on, _a, _b, _src, _dg = pair(st, tn)
    dg_d.append(_dg)
chk('D1 按住1.2秒→取源走 phys 实扫', _src == 'phys', 'src=%s' % _src)
chk('D2 按住→attacking 恒真', _on is True and all(x is True for x in [pair(st, 6200.0)[0]]), '')
chk('D3 按住全程零分歧', max(dg_d) == 0.0, 'max=%s' % max(dg_d))

# ============ E post 模式: 物理态不采信, 自动退注入档 ============
st = mk()
st.note_attack(5000.0)
st.note_key(5000.0, up=False)                        # 注入档按下(post 也能登记)
st.note_key(5000.0, up=True, physical=True, trust=False)   # 物理查不到且不可信
_on, _a, _b, _src, _dg = pair(st, 5050.0)
chk('E1 post模式→取源退 inject', _src == 'inject', 'src=%s' % _src)
chk('E2 post模式→真按下被认到→在攻击', _on is True, 'on=%s' % _on)
chk('E3 post模式正常打→零分歧(不误介入)', _dg == 0.0, 'dg=%s' % _dg)
st2 = mk()
st2.note_attack(5000.0)
st2.note_key(5000.0, up=True, physical=True, trust=False)   # post + 没登记过按下
chk('E4 post且无按下记录→B=None 退A(不硬判假)', pair(st2, 5050.0)[2] is None, '')

# ============ F 两刀真停止: A 与 B 同槽对称, 一起落假 ============
st = mk()
st.note_key(5000.0, up=False)
st.note_attack(5000.0)
fa = [pair(st, 5000.0 + k)[0] for k in (100, 290, 310, 400)]
chk('F1 停手后 A/B 同槽一起落假(无长分歧)', fa == [True, True, False, False], str(fa))
_dg_after = pair(st, 5310.0)[4]
chk('F2 一起过期→不产生分歧时长', _dg_after == 0.0, 'dg=%s' % _dg_after)

# ============ G 喂戳倒挂(数据比本地钟新)不得误判成没攻击 ============
st = mk()
st.note_key(6000.0, up=False)
st.note_attack(6000.0)
_on, _a, _b, _src, _dg = pair(st, 5900.0)     # now 比按键时刻还旧 100ms
chk('G1 倒挂→A 真(同旧口径)', _a is True, 'a=%s' % _a)
chk('G2 倒挂→B 真(钳真, 不误判没按)', _b is True, 'b=%s' % _b)
chk('G3 倒挂→零分歧(不误介入)', _dg == 0.0, 'dg=%s' % _dg)

# ============ H 处置后从零重测 ============
st = mk()
st.note_attack(9000.0)
st.note_key(1000.0, up=False)
st.attacking_pair(9100.0)                     # 先攒出分歧
st.reset_attack_clock()
_on, _a, _b, _src, _dg = pair(st, 9200.0)
chk('H1 归零后→A假 B无数据 取源回到none(时刻族全清)', _a is False and _b is None and _src == 'none',
    'a=%s b=%s src=%s' % (_a, _b, _src))
chk('H2 归零后→attacking假+分歧清零', _on is False and _dg == 0.0, 'on=%s dg=%s' % (_on, _dg))
st.note_key(9300.0, up=False)
st.note_attack(9300.0)
chk('H3 归零后能重新测起来(没锁死)', pair(st, 9300.0)[0] is True, '')

# ============ I 对外唯一口径: attacking 必须 == attacking_pair[0] ============
st = mk()
st._now_ms = 5000.0
st.note_key(5000.0, up=False)
st.note_attack(5000.0)
chk('I1 attacking 与 pair[0] 同值', st.attacking == st.attacking_pair()[0],
    'att=%s pair=%s' % (st.attacking, st.attacking_pair()[0]))
st._now_ms = 8000.0
st.note_attack(8000.0)                        # 只脏刷账本
chk('I2 attacking 单一口径已含B(账本脏→假)', st.attacking is False, 'att=%s' % st.attacking)

# ============ J 准入闭环: hold 账本非空 ⇒ 必有过真按下 ⇒ B 可用(不会退A漏治) ============
#   为什么这条必须单独验: 若 B 在无按下记录时返回 None 退 A, 死锁场景就治不动。
#   闭环在于"按住账本 _atk_hold_vk 只能由真按下建立"(dt_main 46715/46732 起手放行里设),
#   而任何真按下都过 _inject_key → 注入档必留痕, 故脏账本场景 B 一定有数据可判。
st = mk()
st.note_key(1000.0, up=False)        # 真按下过一次(建立 hold 账本的那一下)
st.note_attack(5000.0)               # 之后账本没清, 每帧空刷到这里
_j = pair(st, 5000.0)
chk('J1 脏账本场景 B 有数据(非None不退A)', _j[2] is False, 'b=%s src=%s' % (_j[2], _j[3]))
chk('J2 脏账本场景 attacking 落假', _j[0] is False, 'on=%s' % _j[0])

print('\n===== 结果: %d 项, 失败 %d =====' % (len(results), sum(1 for _, ok, _ in results if not ok)))
sys.exit(1 if any(not ok for _, ok, _ in results) else 0)
