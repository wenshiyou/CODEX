# -*- coding: utf-8 -*-
"""L2 核验: 「第二次出发重算 → 目标自动变成对头(返回)」——用户核心症状的正面对证
抽盘上真码 _roam_far_side_dest + _arrived_far 的判据式, 喂真值场景(台区间 xs=40..140):
  S1 人在中部   → 取左端为远端, 停点落在端点内 stop_d
  S2 人已站右停点118 → 重算必须给出【左】停点(返回), 且此刻到端判据为假(还要走)
  S3 人站左停点  → 重算必须给出【右】停点
  S4 短台 span=30 → 停距限幅后停点仍在台内(旧钳制未被本次改动影响)
  S5 走到新停点 → 到端判据必须为真(停下放大)
说明: _roam_snap_node 打桩返回 None = 不吸附(验的是方向与停距, 不含吸附偏移)。
"""
import ast
import io
import math

SRC = io.open('combat_core.py', encoding='utf-8').read()
tree = ast.parse(SRC)
ok = bad = 0


def chk(name, cond, detail=''):
    global ok, bad
    if cond:
        ok += 1
        print('  [OK ] %s %s' % (name, detail))
    else:
        bad += 1
        print('  [FAIL] %s %s' % (name, detail))


def cv(name, default=None):
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if getattr(t, 'id', '') == name:
                    return ast.literal_eval(n.value)
    return default


MIN_D, MAX_D = cv('FAR_STOP_MIN_PX'), cv('FAR_STOP_MAX_PX')
BAND, LEAD = cv('FAR_NOFOLD_MIN_BAND_PX'), cv('FAR_STOP_LEAD_PX')
MINSIDE = cv('ROAM_MIN_SIDE_PX')
chk('读到盘上常量', None not in (MIN_D, MAX_D, BAND, LEAD, MINSIDE),
    'min=%s max=%s band=%s lead=%s minside=%s' % (MIN_D, MAX_D, BAND, LEAD, MINSIDE))

fd = next((n for n in ast.walk(tree)
           if isinstance(n, ast.FunctionDef) and n.name == '_roam_far_side_dest'), None)
seg_fd = ast.get_source_segment(SRC, fd)
assert seg_fd.lstrip().startswith('def _roam_far_side_dest'), '抠错函数'

class Stub:
    """只提供真函数要读的几个入口, 数据=一条水平台 40..140 (或短台 span)"""

    def __init__(self, dot, xs=(40.0, 140.0), y=82.0, tid=7):
        self._player_map_pos = dot
        self._xs = xs
        self._y = y
        self._tid = tid
        self._clear_dest_meta = None
        self._far_dest_why = ''

    def _pf_of_dot(self, p):
        return {'id': self._tid}

    def _get_current_manual_platform(self):
        return {'id': self._tid}

    def _platform_points(self, cur):
        return [(self._xs[0], self._y), ((self._xs[0] + self._xs[1]) / 2.0, self._y),
                (self._xs[1], self._y)]

    def _platform_y_at_x(self, pts, x):
        return self._y if self._xs[0] - 0.01 <= x <= self._xs[1] + 0.01 else None

    def _roam_snap_node(self, pts, tx, ty):
        return None

    def _rlog_throttle(self, *a, **k):
        pass


def far_dest(dot, xs=(40.0, 140.0)):
    ns = {'math': math, 'random': __import__('random'), 'abs': abs,
          'float': float, 'tuple': tuple, 'int': int, 'isinstance': isinstance, 'len': len,
          'FAR_STOP_MIN_PX': MIN_D, 'FAR_STOP_MAX_PX': MAX_D,
          'FAR_NOFOLD_MIN_BAND_PX': BAND, 'ROAM_MIN_SIDE_PX': MINSIDE}
    exec(compile(seg_fd, '<fd>', 'exec'), ns)
    s = Stub(dot, xs)
    ns['self'] = s
    return ns['_roam_far_side_dest'](s), s._clear_dest_meta


def arrived(meta, dot):
    """用盘上判据式子算(与 _arrived_far 同一行表达式)"""
    d = math.hypot(dot[0] - meta['far'][0], dot[1] - meta['far'][1])
    return d <= max(1.0, meta['stop_d'] + LEAD), d


# ---- S1 中部 ----
d1, m1 = far_dest((90.0, 82.0))
chk('S1 人在中部 → 目标算得出', d1 is not None and m1 is not None, 'dest=%s' % (d1 and (round(d1[0]),)))
chk('S1b 停点离端点 = stop_d', abs(abs(d1[0] - m1['far'][0]) - m1['stop_d']) < 0.01,
    'dest=%.1f far=%.1f stop_d=%.1f' % (d1[0], m1['far'][0], m1['stop_d']))

# ---- S2 关键: 人已站在右停点(=S1 若选了右端的情况) → 重算必须给左 ----
right_stop = 140.0 - m1['stop_d']          # 右停点(离右端 stop_d)
d2, m2 = far_dest((right_stop, 82.0))
chk('S2 人站在右端停点%.0f → 远端重算成【左端】= 会返回' % right_stop,
    m2['far'][0] < right_stop, 'far=%.0f dest=%.0f' % (m2['far'][0], d2[0]))
chk('S2b 此刻"到端"判据为假(还得走)', arrived(m2, (right_stop, 82.0))[0] is False,
    'd=%.1f 判据≤%.1f' % (arrived(m2, (right_stop, 82.0))[1], m2['stop_d'] + LEAD))
chk('S2c 走到新停点后判到(停下放大)', arrived(m2, (d2[0], d2[1]))[0] is True,
    'd=%.1f 判据≤%.1f' % (arrived(m2, (d2[0], d2[1]))[1], m2['stop_d'] + LEAD))

# ---- S3 反向: 人站左停点 → 给右 ----
left_stop = 40.0 + m1['stop_d']
d3, m3 = far_dest((left_stop, 82.0))
chk('S3 人站在左端停点%.0f → 远端重算成【右端】' % left_stop,
    m3['far'][0] > left_stop, 'far=%.0f dest=%.0f' % (m3['far'][0], d3[0]))

# ---- S4 短台 span=30: 人站 55 时远侧只剩 15px < ROAM_MIN_SIDE_PX(24) → 贴边不出目标, 且必须留原因 ----
s4_dot = (55.0, 82.0)
d4, m4 = far_dest(s4_dot, xs=(40.0, 70.0))
why4 = Stub(s4_dot, (40.0, 70.0))
if d4 is None:
    # 期望: 按贴边规则正当拒绝, 并把原因写进 _far_dest_why(不许静默)
    ns = {'math': math, 'random': __import__('random'), 'abs': abs,
          'float': float, 'tuple': tuple, 'int': int, 'isinstance': isinstance, 'len': len,
          'FAR_STOP_MIN_PX': MIN_D, 'FAR_STOP_MAX_PX': MAX_D,
          'FAR_NOFOLD_MIN_BAND_PX': BAND, 'ROAM_MIN_SIDE_PX': MINSIDE}
    exec(compile(seg_fd, '<fd>', 'exec'), ns)
    ns['self'] = why4
    ns['_roam_far_side_dest'](why4)
    chk('S4 短台 span=30 人贴边 → 正当不出目标且留原因',
        d4 is None and bool(why4._far_dest_why), 'why=%s' % why4._far_dest_why)
else:
    band = 30.0 - 2.0 * m4['stop_d']
    chk('S4 短台限幅后可走带>=BAND 且停点在台内',
        band >= BAND - 0.01 and 40.0 - 0.01 <= d4[0] <= 70.0 + 0.01,
        'stop_d=%.1f 可走带=%.1f dest=%.0f' % (m4['stop_d'], band, d4[0]))

print('\n结果: %d OK / %d FAIL' % (ok, bad))
raise SystemExit(0 if bad == 0 else 1)
