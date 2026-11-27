# -*- coding: utf-8 -*-
# F: 手动跳标记(_jump_marks)显示由"白色短线"改为【单向蓝色三角】(尖=跳向)。纯显示, 不改触发逻辑。
# 命中 _jump_marks_draw 方法体唯一块才改; 幂等(已含单向蓝色三角标记则跳过)。
import io

F = 'dt_main.py'
L = io.open(F, encoding='utf-8').read().split('\n')

if '单向蓝色三角' in '\n'.join(L):
    print('SKIP: 已是三角形版, 未改动')
    raise SystemExit(0)

starts = [i for i, l in enumerate(L) if 'def _jump_marks_draw(self, map_display' in l]
assert len(starts) == 1, '方法定义命中=%d(应1)' % len(starts)
dn = starts[0]

# 方法体结束 = 该缩进层的下一个 def (顶格 4 空格 class 方法缩进)
mth_indent = L[dn][:len(L[dn]) - len(L[dn].lstrip())]
nxt = dn + 1
while nxt < len(L):
    s = L[nxt]
    if s.strip() and (s[:len(s) - len(s.lstrip())] == mth_indent) and s.lstrip().startswith('def '):
        break
    nxt += 1
assert nxt < len(L), '没找到下一个方法(结束边界)'

body = '\n'.join(L[dn:nxt])
assert 'cv2.line(map_display, (_x0, _y), (_x1, _y), (255, 255, 255), 3, cv2.LINE_AA)' in body, '旧白线绘制语句缺失'
assert 'for _m in' in body and '_jump_marks' in body, '旧循环缺失'

NEW = '\n'.join([
    mth_indent + "def _jump_marks_draw(self, map_display, scale_x, scale_y, render_w, render_h):",
    mth_indent + "    \"\"\"[2026-11-15 用户定稿] 手动跳标记画成【单向蓝色三角】, 尖=跳的方向:",
    mth_indent + "    left← / right→ / up·straight↑ / down↓(小地图Y向下增, 故上=uy负)。与规划跳段的蓝三角同一色系。",
    mth_indent + "    坐标=小地图原始px×scale, 画在绿线/梯子同一张蒙板上; 超屏跳过; 只画不改触发。\"\"\"",
    mth_indent + "    try:",
    mth_indent + "        _s = max(4, int(round(6.0 * max(0.6, min(float(scale_x), 2.0)))))   # 三角大小(屏px)",
    mth_indent + "        _dir = {'left': (-1.0, 0.0), 'right': (1.0, 0.0), 'up': (0.0, -1.0),",
    mth_indent + "                'down': (0.0, 1.0), 'straight': (0.0, -1.0)}",
    mth_indent + "        _BLUE = (255, 0, 0)",
    mth_indent + "        for _m in (getattr(self, '_jump_marks', None) or []):",
    mth_indent + "            try:",
    mth_indent + "                _x = int(float(_m['x']) * scale_x)",
    mth_indent + "                _y = int(float(_m['y']) * scale_y)",
    mth_indent + "                if _x < 0 or _y < 0 or _x >= render_w or _y >= render_h:",
    mth_indent + "                    continue            # 超出屏幕: 数据保留, 不画",
    mth_indent + "                _uv = _dir.get(str(_m.get('kind') or ''))",
    mth_indent + "                if _uv is None:",
    mth_indent + "                    continue            # 未知方向不画",
    mth_indent + "                _ux, _uy = _uv",
    mth_indent + "                _tip = (_x + int(_ux * _s), _y + int(_uy * _s))",
    mth_indent + "                _bx = _x - int(_ux * _s * 0.4); _by = _y - int(_uy * _s * 0.4)",
    mth_indent + "                _w = int(_s * 0.7)",
    mth_indent + "                _p1 = (_bx - int(_uy * _w), _by + int(_ux * _w))",
    mth_indent + "                _p2 = (_bx + int(_uy * _w), _by - int(_ux * _w))",
    mth_indent + "                cv2.fillPoly(map_display, [np.array([_tip, _p1, _p2], np.int32)], _BLUE)",
    mth_indent + "            except Exception:",
    mth_indent + "                continue",
    mth_indent + "    except Exception:",
    mth_indent + "        pass",
    "",
])

io.open(F, 'w', encoding='utf-8', newline='\n').write('\n'.join(L[:dn] + NEW.split('\n') + L[nxt:]))
print('OK: _jump_marks_draw 改为单向蓝色三角 (替换行 %d..%d)' % (dn + 1, nxt))
