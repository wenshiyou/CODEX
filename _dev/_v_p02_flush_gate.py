# -*- coding: utf-8 -*-
"""_v_p02_flush_gate.py — P02"见1必清闩门" L2 验证。

抽 dt_main.py 盘上真码(搜 _df_pub_t 起到 [判死清缓存] 清缓存异常止)执行, 不抄写复刻;
用真 target_state.TargetState 驱动"出1→发布→到期→再发布"整链, 验证闩门四条:
G1 新结论发布 + 缓存非空 → 清一次并留一条日志, _dead_flush_pub_t 钉住发布时刻
G2 同一结论保持期内再走 → 不再清、不再写(每结论一次, 不回流风暴清)
G3 同结论期内检测回填了新缓存 → 仍不清(保持期内同结论只一次, 回填归失帧尺/下结论管)
G4 结论到期作废后无新结论 → 不清(pub_t 归零, 门自然关)
G5 驱动出【新】结论 → 再清一次(新时刻 != 旧闩)

运行: & 'G:\\conda\\envs\\yolo26\\python.exe' -X utf8 _dev\\_v_p02_flush_gate.py
"""
import re
import sys
import time

sys.path.insert(0, r'G:\DeskTools_src')

import monster_hub            # noqa: E402
import monster_pipeline       # noqa: E402
import target_state           # noqa: E402

SRC = open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read()

# ---- 抽盘上真码: [2026-11-27 改两拍] 兑现支(空一贞才清)+登记支(出1当贞只登记)是【连续一段】,
#      整段抽出执行 flush() 一次 = 主线过这一门一贞; 连调两次 = 用户要的"空一贞"节奏。
#      清单本体仍在唯一定义 _flush_combat_caches, 本卷不抄写复刻。 ----
_f0 = SRC.index('def _flush_combat_caches(self):')
_f1 = SRC.index('\n    def ', _f0)
_fn_ns = {}
exec(compile(SRC[_f0:_f1], 'dt_main清账函数真码', 'exec'), _fn_ns)
_h = SRC.index("if getattr(self, '_dead_flush_pending', None):")
_i = SRC.index('_df_pub_t = float(self._target_state.dead_pub_t() or 0.0)', _h)
_j = SRC.rindex('\n', 0, _h) + 1
_k = SRC.index("+新怪1贞' if _dd_ph else ''), force=True)", _i)
_k = SRC.index('\n', _k)
_block = SRC[_j:_k]
assert '_dead_flush_pending = (_df_pub_t' in _block and '_dc = self._flush_combat_caches()' in _block \
    and '_dead_flush_pub_t' in _block, 'ABORT: 抽到的块不含兑现支+闩门+登记支'
# 去缩进(兑现支 if 在 8 空格深处), 包成函数, _debug_log 由参数注入
_body = '\n'.join(re.sub(r'^ {8}', '', _ln) for _ln in _block.splitlines())
_code = 'def flush(self, _debug_log):\n' + '\n'.join('    ' + _ln for _ln in _body.splitlines()) + '\n'
_ns = {}
exec(compile(_code, 'dt_main 两拍清账块(兑现+登记)', 'exec'), _ns)
flush = _ns['flush']

LOGS = []


def _debug_log(fmt=None, *a, **kw):
    # 真 _debug_log 带 force= 关键字(判死日志必落盘), 桩须同样接得住
    LOGS.append(str(fmt) % a if a else str(fmt))


def ck(name, ok, got=None):
    print('%s %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok else '  -> %r' % (got,)))
    assert ok, name


class Stub(object):
    pass


Stub._flush_combat_caches = _fn_ns['_flush_combat_caches']   # 盘上真码绑桩(刀C后清账在函数里)


def new_stub(st, hub):
    s = Stub()
    s._target_state = st
    s._monster_hub = hub
    # ↓ [2026-11-27 两拍新增] 兑现支要碰的清锁/撕包/面板蒙板三样, 桩给真容器才验得出
    s._dead_flush_pending = None
    s._dead_flush_pub_t = 0.0
    s._b_lock = (130, 140)
    s._combat_locked_target = (130, 140)
    s._combat_decision_packet = {'seq': 1, 'pub_t': 0.0}
    s._monster_overlay_data = {"monsters": [(100, 100, 160, 180)],
                               "monster_hp_bars": [(1, 2, 3, 4)],
                               "damage_hit_boxes": [(5, 6, 7, 8, 9)],
                               "locked_target": (130, 140), "locked_rect": (100, 90, 160, 100)}
    s._dropped = []
    s._b_lock_drop = lambda reason: (s._dropped.append(reason),
                                     setattr(s, '_b_lock', None),
                                     setattr(s, '_combat_locked_target', None))
    s._vital_last_boxes = [(900, 470, 40, 12)]
    s._vital_miss_count = 4
    s._vital_miss_max = 5
    s._vital_hits_hp = [(900, 470, 40, 12, 1)]
    s._vital_hits_dmg = [(905, 455, 18, 11, 2)]
    s._damage_hit_boxes = [(905, 455, 18, 11, 2)]
    s._hp_last_seen_ms = 123
    s._dmg_last_hit_ms = 456
    return s


def fill_cache(hub, now_ms):
    """给 hub 灌一只连报两贞的怪 + stub 缓存回填(模拟检测写回)。"""
    box = (100, 100, 160, 180, 0.9)
    hub.feed([box], now_ms, px=130, py=140)
    hub.use_table(hub.targets())
    hub.feed([box], now_ms + 37, px=130, py=140)
    hub.use_table(hub.targets())


# ---- 真 TargetState 驱动: 出手后连续无伤害满门限 → 出1并发布 ----
st = target_state.TargetState()
st.set_run(True)
pool = monster_pipeline.MonsterPool()
hub = monster_hub.MonsterHub(pool, st)
pool.set_pool_win(100)

t0 = time.time() * 1000.0
st.feed_monsters([(130, 140, 0.9)], now_ms=t0)     # 立锚点(有怪)
st.note_attack(t0)
st.note_strike(t0, side=1)                          # 打过第一刀 → 开始计空帧
_pub1 = 0.0
for _i2 in range(1, 40):                            # 一直无伤害, 逐轮把帧喂满
    _tnow = t0 + _i2 * 100.0
    st.feed_monsters([(130, 140, 0.9)], now_ms=_tnow)
    st.feed_dmg(now_ms=_tnow, hit=False)
    if st.dead(_tnow) == 1:
        _pub1 = st.dead_pub_t()
        break
ck('前置 出1并发布了结论时刻', _pub1 and float(_pub1) > 0.0, (_pub1,))

s = new_stub(st, hub)
fill_cache(hub, int(t0))
ck('前置 当贞怪表非空', hub.targets() != [], hub.targets())

# ---- G1 出1当贞·第1拍 = 只登记不清 ----
LOGS[:] = []
flush(s, _debug_log)
ck('G1 第1拍只登记(缓存一条没弃/锁没清/包没撕)',
   hub.targets() != [] and s._vital_last_boxes != [] and s._vital_hits_hp != []
   and s._vital_hits_dmg != [] and s._hp_last_seen_ms == 123 and s._dmg_last_hit_ms == 456
   and s._dead_flush_pending is not None and s._dropped == []
   and s._combat_decision_packet is not None, (hub.targets(), s._dead_flush_pending))
ck('G1b 第1拍留一条登记日志', len(LOGS) == 1 and LOGS[0].startswith('[判死清账] 出1当贞'), LOGS)
ck('G1c 闩钉住发布时刻', s._dead_flush_pub_t == float(_pub1), (s._dead_flush_pub_t, _pub1))

# ---- G2 空一贞·第2拍 = 兑现(四族全清 + 清锁 + 撕包 + 面板蒙板当帧置空) ----
LOGS[:] = []
flush(s, _debug_log)
ck('G2 第2拍兑现: 表/血条/伤害/两戳全弃',
   s._vital_last_boxes == [] and s._vital_hits_hp == []
   and s._vital_hits_dmg == [] and s._damage_hit_boxes == []
   and s._hp_last_seen_ms == 0 and s._dmg_last_hit_ms == 0 and s._vital_miss_count == 0,
   (s._vital_last_boxes, s._vital_hits_dmg))
ck('G2b 兑现同帧清锁+撕包', bool(s._dropped) and s._b_lock is None
   and s._combat_locked_target is None and s._combat_decision_packet is None,
   (s._dropped, s._b_lock, s._combat_decision_packet))
ck('G2c 面板蒙板四项当帧空(用户:要看到血条/伤害/锁/红框不见了)',
   s._monster_overlay_data['monster_hp_bars'] == []
   and s._monster_overlay_data['damage_hit_boxes'] == []
   and s._monster_overlay_data['locked_target'] is None
   and s._monster_overlay_data['locked_rect'] is None, s._monster_overlay_data)
ck('G2d 当贞怪框【没】被清(用户:留着当贞的怪)',
   s._monster_overlay_data['monsters'] != [], s._monster_overlay_data['monsters'])
ck('G2e 待清账已注销(不会第二遍清)', s._dead_flush_pending is None, s._dead_flush_pending)
ck('G2f 兑现留两条日志(清账明细+收势), 全带新文案',
   len(LOGS) == 2 and all('[判死清账·空一贞兑现]' in x for x in LOGS), LOGS)

# ---- G3 同结论保持期内再走 → 不再登记不再清(每结论仍只清一次) ----
LOGS[:] = []
_now = t0 + 120.0
ck('G3前置 仍在保持期', st._dead_pub_on(_now) is True, st.dead_pub_t())
flush(s, _debug_log)
ck('G3 同结论二次=零动作(每结论仍只清一次)',
   LOGS == [] and s._dead_flush_pending is None and len(s._dropped) == 1, LOGS)

# ---- G4 同结论期内回填 → 仍不清(保持期内不风暴) ----
fill_cache(hub, int(t0))
LOGS[:] = []
flush(s, _debug_log)
ck('G4 保持期内回填不清(不风暴)', LOGS == [], (hub.targets(), LOGS))

# ---- G5 结论到期作废 → 门关 ----
_expired_t = float(st._dead_pub_t) + target_state.ATTACK_SLOT_MS + 10.0
ck('G5前置 到期后 _dead_pub_on 作废 pub_t',
   st._dead_pub_on(_expired_t) is False and st.dead_pub_t() == 0.0, st.dead_pub_t())
LOGS[:] = []
fill_cache(hub, int(_expired_t))
flush(s, _debug_log)
ck('G5 无结论挂着=不清', hub.targets() != [] and LOGS == [], (hub.targets(), LOGS))

# ---- G6 驱动出新结论 → 再走两拍, 再清一次 ----
_pub2 = 0.0
st.feed_monsters([(130, 140, 0.9)], now_ms=_expired_t)
st.note_attack(_expired_t)
st.note_strike(_expired_t, side=1)
for _i3 in range(1, 40):
    _tnow2 = _expired_t + _i3 * 100.0
    st.feed_monsters([(130, 140, 0.9)], now_ms=_tnow2)
    st.feed_dmg(now_ms=_tnow2, hit=False)
    if st.dead(_tnow2) == 1:
        _pub2 = st.dead_pub_t()
        break
ck('G6前置 新结论已发布(新时刻)', _pub2 and float(_pub2) != float(_pub1), (_pub2, _pub1))
LOGS[:] = []
flush(s, _debug_log)
ck('G6a 新结论第1拍=只登记', s._dead_flush_pending is not None and hub.targets() != []
   and s._dead_flush_pub_t == float(_pub2), (s._dead_flush_pending, s._dead_flush_pub_t))
LOGS[:] = []
flush(s, _debug_log)
ck('G6b 新结论第2拍=兑现清一次', hub.targets() == [] and s._dead_flush_pending is None
   and len(LOGS) == 2, (hub.targets(), LOGS))

print('\n== 抽到的盘上真码(执行体) ==')
print(_code)
print('ALL PASS')
