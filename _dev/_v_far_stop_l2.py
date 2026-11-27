# -*- coding: utf-8 -*-
"""L2 核验(抽盘上真码 exec, 不写假代码):
1) AST 从 combat_core.py 取出 _roam_feed_goal 里嵌套的 _arrived_far 真实源码, exec 成可调用
2) 真值场景(端点140 / span100 / stop_d22 → 停点118): 站上停点必须判到, 还差8px必须不判到
3) 反向对照: 同场景把判据换回减号(改前) → 站上停点判不到 = 复现真机「到达对面极限线」0 条
4) AST 数 _roam_dest_keeps_pair 的 Call 次数必须=1(只剩同段续跑), 出发支不得再复用
5) AST 验判据里 stop_d 用的是 Add 且无 Sub 残留
"""
import ast
import io
import math

SRC = io.open('combat_core.py', encoding='utf-8').read()
tree = ast.parse(SRC)
ok = bad = 0
LEAD = 4.0


def chk(name, cond, detail=''):
    global ok, bad
    if cond:
        ok += 1
        print('  [OK ] %s %s' % (name, detail))
    else:
        bad += 1
        print('  [FAIL] %s %s' % (name, detail))


feed = next((n for n in ast.walk(tree)
             if isinstance(n, ast.FunctionDef) and n.name == '_roam_feed_goal'), None)
chk('找到 _roam_feed_goal', feed is not None)

inner = {n.name: n for n in ast.walk(feed)
         if isinstance(n, ast.FunctionDef) and n.name in ('_arrived_far', '_arrived_at')}
chk('取出嵌套判据函数', set(inner) == {'_arrived_far', '_arrived_at'}, sorted(inner))

far_seg = ast.get_source_segment(SRC, inner['_arrived_far'])
far_def = far_seg.replace('            def', 'def', 1)


def build_src(seg):
    return seg.replace('            def', 'def', 1)


class Stub:
    def __init__(self, meta, dot, ids):
        self._clear_dest_meta = meta
        self._player_map_pos = dot
        self._ids = ids

    def _pf_of_dot(self, p):
        return {'id': self._ids.get((round(p[0]), round(p[1])), 7)}


def call(seg, stub, pt):
    ns = {'math': math, 'FAR_STOP_LEAD_PX': LEAD,
          '_arrived_at': lambda p: 'FALLBACK', 'self': stub}
    exec(compile(build_src(seg), '<far>', 'exec'), ns)
    return ns['_arrived_far'](pt)


# --- 5) 判据方向(结构核验) ---
add_ok = sub_bad = False
for n in ast.walk(inner['_arrived_far']):
    if isinstance(n, ast.Compare) and isinstance(n.ops[0], ast.LtE):
        for b in ast.walk(n.comparators[0]):
            if isinstance(b, ast.BinOp) and 'stop_d' in ast.get_source_segment(SRC, b):
                if isinstance(b.op, ast.Add):
                    add_ok = True
                if isinstance(b.op, ast.Sub):
                    sub_bad = True
chk('判据 stop_d 走加号', add_ok)
chk('判据无 stop_d 减号残留', not sub_bad)

# --- 真值场景 ---
span, far_x, near_x, stop_d = 100.0, 140.0, 40.0, 22.0
tx = far_x + (near_x - far_x) * (stop_d / span)      # = 118
chk('停点离端点恰为 stop_d(与 _roam_far_side_dest 同式)',
    abs(abs(tx - far_x) - stop_d) < 1e-9, 'tx=%.1f far=%.1f' % (tx, far_x))

meta = {'far': (far_x, 82.0), 'stop_d': stop_d, 'dest': (tx, 82.0)}
ids = {(118, 82): 7, (110, 82): 7, (121, 82): 7, (140, 82): 7, (130, 82): 7}

print('\n  ---- 盘上真码逐场景 ----')
chk('①人站上停点(d=22, 判据≤26) → 判到',
    call(far_seg, Stub(meta, (tx, 82.0), ids), meta['dest']) is True)
chk('②人还差8px到停点(d=30) → 不判到',
    call(far_seg, Stub(meta, (110.0, 82.0), ids), meta['dest']) is False)
chk('③人过冲到端点内19 → 判到',
    call(far_seg, Stub(meta, (121.0, 82.0), ids), meta['dest']) is True)
chk('④层不对 → 不算到(人121属台9, 停点118属台7; d=19 本可判到)',
    call(far_seg, Stub(meta, (121.0, 82.0), {(118, 82): 7, (121, 82): 9}), meta['dest']) is False)
chk('⑤元数据缺 far → 退回 _arrived_at',
    call(far_seg, Stub({'stop_d': stop_d}, (tx, 82.0), ids), meta['dest']) == 'FALLBACK')
chk('⑥光点取不到 → False',
    call(far_seg, Stub(meta, None, ids), meta['dest']) is False)
chk('⑦pt=None → False',
    call(far_seg, Stub(meta, (tx, 82.0), ids), None) is False)

# --- 3) 反向对照: 改前的减号版 ---
seg_minus = far_seg.replace("float(_meta.get('stop_d', 0.0)) + FAR_STOP_LEAD_PX",
                            "float(_meta.get('stop_d', 0.0)) - FAR_STOP_LEAD_PX")
chk('反向对照样本可造出(说明确实是这一处)', seg_minus != far_seg)
chk('⑧改前(减号)同场景① → 判不到(复现真机 0 条)',
    call(seg_minus, Stub(meta, (tx, 82.0), ids), meta['dest']) is False)

# --- 4) keeps_pair 调用点 ---
kp = [n for n in ast.walk(tree)
      if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == '_roam_dest_keeps_pair']
chk('⑨keeps_pair 调用点只剩 1 处(同段续跑)', len(kp) == 1, '实=%d 行=%s' % (len(kp), [c.lineno for c in kp]))

print('\n结果: %d OK / %d FAIL' % (ok, bad))
raise SystemExit(0 if bad == 0 else 1)
