# -*- coding: utf8 -*-
# [2026-11-22 排障只读工具] 定位"巡路目标坐标(715,201)算不出路:目标离绿线太远,无图节点":
# 扫 route_022 各平台录点, 找 (715,201) 附近点、它属于哪条线、线的x覆盖、以及勾选情况。只读不改。
import io, json, math, os

D = r'G:\DeskTools_src\data'
T = (715.0, 201.0)

pf = json.load(io.open(os.path.join(D, 'route_022_platforms.json'), encoding='utf8'))
print('platforms 顶层类型:', type(pf).__name__)
items = pf if isinstance(pf, list) else pf.get('platforms', pf)
if isinstance(items, dict):
    print('dict keys:', list(items.keys())[:10])
    items = items.get('list') or list(items.values())

for k, p in enumerate(items):
    if not isinstance(p, dict):
        print('非dict项:', p)
        continue
    pts = p.get('points') or p.get('pts') or []
    pid = p.get('id', k)
    sel = p.get('selected', p.get('checked', '?'))
    if not pts:
        print('平台%s: 无点 selected=%s' % (pid, sel))
        continue
    xs = [float(q[0]) for q in pts]; ys = [float(q[1]) for q in pts]
    near = [(round(float(q[0]), 1), round(float(q[1]), 1), round(math.hypot(float(q[0]) - T[0], float(q[1]) - T[1]), 1)) for q in pts
            if math.hypot(float(q[0]) - T[0], float(q[1]) - T[1]) <= 40.0]
    hit = any(math.hypot(float(q[0]) - T[0], float(q[1]) - T[1]) <= 6.0 for q in pts)
    print('平台%s selected=%s 点数=%d x=[%.0f..%.0f] y=[%.0f..%.0f]%s 40px内近点=%s'
          % (pid, sel, len(pts), min(xs), max(xs), min(ys), max(ys),
             '  <== 恰有(715,201)±6的录点!' if hit else '', near))

for fn in ('route_022_calib.json', 'route_022_jumps.json', 'route_022_ladders.json', 'route_022_ladder_tpl.json'):
    fp = os.path.join(D, fn)
    if os.path.exists(fp):
        j = json.load(io.open(fp, encoding='utf8'))
        s = json.dumps(j, ensure_ascii=False)
        print('%s: %s' % (fn, s[:400]))
# plans.json: 巡游勾选来源之一
pp = os.path.join(D, 'plans.json')
if os.path.exists(pp):
    print('plans.json:', io.open(pp, encoding='utf8').read()[:800])
rp = os.path.join(D, 'route_config.json')
if os.path.exists(rp):
    print('route_config.json:', io.open(rp, encoding='utf8').read()[:300])
