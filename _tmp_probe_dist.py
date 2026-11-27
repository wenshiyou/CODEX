# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, r"C:\DeskTools_src")
from dt_main import MinimapRouteRecorder as M
pts = [[50, 100], [150, 120]]
print("_point_to_polyline_dist 签名:", M._point_to_polyline_dist.__code__.co_varnames[:4])
for probe in [(100, 110), (100, 111), (100, 113), (153, 120)]:
    try:
        d = M._point_to_polyline_dist(None, probe[0], probe[1], pts)
    except Exception as e:
        d = "EXC %r" % (e,)
    print("光点", probe, "-> 垂距", d)
