# -*- coding: utf-8 -*-
"""_v_dead_cache_l2.py — 判死"见1必清一次全部缓存框"落点 L2 验证。

抽 dt_main.py 盘上真码(_dead_flush_pub_t 闩后那段 try/except, 2026-11-25 P02 起在两腿分流前)执行, 不抄写复刻;
对象用真模块实例: monster_pipeline.MonsterPool + monster_hub.MonsterHub + target_state.TargetState。

断言:
A 出1当帧: 当贞怪表清空(池已无跨帧户口—11-25 两贞准入撤销) + 血条缓存框清空 + 血条失帧计数归零
B 日志取现场实测数值(弃了几只框/几根血条/失帧几贞)
C 两份都空时再走一次=一个字不写(不多刷日志)
D 清完后 真怪靠【当帧检出】重新进表(旧框不零留宿; 11-25 一贞口径)

运行: & 'G:\\conda\\envs\\yolo26\\python.exe' -X utf8 _dev\\_v_dead_cache_l2.py
"""
import re
import sys
import time

sys.path.insert(0, r'G:\DeskTools_src')

import monster_hub            # noqa: E402
import monster_pipeline       # noqa: E402
import target_state           # noqa: E402

SRC = open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read()

# ---- 抽盘上真码: [2026-11-25 刀C] 清单已收唯一定义 _flush_combat_caches;
#      本卷=函数体真码绑桩 + 判死段调用/日志段真码组装执行, 仍不抄写复刻 ----
_f0 = SRC.index('def _flush_combat_caches(self):')
_f1 = SRC.index('\n    def ', _f0)
_fn_ns = {}
exec(compile(SRC[_f0:_f1], 'dt_main清账函数真码', 'exec'), _fn_ns)
_i = SRC.index('_dc = self._flush_combat_caches()')
_j = SRC.rindex('try:', 0, _i)
_k = SRC.index('[判死清账] 清缓存异常', _i)
_k = SRC.index('\n', _k)
_block = SRC[_j:_k]
assert '_dc = self._flush_combat_caches()' in _block and '[判死清账·空一贞兑现]' in _block, 'ABORT: 抽到的块不含调用+日志'
# 去缩进(块在12空格深处), 包成函数, _debug_log 由参数注入
_body = '\n'.join(re.sub(r'^ {12}', '', _ln) for _ln in _block.splitlines())
_code = 'def drop(self, _debug_log):\n' + '\n'.join('    ' + _ln for _ln in _body.splitlines()) + '\n'
_ns = {}
exec(compile(_code, 'dt_main收势清缓存块', 'exec'), _ns)
drop = _ns['drop']

LOGS = []


def _debug_log(fmt=None, *a, **kw):
    # 真 _debug_log 带 force= 关键字(判死日志必落盘), 桩须同样接得住
    LOGS.append(str(fmt) % a if a else str(fmt))


def ck(name, ok, got=None):
    print('%s %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok else '  -> %r' % (got,)))
    assert ok, name


def new_hub():
    pool = monster_pipeline.MonsterPool()
    st = target_state.TargetState()
    hub = monster_hub.MonsterHub(pool, st)
    pool.set_pool_win(100)
    st.set_run(True)
    return pool, st, hub


class Stub(object):
    pass


Stub._flush_combat_caches = _fn_ns['_flush_combat_caches']   # 盘上真码绑桩(刀C后清账在函数里)


def new_stub(hub):
    s = Stub()
    s._monster_hub = hub
    s._vital_last_boxes = [(900, 470, 40, 12), (960, 476, 40, 12)]   # 血条缓存框(跨贞残留)
    s._vital_miss_count = 3                                          # 已记3贞没命中
    s._vital_miss_max = 5
    s._vital_hits_hp = [(900, 470, 40, 12, 1)]                       # 血条命中框
    s._vital_hits_dmg = [(905, 455, 18, 11, 2), (930, 460, 18, 11, 3)]  # 伤害数字命中框
    s._damage_hit_boxes = [(900, 470, 40, 12, 1), (905, 455, 18, 11, 2)]
    # B线程在读的两项: 2026-11-25 深夜用户第三次拍板「输出1后清所有缓存」后并入弃账清单,
    # 断言从"未被动"翻为"已弃"(P03 边界撤销; 病根"每帧清"已由 P01/P02 闩拆掉, 一次结论只清一次)。
    s._vital_hp_boxes = [(777, 777, 30, 8)]
    s._hp_last_seen_ms = 123456789
    s._vital_dmg_hit_ms = 123456780
    s._dmg_last_hit_ms = 123456770
    # ★[2026-11-25 第四轮P03] _dmg_scan_hit_recent 系本卷 stub 自造死名(全仓0代码), 空断言已删。
    s._inplace_dmg_latch_ms = 123456700.0
    return s


_box = (100, 100, 160, 180, 0.9)     # 一只怪: 中心(130,140)
_now = int(time.time() * 1000)

pool, st, hub = new_hub()
# 11-25 两贞准入撤销: 当帧检出当帧进表(一次 feed 即可, 第二次照旧覆盖不破坏场景)
hub.feed([_box], _now, px=130, py=140)
hub.use_table(hub.targets())
hub.feed([_box], _now + 370, px=130, py=140)
hub.use_table(hub.targets())
ck('前置 当帧检出即在表(11-25 一贞口径)', len(hub.targets()) == 1, hub.targets())

s = new_stub(hub)
LOGS[:] = []
drop(s, _debug_log)

ck('A1 当贞怪表清空', hub.targets() == [], hub.targets())
ck('A2 池户口字段已随两贞准入撤销退场(11-25 用户"一贞就锁"), 池无跨帧状态',
   not hasattr(pool, '_prev') and not hasattr(pool, '_prev_seq') and not hasattr(pool, '_seq'),
   (hasattr(pool, '_prev'), hasattr(pool, '_prev_seq'), hasattr(pool, '_seq')))
ck('A3 血条缓存框清空', s._vital_last_boxes == [], s._vital_last_boxes)
ck('A4 血条失帧计数归零', s._vital_miss_count == 0, s._vital_miss_count)
ck('A5 血条命中框清空', s._vital_hits_hp == [], s._vital_hits_hp)
ck('A6 伤害命中框清空', s._vital_hits_dmg == [], s._vital_hits_dmg)
ck('A7 伤害色块表清空', s._damage_hit_boxes == [], s._damage_hit_boxes)
# ★[2026-11-25 第四轮P03] 两 0 读方存活记忆戳并入弃账清单(收势闩批下后, 一次结论只清一次)。
ck('A8 存活记忆两戳随收势弃账=0',
   s._hp_last_seen_ms == 0 and s._dmg_last_hit_ms == 0, (s._hp_last_seen_ms, s._dmg_last_hit_ms))
ck('X1 判活读用血条框已弃(2026-11-25深夜拍板"输1清所有缓存", P03边界撤销)',
   s._vital_hp_boxes == [], s._vital_hp_boxes)
ck('X2 判活读用伤害时刻已弃(同拍板; 死戳分家史见A8)',
   s._vital_dmg_hit_ms == 0, s._vital_dmg_hit_ms)
ck('X3 原地打怪伤害闩锁未被动(用户未点名, 封存)', s._inplace_dmg_latch_ms == 123456700.0, s._inplace_dmg_latch_ms)
ck('B 日志取现场实测数值(门面拷贝1/血条2/失帧3/门限5/血条命中1/伤害2/色块2/判活框1/伤刻)',
   len(LOGS) == 1 and '弃怪表门面拷贝1' in LOGS[0] and '弃血条缓存2(失帧3/5)' in LOGS[0]
   and '弃血条命中1' in LOGS[0] and '弃伤害2(色块2)' in LOGS[0]
   and '弃判活读用血条框1' in LOGS[0] and '弃存活记忆戳(血条123456789 伤害123456770)' in LOGS[0], LOGS)

# ---- C 两份都空 → 仍留一条兑现痕(2026-11-27 有意改: 用户"我要看到清了号", 没东西清也要能
#      在日志里认出兑现发生过); 待清账兑现即注销, 每场判死最多一条, 不回流每帧风暴(见 G3/G4) ----
LOGS[:] = []
drop(s, _debug_log)
ck('C 无东西可清时只留一条兑现痕(不每帧刷)',
   len(LOGS) == 1 and '缓存本已空' in LOGS[0], LOGS)

# ---- D 旧框不留宿: 清完后同一只框靠【当帧检出】重新挣位(11-25 起不再需连报两贞) ----
hub.feed([_box], _now + 740, px=130, py=140)
hub.use_table(hub.targets())
ck('D1 清后首帧喂入=当帧即进表(一贞可锁口径)', len(hub.targets()) == 1, hub.targets())
hub.feed([_box], _now + 1110, px=130, py=140)
hub.use_table(hub.targets())
ck('D2 后续帧照旧当帧覆盖', len(hub.targets()) == 1, hub.targets())

# ---- E 只有伤害命中框挂着(表/血条缓存都空) → 仍要清、仍要写一条 ----
pool2, st2, hub2 = new_hub()
s2 = new_stub(hub2)
s2._vital_last_boxes = []
s2._vital_hits_hp = []
LOGS[:] = []
drop(s2, _debug_log)
ck('E1 只剩伤害命中框也清', s2._vital_hits_dmg == [] and s2._damage_hit_boxes == [],
   (s2._vital_hits_dmg, s2._damage_hit_boxes))
ck('E2 这种情况也留一条实测日志', len(LOGS) == 1 and '弃怪表门面拷贝0' in LOGS[0]
   and '弃伤害2(色块2)' in LOGS[0], LOGS)

print('\n== 抽到的盘上真码(执行体) ==')
print(_code)
print('ALL PASS')
