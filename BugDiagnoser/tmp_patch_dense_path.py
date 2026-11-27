# -*- coding: utf-8 -*-
"""#2b 点阵密度: 通用巡路路径原来只把【稀疏规划节点】两点连线(用户看到"一段一段")。
   改成 walk 段沿【录制绿线】每 ~2px 加密打点(合并前那种密集点阵), 与归位路径同一画法。
   jump/ladder/descend 是离散转移, 仍按端点连引导线。真实落脚点的实心点+序号一字不动。

只动渲染层(第八节第6条: 别拿渲染结论改规划) —— 规划 _roam_shadow_plan.pts 一字未改。
锚点替换 + assert 命中唯一, 不符即中止不写文件。
"""
import io

PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()

# ── A: 在 _roam_display_path 之前插入绿线加密 helper ──────────────────────────
ANCHOR_A = "    def _roam_display_path(self):\n"
HELPER = (
    "    def _roam_dense_green_pts(self, p0, p1, step=2.0):\n"
    "        \"\"\"把一段规划 walk 边按【录制绿线】加密成每 ~step 小地图px 一个点(合并前密集点阵那种),\n"
    "        不再只画两端稀疏节点。返回含端点的加密点列; 找不到贴合绿线(非水平同一台)返回 [] 退化直线。\n"
    "        选台口径: X 范围覆盖两端 + 两端点绿线插值 Y 与实际 Y 最接近的一台(容差内), 与 _polyline_y_at 同源。\"\"\"\n"
    "        try:\n"
    "            ax, ay = float(p0[0]), float(p0[1])\n"
    "            bx, by = float(p1[0]), float(p1[1])\n"
    "            if abs(bx - ax) < 0.5:\n"
    "                return []\n"
    "            lo_x, hi_x = min(ax, bx), max(ax, bx)\n"
    "            best, best_err = None, 1e9\n"
    "            for pf in (self.platforms or []):\n"
    "                pts = self._platform_points(pf)\n"
    "                if not pts or len(pts) < 2:\n"
    "                    continue\n"
    "                xs = [float(p[0]) for p in pts]\n"
    "                if lo_x < min(xs) - 1 or hi_x > max(xs) + 1:\n"
    "                    continue\n"
    "                ya = self._polyline_y_at(pts, ax)\n"
    "                yb = self._polyline_y_at(pts, bx)\n"
    "                if ya is None or yb is None:\n"
    "                    continue\n"
    "                err = abs(ya - ay) + abs(yb - by)\n"
    "                if err < best_err:\n"
    "                    best_err, best = err, pts\n"
    "            if best is None or best_err > 6.0:\n"
    "                return []\n"
    "            n = max(1, int(round((hi_x - lo_x) / step)))\n"
    "            out = []\n"
    "            for k in range(n + 1):\n"
    "                xv = lo_x + (hi_x - lo_x) * k / n\n"
    "                yv = self._polyline_y_at(best, xv)\n"
    "                if yv is None:\n"
    "                    yv = ay + (by - ay) * (xv - lo_x) / (hi_x - lo_x)\n"
    "                out.append((xv, yv))\n"
    "            if bx < ax:\n"
    "                out.reverse()\n"
    "            return out\n"
    "        except Exception:\n"
    "            return []\n"
    "\n"
)
assert src.count(ANCHOR_A) == 1, "A 锚点 _roam_display_path 命中 %d 次" % src.count(ANCHOR_A)
src = src.replace(ANCHOR_A, HELPER + ANCHOR_A, 1)

# ── B: walk 段引导线 → 沿绿线加密点阵(保留引导线 + 端点) ────────────────────────
OLD_B = (
    "            for _i in range(1, len(_rsp)):\n"
    "                _a = _racts[_i] if _i < len(_racts) else 'walk'\n"
    "                cv2.line(map_display, _rpx(float(_rsp[_i - 1][0]), float(_rsp[_i - 1][1])),\n"
    "                         _rpx(float(_rsp[_i][0]), float(_rsp[_i][1])),\n"
    "                         _rcol.get(_a, (255, 255, 0)), 1)\n"
)
NEW_B = (
    "            # ★★[2026-11-15 #2b] walk 段沿录制绿线每~2px加密打点(合并前密集点阵那种), 不再两点斜直线;\n"
    "            #   jump/ladder/descend 是离散转移仍连端点引导线。下方真实落脚点的实心点+序号未动。\n"
    "            for _i in range(1, len(_rsp)):\n"
    "                _a = _racts[_i] if _i < len(_racts) else 'walk'\n"
    "                _c1 = (float(_rsp[_i - 1][0]), float(_rsp[_i - 1][1]))\n"
    "                _c2 = (float(_rsp[_i][0]), float(_rsp[_i][1]))\n"
    "                _col = _rcol.get(_a, (255, 255, 0))\n"
    "                _dense = self._roam_dense_green_pts(_c1, _c2, 2.0) if _a == 'walk' else []\n"
    "                _poly = _dense if _dense else [_c1, _c2]\n"
    "                if len(_poly) >= 2:\n"
    "                    _sp = np.array([_rpx(_dx, _dy) for (_dx, _dy) in _poly], np.int32).reshape(-1, 1, 2)\n"
    "                    cv2.polylines(map_display, [_sp], False, _col, 1)\n"
    "                    for _pp in _poly:\n"
    "                        cv2.circle(map_display, _rpx(_pp[0], _pp[1]), 1, _col, -1)\n"
)
assert src.count(OLD_B) == 1, "B 锚点 walk 引导线循环命中 %d 次" % src.count(OLD_B)
src = src.replace(OLD_B, NEW_B, 1)

io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK #2b: 巡路 walk 段沿绿线每~2px加密打点(新增 _roam_dense_green_pts), 端点引导线+序号保留")
