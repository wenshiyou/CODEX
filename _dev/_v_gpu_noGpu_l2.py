# -*- coding: utf-8 -*-
"""【没显卡的机器必须自动转CPU】端到端实证卷(2026-11-24 用户「你要实装好，没有显卡的转成CPU，自动转」)

不是假包模拟(那是 _v_gpu_fallback_l2.py 干的)。这一卷用【真 onnxruntime + 真模型 + 盘上真代码】，
制造"显卡侧用不了"的真实现场, 看挑道口是不是真的自动落到 CPU 并且留痕。

跑法(两条现场都要过):
  1) 正常环境:            python -X utf8 _dev\\_v_gpu_noGpu_l2.py
  2) 藏掉 DirectML.dll:    改名后跑同一条命令(由外层 bat 负责改名与恢复)
     这一条模拟的是: 显卡驱动/DX12 组件缺失、或打包件没收到 DirectML.dll 的机器。
"""
import os
import re
import sys
import time

ROOT = r'G:\DeskTools_src'
DT = os.path.join(ROOT, 'dt_main.py')
MODEL = os.path.join(ROOT, 'YOLO', '射手村训练场1.onnx')

_LOGS = []


def _debug_log(msg, *a, **k):
    _LOGS.append(str(msg))


def load_real_selector():
    """从盘上 dt_main.py 抠出真实的 _ort_make_session 原文, 原样塞进一个壳类里跑(不改一个字)。"""
    with open(DT, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    head = None
    for i, ln in enumerate(lines):
        if ln.startswith('    def _ort_make_session('):
            head = i
            break
    if head is None:
        raise SystemExit('盘上找不到 _ort_make_session, 挑道口没实装?')
    end = head + 1
    while end < len(lines) and not lines[end].startswith('    def '):
        end += 1
    block = ''.join(lines[head:end])
    assert 'get_available_providers' in block and 'CPUExecutionProvider' in block, block[:200]
    ns = {'_debug_log': _debug_log}
    exec(compile('class _Shell:\n' + block, DT, 'exec'), ns)
    return ns['_Shell'](), head + 1


def make_input():
    import numpy as np
    return np.zeros((1, 3, 640, 640), dtype=np.float32)


def main():
    ok = []

    def chk(name, cond, detail=''):
        ok.append(bool(cond))
        print(('  PASS ' if cond else '  FAIL ') + name + ((' | ' + str(detail)) if detail else ''))

    shell, ln = load_real_selector()
    print('挑道口 = dt_main.py:%d (盘上真码原样抽取)' % ln)
    print('用脚本: %s' % sys.executable)

    # —— 现场自检: 这机器现在到底看得见什么执行器 ——
    try:
        import onnxruntime as ort
        _import_err = None
    except Exception as e:                       # DirectML.dll 被藏后如果连 import 都炸, 记下来
        _import_err = e
        ort = None
    if ort is None:
        print('!! import onnxruntime 就失败: %r' % (_import_err,))
        chk('I1 import失败必须把原因带出来(不许静默)', _import_err is not None, repr(_import_err)[:160])
        print('结论: 这台机器上的包已经用不了 -> 必须改打包/装包口径, 不是挑道口能救的')
        return 1
    avail = list(ort.get_available_providers())
    print('ort 包位置 = %s' % os.path.dirname(ort.__file__))
    print('ort %s 可用执行器 = %s' % (ort.version, avail))
    capi = os.path.join(os.path.dirname(ort.__file__), 'capi')
    dml = os.path.join(capi, 'DirectML.dll')
    print('DirectML.dll 在位 = %s (%s)' % (os.path.exists(dml), dml))

    # —— A. 走真挑道口建会话 ——
    _LOGS.clear()
    t0 = time.perf_counter()
    sess, note = shell._ort_make_session(ort, MODEL, _mk_so(ort, 2))
    ms = (time.perf_counter() - t0) * 1000.0
    used = list(sess.get_providers())
    print('建会话 %.0fms 实际挂上 = %s  现场说明 = %s' % (ms, used, note))

    chk('A1 必须拿到一个活会话(不许 None)', sess is not None)
    chk('A2 不管有没有显卡, CPU 永远挂在末尾兜底', 'CPUExecutionProvider' in used, used)
    if 'DmlExecutionProvider' in avail and os.path.exists(dml):
        chk('A3 本机有显卡且dll在位 -> 应该真用上显卡', 'DmlExecutionProvider' in used, used)
        chk('A4 用了显卡不该有多余告警', not _LOGS, _LOGS)
    else:
        # 这就是"没显卡/dll 缺失"的真实现场
        chk('A3 显卡侧不可用 -> 必须自动落到纯CPU会话', used == ['CPUExecutionProvider'], used)
        chk('A4 自动转CPU必须留一条现场痕迹(带真实原因,不许写死)', len(_LOGS) >= 1, _LOGS)
        chk('A5 说明里要看得见实际用的和这台机可用的',
            ('退回纯CPU' in note or '显卡没生效' in note or used[0] in note), note)

    # —— B. 建完会话必须真能推理(不能只是个空壳) ——
    inp = make_input()
    name = sess.get_inputs()[0].name
    t0 = time.perf_counter()
    out = sess.run(None, {name: inp})
    inf_ms = (time.perf_counter() - t0) * 1000.0
    arr = out[0]
    chk('B1 真推理跑通且形状对', hasattr(arr, 'shape') and arr.shape[0] == 1 or arr.ndim == 2,
        'shape=%s 单次%.1fms' % (getattr(arr, 'shape', '?'), inf_ms))
    print('  单次推理 %.1fms (后端=%s)' % (inf_ms, used))

    # —— C. 全工程只能有这一把挑尺(不许别处再写死 CPU 建会话) ——
    import subprocess
    r = subprocess.run(['git', '-C', ROOT, 'grep', '-n', 'InferenceSession', '--',
                        'dt_main.py', 'combat_core.py', 'combat_logic.py', 'monster_pipeline.py',
                        'roam_mod.py', 'ui_common.py'],
                       capture_output=True, text=True, encoding='utf-8')
    hits = [x for x in r.stdout.splitlines() if x.strip()]
    print('  建会话点:', ' / '.join(h.split(':', 2)[2].strip()[:58] for h in hits))
    chk('C1 建会话只有两处(挑道口 + 只读shape那处)', len(hits) == 4, '%d 行命中' % len(hits))

    print('-' * 60)
    print('结论: %d/%d 通过' % (sum(ok), len(ok)))
    return 0 if all(ok) else 2


def _mk_so(ort, n):
    so = ort.SessionOptions()
    so.intra_op_num_threads = n
    so.inter_op_num_threads = 1
    try:
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    except Exception:
        pass
    return so


if __name__ == '__main__':
    sys.exit(main())
