# -*- coding: utf-8 -*-
# D-1 (dt_main.py 显示·无行为改动): 巡路剩余路径重绘为 —— 走路=橙色虚线(点阵) / 所选梯子=橙色实线+±8橙半透明带 /
#   跳=蓝色三角(尖朝跳向) / 目标点=橙色实心圆(去红) / 删小地图步数序号, 改 _state_log 状态栏显示。
# 命中唯一 [start..end] 区间才改; 幂等(已含新标记串则跳过)。
import io

F = 'dt_main.py'
L = io.open(F, encoding='utf-8').read().split('\n')

if any('D·用户定稿' in l for l in L):
    print('SKIP: 已是 D 显示版, 未改动')
    raise SystemExit(0)

# start = _rcol 定义行
starts = [i for i, l in enumerate(L) if l.strip().startswith('_rcol = {"walk": (255, 255, 0),')]
assert len(starts) == 1, '_rcol 起点命中=%d(应1)' % len(starts)
start = starts[0]
IND = L[start][:len(L[start]) - len(L[start].lstrip())]
assert IND == ' ' * 12, '期望12空格缩进, 实际=%r' % IND

# end = _putcn 收尾行 (_re[0] + 6, _re[1] - 6)
ends = [i for i in range(start, min(len(L), start + 80)) if '_re[0] + 6, _re[1] - 6' in L[i]]
assert len(ends) == 1, 'end(_putcn 收尾)命中=%d(应1)' % len(ends)
end = ends[0]

# 校验旧块内含将要删除的关键元素(防误配到别的块)
old = '\n'.join(L[start:end + 1])
assert '"ladder": (0, 165, 255), "descend": (255, 0, 255)}' in old, '旧块缺 _rcol ladder/descend 行'
assert 'cv2.putText' in old and '_rhead + _pi' in old, '旧块缺序号 putText'
assert '(0, 0, 255), 2)' in old, '旧块缺红色目标圈'
assert '巡路剩%d点' in old, '旧块缺地图"巡路剩N点"文字'

I = IND            # 12
J = IND + '    '   # 16
K = IND + '        '  # 20
M = IND + '            '  # 24

NEW = '\n'.join([
    I + "# ★[2026-11-15 D·用户定稿] 路径按【线型】区分(走路=橙虚线点阵 / 梯子区=橙实线+±8橙半透明带 / 跳=蓝三角尖朝跳向 /",
    I + "#   下跳=紫引导线), 目标点=橙色实心圆(去红); 小地图不再打每点序号(改由 _state_log 状态栏显进度)。",
    I + "_ORANGE = (0, 165, 255)",
    I + "_BLUE = (255, 0, 0)",
    I + "_rcol = {\"walk\": _ORANGE, \"jump\": _BLUE, \"ladder\": _ORANGE, \"descend\": (255, 0, 255)}",
    I + "for _i in range(1, len(_rsp)):",
    J + "_a = _racts[_i] if _i < len(_racts) else 'walk'",
    J + "_c1 = (float(_rsp[_i - 1][0]), float(_rsp[_i - 1][1]))",
    J + "_c2 = (float(_rsp[_i][0]), float(_rsp[_i][1]))",
    J + "if _a == 'jump':",
    K + "# 蓝色三角, 尖指向跳的方向(朝落点 _c2); 起点侧开口成箭头",
    K + "_p1 = _rpx(_c1[0], _c1[1]); _p2 = _rpx(_c2[0], _c2[1])",
    K + "_vx = _p2[0] - _p1[0]; _vy = _p2[1] - _p1[1]",
    K + "_vl = (_vx * _vx + _vy * _vy) ** 0.5",
    K + "if _vl >= 1.0:",
    M + "_ux = _vx / _vl; _uy = _vy / _vl; _hw = 4.0",
    M + "_b1 = (int(_p1[0] - _uy * _hw), int(_p1[1] + _ux * _hw))",
    M + "_b2 = (int(_p1[0] + _uy * _hw), int(_p1[1] - _ux * _hw))",
    M + "cv2.fillPoly(map_display, [np.array([_p2, _b1, _b2], np.int32)], _BLUE)",
    K + "continue",
    J + "if _a == 'ladder':",
    K + "# 所选梯子: ±band 橙半透明带(底端点=脚下 _c1 取夹取半宽) + 沿梯身橙实线",
    K + "_eng = getattr(self, '_roam_engine', None)",
    K + "_lx, _bd = (_eng.ladder_band(_c1[0], _c1[1]) if hasattr(_eng, 'ladder_band') else (_c1[0], 8.0))",
    K + "if _lx is None:",
    M + "_lx = _c1[0]",
    K + "_xa = _rpx(float(_lx) - float(_bd), _c1[1]); _xb = _rpx(float(_lx) + float(_bd), _c2[1])",
    K + "_rx0 = max(0, min(_xa[0], _xb[0])); _rx1 = min(render_w - 1, max(_xa[0], _xb[0]))",
    K + "_ry0 = max(0, min(_xa[1], _xb[1])); _ry1 = min(render_h - 1, max(_xa[1], _xb[1]))",
    K + "if _rx1 > _rx0 and _ry1 > _ry0:",
    M + "_roi = map_display[_ry0:_ry1 + 1, _rx0:_rx1 + 1]",
    M + "_ovl = np.full(_roi.shape, _ORANGE, np.uint8)",
    M + "map_display[_ry0:_ry1 + 1, _rx0:_rx1 + 1] = cv2.addWeighted(_ovl, 0.30, _roi, 0.70, 0)",
    K + "_ltop = _rpx(float(_lx), _c2[1])",
    K + "_lbot = _rpx(float(_lx), _c1[1])",
    K + "cv2.line(map_display, _lbot, _ltop, _ORANGE, 2, cv2.LINE_AA)",
    K + "continue",
    J + "_col = _rcol.get(_a, _ORANGE)",
    J + "_dense = self._roam_dense_green_pts(_c1, _c2, 2.0) if _a == 'walk' else []",
    J + "_poly = _dense if _dense else [_c1, _c2]",
    J + "if len(_poly) >= 2:",
    K + "_sp = np.array([_rpx(_dx, _dy) for (_dx, _dy) in _poly], np.int32).reshape(-1, 1, 2)",
    K + "cv2.polylines(map_display, [_sp], False, _col, 1)",
    K + "for _pp in _poly:",
    M + "cv2.circle(map_display, _rpx(_pp[0], _pp[1]), 1, _col, -1)",
    I + "for _pt in _rsp:",
    J + "cv2.circle(map_display, _rpx(float(_pt[0]), float(_pt[1])), 2, _ORANGE, -1)",
    I + "cv2.circle(map_display, _rpx(float(_rsp[0][0]), float(_rsp[0][1])), 4, (0, 255, 0), 2)",
    I + "_re = _rpx(float(_rsp[-1][0]), float(_rsp[-1][1]))",
    I + "cv2.circle(map_display, _re, 4, _ORANGE, -1)",
    I + "self._state_log(\"巡路 剩%d点/自#%d\" % (len(_rsp), _rhead))",
])

io.open(F, 'w', encoding='utf-8', newline='\n').write('\n'.join(L[:start] + NEW.split('\n') + L[end + 1:]))
print('OK: 显示块 行 %d..%d 换为【橙虚线走/橙实线梯+±8带/蓝三角跳/橙实心目标/序号进状态栏】' % (start + 1, end + 1))
