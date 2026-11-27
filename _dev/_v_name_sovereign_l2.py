# -*- coding: utf-8 -*-
"""身份源主权链 L2(2026-11-24 体系重构刀①③, 承接刀A):
刀A: 跳变闸不再否决逐字达标名字; 刀①: 干净名字线(人物线程过关处单写, 预测腿零接触);
刀③: 真伪闸身份豁免依据换成干净线——lost期候选直接取线真值(替身让位当帧修回), ±1px对位绷带退役。
方法: 从 dt_main.py 现盘按字符串锚截【真码段】exec(非手抄), 喂桩核行为。"""
import sys, os, textwrap, io
import numpy as np

ROOT = r'G:\DeskTools_src'
SRC = os.path.join(ROOT, 'dt_main.py')

def cut(src, a_start, a_end, must_have):
    i = src.index(a_start)
    j = src.index(a_end, i) + len(a_end)
    seg = src[i:j]
    for m in must_have:
        assert m in seg, '特征锚没截到: %s' % m
    return seg

with io.open(SRC, 'r', encoding='utf-8') as f:
    FULL = f.read()

LOGS = []
def _debug_log(*a, **k):
    LOGS.append(str(a[0]) if a else '')

# ─── 段1: 仲裁候选循环(_pick=None → break) 整段真码 ───
seg1 = cut(FULL,
    '        _pick = None\n        for _pk, _pv in _cand:',
    '            _pick = (_pk, _pv, _bx, _by); break',
    ['[基点采信/名字跳改]', '[基点剔除·跳变闸]', 'if _pk == "name" and _pv[0] >= thr:', '_pick = (_pk, _pv, _bx, _by); break'])
code1 = textwrap.dedent(seg1)

class _Stub:
    def __init__(self):
        self._tp_expect_land = None
        self._combat_tp_post_until = 0
        self._tp_fp_state = 'idle'
        self._tp_fp_confirmed = False

def run_gate(cand, last, thr=0.6, maxmove=100, now=1000.0, stage=2):
    ns = dict(np=np, _debug_log=_debug_log, TP_POST_VERIFY_WIN_MS=800,
              self=_Stub(), thr=thr, maxmove=maxmove, last=last, now=now,
              got={'name': (0.9, (900, 500), None)}, _stg=stage, _b=None,
              _cand=cand, tr={'off_face_r': [1400.0, 700.0], 'off_back': None})
    exec(compile(code1, '<seg1>', 'exec'), ns)
    return ns.get('_pick'), ns

def cand_of(k, s, loc):
    # (key, (score, loc, face)) —— 与真码 _cand 元组结构一致
    return [(k, (s, loc, None))]

P = []
def chk(name, cond):
    P.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name)

LOGS[:] = []
pk, _ = run_gate(cand_of('name', 0.92, (753, 540)), (2174, 1407))
chk('T1 name0.92远距1665 → 放行(修基点)', pk is not None and pk[0] == 'name')
chk('T1b 放行留审计行', any('[基点采信/名字跳改]' in x for x in LOGS))

LOGS[:] = []
pk, _ = run_gate(cand_of('name', 0.55, (753, 540)), (2174, 1407))
chk('T2 name分0.55<thr远距 → 仍剔', pk is None)

LOGS[:] = []
pk, _ = run_gate(cand_of('face_r', 0.90, (753, 540)), (2174, 1407))
chk('T3 face_r0.90远距 → 剔+留剔除行', pk is None and any('[基点剔除·跳变闸]' in x for x in LOGS))

LOGS[:] = []
pk, _ = run_gate(cand_of('name', 0.92, (1280, 1420)), (1285, 1425))
chk('T4 name近距 → 直采, 不打跳改行', pk is not None and not any('[基点采信/名字跳改]' in x for x in LOGS))

LOGS[:] = []
pk, _ = run_gate(cand_of('pet_main', 0.92, (753, 540)), (2174, 1407))
chk('T5 pet源远距 → 剔(没唯一性)', pk is None)

LOGS[:] = []
pk, _ = run_gate(cand_of('name', 0.92, (753, 540)), None)
chk('T6 last=None(冷启动) → 放行', pk is not None and pk[0] == 'name')

# ─── 段2: 身份主权闸(刀③重写: 取代刀A的±1px对位绷带) 真码段 ───
seg2 = cut(FULL,
    "        _nl3 = getattr(self, '_name_line_pos', None)",
    '            rawp = None',
    ['_name_sovereign', '_char_far_verdict(rawp, now_ms)', '_fs3'])
code2 = textwrap.dedent(seg2)

VERDICT_CALLS = []
def run_far(rawp, nl_pos, nl_t, now_ms=1000.0, is_lost=True, far_raw=True, verdict_ret=False):
    VERDICT_CALLS[:] = []
    class _S2:
        def __init__(s):
            s._name_line_pos = nl_pos
            s._name_line_t = nl_t
            s._role_rec = {'params': {'thr': 0.6, 'maxmove': 100, 'faststep': 1.5}}
        def _char_far_verdict(self, c, t):
            VERDICT_CALLS.append(1)
            return verdict_ret
    ns = dict(rawp=rawp, _is_lost=is_lost, _far_raw=far_raw, now_ms=now_ms,
              self=_S2(), ROLE_TRACK_DEFAULT={'thr': 0.6, 'maxmove': 100, 'faststep': 1.5})
    exec(compile(code2, '<seg2>', 'exec'), ns)
    return ns['rawp']

# N1 刀③核心: lost期名字线新鲜 → 候选=线真值(替身让位), 运动闸整段不跑
chk('N1 lost+线新鲜 → rawp直接取线值(21:08当帧修回), verdict不跑',
    run_far((2174, 1407), (753, 540), 999.0) == (753.0, 540.0) and not VERDICT_CALLS)
# N2 线过期(>faststep) → 身份不在场, 替身没资格冒充 → 照旧走运动闸被拒
chk('N2 lost+线过期 → 不替换, verdict拒→None',
    run_far((2174, 1407), (753, 540), 1000.0 - 1501.0) is None and VERDICT_CALLS)
# N3 正常期同帧名字点(=线, 对位0差) → 主权豁免不过运动闸(刀A原语义保留, 依据换成干净线)
chk('N3 非lost+rawp=线对位 → 豁免直采',
    run_far((753, 540), (753, 540), 999.0, is_lost=False, far_raw=True) == (753, 540) and not VERDICT_CALLS)
# N4 非lost但rawp与线差200px(脸/假点跳) → 不豁免
chk('N4 非lost+rawp离线200px → verdict拒→None',
    run_far((953, 540), (753, 540), 999.0, is_lost=False, far_raw=True) is None and VERDICT_CALLS)
# N5 线从未写过(冷启动None) → 无身份 → 照旧走闸
chk('N5 无线(冷启动) → 不豁免',
    run_far((753, 540), None, 0) is None and VERDICT_CALLS)
# N6 ±1px取整差边界 → 仍算对位
chk('N6 对位±1(int/float取整差) → 豁免',
    run_far((753, 540), (754, 541), 999.0, is_lost=False, far_raw=True) == (753, 540))

# ─── 段3: 盘上唯一性/退役扫描(防留两套) ───
chk('S1 仲裁豁免分支只此一处(name+thr放行)', FULL.count('if _pk == "name" and _pv[0] >= thr:') == 1)
chk('S2 刀A绷带整退役(_name_pass_raw/_last_char_match_*零残留)',
    '_name_pass_raw' not in FULL and '_last_char_match_pos' not in FULL and '_last_char_match_time' not in FULL)
chk('S3 身份主权判定只挂真伪闸一处', FULL.count('and not _name_sovereign and (_is_lost or _far_raw)') == 1)
chk('S4 名字线写方唯一(人物线程过关处), 且写方在仲裁命中块',
    FULL.count('self._name_line_pos = tr["foot"]; self._name_line_t = now') == 1)
chk('S5 预测替身写_raw_char_pos原样保留1处(替身语义不变, 只封身份列)',
    FULL.count('self._raw_char_pos = _ppi3') == 1)
chk('S6 名字线门=name且过线分才写(身份定义唯一)', FULL.count('if _pk == "name" and ps >= thr:') == 1)

bad = [n for n, ok in P if not ok]
print('=' * 40)
print('%d/%d PASS' % (len(P) - len(bad), len(P)))
if bad:
    print('FAILS:', bad)
    sys.exit(1)
print('ALL GREEN')
