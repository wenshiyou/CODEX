# -*- coding: utf-8 -*-
"""L2: 真码执行 combat_core._roam_far_side_dest(依赖桩只给现成口径), 场景=1号台真实录点几何 X57~139."""
import sys, random
sys.path.insert(0, r'G:\DeskTools_src')
import combat_core
P, F = [], []
def ck(n, c, g=None):
    (P if c else F).append(n + ('' if c else ' << got=%r' % (g,)))

class H(combat_core.CombatCoreMixin):
    def __init__(self, pts, dot):
        self._pts = pts; self._player_map_pos = dot
        self._far_dest_why = ''; self._clear_dest_meta = None
    def _pf_of_dot(self, dot): return {'id': 0, 'points': self._pts}
    def _platform_points(self, cur): return cur['points']
    def _platform_y_at_x(self, pts, x):
        xs = [float(p[0]) for p in pts]
        if x < min(xs) - 1e-6 or x > max(xs) + 1e-6: return None
        return float(pts[0][1])
    def _roam_snap_node(self, pts, x, y): return None

pts1 = [[57, 82], [139, 82]]     # 1号台两端(录点42个, 首末即端点)
h = H(pts1, (100.0, 82.0))       # 人在中段
sds = []
ok_rng = ok_dist = ok_span = True
for i in range(3000):
    d = h._roam_far_side_dest()
    sd = h._clear_dest_meta['stop_d']; far = h._clear_dest_meta['far']
    sds.append(sd)
    if not (30.0 <= sd <= 35.0): ok_rng = False
    if abs(abs(d[0] - far[0]) - sd) > 1e-6: ok_dist = False
    if not (30.0 <= d[0] - 57.0 <= 52.0 and 30.0 <= 139.0 - d[0] <= 52.0): ok_span = False
ck('1号台 停距全落30~35区间(min=%.2f max=%.2f)' % (min(sds), max(sds)), ok_rng)
ck('到点判据自洽: 目的点距远端=stop_d', ok_dist)
ck('目的点不越台不出线', ok_span)
ck('区间是随机不是定值(样本>10个不同值)', len(set(round(v, 3) for v in sds)) > 10, len(set(sds)))

# 一次定死: 出发锁存后同一段不重抽(meta与dest同源)
d1 = h._roam_far_side_dest(); m1 = dict(h._clear_dest_meta)
ck('出发即锁存meta(dest按meta算)', abs(abs(d1[0] - m1['far'][0]) - m1['stop_d']) < 1e-9)

# 短台守卫仍在: span=43 < 2*24 → 不出发
h2 = H([[57, 82], [100, 82]], (80.0, 82.0))
ck('短台守卫=不出发+留痕', h2._roam_far_side_dest() is None and '台太短' in str(h2._far_dest_why), h2._far_dest_why)

# 60块短台(3号台): 两端极限线会贴身/重叠——新尺事实记录(不误崩即可)
h3 = H([[72, 101], [132, 101]], (102.0, 101.0))
d3 = h3._roam_far_side_dest(); sd3 = h3._clear_dest_meta['stop_d']
ck('60块台仍能出目的地(两极限线间距=%d块: 新尺下贴中央)' % int(60 - 2 * sd3), d3 is not None)
print('== 巡游极限停距30~35 L2 ==  PASS %d / FAIL %d' % (len(P), len(F)))
for x in P: print('  [PASS]', x)
for x in F: print('  [FAIL]', x)
sys.exit(1 if F else 0)
