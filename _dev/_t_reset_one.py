# -*- coding: utf-8 -*-
"""[2026-11-24 手抄复位收编·L2 自检]
正: 归位处改走唯一出口后, 清掉的字段集合与原手抄【逐项相等】(force=True 只多清一项本来就该清的时限);
反: 老调用方(不传 force)行为一字不变 —— cross_down 保护照旧保住进度。
结构: 手抄点只剩刻意的两处(跨台出发保放大 / 下跳到层), 让位块与归位块均已无手工清字段。
"""
import ast
import io
import re
import sys

CC = r'G:\DeskTools_src\combat_core.py'
src = io.open(CC, encoding='utf-8', errors='ignore').read()
tree = ast.parse(src)
seg = None
for nd in ast.walk(tree):
    if isinstance(nd, ast.FunctionDef) and nd.name == '_combat_reset_roam':
        seg = ast.get_source_segment(src, nd)
assert seg and seg.lstrip().startswith('def _combat_reset_roam'), '没抠到出口'

# ★[2026-11-24(二) 脚手架修复, 非产品码] a0d842bd 在复位出口里引了模块常量 HANDOVER_MIN_MS,
#   而本文件是"抠源码 exec", 命名空间没带它 → NameError(与要验的复位逻辑无关)。按盘上真值读, 不写死。
_HB = float([ln.split('=')[1].split('#')[0] for ln in src.split('\n')
             if ln.startswith('HANDOVER_MIN_MS')][0])
ns = {'_debug_log': lambda *a, **k: None, 'time': __import__('time'), 'HANDOVER_MIN_MS': _HB}
exec(compile('import time\n' + seg, '<f>', 'exec'), ns)
outlet = ns['_combat_reset_roam']

FAIL = []
NEED = 0


def ck(name, ok, extra=''):
    global NEED
    NEED += 1
    print('%s %-56s %s' % ('[OK]' if ok else '[FAIL]', name, extra))
    if not ok:
        FAIL.append(name)


FIELDS = ['_clear_phase', '_clear_dest', '_clear_dest_meta', '_clear_down_tid', '_clear_expand_t',
          '_clear_cut_done', '_clear_idle_t', '_far_persist_expand', '_roam_walk_deadline', '_roam_patrol_deadline']


def mk(ph):
    o = type('O', (object,), {})()
    import types
    o._combat_reset_roam = types.MethodType(outlet, o)
    o._clear_phase = ph
    o._clear_dest = (118, 82)
    o._clear_dest_meta = {'far': (139, 81), 'stop_d': 23.0, 'dest': (118, 82)}
    o._clear_down_tid = 2
    o._clear_expand_t = 555.0
    o._clear_cut_done = True
    o._clear_idle_t = 999.0
    o._far_persist_expand = True
    o._roam_walk_deadline = 8888.0
    o._roam_patrol_deadline = 8888.0
    return o


snap = lambda o: {k: getattr(o, k) for k in FIELDS}

# ---- 反证: 老调用方行为不变 ----
o = mk('cross_down')
r = o._combat_reset_roam('击杀新一轮')
ck('R1 不传force + cross_down → 返回 False(保住进度)', r is False)
ck('R2 不传force + cross_down → phase/dest/meta/down_tid/cut_done/expand_t 六项未被抹',
   o._clear_phase == 'cross_down' and o._clear_dest is not None and o._clear_dest_meta is not None
   and o._clear_down_tid == 2 and o._clear_cut_done is True and o._clear_expand_t == 555.0)
ck('R3 不传force + cross_down → persist/idle_t 照旧清(早退前那两行不变)',
   o._far_persist_expand is False and o._clear_idle_t == 0)
o2 = mk('to_opposite')
ck('R4 不传force + to_opposite → 返回 True 且十项全清',
   o2._combat_reset_roam('怪进常规范围→让位打怪') is True
   and snap(o2) == {'_clear_phase': '', '_clear_dest': None, '_clear_dest_meta': None,
                    '_clear_down_tid': None, '_clear_expand_t': 0, '_clear_cut_done': False,
                    '_clear_idle_t': 0, '_far_persist_expand': False, '_roam_walk_deadline': 0, '_roam_patrol_deadline': 0})

# ---- 正证: 归位处等价(手抄八行 vs force=True 九项) ----
def hand_copy(o):
    """原 1459~1466 手抄那八行, 逐字重建作对照基准。"""
    o._clear_phase = ''
    o._clear_dest = None
    o._clear_dest_meta = None
    o._clear_down_tid = None
    o._clear_expand_t = 0
    o._clear_cut_done = False
    o._far_persist_expand = False
    o._clear_idle_t = 0


a, b = mk('cross_down'), mk('cross_down')
hand_copy(a)
b._combat_reset_roam('掉台归位接管', force=True)
diff = {k: (getattr(a, k), getattr(b, k)) for k in FIELDS if getattr(a, k) != getattr(b, k)}
ck('R5 ★force=True 与原手抄八行结果等价(差异仅限漏抄的那两把尺)',
   set(diff) <= {'_roam_walk_deadline', '_roam_patrol_deadline'}, 'diff=%s' % diff)
ck('R6 漏抄项已归一: 手抄残留旧时限 8888 → 出口清成 0(行走4~6s+出发0.5~1s两把尺)',
   a._roam_walk_deadline == 8888.0 and b._roam_walk_deadline == 0
   and a._roam_patrol_deadline == 8888.0 and b._roam_patrol_deadline == 0)
o3 = mk('wait_expand')
ck('R7 force=True 在非跨层相位与默认等价(同一批字段)',
   o3._combat_reset_roam('掉台归位接管', force=True) is True and snap(o3)['_clear_phase'] == '')

# ---- keep_expand: 跨台出发保持放大(11-24 用户重申「进正常寻怪大小才收; 下跳到绿线重合才收」) ----
o = mk('wait_expand')
r = o._combat_reset_roam('跨台出发', keep_expand=True)
ck('R8 keep_expand=True → 放大保持(不缩回) 且返回 True',
   o._far_persist_expand is True and r is True)
ck('R8b keep_expand=True 其余九项照清(与默认态只差放大一项)',
   snap(o) == {'_clear_phase': '', '_clear_dest': None, '_clear_dest_meta': None,
               '_clear_down_tid': None, '_clear_expand_t': 0, '_clear_cut_done': False,
               '_clear_idle_t': 0, '_far_persist_expand': True, '_roam_walk_deadline': 0, '_roam_patrol_deadline': 0})
o = mk('cross_down')
ck('R9 keep_expand=True 仍受 cross_down 保护(保住跨层进度不被抹)',
   o._combat_reset_roam('跨台出发', keep_expand=True) is False
   and o._clear_phase == 'cross_down' and o._far_persist_expand is True
   and o._clear_dest is not None)
o = mk('to_opposite')
ck('R10 默认态(不传 keep_expand)照旧关放大 —— 老调用方零影响',
   o._combat_reset_roam('击杀新一轮') is True and o._far_persist_expand is False)

# ---- 结构: 手抄点清点 ----
CODE = re.sub(r'#.*', '', src)
callers = re.findall(r"self\._combat_reset_roam\('([^']+)'((?:,\s*\w+=\w+)*)\)", CODE)
ck('S1 活调用点共 5 处: force=True 仅归位 1 处, keep_expand=True 仅跨台出发 1 处(刀7删中途跨台腿少1)',
   len(callers) == 5 and sum(1 for c in callers if 'force=True' in c[1]) == 1
   and sum(1 for c in callers if 'keep_expand=True' in c[1]) == 1, '%s' % (callers,))
ck('S2 归位处已无手工清字段(该处只有出口一行)',
   "self._combat_reset_roam('掉台归位接管', force=True)" in CODE
   and CODE.count('_b_lock_drop(\'掉台归位接管\')') == 1)
zone = CODE[CODE.index("_b_lock_drop('掉台归位接管')"):CODE.index("_b_lock_drop('掉台归位接管')") + 700]
ck('S3 归位处边沿块内不再出现任何 _clear_* 赋值', not re.search(r'self\._clear_\w+\s*=', zone))
# 让位块边界要取准: 首轮用 'if _arrived_far' 截尾, 但那是 1719 才定义的函数 → 切片跨到后面
# 若干相位的【正常清理】里, 抓到 _clear_* 属假阳性(产品没问题, 断言写歪)。现按块内唯一锚点截。
i = CODE.index('_eng_e = self._far_lock_backoff_ok()')
j = CODE.index('return', CODE.index('切主线打怪', i))
z2 = CODE[i:j]
ck('S4 让位块内不再手工清字段(全交出口)', not re.search(r'self\._clear_\w+\s*=', z2),
   '块长=%d' % len(z2))
ck('S5 出口签名带 force/keep_expand 且均默认 False(老调用零影响)',
   'def _combat_reset_roam(self, why, force=False, keep_expand=False):' in CODE
   and CODE.count('def _combat_reset_roam') == 1)
ck('S5b keep_expand 分支只在出口内判一次(不在调用点各写各的)',
   CODE.count('if not keep_expand:') == 1)
ck('S6 保护条件已升级为 and not force(不是删保护)', "_ph == 'cross_down' and not force:" in CODE)
# S7 只能在【含注释】的原文里判(剥注释版把 _far_persist_expand = True 后面的说明一起吃掉了)
# ★[2026-11-24 用户重申「进正常寻怪大小才收; 下跳的要下跳到绿线上重合才收」] 原断言要求"套二仍手清六项",
#   那是当年为了保住放大(出口会关放大)而留的第二套实现; 现保放大由出口的 keep_expand 态承担 →
#   套二手清已删, 断言随之翻正: 期望块内【没有】手清、【没有】缩回, 且两处都调同一态。
def _fn(name):
    for nd in ast.walk(tree):
        if isinstance(nd, ast.FunctionDef) and nd.name == name:
            return ast.get_source_segment(src, nd) or ''
    return ''


k = src.index("self._roam_phase_log('', '放大→上下层有怪")
blk = src[k - 1500:k + 60]
ck('S7 跨台出发两套合一: 套二已无手清六项, 走同一 keep_expand 态且块内不缩回(刀7后仅wait_expand 1处)',
   CODE.count("self._combat_reset_roam('跨台出发', keep_expand=True)") == 1
   and "self._clear_phase = ''" not in blk and '_far_persist_expand = False' not in blk
   and '_far_persist_expand = True' in blk, '套二块长=%d' % len(blk))
ck('S7b 缩回/让位唯一闸已接上跨层途中闸',
   'if self._far_cross_down_pending():' in _fn('_far_lock_backoff_ok'))
ck('S7c 跨层闸三条件齐: 仅 cross_down + 已锁层号 + 未落到目标层 才拦(无层号降级放行)',
   all(x in _fn('_far_cross_down_pending') for x in
       ("!= 'cross_down'", 'is None', 'not self._roam_on_target_layer()')))
ck('S7d 跨层闸只在唯一闸里消费一处(不另造第二把尺)',
   CODE.count('_far_cross_down_pending()') == 1
   and CODE.count('_far_cross_down_pending') == 2,      # 2 = 定义 + 唯一闸那一处
   '消费=%d 含定义=%d' % (CODE.count('_far_cross_down_pending()'), CODE.count('_far_cross_down_pending')))

ck('S8 活代码里 _roam_walk_deadline=0 只剩出口一处',
   len(re.findall(r'self\._roam_walk_deadline = 0', CODE)) == 1,
   'n=%d' % len(re.findall(r'self\._roam_walk_deadline = 0', CODE)))
ck('S8b 活代码里 _roam_patrol_deadline=0 只剩出口一处(出发0.5~1s窗复位清)',
   len(re.findall(r'self\._roam_patrol_deadline = 0', CODE)) == 1,
   'n=%d' % len(re.findall(r'self\._roam_patrol_deadline = 0', CODE)))

print('\n===== 结果: %d 项, 失败 %d =====' % (NEED, len(FAIL)))
for f in FAIL:
    print('   FAIL ->', f)
sys.exit(1 if FAIL else 0)
