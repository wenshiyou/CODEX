# -*- coding: utf8 -*-
# ★[2026-11-22 L2] 无熔断账本回归: 从 combat_core.py 原文截取熔断段真码执行(不另写等效实现)
import io, sys, types, textwrap

SRC = io.open(r'G:\DeskTools_src\combat_core.py', encoding='utf8').read()
A = "        _nf_n = int(getattr(self, '_lock_none_miss', 0) or 0)"
B = "        self._lock_none_miss = _nf_n"
i = SRC.index(A); j = SRC.index(B, i) + len(B)
assert SRC.count(A) == 1 and SRC.count(B) == 1, '锚点不唯一'
SEG = textwrap.dedent(SRC[i:j])
BODY = "def fuse(self, merged, now_ms, px):\n    " + SEG.replace('\n', '\n    ')

class CL:
    @staticmethod
    def lock_tol():
        return (100, 100)   # ★[2026-11-22 改口核实] lock_tol 出口自11-20起就=面板「怪物关联窗」
                            #   (默认100, 20~300可调)。熔断的"锁点没怪框"=按这把唯一窗尺, 随面板走。

TS = types.SimpleNamespace(hit_this_round=False)

class Fake:
    def __init__(self):
        self._b_lock = (500, 300)
        self._combat_decision_packet = {'target': (500, 300)}
        self._target_state = TS
        self._b_hp_confirmed = True
        self._b_lock_time = 111
        self._lost_lock_side = 0
        self._lost_lock_side_t = 0
        self._lock_none_miss = 0
        self._none_fuse_ms = 0
        self.drops = []
    def _b_lock_drop(self, reason):
        self.drops.append(reason)
        self._b_lock = None

LOGS = []
ns = {'combat_logic': CL, '_debug_log': lambda m: LOGS.append(m)}
exec(compile(BODY, '<fuse>', 'exec'), ns)
fuse = ns['fuse']

FAILS = []
def ck(name, cond):
    print(('OK   ' if cond else 'FAIL ') + name)
    if not cond:
        FAILS.append(name)

FAR = [(900, 250, 980, 300, 0.7)]     # 中心940 距锁x=440>40 → 容差内无框
NEAR = [(480, 260, 540, 320, 0.7)]    # 中心510 dx=10<=40, 底320 dy=20<=50 → 有框

# A/E: 1轮不熔, 第2轮熔
f = Fake(); TS.hit_this_round = False
fuse(f, FAR, 1000, 500)
ck('E1 第1轮无框无伤: 计数=1 不清锁', f._lock_none_miss == 1 and f._b_lock is not None and not f.drops)
fuse(f, FAR, 1100, 500)
ck('A1 第2轮: 清锁+计数归零', f._b_lock is None and f._lock_none_miss == 0)
ck('A2 drop原因=无熔断开头', len(f.drops) == 1 and f.drops[0].startswith('无熔断'))
ck('A3 出包置空(主线据此走无目标分支, 不再据此收键)', f._combat_decision_packet is None)
ck('A4 回执已拆(11-22用户拆两条收键腿后, 熔断段不再写_none_fuse_ms)', '_none_fuse_ms' not in SEG)
ck('A5 清确认/锁时+记丢失侧', f._b_hp_confirmed is False and f._b_lock_time == 0
   and f._lost_lock_side in (1, -1))
ck('A6 日志带真实判据数值', bool(LOGS) and '连续2检测轮' in LOGS[-1] and '500,300' in LOGS[-1])
# F: 熔断后若再锁上再变无 → 机制可重复触发(一次性、不拉黑)
fuse(f, FAR, 1200, 500)
ck('F1 熔断后仍无锁: 计数保持0 不再动作', f._lock_none_miss == 0 and len(f.drops) == 1)
f2 = Fake()
fuse(f2, FAR, 1000, 500); fuse(f2, FAR, 1100, 500)
ck('F2 新一轮同样连2轮触发', len(f2.drops) == 1)

# B: 容差内有框 → 清零不熔
f = Fake()
fuse(f, FAR, 1000, 500)
fuse(f, NEAR, 1100, 500)
ck('B1 有框轮: 计数清0 不清锁', f._lock_none_miss == 0 and f._b_lock is not None)

# C: 本轮有血伤 → 无框也不熔(有血伤不管"无")
f = Fake(); TS.hit_this_round = True
fuse(f, FAR, 1000, 500); fuse(f, FAR, 1100, 500)
ck('C1 有血伤连2轮不熔', f._lock_none_miss == 0 and not f.drops)
TS.hit_this_round = False
fuse(f, FAR, 1200, 500)
ck('C2 血伤断后从头计(1轮不熔)', f._lock_none_miss == 1 and not f.drops)
fuse(f, FAR, 1300, 500)
ck('C3 断后第2轮补满 → 熔', len(f.drops) == 1)

# D: 无锁 → 零动作
f = Fake(); f._b_lock = None
fuse(f, FAR, 1000, 500)
ck('D1 无锁: 计数0 包不动', f._lock_none_miss == 0 and f._combat_decision_packet == {'target': (500, 300)}
   and not f.drops)

# G: 容差边界(★改口后走面板窗, stub=100: 恰100界内, 101超界)
EDGE_IN = [(590, 240, 610, 300, 0.7)]   # 中心600 dx=100 恰界内 → 有框
EDGE_X = [(591, 240, 611, 300, 0.7)]    # 中心601 dx=101 超 → 无框
EDGE_Y = [(490, 341, 510, 401, 0.7)]    # 中心500 dx=0; 脚401 dy=101>100 超 → 无框
f = Fake(); fuse(f, EDGE_IN, 1000, 500)
ck('G1 dx=100界内算有框: 计数0', f._lock_none_miss == 0)
f = Fake(); fuse(f, EDGE_X, 1000, 500)
ck('G2 dx=101超界算无框: 计数1', f._lock_none_miss == 1)
f = Fake(); fuse(f, EDGE_Y, 1000, 500)
ck('G3 dy=101超界算无框: 计数1', f._lock_none_miss == 1)

# H: 空表也计入"无框"(merged空/None不抛)
f = Fake(); fuse(f, [], 1000, 500); fuse(f, None, 1100, 500)
ck('H1 空表/None轮: 正常计数并在第2轮熔', len(f.drops) == 1)

# I: 源码同源尺核实
ck('I1 熔断只借现成尺lock_tol一处', SEG.count('combat_logic.lock_tol()') == 1)
ck('I2 熔断读的血伤=现成hit_this_round', 'hit_this_round' in SEG and 'feed_hp' not in SEG)
ck('I3 抬手不自己发键,走包=None交主线', '_release' not in SEG and 'key' not in SEG.lower())

print('---')
print('FAILS=%d' % len(FAILS))
sys.exit(1 if FAILS else 0)
