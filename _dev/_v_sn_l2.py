# -*- coding: utf-8 -*-
"""_v_sn_l2.py — 战斗哨兵线程 L2 验证(抽 dt_main.py 盘上真码执行, 不抄写复刻)。
A清锁当拍记账 B新锁当拍销账 C再清再记第二发 D门态发布 E门锁读快照优先(线程停后手动新快照)
F状态器炸→快照None留痕且账本不停 G哨兵死→快照过期→门锁就地兜底现算+告警
运行: & 'H:\\conda\\envs\\yolo26\\python.exe' -X utf8 _dev\\_v_sn_l2.py
"""
import re, sys, time, threading

SRC = open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read()

def extract(name):
    m = re.search(r'\n(    def %s\(self[\s\S]*?)(?=\n    (?:def |# =))' % name, SRC)
    assert m, '抽不到函数 %s' % name
    lines = m.group(1).rstrip('\n').splitlines()
    lines[0] = lines[0].strip()
    out = [lines[0]] + [(ln[2:] if ln.startswith('  ') else ln) for ln in lines[1:]]
    return '\n'.join(out) + '\n'

LOGS = []
def _debug_log(fmt=None, *a):
    try:
        LOGS.append(str(fmt) % a if a else str(fmt))
    except Exception:
        LOGS.append(str(fmt))

def make(name):
    ns = {'time': time, '_debug_log': _debug_log}
    exec(extract(name), ns)
    return ns[name]

_sn_loop = make('_sn_loop')
_lock_frozen = make('_lock_frozen')
assert 'self._sn_skip' in extract('_sn_loop') and 'self._sn_frozen' in extract('_lock_frozen')

class TS:
    def __init__(self):
        self._a = False; self._e = False; self.boom = False
    @property
    def attacking(self):
        if self.boom: raise RuntimeError('假想:状态读取炸')
        return self._a
    @property
    def is_empty(self):
        if self.boom: raise RuntimeError('假想:状态读取炸')
        return self._e

class Stub: pass

s = Stub()
s._b_lock = None
s._sn_running = False
s._sn_skip = None; s._sn_kill_pos = None; s._sn_frozen = (False, '未启动', 0)
s._sn_last_lock = None; s._sn_seq = 0; s._sn_hb_t = time.time(); s._sn_err_t = 0; s._sn_fb_t = 0
ts = TS(); s._target_state = ts

results = []
def ck(name, cond, extra=''):
    results.append(('PASS' if cond else 'FAIL') + ' ' + name + (' | ' + str(extra) if extra else ''))

def start():
    s._sn_running = True
    t = threading.Thread(target=_sn_loop, args=(s,), daemon=True)
    t.start()
    return t
def stop(th):
    s._sn_running = False
    th.join(timeout=1.0)

th = start()
try:
    time.sleep(.15)
    # A 记账
    s._b_lock = (644, 439); time.sleep(.10)
    s._b_lock = None; time.sleep(.10)
    ck('A1 清锁当拍记账', s._sn_skip is not None and s._sn_skip[:2] == (644, 439), s._sn_skip)
    ck('A2 死点与账同源', s._sn_kill_pos is not None and s._sn_kill_pos == s._sn_skip)
    ck('A3 记账日志', any('记账#1' in x for x in LOGS))
    # B 销账(只一发)
    s._b_lock = (900, 300); time.sleep(.10)
    ck('B1 新锁当拍销账', s._sn_skip is None)
    ck('B2 销账日志', any('销账#1' in x for x in LOGS))
    # C 再清再记第二发
    s._b_lock = None; time.sleep(.10)
    ck('C1 第二发记账', s._sn_skip is not None and s._sn_skip[3] == 2 and s._sn_skip[:2] == (900, 300), s._sn_skip)
    # D 门态发布
    ts._a = True; ts._e = False; time.sleep(.10)
    ck('D1 攻未死=门关', s._sn_frozen[0] is True, s._sn_frozen)
    ts._e = True; time.sleep(.10)
    ck('D2 判死出1=门开', s._sn_frozen[0] is False, s._sn_frozen)
    stop(th)
    # E 门锁读快照优先(线程已停, 手盖新快照, 与现场态刻意相反)
    _now = int(time.time() * 1000)
    s._sn_frozen = (False, '手盖开', _now); ts._a = True; ts._e = False
    ck('E1 快照优先不现算', _lock_frozen(s) is False, '现算会是True')
    s._sn_frozen = (True, '手盖关', _now); ts._a = False; ts._e = False
    ck('E2 快照关也照读', _lock_frozen(s) is True)
    # F 状态器炸(线程重启后读target_state即抛): 快照=None留痕, 账本不受累
    th = start(); time.sleep(.10)
    ts.boom = True; time.sleep(.15)
    ck('F1 炸→快照None留痕', s._sn_frozen[0] is None, s._sn_frozen[1])
    ck('F2 炸不拖账本', s._sn_skip is not None and s._sn_skip[3] == 2)
    stop(th)
    # G 哨兵死→快照过期→门锁就地兜底现算+告警
    s._sn_frozen = (False, '陈旧', int(time.time() * 1000) - 5000)
    ts.boom = False; ts._a = True; ts._e = False
    LOGS.clear()
    ck('G1 兜底现算=关', _lock_frozen(s) is True)
    ck('G2 兜底告警留痕', any('门就地兜底' in x for x in LOGS), LOGS[:1])
finally:
    s._sn_running = False
    th.join(timeout=1.0)

print('\n'.join(results))
bad = [r for r in results if r.startswith('FAIL')]
print('==== 共%d项: PASS=%d FAIL=%d ====' % (len(results), len(results) - len(bad), len(bad)))
sys.exit(1 if bad else 0)
