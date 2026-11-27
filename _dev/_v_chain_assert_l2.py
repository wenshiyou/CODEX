# -*- coding: utf-8 -*-
"""_v_chain_assert_l2.py — 刀16-B「断言式定责日志」L2 验证（2026-11-26 改版）。

★本轮口径(用户原话):「缩小一点监控范围, 就只管锁了怪不打怪、怪表有怪不锁的, 这二个问题;
  把上下梯子前后给单独拿出来, 不用来适配这个机制; 坐标巡路时也单独拿出来」
所以本卷验两件事: (1) 两条断言本身准不准; (2) 划出的时段是不是【整段划出去】而不是挂豁免 if。

抽 combat_core.py 盘上真码执行(不抄写复刻):
  块起点 = '# ★★[2026-11-26 刀16-B·断言式定责日志]'  块终点 = '[链路断言] 只读取证异常' 行尾
尺全用真模块: combat_logic.lock_tol()(实测 100,100) + combat_core.STALL_LOCK_MS(真常量)。

运行: & 'G:\\conda\\envs\\yolo26\\python.exe' -X utf8 _dev\\_v_chain_assert_l2.py
"""
import re
import sys
import time

sys.path.insert(0, r'G:\DeskTools_src')

import combat_logic           # noqa: E402  真尺
import combat_core            # noqa: E402  真常量(不成环: 它只 import combat_logic)
import target_state           # noqa: E402  真目标态

SRC = open(r'G:\DeskTools_src\combat_core.py', encoding='utf-8').read()

# ---- 抽盘上真码 ----
_a = SRC.index('# ★★[2026-11-26 刀16-B·断言式定责日志]')
_b = SRC.index('[链路断言] 只读取证异常', _a)
_b = SRC.index('\n', _b)
_block = SRC[_a:_b]
_body = '\n'.join(re.sub(r'^ {8}', '', _ln) if _ln.strip() else _ln
                  for _ln in _block.splitlines())
_code = ('def run(self, merged, _dl, now_ms, combat_logic, _debug_log):\n'
         + '\n'.join('    ' + _ln for _ln in _body.splitlines()) + '\n')
_ns = {'time': time,
       # ★必须注入模块级真名: exec 出来的函数 globals 是个空 dict, 块内引用 STALL_LOCK_MS/time
       #   会 NameError, 而那块自己有 except 兜底 → 静默吞掉 → "该报的一条不报"看起来全绿。
       #   上一版就是这个坑(7 项红, 全是 nostrike 侧), 故下面 T8 把"块内不许有异常留痕"做成硬断言。
       'STALL_LOCK_MS': combat_core.STALL_LOCK_MS,
       'random': __import__('random')}
exec(compile(_code, 'combat_core链路断言真码', 'exec'), _ns)
_run = _ns['run']
_DBG_LOG = []


def _DBG(*a, **k):
    if a and isinstance(a[0], str):
        _DBG_LOG.append(a[0])


WATCH = combat_core.STALL_LOCK_MS       # 真常量, 卷内不自造毫秒数
results = []


def chk(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print('[%s] %s %s' % ('PASS' if cond else 'FAIL', name, detail))


def R(s, merged, _dl, now):
    _run(s, merged, _dl, now, combat_logic, _DBG)


class Stub(object):
    """只收集上报, 绝不真发键。字段全用生产真名, 缺一个就会被 getattr 兜成默认值(测不出)。"""

    def __init__(self, lk, ts, lock_t=0, strike=0, climb='none', goal=None,
                 arrived=None, hold=0):
        self._b_lock = lk
        self._target_state = ts
        self._b_lock_time = lock_t
        self._combat_first_strike_time = strike
        self._climb_state = climb
        self._roam_goal_ext = goal
        self._roam_arrived_goal = arrived
        self._mv_roam_block_t = hold
        self.hits = []

    def _rlog_throttle(self, key, msg, interval_ms=700, color=None, log='combat'):
        self.hits.append(key)
        return True


def mk_ts(attacking, is_empty, srcA=None, srcB=None):
    ts = target_state.TargetState()
    _A = attacking if srcA is None else srcA
    _B = None if srcB is None else srcB
    type(ts).attacking = property(lambda s: attacking)
    type(ts).is_empty = property(lambda s: is_empty)
    ts.attacking_pair = lambda now_ms=None: (
        attacking, _A, _B, ('phys' if _B is not None else 'none'), 0.0)
    return ts


BOX = (800, 400, 860, 440)                  # 与锁点无关的远处怪框
_LK = (475, 442)


def near_box(lk):
    dx, dy = combat_logic.lock_tol()
    return (int(lk[0] - dx // 2), int(lk[1] - 40 - dy), int(lk[0] + dx // 2), int(lk[1]))


FAR = (1048, 385, 1108, 425, 0.8)           # 关联窗外的框
_OLD = 'chain_deadlock'
_OLD2 = 'chain_boxmiss'
N = 1_700_000_000_000                        # 固定基准毫秒(全场景同基准, 不碰墙钟)

# ================= 结构断言 =================
chk('T1 只剩两条上报口(旧 deadlock/boxmiss 已整条拆净)',
    'chain_nostrike' in _block and 'chain_nolock' in _block
    and _OLD not in _block and _OLD2 not in _block, '')
chk('T2 时段划出四条齐(cross/dest/爬梯相位/接管窗)',
    "'cross'" in _block and "'dest'" in _block and '_climb_state' in _block
    and '_mv_roam_block_t' in _block, '')
# ★本轮最重要的一条: 巡怪(GOAL_MON)也会写 _roam_goal_ext, 不限定 dest 会让监控全程哑火
chk('T3 O2 必须限定 kind==dest(否则巡怪被当成坐标巡路, 机制自废)',
    "_g7[0] == 'dest'" in _block, '')
chk('T4 出手/锁龄取现成真源, 不再吃决策包快照 _fb',
    '_b_lock_time' in _block and '_combat_first_strike_time' in _block and '_fb' not in _block, '')
chk('T5 该打档按 state 认 cast+slope(只认 tier==in 会漏跳高怪)',
    "in ('cast', 'slope')" in _block, '')
_assign = re.findall(r'^\s*self\.[A-Za-z_]\w*\s*=', _block, re.M)
chk('T6 零副作用: 块内不得有任何 self.x= 赋值', not _assign, str(_assign))
_danger = re.findall(r'set_b_lock_enabled|_release_all_attack_keys|_inject_key|clear_goal|_stop_random',
                     _block)
chk('T7 零副作用: 不得调用发键/清锁/清目标/停止口', not _danger, str(_danger))

# ================= 断言A 锁了不打 =================
_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100)
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('A 射程内锁满3秒未出刀→报nostrike', _s.hits == ['chain_nostrike'], str(_s.hits))

_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100, strike=N - 500)
R(_s, [near_box(_LK) + (0.9,)], {'state': 'cast', 'tier': 'in'}, N)
chk('B 正常打怪(已出刀)→零上报(不误伤)', _s.hits == [], str(_s.hits))

# ★本轮改进点: 旧版要求"当贞无框"才报, 于是"框就在眼前却不打"永远抓不到
_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100)
R(_s, [near_box(_LK) + (0.9,)], {'state': 'cast', 'tier': 'in'}, N)
chk('C 有对齐框却不打→照报(旧版这类必漏)', _s.hits == ['chain_nostrike'], str(_s.hits))

_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100)
R(_s, [FAR], {'state': 'slope', 'tier': 'slope'}, N)
chk('D 跳高档(射程内站定跳打)同样算该打', _s.hits == ['chain_nostrike'], str(_s.hits))

_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100)
R(_s, [FAR], {'state': 'pursue', 'tier': 'out'}, N)
chk('E 射程外走近没出手→零报(用户:只能在攻击范围内的)', _s.hits == [], str(_s.hits))

_s = Stub(_LK, mk_ts(True, False), lock_t=N - (WATCH - 100))
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('F 锁龄未满3秒→零报(刚锁上给决策时间)', _s.hits == [], str(_s.hits))

_s = Stub(_LK, mk_ts(False, True, srcA=True, srcB=False), lock_t=N - WATCH - 100)
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('G 账本脏但对外已被双源压假→仍报(不被16-A解药遮蔽)', _s.hits == ['chain_nostrike'], str(_s.hits))

# ================= 时段划出 =================
_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100, climb='to_ladder')
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('H 上梯【前】朝梯走→整段不参与(用户:上下梯子前后别算)', _s.hits == [], str(_s.hits))

_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100, climb='climbing')
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('I 爬梯期间→整段不参与', _s.hits == [], str(_s.hits))

_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100, climb='none',
          goal=('dest', (60.0, 40.0), '巡坐标'))
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('J 坐标巡路在途→整段不参与', _s.hits == [], str(_s.hits))

# ★★最关键的防自废项: 巡怪也在写同一个字段, 绝不能被 J 那条一起划走
_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100, climb='none',
          goal=('monster', (60.0, 40.0), '锁怪'))
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('K 巡怪(GOAL_MON)在途→必须照报(否则机制全程哑火)', _s.hits == ['chain_nostrike'], str(_s.hits))

# 已到点的 dest 目标(留着没清)不该继续挡住监控
_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100, climb='none',
          goal=('dest', (60.0, 40.0), '巡坐标'), arrived=(60.0, 40.0))
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('L dest 已到点→放开(不永久豁免)', _s.hits == ['chain_nostrike'], str(_s.hits))

_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100, climb='none', hold=N + 500)
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('M 落地接管保持那一秒→不参与(给重扫重锁留时间)', _s.hits == [], str(_s.hits))

_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100, climb='none', hold=N - 500)
R(_s, [FAR], {'state': 'cast', 'tier': 'in'}, N)
chk('N 接管窗过期→放开(不永久豁免)', _s.hits == ['chain_nostrike'], str(_s.hits))

_s = Stub(_LK, mk_ts(True, False), lock_t=N - WATCH - 100, climb='none')
R(_s, [FAR], {'state': 'cross', 'tier': 'cross'}, N)
chk('O 跨台档(丢坐标去巡路)→不参与', _s.hits == [], str(_s.hits))

# ================= 断言B 有怪不锁 =================
_s = Stub(None, mk_ts(False, True), climb='none')
R(_s, [BOX + (0.9,)], {'state': 'pursue', 'tier': 'out'}, N)
chk('P 无锁+当贞有怪→报nolock', _s.hits == ['chain_nolock'], str(_s.hits))

_s = Stub(None, mk_ts(False, True), climb='none', goal=('dest', (60.0, 40.0), '巡坐标'))
R(_s, [BOX + (0.9,)], {'state': 'cross', 'tier': 'cross'}, N)
chk('Q 无锁但正走坐标巡路→不参与(丢坐标去巡路是正常)', _s.hits == [], str(_s.hits))

_s = Stub(None, mk_ts(False, True), climb='none')
R(_s, [], {'state': 'idle', 'tier': None}, N)
chk('R 无锁且当贞没怪→零报(没怪不锁是正常)', _s.hits == [], str(_s.hits))

_s = Stub(None, mk_ts(False, True), climb='climbing')
R(_s, [BOX + (0.9,)], {'state': 'cast', 'tier': 'in'}, N)
chk('S 爬梯中有怪没锁→不参与(梯上本就不锁)', _s.hits == [], str(_s.hits))

# ================= 尺同源 =================
chk('T 时限用真常量 STALL_LOCK_MS(卷内不自造毫秒)',
    'STALL_LOCK_MS' in _block and WATCH == 3000, 'WATCH=%d' % WATCH)
# ★U 跨文件对账(2026-11-26 选甲收口后升级): 时限只能有 combat_core 一处定义, dt_main 那个
#   0 引用尸体必须已删净 —— 只查单文件的"唯一"是假唯一(本轮撞尺恰恰是跨文件各写一份)。
_defs = re.findall(r'^STALL_LOCK_MS\s*=', SRC, re.M)
_dt_src = open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read()
_defs_dt = re.findall(r'^STALL_LOCK_MS\s*=', _dt_src, re.M)
chk('U 时限全工程唯一定义(combat_core=1 且 dt_main 尸体已清=0)',
    len(_defs) == 1 and len(_defs_dt) == 0, 'cc=%d dt=%d' % (len(_defs), len(_defs_dt)))
# 改名不允许可见残留: 两个生产文件里都不许再出现被废的旧名
chk('V 旧名 NOSTRIKE_WATCH_MS 生产码零残留',
    'NOSTRIKE_WATCH_MS' not in SRC and 'NOSTRIKE_WATCH_MS' not in _dt_src, '')
# ★T8: 全程不许出现"只读取证异常"留痕 —— 块内 except 会把 NameError 吞成"一条不报"的假绿
chk('T8 全程零异常留痕(所有场景都真跑到判据, 不是被 except 吞出来的假绿)',
    not any('[链路断言] 只读取证异常' in x for x in _DBG_LOG),
    '异常条数=%d %s' % (len(_DBG_LOG), _DBG_LOG[:1]))

print('\n===== 结果: %d 项, 失败 %d =====' % (len(results), sum(1 for _, ok, _ in results if not ok)))
sys.exit(1 if any(not ok for _, ok, _ in results) else 0)
