# -*- coding: utf-8 -*-
"""[2026-11-24 巡游优化版 L2 自检]
真码来自 combat_core.py(AST 抠函数, 不复制实现); 数据用真录 route_022 绿线。
覆盖: ①极限停距20~25 ②短台可走带钳制 ③提前刹车判据 ④dest/meta 成对
     ⑤到层正面信号 ⑥相位机结构断言(时限只开视野/到端不换端/复位只保cross_down)
"""
import ast
import io
import json
import math
import random
import re
import sys

SRC = r'G:\DeskTools_src\combat_core.py'
DTS = r'G:\DeskTools_src\dt_main.py'
RT = r'G:\DeskTools_src\data\route_022_platforms.json'
NEED = 0
FAIL = []


def ck(name, ok, extra=''):
    global NEED
    NEED += 1
    print('%s %-58s %s' % ('[OK]' if ok else '[FAIL]', name, extra))
    if not ok:
        FAIL.append(name)


src = io.open(SRC, encoding='utf-8', errors='ignore').read()
tree = ast.parse(src)
funcs = {}
for nd in ast.walk(tree):
    if isinstance(nd, ast.FunctionDef) and nd.name in (
            '_roam_far_side_dest', '_roam_dest_keeps_pair', '_roam_on_target_layer'):
        funcs[nd.name] = ast.get_source_segment(src, nd)
ck('AST 抠到 3 个真函数', len(funcs) == 3, ','.join(sorted(funcs)))

# ---- 常量: 从 dt_main 真源读(覆盖块口径), 缺则用 combat_core 兜底 ----
dt = io.open(DTS, encoding='utf-8', errors='ignore').read()


def cval(key, default=None):
    m = re.search(r'^%s\s*=\s*([0-9.]+)' % key, dt, re.M)
    if m:
        return float(m.group(1))
    m = re.search(r'^%s\s*=\s*([0-9.]+)' % key, src, re.M)
    return float(m.group(1)) if m else default


SMIN = cval('FAR_STOP_MIN_PX')
SMAX = cval('FAR_STOP_MAX_PX')
BAND = cval('FAR_NOFOLD_MIN_BAND_PX')
LEAD = cval('FAR_STOP_LEAD_PX')
ck('四把新尺都在 dt_main 真源且有值',
   None not in (SMIN, SMAX, BAND, LEAD) and SMIN == 20.0 and SMAX == 25.0 and BAND == 15.0,
   'min=%s max=%s band=%s lead=%s' % (SMIN, SMAX, BAND, LEAD))
def _code_lines(t):
    return [ln for ln in t.split('\n') if not ln.strip().startswith('#')]


ck('FAR_STAND_SCAN_MS 无活代码引用(只许剩沿革注释)',
   all('FAR_STAND_SCAN_MS' not in ln for ln in _code_lines(src) + _code_lines(dt)))


# ---- 造一个 stub self, 只喂真函数要用的东西 ----
class Stub(object):
    pass


def make_stub(plats, dot):
    s = Stub()
    s._player_map_pos = dot
    s._far_dest_why = ''
    s._clear_dest_meta = None
    s._clear_down_tid = None
    s._logs = []
    s.platforms = plats

    def _active_platforms():
        return [int(p['id']) + 1 for p in plats]

    def _platform_points(pf):
        return [(float(a), float(b)) for a, b in pf['points']]

    def _platform_y_at_x(pts, x):
        if not pts:
            return None
        xs = [p[0] for p in pts]
        if x <= xs[0]:
            return pts[0][1]
        if x >= xs[-1]:
            return pts[-1][1]
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            if x0 <= x <= x1 and x1 > x0:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return pts[-1][1]

    def _pf_of_dot(pt):
        best, bd = None, 1e18
        for pf in plats:
            pts = [(float(a), float(b)) for a, b in pf['points']]
            for i in range(len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                dx, dy = (x1 - x0), (y1 - y0)
                L2 = dx * dx + dy * dy
                t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((pt[0] - x0) * dx + (pt[1] - y0) * dy) / L2))
                d = math.hypot(pt[0] - (x0 + t * dx), pt[1] - (y0 + t * dy))
                if d < bd:
                    bd, best = d, pf
        return best if bd <= 6.0 else None

    def _get_current_manual_platform():
        return None

    def _roam_snap_node(pts, x, y):
        return min(pts, key=lambda p: math.hypot(p[0] - x, p[1] - y))

    def _rlog_throttle(k, msg, ms, log='behavior'):
        s._logs.append((k, msg))

    s._active_platforms = _active_platforms
    s._platform_points = _platform_points
    s._platform_y_at_x = _platform_y_at_x
    s._pf_of_dot = _pf_of_dot
    s._get_current_manual_platform = _get_current_manual_platform
    s._roam_snap_node = _roam_snap_node
    s._rlog_throttle = _rlog_throttle
    for nm, body in funcs.items():
        ns = {}
        exec(compile('import math, random\n' + body, '<f>', 'exec'),
             dict(math=math, random=random, FAR_STOP_MIN_PX=SMIN, FAR_STOP_MAX_PX=SMAX,
                  FAR_NOFOLD_MIN_BAND_PX=BAND, ROAM_MIN_SIDE_PX=24.0), ns)
        setattr(Stub, nm, ns[nm])
    return s


data = json.load(io.open(RT, encoding='utf-8', errors='ignore'))
plats = []
for k, pf in enumerate(data.get('platforms') or data if isinstance(data, list) else data.get('platforms', [])):
    pts = pf.get('points') or pf.get('poly') or []
    if len(pts) >= 2:
        plats.append({'id': pf.get('id', k), 'points': pts})
if not plats:
    raw = data if isinstance(data, list) else data.get('platforms', [])
    for k, pf in enumerate(raw):
        pts = pf if isinstance(pf, list) else (pf.get('points') or [])
        if len(pts) >= 2:
            plats.append({'id': k, 'points': pts})
print('route_022 台数=%d 台长=%s' % (len(plats),
      [round(max(p[0] for p in pf['points']) - min(p[0] for p in pf['points'])) for pf in plats]))

# (挂载检查挪到首次真调用之后, 见 S1c)

# ================= 场景1: 长台(台0 span82) 人靠右 → 目标应在左端内20~25 =================
random.seed(7)
s = make_stub(plats, (135.0, 81.0))
d = s._roam_far_side_dest()
mt = s._clear_dest_meta
span0 = max(p[0] for p in plats[0]['points']) - min(p[0] for p in plats[0]['points'])
ok1 = (d is not None and mt is not None and 20.0 <= mt['stop_d'] <= 25.0
       and abs(mt['dest'][0] - d[0]) <= 0.5 and abs(mt['dest'][1] - d[1]) <= 0.5)
ck('S1 长台(span%.0f): 停距落在20~25 且 meta.dest 与返回 dest 成对' % span0, ok1,
   'dest=%s stop_d=%.1f far=%s' % (d and (int(d[0]), int(d[1])), mt and mt['stop_d'], mt and mt['far']))
ok1b = d is not None and d[0] < 135.0
ck('S1b 长台: 人在右端 → 目的地在更远的左端(方向翻边正确)', ok1b)
ck('S1c 三个真函数已挂上(经真调用证明)',
   all(hasattr(Stub, n) for n in ('_roam_far_side_dest', '_roam_dest_keeps_pair', '_roam_on_target_layer')))

# ================= 场景2: 短台(台2 span60) 停距必须被钳制, 极限线不落台外 =================
random.seed(11)
sp = [p for p in plats]
short = sp[2] if len(sp) > 2 else sp[-1]
xsl = min(p[0] for p in short['points'])
xsr = max(p[0] for p in short['points'])
ys = [p[1] for p in short['points']]
s2 = make_stub(sp, (xsl + 2.0, ys[0]))
d2 = s2._roam_far_side_dest()
m2 = s2._clear_dest_meta
span2 = xsr - xsl
if d2 is None:
    ck('S2 短台(span%.0f): 能算出目的地(太短则按台太短门拒出发)' % span2, False,
       'why=%s' % s2._far_dest_why)
else:
    band = span2 - 2.0 * m2['stop_d']
    inside = min(xsl, xsr) - 0.5 <= d2[0] <= max(xsl, xsr) + 0.5
    ck('S2 短台(span%.0f): 可走带钳制后 ≥%.0fpx 且极限线落在台内' % (span2, BAND),
       band >= BAND - 0.01 and inside, 'stop_d=%.1f 可走带=%.1f dest_x=%.0f 台区间=[%.0f,%.0f]'
       % (m2['stop_d'], band, d2[0], xsl, xsr))
    ck('S2b 短台(span%.0f): 本就够带则不钳, 钳了则必留痕' % span2,
       (band >= BAND) or any(k == 'far_clamp' for k, _ in s2._logs),
       '可走带=%.1f 留痕=%s' % (band, [m for k, m in s2._logs if k == 'far_clamp'] or '无'))

# ---- 场景2c: 合成 span=52 的更短台 → 抽到任何 20~25 都必须钳制(60-2*25=10<15, 52-2*20=12<15) ----
_hit = 0
for _sd_seed in range(4):
    random.seed(_sd_seed)
    _sp52 = [{'id': 0, 'points': [(60.0, 101.0), (112.0, 101.0)]}]
    _s2c = make_stub(_sp52, (62.0, 101.0))
    _d2c = _s2c._roam_far_side_dest()
    if _d2c is None:
        continue
    _hit += 1
    _m2c = _s2c._clear_dest_meta
    ck('S2c 合成台span52 seed=%d: 停距收到≤18.5 + 可走带≥15 + 极限线在台内 + 有留痕' % _sd_seed,
       _m2c['stop_d'] <= 18.5 + 1e-6 and 52.0 - 2.0 * _m2c['stop_d'] >= BAND - 0.01
       and 59.5 <= _d2c[0] <= 112.5 and any(k == 'far_clamp' for k, _ in _s2c._logs),
       'stop_d=%.1f 可走带=%.1f dest_x=%.0f' % (_m2c['stop_d'], 52.0 - 2 * _m2c['stop_d'], _d2c[0]))
ck('S2d 合成短台至少跑出 3 个样本(证明台长52 未被"台太短"门拒掉)', _hit >= 3, 'n=%d' % _hit)

# ================= 场景3: dest/meta 成对校验 =================
s3 = make_stub(sp, (135.0, 81.0))
_ck = s3._roam_far_side_dest()
_ckm = s3._clear_dest_meta
ck('S3 meta 带 dest 字段(成对锁存)', 'dest' in (_ckm or {}), str(sorted((_ckm or {}).keys())))
ck('S3a 成对的 dest 原样返回', s3._roam_dest_keeps_pair(_ck) == _ck)
ck('S3b 换了 dest(旧点)→ 判不成对返回 None', s3._roam_dest_keeps_pair((_ck[0] + 6.0, _ck[1])) is None)
s3._clear_dest_meta = None
ck('S3c meta 被清 → 旧 dest 作废逼重算', s3._roam_dest_keeps_pair(_ck) is None)

# ================= 场景4: 到层正面信号 =================
s4 = make_stub(sp, (xsl + 3.0, ys[0]))
ck('S4 未锁存层号 → False(不硬猜)', s4._roam_on_target_layer() is False)
s4._clear_down_tid = short['id']
ck('S4a 光点已在目标层台 → True', s4._roam_on_target_layer() is True)
s4._player_map_pos = (135.0, 81.0)
s4._clear_down_tid = plats[0]['id']
ck('S4b 锁存层号与当前台一致 → True', s4._roam_on_target_layer() is True)
s4._clear_down_tid = 999
ck('S4c 层号不一致 → False', s4._roam_on_target_layer() is False)

# ================= 场景5: 相位机结构断言(源码级, 真机再验行为) =================
body = src[src.index("    def _roam_feed_goal"):]
body = body[:body.index("\n    def ")] if "\n    def " in body[10:] else body
ck('S5 行走段以4~6s计时到为唯一停车判据(消费 _roam_walk_deadline)',
   "if _now_p >= float(getattr(self, '_roam_walk_deadline', 0) or 0):" in body)
ck('S5b 旧的 or 判停已物理删除', re.search(r'if _arrived_far\(_dest\) or', body) is None)
ck('S5c 计时到才进 wait_expand, 且文案为"行走4~6s计时到"',
   '行走4~6s计时到→停止移动' in body)
ck('S5d 到端只等: clear_goal 文案不换端', "m.clear_goal('到端无怪→原地放大等(不换端)')" in body)
ck('S5e 全文件 "phase=to_opposite" 只剩主出发支一处(到端不再触发换端)',
   src.count("self._clear_phase = 'to_opposite'") == 1,
   'n=%d' % src.count("self._clear_phase = 'to_opposite'"))
ck('S5e2 整函数 far_side_dest 共3处(to_opposite兜底+撞线掉头+主出发)',
   body.count('self._roam_far_side_dest()') == 3, 'n=%d' % body.count('self._roam_far_side_dest()'))
ck('S5f 撞极限线掉头不停(重算远端续走, 计时不重置)',
   '_rev = self._roam_far_side_dest()' in body and '撞极限线→掉头往回走(计时不重置)' in body)
rs = src[src.index('    def _combat_reset_roam'):src.index('    def _roam_feed_goal')]
ck('S6 复位保护名单只剩 cross_down', "'wait_expand'" not in rs and "== 'cross_down'" in rs)
ck('S6b 复位连带清 _clear_down_tid(防陈旧误判到层)', '_clear_down_tid = None' in rs)
ck('S7 提前刹车方向已修正为加号(减号/+2.0容差都不得残留)',
   '+ FAR_STOP_LEAD_PX' in src and '- FAR_STOP_LEAD_PX' not in src
   and 'stop_d\', 0.0)) + 2.0' not in src)
ck('S7b 出发支一律重算: keeps_pair 调用点只剩同段续跑 1 处(11-24(二)用户令)',
   src.count('self._roam_dest_keeps_pair(') == 1,
   'n=%d' % src.count('self._roam_dest_keeps_pair('))

print('\n===== 结果: %d 项, 失败 %d =====' % (NEED, len(FAIL)))
for f in FAIL:
    print('   FAIL ->', f)
sys.exit(1 if FAIL else 0)
