# -*- coding: utf-8 -*-
"""L2 自检卷: 2026-11-24 两条定稿一起验
① YOLO 执行器唯一挑道口 `_ort_make_session` —— 有显卡用显卡、没显卡也能跑、显卡侧失败不落 cv2.dnn
② 判死与空打分开设的实装 —— 判死仍 5 贞、空打(新怪) 5+1=6 贞

做法: 从盘上 dt_main.py 抽出两个函数的【真码】exec, 一个喂真 onnxruntime(本机), 一个喂假 ort
      (模拟纯CPU机/CUDA机/显卡dll缺失/请求了却没挂上/CPU也建不起来), 再用真 TargetState 复核判死。
跑法: & 'G:\\conda\\envs\\yolo26\\python.exe' -X utf8 _dev\\_v_gpu_fallback_l2.py
"""
import io
import os
import sys
import textwrap
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DT = os.path.join(ROOT, 'dt_main.py')
MODEL = os.path.join(ROOT, 'YOLO', '射手村训练场1.onnx')

import onnxruntime as ort  # noqa: E402  本机真包(DirectML 已装)
import target_state as _ts_mod  # noqa: E402

ok, bad = [], []


def chk(name, cond, detail=''):
    (ok if cond else bad).append('%s %s%s' % ('PASS' if cond else 'FAIL', name,
                                              ('' if not detail else ' | ' + detail)))


def grab(fname):
    with io.open(DT, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    st = None
    for i, ln in enumerate(lines):
        if ln.strip().startswith('def %s(' % fname):
            st = i
            break
    if st is None:
        raise RuntimeError('没抽到 %s' % fname)
    ind = len(lines[st]) - len(lines[st].lstrip())
    en = st + 1
    while en < len(lines):
        s = lines[en]
        if s.strip() and (len(s) - len(s.lstrip())) <= ind and not s.strip().startswith('@'):
            break
        en += 1
    return textwrap.dedent(''.join(lines[st:en])), st + 1, en


LOGS = []


def _debug_log(msg, *a, **k):
    LOGS.append(str(msg))


SRC_EP, L1, L2 = grab('_ort_make_session')
chk('A0 抽到盘上真挑道口', 'def _ort_make_session' in SRC_EP, 'dt_main.py %d~%d行' % (L1, L2))

_g = {'_debug_log': _debug_log}
_ns = {}
exec(compile(SRC_EP, '<盘上_ort_make_session>', 'exec'), _g, _ns)
F = _ns['_ort_make_session']


class S(object):
    """假 self: 挑道口不读 self 的任何状态, 空壳即可(留此断言防它日后偷依赖)。"""
    pass


class FakeSess(object):
    def __init__(self, used):
        self._used = used

    def get_providers(self):
        return list(self._used)


class FakeOrt(object):
    """按场景模拟一台机器的 onnxruntime 行为."""

    def __init__(self, avail, used=None, fail_on=(), cpu_also_fails=False):
        self.avail = list(avail)
        self.used = used if used is not None else (avail[:1] or ['CPUExecutionProvider'])
        self.fail_on = set(fail_on)          # 请求列表首项在这些值上 => 建会话抛
        self.cpu_also_fails = cpu_also_fails
        self.seen = []

    def get_available_providers(self):
        return list(self.avail)

    def InferenceSession(self, path, sess_options=None, providers=None):
        self.seen.append(list(providers))
        head = providers[0]
        if head in self.fail_on:
            # 忠实模拟显卡侧失败: 必须【抛】, 不能悄悄给一个 CPU 会话(那是另一个场景 E)
            raise RuntimeError('%s 建会话失败(模拟: 缺dll/无DX12设备)' % head)
        return FakeSess(['CPUExecutionProvider'] if head == 'CPUExecutionProvider' else self.used)


def run(fake):
    del LOGS[:]
    s, note = F(S(), fake, MODEL, None)
    return s, note, list(LOGS), fake.seen


# ---------- ① 本机真包: 有显卡必须真用上 ----------
del LOGS[:]
_real_note = ''
try:
    _so = ort.SessionOptions()
    _so.intra_op_num_threads = 4
    _sess, _real_note = F(S(), ort, MODEL, _so)
    _used = _sess.get_providers()
except Exception as _e:
    chk('A1 本机真包建会话', False, repr(_e))
    _used = []
if _used:
    chk('A1 本机(DML在可用列表)→ 实际挂上显卡', 'DmlExecutionProvider' in _used, str(_used))
    chk('A2 现场说明带实际执行器+可用列表(用了什么看得见)',
        'DmlExecutionProvider' in _real_note and '可用' in _real_note, _real_note)
    chk('A3 不该报"显卡没生效"', not any('没生效' in m for m in LOGS), str(LOGS))
    # 真推理一次, 拿到显卡上的实测毫秒
    import numpy as np  # noqa: E402
    _in = _sess.get_inputs()[0]
    _x = np.zeros(_in.shape, dtype=np.float32)
    for _ in range(3):
        _sess.run(None, {_in.name: _x})
    _t = time.perf_counter()
    for _ in range(10):
        _sess.run(None, {_in.name: _x})
    _ms = (time.perf_counter() - _t) * 100.0
    chk('A4 显卡上真跑一次推理(不是只建会话)', _ms < 60.0, '单次%.1fms' % _ms)

# ---------- ② 没显卡的机器: 必须照常跑, 不许抛 ----------
_s, _note, _logs, _seen = run(FakeOrt(['CPUExecutionProvider']))
chk('B1 纯CPU机 请求列表=只有CPU(不把DML塞进去)', _seen == [['CPUExecutionProvider']], str(_seen))
chk('B2 纯CPU机 实际用CPU且不报错', _s.get_providers() == ['CPUExecutionProvider'], _note)
chk('B3 纯CPU机 不许有"失败/没生效"类异常留痕',
    not any(('失败' in x or '没生效' in x) for x in _logs), str(_logs))
chk('B4 纯CPU机 必须留一条"自动用CPU"说明(带现场可用列表实际值)',
    any('自动用CPU' in x and 'CPUExecutionProvider' in x for x in _logs), str(_logs))

# ---------- ③ CUDA 优先(装了CUDA版也不被 DirectML 抢) ----------
_s, _note, _logs, _seen = run(FakeOrt(['CUDAExecutionProvider', 'DmlExecutionProvider',
                                       'CPUExecutionProvider']))
chk('C1 CUDA 排第一', _seen[0][0] == 'CUDAExecutionProvider', str(_seen))
chk('C2 CPU 永远兜底在末尾', _seen[0][-1] == 'CPUExecutionProvider', str(_seen[0]))

# ---------- ④ 显卡侧建会话失败(dll 缺失/DX12 没有) → 退纯CPU, 不落 cv2.dnn ----------
fo = FakeOrt(['DmlExecutionProvider', 'CPUExecutionProvider'], fail_on={'DmlExecutionProvider'})
_s, _note, _logs, _seen = run(fo)
chk('D1 失败后确实又用纯CPU建了一次', _seen[-1] == ['CPUExecutionProvider'], str(_seen))
chk('D2 退回来的会话可用(不抛给外层)', _s.get_providers() == ['CPUExecutionProvider'], _note)
chk('D3 必须留痕写明"退回纯CPU、不落cv2.dnn"',
    any('退回纯CPU的onnxruntime' in m and '不落cv2.dnn' in m for m in _logs), str(_logs))
chk('D4 说明里带现场可用列表(排查看得见)', '显卡侧失败退回' in _note and '可用' in _note, _note)

# ---------- ⑤ 请求了显卡但 ort 没挂上 → 不许悄悄跑 CPU ----------
_s, _note, _logs, _seen = run(FakeOrt(['DmlExecutionProvider', 'CPUExecutionProvider'],
                                      used=['CPUExecutionProvider']))
chk('E1 悄悄回落必须留一条"显卡没生效"',
    any('显卡没生效' in m for m in _logs), str(_logs))

# ---------- ⑥ 连 CPU 都建不起来 → 必须向上抛, 交外层按原口径 ----------
try:
    run(FakeOrt(['CPUExecutionProvider'], fail_on={'CPUExecutionProvider'}))
    chk('F1 CPU 建会话失败要向上抛(不静默)', False, '没抛')
except Exception as _e:
    chk('F1 CPU 建会话失败要向上抛(不静默)', True, repr(_e))

# ---------- ⑦ 取可用列表就炸 → 按 CPU 建 + 留痕 ----------
class BoomAvail(FakeOrt):
    def get_available_providers(self):
        raise RuntimeError('包残了(模拟)')


_s, _note, _logs, _seen = run(BoomAvail(['x']))
chk('G1 取不到可用列表也能建 CPU 会话', _seen == [['CPUExecutionProvider']], str(_seen))
chk('G2 这种情况必须留痕', any('取可用执行器失败' in m for m in _logs), str(_logs))

# ---------- ⑧ 机制唯一: 挑法不许有第二套 ----------
with io.open(DT, 'r', encoding='utf-8') as f:
    _dt = f.read()
chk('H1 主加载点不再写死 CPU 执行器',
    "_ort_make_session(_ort, model_path, _so)" in _dt and
    "_ort.InferenceSession(\n                    model_path, sess_options=_so, providers=['CPUExecutionProvider'])" not in _dt)
chk('H2 全工程 providers= 字面量只剩挑道口 + 只读shape那处',
    _dt.count("providers=['CPUExecutionProvider']") == 2,
    '计数=%d' % _dt.count("providers=['CPUExecutionProvider']"))

# ---------- ⑨ 判死5贞 / 空打6贞 —— 两条尺分开, 各跑真码 ----------
SRC_VB, V1, V2 = grab('_vital_boxes')
_nv = {}
exec(compile(SRC_VB, '<盘上_vital_boxes>', 'exec'), {'_debug_log': _debug_log}, _nv)
VB = _nv['_vital_boxes']
_pnl = 5


class VS(object):
    def __init__(self, ever, miss, boxes):
        self._vital_miss_max = _pnl
        self._vital_miss_count = miss
        self._vital_last_boxes = boxes
        self._b_lock = (100, 200)
        self._target_state = _TSProxy(ever)


class _TSProxy(object):
    def __init__(self, ever):
        self._ever = ever

    def snapshot(self):
        return {'ever_hp': self._ever}


BOXT = [(10, 20, 30, 8)]
chk('I1 空打: 新怪第5贞(面板满值)还撑得住', VB(VS(False, _pnl, BOXT)) == BOXT)
chk('I2 空打: 新怪第6贞(5+1)才放手', VB(VS(False, _pnl + 1, BOXT)) == [])
chk('I3 空打: 见过血的老怪仍按面板5贞(两把尺没混)', VB(VS(True, _pnl, BOXT)) == [])

ts = _ts_mod.TargetState()
ts.set_miss_max(_pnl)
ts.set_run(True)
ts.set_target((100, 200))
_t0 = time.time() * 1000.0
_out1 = None
for _r in range(1, 9):
    _t = _t0 + _r * 100.0
    ts.note_strike(now_ms=_t)
    ts.note_attack(now_ms=_t)
    ts.feed_monsters([(95, 195, 115, 215, 0.9)], now_ms=_t)
    ts.feed_dmg(hit=False, now_ms=_t)
    if ts.dead(now_ms=_t):
        _out1 = _r
        break
chk('I4 判死: 仍在第5贞出1(没被空打的6贞带跑)', _out1 == 5, '出1贞=%s kind=%s' % (_out1, ts.dead_kind))

print('=' * 76)
print('盘上挑道口 %d~%d行 | _vital_boxes %d~%d行 | 本机可用执行器=%s'
      % (L1, L2, V1, V2, ort.get_available_providers()))
for r in ok:
    print('  ' + r)
for r in bad:
    print('  ' + r)
print('-' * 76)
print('结论: %d/%d 通过' % (len(ok), len(ok) + len(bad)))
sys.exit(1 if bad else 0)
