# -*- coding: utf-8 -*-
"""刀B L2(2026-11-24 用户拍板): 预测腿出画面钳——光点假跳把目标甩出画面rect时, 这拍不推进。
lost锚点推进与平台窗结算两条腿同款钳(同一helper, 两处调用); window_rect未就绪=放行老行为。
方法同刀A卷: 截真码段exec(非手抄)。"""
import sys, os, io, re, time, textwrap

ROOT = r'G:\DeskTools_src'
SRC = os.path.join(ROOT, 'dt_main.py')
with io.open(SRC, 'r', encoding='utf-8') as f:
    FULL = f.read()

LOGS = []
def _debug_log(*a, **k):
    LOGS.append(str(a[0]) if a else '')

# ── 从盘上截所需模块常数(沙箱NS必带全, 惯例坑第4次防) ──
CONST_NAMES = ['K_MIN', 'K_MAX', 'PRED_DOT_DEAD_PX', 'PURPLE_K_DEFAULT']
ns_const = {'_debug_log': _debug_log, 'time': time}
_m = re.search(r'^ROLE_TRACK_DEFAULT\s*=\s*\{.*?^\}', FULL, re.M | re.S)
assert _m, 'ROLE_TRACK_DEFAULT 截不到'
exec(_m.group(0), ns_const)
for _cr in re.finditer(r'^K_MIN, K_MAX\s*=\s*[^\n]+$', FULL, re.M):
    exec(_cr.group(0), ns_const)
assert 'K_MIN' in ns_const and 'K_MAX' in ns_const, 'K_MIN/K_MAX 截不到'
for _cn in ['PURPLE_K_DEFAULT', 'PRED_DOT_DEAD_PX']:
    _cr = re.search(r'^%s\s*=\s*[^\n]+$' % _cn, FULL, re.M)
    assert _cr, '常数缺: %s' % _cn
    exec(_cr.group(0), ns_const)
assert 'maxmove' in ns_const['ROLE_TRACK_DEFAULT']

def cut(a_start, a_end, must):
    i = FULL.index(a_start)
    j = FULL.index(a_end, i) + len(a_end)
    seg = FULL[i:j]
    for m in must:
        assert m in seg, '特征锚没截到: %s' % m
    return seg

# ── helper 真码段 ──
seg_h = cut('    def _pred_clamp_screen(self, pt', '        except Exception:\n            return True',
            ['[预测·出画面钳]', '_pred_oob_log_t'])
code_h = textwrap.dedent(seg_h)
_hf = {}
exec('import time\n' + code_h, dict(time=time, _debug_log=_debug_log), _hf)
clamp_fn = _hf['_pred_clamp_screen']

# ── _pred_advance 整函数真码段 ──
i_a = FULL.index('    def _pred_advance(self, fz, now_ms):')
j_a = FULL.index('    def _move_offset_px', i_a)          # 结束锚不含(下一函数头)
seg_a = FULL[i_a:j_a]
for m in ['if not self._pred_clamp_screen((_tx, _ty), ', "fz['adv_pt'] = (_tx, _ty)"]:
    assert m in seg_a, 'advance段缺: %s' % m
code_a = textwrap.dedent(seg_a.rstrip())
_aa = dict(ns_const)
_aa.update(time=time, _debug_log=_debug_log)
exec(code_a, _aa)
adv_fn = _aa['_pred_advance']

class _Self:
    def __init__(self, rect=(0, 0, 1280, 720)):
        self.window_rect = ({'left': rect[0], 'top': rect[1], 'width': rect[2], 'height': rect[3]}
                            if rect else None)
        self._purple_k = 16.42
        self._role_rec = {'params': {'maxmove': 48}}
        self._pred_oob_log_t = 0
        self._pred_dot_val = None
        self._pred_dot_last = None
        self._pred_freeze = None
        self._pred_acc_pt = None
        self._pred_win_dot = None
    def _pred_dot(self):
        return self._pred_dot_val

def bind(rect=(0, 0, 1280, 720)):
    s = _Self(rect)
    s._pred_clamp_screen = lambda pt, where='': clamp_fn(s, pt, where)
    return s

P = []
def chk(name, cond):
    P.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name)

# B1 lost腿: 光点假跳122px → 目标172+2003=出画面 → 回锚不推进+留痕
s = bind()
fz = {'pt0': (172.0, 446.0), 'map0': (100.0, 100.0), 'mode': 'lost'}
s._pred_dot_val = (222.0, 100.0)
LOGS[:] = []
(_px, _py), _k, _mv = adv_fn(s, fz, 1000.0)
chk('B1 光点假跳122px(目标2175>1280) → 这拍回锚不推进', _mv is False and abs(_px - 172.0) < 0.5)
chk('B1b 越界留痕带现场值(目标/画面/光点/k)',
    any('[预测·出画面钳]' in x and '2175' in x and '16.42' in x for x in LOGS))

# B2 画内正常移动照推
s = bind()
fz = {'pt0': (172.0, 446.0), 'map0': (100.0, 100.0), 'mode': 'lost'}
s._pred_dot_val = (103.0, 101.0)
LOGS[:] = []
(_px, _py), _k, _mv = adv_fn(s, fz, 1000.0)
chk('B2 画内小位移 → 照常推进, 不打钳行', _mv is True and _px > 172.0 and not LOGS)

# B3 window_rect未就绪 → 放行老行为(档案缺位不拦腿)
s = bind(rect=None)
fz = {'pt0': (172.0, 446.0), 'map0': (100.0, 100.0), 'mode': 'lost'}
s._pred_dot_val = (222.0, 100.0)
LOGS[:] = []
(_px, _py), _k, _mv = adv_fn(s, fz, 1000.0)
chk('B3 rect未就绪 → 钳放行照旧小步推进(不打钳行)', _mv is True and _px > 172.0 and not any('出画面钳' in x for x in LOGS))

# B4 限频: 连续两次越界只留一条
s = bind()
fz = {'pt0': (172.0, 446.0), 'map0': (100.0, 100.0), 'mode': 'lost'}
s._pred_dot_val = (222.0, 100.0)
LOGS[:] = []
adv_fn(s, fz, 1000.0)
adv_fn(s, fz, 1000.0)
chk('B4 连拍越界 → 留痕限频2秒一条', sum(1 for x in LOGS if '[预测·出画面钳]' in x) == 1)

# B5 死区不受钳影响(钳在死区之后)
s = bind()
fz = {'pt0': (172.0, 446.0), 'map0': (100.0, 100.0), 'mode': 'lost'}
s._pred_dot_val = (101.0, 101.0)
LOGS[:] = []
(_px, _py), _k, _mv = adv_fn(s, fz, 1000.0)
chk('B5 死区内 → 不动不钳不留痕', _mv is False and not LOGS and abs(_px - 172.0) < 0.5)

# B6 平台窗结算段: 截真码验证出界不加位移不重锚
seg_w = cut('                        if abs(_wdx) >= PRED_DOT_DEAD_PX or abs(_wdy) >= PRED_DOT_DEAD_PX:',
            '                                _moved = True',
            ['_pred_clamp_screen(_nacc, ', "if self._pred_clamp_screen"])
code_w = textwrap.dedent(seg_w)
s = bind()
s._pred_clamp_screen = lambda pt, where='': clamp_fn(s, pt, where)
LOGS[:] = []
_ns = dict(PRED_DOT_DEAD_PX=ns_const['PRED_DOT_DEAD_PX'], _acc=(172.0, 446.0),
           _wdx=120.0, _wdy=0.0, _kk=16.42, _d_now=(220.0, 100.0), _wd=(100.0, 100.0),
           self=s, _moved=False)
exec(code_w, _ns)
chk('B6 窗结算落点出界 → 位移不加、窗起点不重锚', _ns['_moved'] is False and s._pred_acc_pt is None)
_ns['_wdy'] = -60.0  # 落点(172+1970, 446-985)=(2142,-539) 仍出界 → 同样拒
_ns['_wdx'] = 120.0
exec(code_w, _ns)
chk('B6b 竖向出界(负y)同样拦', _ns['_moved'] is False)
s = bind()
s._pred_clamp_screen = lambda pt, where='': clamp_fn(s, pt, where)
_ns = dict(PRED_DOT_DEAD_PX=ns_const['PRED_DOT_DEAD_PX'], _acc=(172.0, 446.0),
           _wdx=3.0, _wdy=0.0, _kk=16.42, _d_now=(103.0, 100.0), _wd=(100.0, 100.0),
           self=s, _moved=False)
exec(code_w, _ns)
chk('B6c 窗结算画内位移 → 照加照重锚', _ns['_moved'] is True and s._pred_acc_pt is not None)

# B7 唯一性/接线扫描
chk('S1 helper定义仅一处', FULL.count('def _pred_clamp_screen') == 1)
chk('S2 调用点恰两处(lost+窗)', FULL.count('self._pred_clamp_screen((') + FULL.count('self._pred_clamp_screen(_nacc,') == 2)
chk('S3 钳行文案与判据同步(出画面/不推进)', '[预测·出画面钳]' in FULL and '这拍不推进' in FULL)
chk('S4 瞬移专链未被误伤(_tp盲飞段无改动痕迹: blind仍在)', "_tp_fp_blind_until" in FULL and "return 'blind'" in FULL)

bad = [n for n, ok in P if not ok]
print('=' * 40)
print('%d/%d PASS' % (len(P) - len(bad), len(P)))
if bad:
    print('FAILS:', bad)
    sys.exit(1)
print('ALL GREEN')
