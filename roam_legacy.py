# -*- coding: utf-8 -*-
"""巡路·过台/归位簇(原样搬迁, 用户2026-11-13「原理一样, 只是模式不同…没有转移进来的也转移好」)。

来源: git show 97ffe4e4^:dt_main.py (模块合并前那一版), 函数体一字未改。
只把依赖的模块级常量按 dt_main.py 当前值抄同一份(同值同义), 不改任何判据/阈值。
"""

import heapq
import threading
import time


def set_logger(fn):
    """把 dt_main 的 _debug_log 注入进来(搬迁代码里直接写 _debug_log(...), 名字解析到本模块全局)。"""
    global _debug_log
    _debug_log = fn


_debug_log = lambda *a, **k: None   # 未注入前静默(只影响日志, 不影响判定)


class FallLegacy(object):
    """旧掉台归位簇: 目标台选择 + 跳优先判定 + 路径规划 + 走/梯/跨台执行。

    由 dt_main 的 Bot 继承(见 dt_main 类声明), 因此 self 上仍然持有 _platform_points、
    _platform_x_range、_polyline_y_at、_gap_jump_map_d、_inject_key 等现有方法。
    """

    def _fall_pick_target(self, mmp, sel_pfs, blacklist):
        """选归位目标台(用户2026-10-19定稿):勾选台里选离光点X/Y最近的台(点到绿线折线的几何距离,X/Y都算)。
        单台=唯一台(自然满足,不用特判);多台=回最近,省路最稳。
        旧2026-10-12"高度优先"版已废:实测同一点(162,90)两次脱轨目标不同(7号台/1号台)、
        从(65,84)脱轨绕远去88px外的6号台(上梯→跳缺口→下梯→梯底微步5次→再上梯,21秒),旁边12px的4号台不参选。
        blacklist内的台排除(规划不通时由_fall_begin_and_run加黑名单换次近台)。"""
        cur_x, cur_y = float(mmp[0]), float(mmp[1])
        cands = [pf for pf in sel_pfs if pf.get('id') not in blacklist]
        if not cands:
            return None
        best = None
        bd = 1e18
        for pf in cands:
            d = self._point_to_polyline_dist(cur_x, cur_y, self._platform_points(pf))
            if d < bd:
                bd = d
                best = pf
        return best

    def _fall_jump_gap(self, mmp, target_pf, sp=None):
        """★[2026-11-05 14:18 用户定稿·归位「跳优先」能力判定]
        用户原话:"回位是这样的,先看有没有能力跳,算一下人物和台子的Y差,和X差 对比一下面板上跳的值 在范围内就可以直接跳,
        跳不了 就改找个梯子上去"; 14:22"如果目的地在下面,人在上面,这个是从小地图上看,光点 就向下跳"。
        本函数只算【几何 + 门槛】,不建路径(建路径在 _fall_plan_path)。
        ★X差口径[实测修正]:取【当前台边缘 → 目标台边缘的空档】,不是"光点→目标台边缘"。
          因为人物会先走到起跳点再跳(用户:"在离目标台2PX的X距离时进行跑跳"),光点离目标台多远不影响能不能跳。
          (首版用光点距离,实跑 route_022 光点(85,93)时算成 X差6 > 面板5 → 误判"跳不过去",而实际空档只有1px。)
        返回 dict 或 None(None=跳不过去,交回 Dijkstra 梯子/缺口边):
          kind       'jump'=同层/略高处跑跳过去   'drop'=目标在下方,向下跳(走出边缘落下去)
          gdx        X差:两台边缘空档(人已在目标台X范围内=0)
          gdy        Y差:目标台近端处绿线Y - 光点Y(负=目标在上,正=目标在下)
          dir        +1 向右 / -1 向左
          takeoff_x  起跳X = 目标台近端边缘往回 FALL_JUMP_TAKEOFF_MAP_PX(2小地图px,用户14:22"换成2PX"),
                     并夹在当前台范围内(空档大时不会算出悬空起跳点)
          far_edge_x 目标台近端边缘(越过它=跨到对面)
          tgt_y      目标台近端处绿线Y(跳完验收比对用)
          gap        = gdx(日志/描述用)
        门槛(与成熟跨缺口口径一致,绝不改成熟常量):
          · 目标比人高 且 高差 > PLATFORM_GAP_SAME_FLOOR_DY(8) → 太高跳不上去,返回 None(走梯子中转)
          · 目标在下方 且 低差 > 8 → 'drop' 向下跳(Y方向不受面板跳值限制,本来就是掉下去)
          · 同层(高差≤8) → 空档 <= 面板跳值 _gap_jump_map_d() 才 'jump',否则 None(走梯子/瞬移)"""
        try:
            if target_pf is None or not mmp or mmp[1] is None:
                return None
            px, py = float(mmp[0]), float(mmp[1])
            pts = self._platform_points(target_pf)
            if not pts:
                return None
            tx0, tx1 = self._platform_x_range(target_pf)
            _same = sp is None or sp.get('id') == target_pf.get('id')
            if _same:
                sx0 = sx1 = px            # 同台/无当前台:空间按光点算
            else:
                sx0, sx1 = self._platform_x_range(sp)
            if px < tx0:
                dd = 1; near = float(tx0); cur_edge = float(sx1)   # 人在左→向右跨:当前台右端→目标台左端
            elif px > tx1:
                dd = -1; near = float(tx1); cur_edge = float(sx0)  # 人在右→向左跨:当前台左端→目标台右端
            else:
                dd = 1; near = float(px); cur_edge = float(px)     # 已在目标台X范围内(正上/正下方)
            gdx = max(0.0, abs(near - cur_edge))
            ty = self._polyline_y_at(pts, near)
            if ty is None:
                ty = self._platform_y_avg(target_pf)
            if ty is None:
                return None
            gdy = float(ty) - py                   # 负=目标在上, 正=目标在下
            _jmap = float(self._gap_jump_map_d())
            # ★[实测修正]目标更低就是【向下跳】(用户14:18:"如果目的地在下面,人在上面…就向下跳"),
            #   判据用 >2px(容下插值抖动/1~2px测量误差),不能拿 SAME_FLOOR_DY=8 当分界——
            #   实测上层台y=89、下层台y=93 只差4px,用8判会被当成"同层跑跳"去按跳键,方向都反了。
            if gdy > FALL_ON_TOL:
                if gdx > PLATFORM_GAP_TELEPORT_MAP_D:
                    return None                    # 目标在下方但X离太远=先交Dijkstra走到同X上方再落
                kind = 'drop'                      # 向下跳:只按方向走出边缘,不按跳键
            elif gdy < -PLATFORM_GAP_SAME_FLOOR_DY:
                return None                        # 目标在上且高差>8=跳不上去,交梯子中转(分目的地)
            elif gdx <= _jmap:
                kind = 'jump'                      # 同层/略高处:空档在面板跳值内=跑跳
            else:
                return None                        # 同层但空档超过面板跳值=跳不过去,交梯子/瞬移
            # 起跳点:目标台近端边缘往回 2px;夹在当前台范围内(空档大时不给出悬空起跳点)
            if dd > 0:
                tk = min(near - FALL_JUMP_TAKEOFF_MAP_PX, cur_edge)
                if not _same:
                    tk = max(tk, sx0)
            else:
                tk = max(near + FALL_JUMP_TAKEOFF_MAP_PX, cur_edge)
                if not _same:
                    tk = min(tk, sx1)
            return {'kind': kind, 'gdx': float(gdx), 'gdy': float(gdy), 'dir': int(dd),
                    'takeoff_x': float(tk),
                    'far_edge_x': float(near), 'tgt_y': float(ty), 'gap': float(gdx)}
        except Exception:
            return None

    def _fall_plan_via_ladder(self, mmp, target_pf):
        """★[2026-11-05 14:18 用户定稿·梯子中转(分目的地/终目的地两段)]
        用户原话:"如果算出来上不去,距离太高了,就找梯子,看下目标台的梯子和哪个台子相通,就把相通台子定为分目的地;
        到了分目的地后,移动到分目的地的,后再计算通往终目的地的路线"。
        只在"跳优先判不过 + Dijkstra 也无路"时兜底(主链仍是 _fall_plan_path):
          ① 找连在【目标台】上的梯子(梯X在目标台X范围±3内,梯端Y与该X处绿线插值Y差≤2);
          ② 梯子另一端连的台 = 分目的地;
          ③ 先规划"光点→分目的地"(_no_via 只递归一层,防互递归),再追加"上/下这把梯"段,
             最后追加"在目标台面上走到台中点"的走路段。
        返回段列表或 None。"""
        try:
            if target_pf is None or not mmp:
                return None
            _tpts = self._platform_points(target_pf)
            if not _tpts:
                return None
            _tx0, _tx1 = self._platform_x_range(target_pf)
            _ladders = getattr(self, 'ladders', []) or []
            _all = self.platforms or []
            if not _ladders or not _all:
                return None
            Y_TOL = 2.0
            X_TOL = 3.0
            _hit = None
            for L in _ladders:
                try:
                    lx = float(L['x']); yt = float(L['y_top']); yb = float(L['y_bottom'])
                except Exception:
                    continue
                if not ((_tx0 - X_TOL) <= lx <= (_tx1 + X_TOL)):
                    continue
                yy = self._polyline_y_at(_tpts, lx)
                if yy is None:
                    continue
                if abs(yy - yt) <= Y_TOL:
                    _hit = (L, lx, yt, yb, 'top'); break     # 目标台接梯顶 → 要往上爬
                if abs(yy - yb) <= Y_TOL:
                    _hit = (L, lx, yt, yb, 'bottom'); break  # 目标台接梯底 → 要往下走
            if _hit is None:
                return None
            L, lx, yt, yb, _end = _hit
            # 分目的地 = 梯子另一端相连的台
            _mid = None
            for pf in _all:
                if pf.get('id') == target_pf.get('id'):
                    continue
                _x0, _x1 = self._platform_x_range(pf)
                if not ((_x0 - X_TOL) <= lx <= (_x1 + X_TOL)):
                    continue
                _y = self._polyline_y_at(self._platform_points(pf), lx)
                if _y is None:
                    continue
                if _end == 'top' and abs(_y - yb) <= Y_TOL:
                    _mid = pf; break
                if _end == 'bottom' and abs(_y - yt) <= Y_TOL:
                    _mid = pf; break
            if _mid is None:
                return None
            # 前段:光点 → 分目的地(人已在分目的地就不用走)
            try:
                _dm = self._point_to_polyline_dist(float(mmp[0]), float(mmp[1]),
                                                   self._platform_points(_mid))
            except Exception:
                _dm = 1e9
            if _dm <= FALL_ON_TOL:
                _pre = []
            else:
                _pre = self._fall_plan_path(mmp, _mid, _no_via=True) or []
                if not _pre:
                    return None
            _segs = list(_pre)
            _segs.append({'type': 'ladder', 'x': lx, 'y_top': yt, 'y_bottom': yb,
                          'lad_id': L.get('id', (lx, yt, yb)),
                          'dir': (1 if _end == 'top' else -1)})
            _c = self._fall_pf_center(target_pf)
            if _c is not None and abs(float(_c[0]) - lx) > 1:
                _segs.append({'type': 'walk', 'to_x': float(_c[0]), 'to_y': float(_c[1]),
                              'pf_id': target_pf.get('id')})
            return _segs
        except Exception:
            return None

    def _fall_plan_path(self, mmp, target_pf, _no_via=False):
        """归位路径规划·无向最短路版(用户2026-10-12定稿:"按最近来,不一定要从目标台底下上去")。
        节点=每张录制台;梯子=可上可下的无向边(顶连台<->底连台);同一把梯同一端连了多张台(同高)=同层可直接走的walk边。
        起点=人物光点实际所在台(点到绿线<=FALL_ON_TOL,悬空取最近台),终点=目标台;Dijkstra按(梯子把数最少,总步行X最短)求最近路。
        这样人在更高台(如1号台)要去3号台时,会先规划"下梯到中间台、再上梯"的完整链,不会像旧单向反推那样漏掉开头的下梯段。
        梯子-台连接判定:绿线在梯X处插值Y与梯端Y差<=2、梯X在台X范围±3内;断头梯(任一端无台)自动排除。
        返回段:walk{'type','to_x','to_y','pf_id'} / ladder{'type','x','y_top','y_bottom','lad_id','dir'(1上/-1下)};规划不出返回None。
        仅平台模式调用,自由模式不碰。"""
        if target_pf is None or not mmp:
            return None
        cur_px, cur_py = float(mmp[0]), float(mmp[1])
        c = self._fall_pf_center(target_pf)
        if c is None:
            return None
        Y_TOL = 2.0    # 梯端Y与绿线在梯子X处插值Y的相连容差(实测正确连接0~0.8)
        X_TOL = 3.0    # 梯子X必须在台X范围±3内
        ladders = getattr(self, 'ladders', []) or []
        all_pfs = self.platforms or []
        # ★[14:40用户定稿「先看有没有能力跳…跳不了就改找个梯子上去」]
        #   原来这里写的是 `if not ladders or not all_pfs: return None` —— 只要本图【一把梯子都没录】就整条否决,
        #   连"能跳过去"的边都不算。实测 route_022_ladders.json 就是 count:0,于是掉台后规划4次全 None、
        #   直接放弃归位(debug.log 13:37:24~25「规划4次仍无可用路径」)。
        #   ⇒ 规划只要求"有台",梯子只是可选边(没梯子还有 gap 边:跳/瞬移)。
        if not all_pfs:
            return None

        def _y_at(pf, x):
            return self._polyline_y_at(self._platform_points(pf), x)

        def _x_in(pf, x):
            xmn, xmx = self._platform_x_range(pf)
            return (xmn - X_TOL) <= x <= (xmx + X_TOL)

        def _lid(L):
            return L.get('id', (L['x'], L['y_top'], L['y_bottom']))

        # 人物当前台(用户2026-10-12定稿,治"掉台后先跑到台子正中心下方发呆20秒才真正规划"):
        #  ① 优先选光点确实站在其上的台(点到绿线<=FALL_ON_TOL),取最近;
        #  ② 一台都不沾=悬空/掉台下落中,起点台选"脚下或同高度"最近的台(绿线Y>=光点Y,Y小=上、Y大=下),
        #     绝不能选头顶的台——否则人掉到目标台正下方时平面最近恰好是目标台,会被误判"已在目标台",
        #     先走回台中心、人在台下高度对不上磨满20秒超时,才重规划找梯子。
        def _pf_ref_y(pf):
            _yy = self._polyline_y_at(self._platform_points(pf), cur_px)
            if _yy is not None:
                return _yy
            return self._platform_y_avg(pf)

        sp = None; sd = 1e18
        _on = []
        for pf in all_pfs:
            d = self._point_to_polyline_dist(cur_px, cur_py, self._platform_points(pf))
            if d <= FALL_ON_TOL:
                _on.append((d, pf))
        if _on:
            _on.sort(key=lambda t: t[0])
            sp = _on[0][1]; sd = _on[0][0]
        else:
            # [用户2026-10-13]同高容差3px:光点比"台下绿线"低不超过3px(1~3px测量误差/刚离开台边缘)仍算脚下台——
            # 治"人从台上刚往外掉、光点离绿线3px(>FALL_ON_TOL=2)时,真正站的台被>=判成头顶台丢弃,
            # 起点误选9px外的相邻台,规划出'走到台外'的绕圈路径→人走出边缘掉落、掉到下层后原地不动20秒"。
            # 人在台下几十px(真·头顶台)时Y差远超3px照样排除,"绝不选头顶台"不受影响。
            _SAME_FLOOR_TOL = 3.0
            _below = []; _above = []
            for pf in all_pfs:
                d = self._point_to_polyline_dist(cur_px, cur_py, self._platform_points(pf))
                (_below if _pf_ref_y(pf) >= cur_py - _SAME_FLOOR_TOL else _above).append((d, pf))
            _pool = _below if _below else _above
            if _pool:
                _pool.sort(key=lambda t: t[0])
                sp = _pool[0][1]; sd = _pool[0][0]
        if sp is None:
            return None
        sp_id = sp.get('id')
        tgt_id = target_pf.get('id')
        # 就在目标台台面上(光点真贴目标台绿线,含轻微左右脱轨):直接水平走回中心;
        # 人在目标台下方(sd>FALL_ON_TOL,悬空误判)不走这条,进Dijkstra按真实下层台规划梯子/跳一次到位
        if sp_id == tgt_id and sd <= FALL_ON_TOL:
            return [{'type': 'walk', 'to_x': c[0], 'to_y': c[1], 'pf_id': tgt_id}]

        # ★★[2026-11-05 14:18 用户定稿]【跳优先】:先算 X差/Y差 对比面板跳值,在范围内就直接跳——
        #   不走 Dijkstra(它把梯子数排第一,所以只要有一把能连到目标台的梯子就会绕梯子,与用户"能跳就直接跳"相反)。
        #   跳不过去(太高/空档超面板值)才落到下面的 Dijkstra(梯子/缺口边),最后还有梯子中转兜底。
        if not _no_via:
            _jg = self._fall_jump_gap(mmp, target_pf, sp)
            if _jg is not None:
                _sg = []
                # 起跳前先走到起跳点(目标台近端边缘往回 2小地图px);已经站在起跳点附近就不用走
                #   ★阈值0.5不是1[实测修正]:1小地图px=_purple_k(默认15)屏幕px,差1整px=差15屏幕px,
                #     用>1会把"离边缘仅1px起跳"当成"已在起跳点"→原地跳,违背用户"离目标台2PX时跑跳"。
                if abs(_jg['takeoff_x'] - cur_px) > 0.5:
                    _ey = self._polyline_y_at(self._platform_points(sp), _jg['takeoff_x'])
                    if _ey is None:
                        _ey = _pf_ref_y(sp)
                    _sg.append({'type': 'walk', 'to_x': float(_jg['takeoff_x']),
                                'to_y': float(_ey), 'pf_id': sp_id})
                _sg.append({'type': 'gap', 'kind': _jg['kind'], 'dir': _jg['dir'],
                            'takeoff_x': float(_jg['takeoff_x']), 'far_edge_x': float(_jg['far_edge_x']),
                            'ey': float(_jg['tgt_y']), 'gap': float(_jg['gap']),
                            'tgt_y': float(_jg['tgt_y']),
                            'from_pf': sp_id, 'to_pf': tgt_id})
                # 跳上去后再在目标台面上走到台中点(用户:最终要回到人物台子上)
                if abs(c[0] - _jg['far_edge_x']) > 1:
                    _sg.append({'type': 'walk', 'to_x': float(c[0]), 'to_y': float(c[1]),
                                'pf_id': tgt_id})
                _debug_log("[掉台归位] 跳优先判定可过: X差%.1f Y差%.1f 面板跳值%d → %s%s" % (
                    _jg['gap'], _jg['gdy'], self._gap_jump_map_d(),
                    '向下跳' if _jg['kind'] == 'drop' else '跑跳',
                    '(起跳x%.1f→边%.1f)' % (_jg['takeoff_x'], _jg['far_edge_x'])))
                return _sg

        # 建无向边:lad_adj[u]=[(v,L,dir('up'/'down'从u看),到达v端Y)];walk_adj[u]=[(v,连接x)](同梯同端同高=同层)
        lad_adj = {pf.get('id'): [] for pf in all_pfs}
        walk_adj = {pf.get('id'): [] for pf in all_pfs}
        for L in ladders:
            lx = float(L['x']); yt = float(L['y_top']); yb = float(L['y_bottom'])
            tops = []; bots = []
            for pf in all_pfs:
                if _x_in(pf, lx):
                    yy = _y_at(pf, lx)
                    if abs(yy - yt) <= Y_TOL:
                        tops.append(pf.get('id'))
                    if abs(yy - yb) <= Y_TOL:
                        bots.append(pf.get('id'))
            for t in tops:
                for b in bots:
                    if t == b:
                        continue
                    lad_adj[t].append((b, L, 'down', yb))   # 顶台->底台=下梯,到底台时Y=梯底
                    lad_adj[b].append((t, L, 'up', yt))     # 底台->顶台=上梯,到顶台时Y=梯顶
            for grp in (tops, bots):
                for i in range(len(grp)):
                    for j in range(len(grp)):
                        if i != j:
                            walk_adj[grp[i]].append((grp[j], lx))

        by_id = {pf.get('id'): pf for pf in all_pfs}
        # 跨缺口边(用户2026-10-12:"路程最短优先,能跳就跳能瞬移就瞬移,同Y断开一点不许绕梯子;断开都跳但高差大不跳")。
        # 口径完全照搬成熟多台跨越_platform_gap_plan(一跳13/瞬移40/同层高差8/起跳点内收3),不改成熟函数、自由支线不碰。
        gap_adj = {pf.get('id'): [] for pf in all_pfs}
        try:
            _fcg = self._get_fight_config()
            _tp_key = _fcg.get("teleport_key", "") if isinstance(_fcg, dict) else ""
        except Exception:
            _tp_key = ""

        def _gap_edge(ai, bi):
            a = by_id[ai]; b = by_id[bi]
            a0, a1 = self._platform_x_range(a); b0, b1 = self._platform_x_range(b)
            _pt = self._find_platform_intersection(a, b)
            if _pt is not None:
                return ('walk', 1, _pt[0], _pt[0], _pt[1], 0.0)   # 绿线相交/重合=直接走到交叉点
            if a1 < b0:
                dd = 1; ex, nx = a1, b0                            # a在左、b在右,向右跨
            elif a0 > b1:
                dd = -1; ex, nx = a0, b1                           # a在右、b在左,向左跨
            else:
                return None                                        # X重叠但绿线不相交=上下层台,只能走梯子
            ey = _y_at(a, ex); ny = _y_at(b, nx)
            if ey is None or ny is None:
                return None
            gdx = (nx - ex) * dd
            gdy = ny - ey
            if gdx <= 0:
                return ('walk', dd, ex, nx + dd * 2, ey, 0.0)      # 边缘重合=直接走
            if abs(gdy) > PLATFORM_GAP_SAME_FLOOR_DY:
                return None                                        # 高差>8=有高低层,交梯子不硬跳
            if gdx <= self._gap_jump_map_d():   # 08:34面板『跳跃·距离』(游戏px÷k换算),留空=常量13
                return ('jump', dd, ex - dd * PLATFORM_GAP_TAKEOFF_INSET, nx + dd * 2, ey, gdx)
            if gdx <= PLATFORM_GAP_TELEPORT_MAP_D and _tp_key:
                return ('teleport', dd, ex - dd * PLATFORM_GAP_TAKEOFF_INSET, nx + dd * 2, ey, gdx)
            return None                                            # 空档>40跳/瞬移都过不去

        for ai in by_id:
            for bi in by_id:
                if ai != bi:
                    _ge = _gap_edge(ai, bi)
                    if _ge is not None:
                        gap_adj[ai].append((bi,) + _ge)

        # Dijkstra:状态(梯子把数, 累计步行X, 当前台, 进入该台时X, 边链);梯子慢故梯子数优先、并列比步行
        import heapq
        pq = [(0, 0.0, sp_id, cur_px, [])]
        best = {}
        win = None
        while pq:
            nl, wu, u, ex, path = heapq.heappop(pq)
            if (nl, wu) >= best.get(u, (1e18, 1e18)):
                continue
            best[u] = (nl, wu)
            if u == tgt_id:
                win = path
                break
            for v, L, dd, _ey in lad_adj.get(u, []):
                lx = float(L['x'])
                heapq.heappush(pq, (nl + 1, wu + abs(lx - ex), v, lx, path + [('L', u, v, L, dd)]))
            for v, lx in walk_adj.get(u, []):
                heapq.heappush(pq, (nl, wu + abs(lx - ex), v, lx, path + [('W', u, v, lx)]))
            for _ge in gap_adj.get(u, []):
                v, gkind, gdd, tk, fr, gey, gdxv = _ge
                if gkind == 'walk':
                    heapq.heappush(pq, (nl, wu + abs(fr - ex), v, fr, path + [('G', u, v, gkind, gdd, tk, fr, gey, gdxv)]))
                else:
                    heapq.heappush(pq, (nl, wu + abs(tk - ex) + abs(fr - tk), v, fr,
                                        path + [('G', u, v, gkind, gdd, tk, fr, gey, gdxv)]))
        if not win:
            # ★[2026-11-05 14:18 用户定稿]跳不过去且梯子/缺口边也连不上 → 梯子中转兜底:
            #   "找梯子,看下目标台的梯子和哪个台子相通,就把相通台子定为分目的地;到了分目的地后再计算通往终目的地的路线"。
            #   (_no_via=True 防 _fall_plan_path ↔ _fall_plan_via_ladder 互递归)
            if _no_via:
                return None
            _via = self._fall_plan_via_ladder(mmp, target_pf)
            if _via:
                _debug_log("[掉台归位] 主路不通 → 梯子中转(经分目的地→终目的地),共%d段" % len(_via))
                return _via
            return None

        # 边链转正推段
        segs = []
        cur_u = sp_id
        cur_x = cur_px

        def _walk_to(pf_id, tx):
            pf = by_id.get(pf_id)
            if pf is None:
                return
            ty = _y_at(pf, tx)
            if ty is None:
                xmn, xmx = self._platform_x_range(pf)
                ty = self._platform_y_avg(pf)
            segs.append({'type': 'walk', 'to_x': float(tx), 'to_y': float(ty), 'pf_id': pf_id})

        for eg in win:
            if eg[0] == 'W':
                _u, v, lx = eg[1], eg[2], eg[3]
                if abs(lx - cur_x) > 1:
                    _walk_to(v, lx)
                cur_u = v; cur_x = lx
            elif eg[0] == 'G':
                _u, v, gkind, gdd, tk, fr, gey, _gdx = eg[1], eg[2], eg[3], eg[4], eg[5], eg[6], eg[7], eg[8]
                if gkind == 'walk':
                    if abs(fr - cur_x) > 1:
                        _walk_to(v, fr)
                else:
                    if tk is not None and abs(tk - cur_x) > 1:
                        _walk_to(_u, tk)   # 先走到起跳/闪现点(台边内收3,同层)
                    segs.append({'type': 'gap', 'kind': gkind, 'dir': gdd, 'takeoff_x': float(tk),
                                 'far_edge_x': float(fr), 'ey': float(gey), 'gap': float(_gdx),
                                 'from_pf': _u, 'to_pf': v})
                cur_u = v; cur_x = fr
            else:
                _u, v, L, dd = eg[1], eg[2], eg[3], eg[4]
                lx = float(L['x']); yt = float(L['y_top']); yb = float(L['y_bottom'])
                if abs(lx - cur_x) > 1:
                    # 人在起点台_u走到梯子端:上梯走到梯底(yb),下梯走到梯顶(yt);Y取该台绿线在梯X处插值(=梯端Y)
                    _walk_to(_u, lx)
                segs.append({'type': 'ladder', 'x': lx, 'y_top': yt, 'y_bottom': yb,
                             'lad_id': _lid(L), 'dir': (1 if dd == 'up' else -1)})
                cur_u = v; cur_x = lx
        # 末段:目标台从最后落点走到中心
        if abs(c[0] - cur_x) > 1:
            segs.append({'type': 'walk', 'to_x': c[0], 'to_y': c[1], 'pf_id': tgt_id})
        if not segs:
            segs.append({'type': 'walk', 'to_x': c[0], 'to_y': c[1], 'pf_id': tgt_id})
        return segs

    def _fall_seg_desc(self, segs):
        """路径段转中文描述(日志用)。"""
        parts = []
        for s in segs:
            if s['type'] == 'gap':
                _kn = s['kind']
                _nm = '向下跳' if _kn == 'drop' else ('瞬移' if _kn == 'teleport' else '跳')
                parts.append(("%s→x%.0f(空档%.0f)" % (_nm, s['far_edge_x'], s.get('gap', 0))))
            elif s['type'] == 'walk':
                parts.append("走→(%.0f,%.0f)" % (s['to_x'], s['to_y']))
            elif s.get('dir', 1) < 0:
                parts.append("下梯x%.0f(%.0f下到%.0f)" % (s['x'], s['y_top'], s['y_bottom']))
            else:
                parts.append("上梯x%.0f(%.0f上到%.0f)" % (s['x'], s['y_bottom'], s['y_top']))
        return " | ".join(parts)

    def _fall_run_segments(self, segs):
        """逐段执行归位路径:walk走(成熟_move_horizontal)、ladder上梯(成熟_climb_state_machine)、下梯(成熟descend)。
        全部走完=True,任一段卡住超时/失败=False(外层按最新光点重新规划;梯子段失败不再拉黑换路,用户2026-10-12删拉黑)。
        每开始一段写_fall_cur_seg_idx,供小地图只画剩余路径(走过的段不画=走过即消失)。
        每段前都压一次关锁:爬梯到顶状态机会自动开锁重锁,多段路径之间/走路段必须重新关,
        保证走到目标台中心前归位独占、不打怪;最终到达由_fall_begin_and_run统一清锁重锁开主线。"""
        for _i, seg in enumerate(segs):
            if self._fall_detect_stop or not getattr(self, '_running', False):
                return False
            self._fall_cur_seg_idx = _i
            self._set_b_lock_enabled(False, '掉台归位·段间保持关锁一心回台')
            if seg['type'] == 'gap':
                if not self._fall_exec_gap(seg):
                    return False
            elif seg['type'] == 'walk':
                if not self._fall_exec_walk(seg['to_x'], seg['to_y'], seg.get('pf_id')):
                    return False
            elif seg.get('dir', 1) < 0:
                if not self._fall_exec_ladder_down(seg.get('lad_id'), seg['x'], seg['y_top'], seg['y_bottom']):
                    return False
            else:
                if not self._fall_exec_ladder(seg.get('lad_id'), seg['x'], seg['y_top'], seg['y_bottom']):
                    return False
        self._fall_cur_seg_idx = len(segs)
        return True

    def _fall_exec_walk(self, to_x, to_y, pf_id=None):
        """检测线程直接发键·水平走到(to_x,to_y)(小地图坐标)。
        用户2026-10-12定稿:不再自写按键,直接每帧调主线成熟走路_move_horizontal(动作逻辑一字不改,
        内部含幂等按住方向/卡住1.5s小跳/绿线上坡跳/台内不跳防掉台),返回True=同层到达(|dx|<=4且|dy|<=6)。
        约30fps(33ms)驱动,与主线帧率一致;20秒未到=False(外层按最新光点重规划)。
        坡脚补跳(用户2026-10-12):归位走路段屏蔽了_move_horizontal自带的碎跳(suppress_gap_jump=True),
        但坡台转折坡坎(如route_009 4号台X92)纯水平走会原地踏步上不去;这里仅在"还没到+目标比人高(要上坡)+
        X连续0.6s几乎不动"时,由归位线程自己补一下"朝目标方向+跳"越坎,补跳后0.45s腾空期不判卡住;
        平地/下坡(目标不更高)一律不跳。不改共用_move_horizontal默认、不碰自由/多台支线。"""
        _fc = self._get_fight_config()
        _jvk = self._key_to_vk(_fc.get("jump_key", "") or "c") or 0x43
        t0 = time.time() * 1000
        _last_x = None
        _stuck_t = 0.0
        _jump_t = 0.0
        _offline_t = 0.0   # 光点脱离当前段台绿线的起始时间(0=贴着;跨层/掉层持续FALL_WALK_OFFLINE_MS即快速重规划)
        _seg_pf = None     # 当前走路段所属台(绿线归属判据,坡台一条绿线Y变化也同层)
        if pf_id is not None:
            for _p in (self.platforms or []):
                if _p.get('id') == pf_id:
                    _seg_pf = _p
                    break
        while not self._fall_detect_stop and getattr(self, '_running', False):
            mmp = getattr(self, '_player_map_pos', None)
            now = time.time() * 1000
            if mmp is None:
                time.sleep(0.033)
                continue
            _px, _py = float(mmp[0]), float(mmp[1])
            if self._move_horizontal(mmp, to_x, to_y, suppress_gap_jump=True):
                self._key_up(VK_LEFT)
                self._key_up(VK_RIGHT)
                return True
            # 绿线归属监测(用户2026-10-14):光点脱离当前段台绿线>FALL_WALK_OFFLINE_DIST持续FALL_WALK_OFFLINE_MS=掉层/跨层死区,立即重规划,不干等20秒;
            # 同层=在同一条绿线上(坡台一条折线Y变化也同层,不按Y数值差);坡脚补跳腾空期0.45s内豁免(跳起本就短暂离绿线)。
            if _seg_pf is not None and (now - _jump_t) > 450:
                _dpf = self._point_to_polyline_dist(_px, _py, self._platform_points(_seg_pf))
                if _dpf > FALL_WALK_OFFLINE_DIST:
                    if _offline_t == 0.0:
                        _offline_t = now
                    elif now - _offline_t >= FALL_WALK_OFFLINE_MS:
                        self._key_up(VK_LEFT)
                        self._key_up(VK_RIGHT)
                        _debug_log("[掉台归位] 走路段光点脱离%d号台绿线%.0fpx持续%.1fs(掉层/跨层死区)→重规划" % (
                            pf_id + 1, _dpf, (now - _offline_t) / 1000.0))
                        return False
                else:
                    _offline_t = 0.0
            else:
                _offline_t = 0.0
            # 坡脚补跳:朝目标、要上坡(to_y更小=更高)、X卡住0.6s、不在上一次补跳腾空期
            _dxw = to_x - _px
            if abs(_dxw) > 6 and (to_y is not None) and to_y < _py - 3 and (now - _jump_t) > 450:
                if _last_x is None or abs(_px - _last_x) >= 0.5:
                    _last_x = _px
                    _stuck_t = now
                elif _stuck_t and now - _stuck_t >= 600:
                    _nvk = VK_RIGHT if _dxw > 0 else VK_LEFT
                    self._key_down(_nvk)                       # 朝目标方向保持按住
                    self._key_down(_jvk); time.sleep(0.12); self._key_up(_jvk)   # 补一个跳越坡坎
                    _debug_log("[掉台归位] 坡脚补跳越坎:光点(%.0f,%.0f)目标(%.0f,%.0f)朝%s,X卡0.6s" % (
                        _px, _py, to_x, to_y, '右' if _dxw > 0 else '左'))
                    _jump_t = now
                    _stuck_t = 0.0
                    _last_x = _px
            if now - t0 > 20000:
                self._key_up(VK_LEFT)
                self._key_up(VK_RIGHT)
                _debug_log("[掉台归位] 水平走到(%.0f,%.0f)20秒未到→重规划" % (to_x, to_y))
                return False
            time.sleep(0.033)
        self._key_up(VK_LEFT)
        self._key_up(VK_RIGHT)
        return False

    def _fall_exec_ladder(self, lad_id, x, y_top, y_bottom):
        """检测线程直接发键·上梯段(用户2026-10-12定稿:平移主线成熟上梯整套,动作内部一字不改)。
        对接方式=用户拍板"对齐梯子正下方→停稳→直跳":
        阶段0 先用成熟走路_move_horizontal(屏蔽微高差碎跳)把人水平对齐到梯子X正下方,再松键等光点水平+垂直都
               纹丝不动(连续帧位移<=LADDER_MM_STILL_DX、松键≥150ms落地硬直结束)=真停稳;绝不在滑行/落地硬直中进直跳
               (旧对接walk一到就enter,人还在滑/没落地,命中成熟goto里ad<1无停稳兜底直跳,零速跳跳不起来、抓不到绳)。
        阶段1 _enter_to_ladder_up进成熟状态机并强制锁规划梯(整条上梯不另选);
        阶段2 约30fps tick _climb_state_machine:停稳直跳/后脑判定/持续按↑/到顶,全是状态机原逻辑。
        状态机复位(_climb_state回none)即本段结束:光点Y到梯顶+2=成功;复位没到顶=失败交外层重规划。归位期间
        主线_aux_busy暂停_transit_step,爬梯状态机唯一由本归位线程tick,无并发。"""
        # 按id取规划梯(与_ladder_mm_goto_tick同一方式);id取不到按坐标兜底
        ld = None
        for _x in (getattr(self, 'ladders', None) or []):
            _id = _x.get('id', (_x['x'], _x['y_top'], _x['y_bottom']))
            if _id == lad_id:
                ld = _x
                break
        if ld is None:
            for _x in (getattr(self, 'ladders', None) or []):
                if abs(float(_x['x']) - x) <= 1 and abs(float(_x['y_top']) - y_top) <= 1 and abs(float(_x['y_bottom']) - y_bottom) <= 1:
                    ld = _x
                    break
        if ld is None:
            _debug_log("[掉台归位] 规划梯id=%s不在录制表→重规划" % str(lad_id))
            return False
        lx = float(ld['x']); lbot = float(ld['y_bottom'])

        # ===== 阶段0:对齐梯子正下方 + 真停稳(用户2026-10-12定稿节奏:治"一直左右晃、看不到停") =====
        # 每一步都让人真停下来再读点,绝不在滑行/落地硬直中翻方向(旧10ms快轮询在滑动中点上反复改向=左右晃五六次):
        #  ① 粗走(第1次移动):成熟_move_horizontal(屏蔽碎跳)逼近梯子。注意走路脚只在|dx|>4才按方向键、
        #     |dx|<=4即松键判到达,故粗走送到|dx|<=4就停(设<=3会在3~4px区间空转20秒),余下3~4px交给③首次80ms微步收;
        #  ② 松键固定停150ms,消掉粗走惯性/落地硬直,读一个稳定光点;
        #  ③ 精对步进:第1步(整体第2次移动)朝梯按住100ms→松→【固定停100ms】再检测;第2步按住80ms;第3步起
        #     按住50ms(用户2026-10-13:100/80/50/50/50)→松→【固定停100ms】再检测。方向只在每步开头按"上一步停稳后的光点"重算,过冲自动反向、
        #     但因每次停透不会连续乱翻;停稳后|dx|<=0.5(光点整数X与梯X重合),再连续≈150ms帧位移<=0.5确认人不滑,
        #     才进成熟(防滑动帧零速跳空,真机铁证:差1滑动帧起跳必跳空掉回)。
        #  正常粗送到4内→100ms≈2→80ms≈1.5→再50ms≈1,两~三次微步内到0(用户目标三次内对齐);步进上限5次仍不齐→False交外层重规划。
        self._release_move_conflicts()
        self._key_up(VK_UP); self._key_up(VK_DOWN)
        _a_t0 = time.time() * 1000

        # ① 粗走:一口气送到 |dx|<=3(用户:首次移动先到3px内)
        _px = _py = None
        while not self._fall_detect_stop and getattr(self, '_running', False):
            now = time.time() * 1000
            mmp = getattr(self, '_player_map_pos', None)
            if mmp is None:
                if now - _a_t0 > 20000:
                    self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                    _debug_log("[掉台归位] 梯底粗走20秒无光点→重规划")
                    return False
                time.sleep(0.033); continue
            _px, _py = float(mmp[0]), float(mmp[1])
            if abs(_px - lx) <= 4:
                break   # 走路脚|dx|>4才发键,送到4px内即停,余下交精对首次80ms微步(设3会在3~4px空转)
            self._move_horizontal(mmp, lx, lbot, suppress_gap_jump=True)
            if now - _a_t0 > 20000:
                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                _debug_log("[掉台归位] 梯底粗走20秒未逼近(光点%.0f,%.0f 梯x=%.0f)→重规划" % (_px, _py, lx))
                return False
            time.sleep(0.033)
        self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
        # ② 松键固定停150ms,把粗走惯性/落地硬直消干净再读点
        time.sleep(0.15)

        # ③ 精对步进:第1步80ms、之后每步50ms,每步松键后固定停100ms再读"停稳光点"判定
        _nudge = 0
        _NUDGE_MAX = 5
        _settled = False
        while not self._fall_detect_stop and getattr(self, '_running', False):
            if time.time() * 1000 - _a_t0 > 20000:
                _debug_log("[掉台归位] 梯底精对20秒未对齐(光点%.0f,%.0f 梯x=%.0f 点动%d次)→重规划" % (
                    _px if _px is not None else -1, _py if _py is not None else -1, lx, _nudge))
                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                return False
            mmp = getattr(self, '_player_map_pos', None)
            if mmp is None:
                time.sleep(0.02); continue
            _px, _py = float(mmp[0]), float(mmp[1])
            _adx = abs(_px - lx)
            if _adx <= 0.5:
                # 已重合:松键,连续≈150ms(3拍x50ms)仍重合且帧位移<=0.5=真停稳;中途滑开则回步进继续对(不计失败)
                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                _ok_frames = 0
                _prev_x = _px
                _confirm_t0 = time.time() * 1000
                _really = False
                while not self._fall_detect_stop and getattr(self, '_running', False):
                    time.sleep(0.05)
                    _m2 = getattr(self, '_player_map_pos', None)
                    if _m2 is None:
                        continue
                    _cx, _cy = float(_m2[0]), float(_m2[1])
                    # [用户2026-10-12]停稳确认同时要求Y到梯底(|cy-lbot|<=1.5):治人在坡上偏高(真机Y98对梯底100)
                    # 没站实就起跳、抓空掉回;站实坡面Y≈99~100满足,偏高瞬态松键等落地后自然满足
                    if abs(_cx - lx) <= 0.5 and abs(_cx - _prev_x) <= LADDER_MM_STILL_DX and abs(_cy - lbot) <= 1.5:
                        _ok_frames += 1
                    else:
                        _ok_frames = 0
                        _px, _py = _cx, _cy
                    _prev_x = _cx
                    if _ok_frames >= 3:
                        _really = True
                        break
                    if time.time() * 1000 - _confirm_t0 > 800:
                        break
                if _really:
                    _settled = True
                    break
                continue   # 停稳确认期滑开了:用最新点回步进继续对齐
            if _nudge >= _NUDGE_MAX:
                _debug_log("[掉台归位] 梯底微步%d次仍adx%.1f对不准(光点%.0f,梯%.0f)→重规划" % (_nudge, _adx, _px, lx))
                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                return False
            # [用户2026-10-13]微步节奏:第1步100ms→第2步80ms→第3~5步50ms(中间停100ms检测不变,次数上限5次不变)
            if _nudge == 0:
                _hold = 0.10
            elif _nudge == 1:
                _hold = 0.08
            else:
                _hold = 0.05
            _nvk = VK_RIGHT if lx > _px else VK_LEFT
            _pre_x, _pre_y = _px, _py
            self._key_down(_nvk)
            time.sleep(_hold)
            self._key_up(_nvk)
            time.sleep(0.10)   # 固定停100ms再检测(用户2026-10-12:中间这个停很重,必须肉眼可见停住,不再连点)
            _m3 = getattr(self, '_player_map_pos', None)   # 逐微步诊断(只打印不改动作):定死坡面推不动/时长不足
            if _m3 is not None:
                _debug_log("[掉台归位] 梯底微步 步%d 朝%s %dms (%.1f,%.1f)->停稳(%.1f,%.1f) adx%.2f 梯底Y%.0f" % (
                    _nudge + 1, ('右' if _nvk == VK_RIGHT else '左'), int(_hold * 1000),
                    _pre_x, _pre_y, float(_m3[0]), float(_m3[1]), abs(float(_m3[0]) - lx), lbot))
            _nudge += 1
        self._key_up(VK_LEFT); self._key_up(VK_RIGHT); self._key_up(VK_UP); self._key_up(VK_DOWN)
        if not _settled:
            return False   # 停止运行/F12
        _debug_log("[掉台归位] 梯底已对齐停稳(光点%.0f,%.0f 梯x=%.0f adx%.1f 点动%d次,节奏=粗走到4px+80ms+50ms每步停100ms),进成熟上梯停稳直跳" % (
            _px, _py, lx, abs(_px - lx), _nudge))

        # ===== 阶段1+2:进成熟状态机、锁规划梯、约30fps tick 到复位 =====
        # [用户2026-10-12]上梯兜底20s→10s:本段计时从进段算起、不重置,是防死循环的最后防线
        t0 = time.time() * 1000
        started = False
        _up_resumed = False   # 已进入"状态机复位但人还在梯中→继续向上"补爬(日志去重)
        while not self._fall_detect_stop and getattr(self, '_running', False):
            mmp = getattr(self, '_player_map_pos', None)
            now = time.time() * 1000
            if mmp is None:
                time.sleep(0.033); continue
            if not started:
                # 成熟入口:_reset_climb清零+置to_ladder(不传怪坐标,怪参照None)
                self._enter_to_ladder_up(mmp[0], mmp[1], now)
                # [用户2026-10-20]归位上梯只直跳:enter内部_reset_climb会把_ladder_no_more_runjump清False,
                # 必须在enter之后强制置True——跑跳带唯一闸门(_ladder_mm_up内)见True即跳过跑跳,
                # 本把梯全程只走"停稳直跳/ad<1直接直跳";阶段0已把人对齐梯底停稳,实际就是原地直跳。
                self._ladder_no_more_runjump = True
                # enter会把锁清None,紧接着强制锁规划梯并钉端点,让mm_goto_tick开头直接用这把、跳过自动选梯
                self._ladder_mm_lock_id = lad_id
                self._ladder_mm_cand_id = None
                self._ladder_mm_cand_streak = 0
                self._ladder_mm_no_pick_t = 0
                self._ladder_mm_ybad_streak = 0
                self._ladder_mm_pin(ld)
                started = True
                _debug_log("[掉台归位] 上梯段驱动成熟状态机,锁规划梯id=%s x=%.0f top=%.0f bot=%.0f(光点%.0f,%.0f)" % (
                    str(lad_id), lx, float(ld['y_top']), lbot, mmp[0], mmp[1]))
            # 状态机复位(到顶/保命超时/失败自己_reset_climb回none):先判是否真到顶,没到顶但人还在梯上=继续向上(用户2026-10-12)
            if self._climb_state == 'none':
                self._key_up(VK_LEFT)
                self._key_up(VK_RIGHT)
                # === 上梯成功=光点与梯顶【重合】(实装 LADDER_TOP_ARRIVE_TOL=1:差>=2=还在梯中,不算成功) ===
                if abs(mmp[1] - y_top) <= LADDER_TOP_ARRIVE_TOL:
                    self._key_up(VK_UP)
                    _debug_log("[掉台归位] 上梯到顶成功(光点Y=%.0f 梯顶Y=%.0f 重合<=%d)" % (
                        mmp[1], y_top, LADDER_TOP_ARRIVE_TOL))
                    return True
                # === 未到顶:先判人是否还在本梯上(光点X与梯X重叠±2 且 光点Y在梯顶~梯底区间±1)=还挂在梯上 ===
                _on_ladder = (abs(mmp[0] - lx) <= 2
                              and (y_top - LADDER_TOP_ARRIVE_TOL) <= mmp[1] <= (lbot + LADDER_TOP_ARRIVE_TOL))
                if not _on_ladder:
                    self._key_up(VK_UP)
                    _debug_log("[掉台归位] 状态机复位且人已不在梯上(光点%.0f,%.0f 梯x=%.0f 顶%.0f 底%.0f)→重规划" % (
                        mmp[0], mmp[1], lx, y_top, lbot))
                    return False
                # 人还在梯中(离梯顶>=2)=还没到顶:按住↑继续向上,不许中间松键/判失败(用户2026-10-12)
                if VK_UP not in self._random_move_keys:
                    self._key_down(VK_UP)
                if not _up_resumed:
                    _up_resumed = True
                    _debug_log("[掉台归位] 状态机复位但光点仍在梯中(光点Y=%.0f 梯顶Y=%.0f 梯底Y=%.0f)→按住↑继续向上" % (
                        mmp[1], y_top, lbot))
                if now - t0 > 10000:
                    self._key_up(VK_UP)
                    _debug_log("[掉台归位] 上梯(x=%.0f)超10秒仍在梯中未到顶→重规划" % lx)
                    return False
                time.sleep(0.033)
                continue
            # [起跳前持续松左右·用户2026-10-12]对位(mm_goto)期每一帧都强制松开左右移动键(幂等,不是只松一次),
            # 杜绝任何模块残留按住/松键延迟导致起跳带水平速度跳空;归位阶段0已把人对到梯底停稳,此阶段成熟
            # 无需再水平走、只原地直跳。起跳转post_jump后不再干预(成熟自己按↑抓绳)。成熟上梯内部判定一字不改。
            if getattr(self, '_ladder_jump_phase', 'mm_goto') == 'mm_goto':
                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
            # 驱动成熟状态机一帧(to_ladder停稳直跳/起跳抓梯→climbing持续按↑→到顶reset)
            self._climb_state_machine(mmp[0], mmp[1], now)
            if now - t0 > 10000:
                _debug_log("[掉台归位] 上梯(x=%.0f)10秒未结束→重规划" % lx)
                self._reset_climb()
                self._key_up(VK_UP)
                self._key_up(VK_LEFT)
                self._key_up(VK_RIGHT)
                return False
            time.sleep(0.033)
        self._reset_climb()
        self._key_up(VK_UP)
        return False

    def _fall_exec_ladder_down(self, lad_id, x, y_top, y_bottom):
        """检测线程直接发键·下梯段(用户2026-10-12:平移主线成熟下行descend状态机,内部一字不改)。
        规划已用前一walk段把人送到梯子顶端所在台;这里进成熟下行(原地按住↓下跳→跳不了自动转梯子→横跳离梯,
        全是_descend_step原逻辑),约30fps tick _climb_state_machine到复位(_climb_state回none)。
        复位后光点Y到梯底(y_bottom-2)或更下=下到了下层台=成功;复位没到=失败交外层换路线重规划。
        下行不对齐、不碎步(用户定),故没有上梯那套微步对齐。归位期间主线_aux_busy暂停,状态机唯一由本线程tick。"""
        t0 = time.time() * 1000
        started = False
        while not self._fall_detect_stop and getattr(self, '_running', False):
            mmp = getattr(self, '_player_map_pos', None)
            now = time.time() * 1000
            if mmp is None:
                time.sleep(0.033); continue
            if not started:
                self._release_move_conflicts()
                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                # target_y=梯底:成熟下行落到该高度附近收尾;target_x=梯x(方式二转梯子时选这把)
                self._descend_mod().start(mmp[0], mmp[1], now, x, y_bottom)
                started = True
                _debug_log("[掉台归位] 下梯段驱动成熟下行,梯id=%s x=%.0f 顶%.0f→底%.0f(光点%.0f,%.0f)" % (
                    str(lad_id), x, y_top, y_bottom, mmp[0], mmp[1]))
            if self._climb_state == 'none':
                self._key_up(VK_DOWN); self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                # 成熟下行落地可能已reset开锁,归位未到中心前重新关锁,保持一心回台
                self._set_b_lock_enabled(False, '掉台归位·下梯落地保持关锁到中心')
                if mmp[1] >= y_bottom - 2:
                    _debug_log("[掉台归位] 成熟下行到梯底(光点Y=%.0f 梯底Y=%.0f)" % (mmp[1], y_bottom))
                    return True
                _debug_log("[掉台归位] 下行复位但未到梯底(光点Y=%.0f 梯底Y=%.0f)→换路线重规划" % (mmp[1], y_bottom))
                return False
            self._climb_state_machine(mmp[0], mmp[1], now)
            if now - t0 > 20000:
                _debug_log("[掉台归位] 下梯(x=%.0f)20秒未结束→换路线重规划" % x)
                self._reset_climb()
                self._key_up(VK_DOWN); self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                return False
            time.sleep(0.033)
        self._reset_climb()
        self._key_up(VK_DOWN)
        return False

    def _fall_exec_gap(self, seg):
        """检测线程直接发键·跨缺口段(用户2026-10-12:平移成熟_gap_cross_tick时序,但用归位自己的键、只靠小地图光点verify,
        不走主线_combat_transit/_gap_cross状态,避免_aux_busy暂停主线时呆住)。
        approach=_move_horizontal走到起跳点;act=按住方向+跳(或瞬移);verify=光点越过对面台近侧边=成功、Y下沉>12=掉落。
        ★[2026-11-05 14:18 用户定稿·归位跳优先]带 tgt_y 的段(跳优先生成)改用【真落点验收】:
          跳完必须验光点是否真落在目标台绿线上(点到绿线<=FALL_ON_TOL 且 |Y-tgt_y|<=8),没上去再跳,
          最多 FALL_JUMP_MAX_TRIES(3) 次;kind='drop'=目标在下方,直接走出边缘向下跳(不按跳键)。
        不带 tgt_y 的旧段(成熟跨缺口边)完全保持原逻辑,口径不动。"""
        kind = seg['kind']; d = int(seg['dir'])
        takeoff = float(seg['takeoff_x']); far = float(seg['far_edge_x']); ey = float(seg['ey'])
        gapv = float(seg.get('gap', 0))
        tgt_y = seg.get('tgt_y', None)
        _tgt_pf = None
        if tgt_y is not None and seg.get('to_pf') is not None:
            try:
                for _p in (self.platforms or []):
                    if _p.get('id') == seg.get('to_pf'):
                        _tgt_pf = _p; break
            except Exception:
                _tgt_pf = None
        fc = self._get_fight_config()
        jk = fc.get('jump_key', '') or 'c'
        tk = fc.get('teleport_key', '')
        dirvk = VK_RIGHT if d > 0 else VK_LEFT
        _max_tries = FALL_JUMP_MAX_TRIES if tgt_y is not None else PLATFORM_GAP_MAX_TRIES
        mode = 'approach'; tries = 0; act_t = 0.0; t0 = time.time() * 1000

        def _landed_on_target(mpx, mpy):
            """★真落点验收:光点必须【真站在目标台绿线上】才算出成功。
            判据=点到目标台绿线折线的几何距离<=FALL_ON_TOL(与掉台判定同口径,X/Y都算)。
            绝不加 |Y-ey|<=8 这类宽松窗:实测上层台y=89/下层台y=93只差4px,
            宽松窗会让"还站在原来那张台上"就误判成跳成功了。"""
            if _tgt_pf is None:
                return (mpx - far) * d >= 0
            try:
                return self._point_to_polyline_dist(mpx, mpy,
                                                    self._platform_points(_tgt_pf)) <= FALL_ON_TOL
            except Exception:
                return False
        while not self._fall_detect_stop and getattr(self, '_running', False):
            mmp = getattr(self, '_player_map_pos', None)
            now = time.time() * 1000
            if mmp is None:
                time.sleep(0.033); continue
            mpx, mpy = mmp
            if mode == 'approach':
                if self._move_horizontal((mpx, mpy), takeoff, ey):
                    self._key_down(dirvk)   # 到起跳点,按住方向立刻动作
                    mode = 'act'; act_t = now
                    _debug_log("[掉台归位] 跨缺口到起跳点%.0f,执行%s(空档%.0f)" % (takeoff, kind, gapv))
                time.sleep(0.033); continue
            if mode == 'act':
                self._key_down(dirvk)
                if kind == 'drop':
                    # ★向下跳:只按住方向走出边缘自然落下去,不按跳键(按了反而可能滞空/上飘)
                    _debug_log("[掉台归位] 目标台在人下方(Y差%.1f)→走出边缘向下跳" % (float(ey) - float(mpy)))
                elif kind == 'teleport' and tk:
                    self._press_game_key(tk, duration=120)
                elif jk:
                    self._press_game_key(jk, duration=120)
                mode = 'verify'; act_t = now
                time.sleep(0.033); continue
            crossed = _landed_on_target(mpx, mpy)
            # ★只有"目标在上/同层"(jump)才怕Y下沉=没跳上去;向下跳(drop)本来就该Y变大,绝不按 fell 判失败
            fell = ((mpy - ey) > 12) and (kind != 'drop')
            if crossed:
                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                _debug_log("[掉台归位] 跨缺口%s成功越过(光点%.0f 边%.0f)" % (kind, mpx, far))
                return True
            if fell or now - act_t > (FALL_DROP_LAND_MS if kind == 'drop'
                                      else (FALL_JUMP_VERIFY_MS if tgt_y is not None
                                            else PLATFORM_GAP_VERIFY_MS)):
                tries += 1
                if tries >= _max_tries:
                    if kind == 'jump' and tk and gapv <= PLATFORM_GAP_TELEPORT_MAP_D:
                        _debug_log("[掉台归位] 跨缺口跳%d次失败,降级瞬移" % tries)
                        kind = 'teleport'; tries = 0; mode = 'approach'
                        self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                        time.sleep(0.033); continue
                    _debug_log("[掉台归位] 跨缺口%s%d次仍过不去(空档%.0f)→重规划" % (kind, tries, gapv))
                    self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                    return False
                mode = 'approach'; act_t = 0.0
                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                if tgt_y is not None and kind != 'drop':
                    _debug_log("[掉台归位] 跳上去没落在目标台(光点%.0f Y%.0f 目标Y%.0f)→再跳第%d次" % (
                        mpx, mpy, ey, tries + 1))
                elif kind == 'drop':
                    _debug_log("[掉台归位] 向下跳还没落到目标台(光点%.0f Y%.0f 目标Y%.0f)→再往边缘走第%d次" % (
                        mpx, mpy, ey, tries + 1))
                time.sleep(0.033); continue
            self._key_down(dirvk)   # 验证窗内继续按住方向飘落到对面
            if now - t0 > 20000:
                _debug_log("[掉台归位] 跨缺口20秒未过→重规划")
                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
                return False
            time.sleep(0.033)
        self._key_up(VK_LEFT); self._key_up(VK_RIGHT)
        return False

    def _fall_land_wait_update(self, mmp, on_pf):
        """等待落地每帧推进(20Hz)。返回(landed,forced):
        landed=True=贴绿线且Y连续JUMP_DOWN_LAND_STABLE_MS不再下降=落稳可规划;
        forced=True=等待超过FALL_WAIT_LAND_TIMEOUT_MS仍没贴绿线(掉到没录到的台),强制按当前光点规划。
        判据与下跳落地观测(6998行附近)同源:Y增大>3=还在下落,刷新基准、稳定计时清零;否则累计稳定时长。"""
        _now_ms = time.time() * 1000
        if _now_ms - self._fall_land_wait_t0 > FALL_WAIT_LAND_TIMEOUT_MS:
            _debug_log("[掉台归位] 等待落地满%.1fs未贴绿线,强制按当前光点规划" % (FALL_WAIT_LAND_TIMEOUT_MS / 1000.0))
            return False, True
        if mmp is None:
            return False, False
        _y = float(mmp[1])
        if not on_pf or (self._fall_land_y is not None and _y > self._fall_land_y + 3):
            # 没贴任何台,或贴了但Y仍在明显增大(下落途中扫过中间层绿线):刷新基准、稳定计时清零,不判落稳
            self._fall_land_y = _y
            self._fall_land_stable_t = _now_ms
            return False, False
        # 贴住某条绿线且Y没继续下降:累计稳定时长,满180ms=落稳
        if self._fall_land_stable_t is None:
            self._fall_land_stable_t = _now_ms
        if _now_ms - self._fall_land_stable_t >= JUMP_DOWN_LAND_STABLE_MS:
            _debug_log("[掉台归位] 落地:贴绿线且Y稳定%dms,开始路径规划" % (_now_ms - self._fall_land_stable_t))
            return True, False
        return False, False

    def _fall_detect_loop(self):
        """独立归位检测+执行线程(用户2026-10-12重做:检测线程自己发键走路径,彻底不经过主线_transit_step)。
        20Hz监测光点脱轨→脱轨即刻调_fall_begin_and_run:关主线/关锁/松键/清跨层状态→反推路径→
        本线程直接发键(水平走+上梯)回目标台5/2→到达后松键/清锁/重锁/开主线。
        归位期间_fall_returning=True让_aux_busy暂停主线巡路+打怪(不抢键),移动由本线程独立完成。
        仅平台模式(手动+勾选台)生效,自由打怪完全不碰。"""
        _debug_log("[掉台归位] 检测+执行线程启动")
        # 版本指纹(用户2026-10-22加):重启后先看这行有没有,判"跑的是新代码还是旧进程/exe旧包"
        _debug_log("[版本] 固定矩形多基点版 c616ff0+(基点1/2/3按钮可采/上方数值显示)")
        while not getattr(self, '_fall_detect_stop', False):
            try:
                _run = getattr(self, '_running', False)
                _on = getattr(self, '_aux_enable_fall', True)
                # === [2026-10-22 定时休息] 主动归位命令 ===
                # 【用户原话】时间到了 → 关锁、清锁、松全部键 → 开归位功能把人开到指定平台
                #                → 检测到到了就停 → 等时间过
                # 休息时间到了 → 同样开归位功能把人开到"要打怪的起始台" → 再开锁、开主线、打怪
                #
                # ★关键：这里【不能】直接调 _fall_begin_and_run 就完事 —— 那样绕过了真归位的
                #   "等待落地"阶段(光点贴绿线+Y稳定180ms才规划)，人在空中/跳跃中就规划路径 →
                #   上梯抓不住、上不去(用户真机反馈)。所以这里走真归位【完全相同】的状态机：
                #   ①关锁+清锁+松全部键(_fall_lockout)
                #   ②等落地(_fall_enter_land_wait → _fall_land_wait_update)
                #   ③规划+走梯+跨层(_fall_begin_and_run，指定目标台)
                #   ④到达检测(光点压目标台绿线且X在中心±5)→ 到了就停
                #
                # 移动必须在本线程跑：_fall_begin_and_run 是同步阻塞的(内部循环走到到达为止)，
                # 塞主循环会卡死画面。
                # [2026-10-22 修·致命bug] 【取走语义】读到命令后必须立刻把 _rest_goto_request 置 None。
                # 本线程是 20Hz 轮询，若读完不取走，下一轮轮询又会读到同一条命令 → 无限重复归位
                # （角色反复在两个台之间来回走，主线永远被 _fall_returning 挡住，脚本看起来"卡住不动"）。
                _goto_req = getattr(self, '_rest_goto_request', None)
                if _goto_req is not None and _run and self.platforms:
                    self._rest_goto_request = None      # ← 取走命令（关键）
                    self._rest_goto_running = True
                    _arrived = False
                    try:
                        _mmp_g = getattr(self, '_player_map_pos', None)
                        if _mmp_g is None:
                            # 没有光点坐标 → 放弃，回填失败让主线恢复（不能静默卡住）
                            self._rest_goto_result = False
                            _debug_log("[定时休息] 无光点坐标,放弃本次归位")
                        else:
                            _debug_log("[定时休息] 开始归位:走向%d号台" % _goto_req)
                            # ① 关锁 + 清锁 + 松全部键 + 关主线(暂停) —— = _fall_lockout
                            #    归位期间 _fall_returning=True → 并入 _aux_busy → 主线自动停(不抢键)
                            self._fall_lockout('定时休息·前往%d号台' % _goto_req)
                            # ② 等落地：光点贴住某条绿线且Y连续稳定(JUMP_DOWN_LAND_STABLE_MS)才规划
                            #    (与真归位完全一致：真归位脱轨后也是先走这一步)
                            self._fall_enter_land_wait(_mmp_g)
                            _wait_deadline = time.time() + (FALL_WAIT_LAND_TIMEOUT_MS + 2000) / 1000.0
                            while not self._fall_detect_stop and getattr(self, '_running', False):
                                _mmp_now = getattr(self, '_player_map_pos', None)
                                if _mmp_now is None:
                                    time.sleep(0.05)
                                    continue
                                _on_pf = self._dot_on_any_platform(_mmp_now)
                                _landed, _forced = self._fall_land_wait_update(_mmp_now, _on_pf)
                                if _landed or _forced:
                                    break
                                if time.time() > _wait_deadline:
                                    _debug_log("[定时休息] 等落地超时,强制按当前光点规划")
                                    break
                                time.sleep(0.05)
                            self._fall_land_waiting = False
                            # ③ 规划 + 走梯 + 跨层 + 到达检测（force 指定目标台）
                            self._fall_force_pf_id = _goto_req
                            self._fall_force_reason = '定时休息前往%d号台' % _goto_req
                            _arrived = bool(self._fall_begin_and_run(_mmp_g))
                            self._fall_force_pf_id = None
                            self._fall_force_reason = ""
                            # ④ 到达检测的结果 → 回填给主循环(到了=True)
                            self._rest_goto_result = bool(_arrived)
                            _debug_log("[定时休息] 归位结束:到达=%s" % _arrived)
                    except Exception as _ge:
                        # 归位内部异常 → 也要回填结果，否则主线永远等在"移动中"
                        self._rest_goto_result = False
                        _debug_log("[定时休息] 归位异常: %s: %s" % (type(_ge).__name__, _ge))
                    finally:
                        self._rest_goto_running = False
                # ★★[2026-11-02 11:46 用户「掉台归位机制,没有选择台子时不要让他启动」]
                #   显式双保险:自由打法/直打 _active_platforms() 恒为空本就进不来;
                #   再加 _platform_play() 明硬门,防将来口径变化时归位漏进直打。
                # ★[2026-11-11] 台子判定用归位专用口径(没勾台按方案全部台兜底), 否则本线程整个不进来
                if _run and _on and self._fall_platform_ids() and self.platforms:
                    # [用户2026-10-20]爬梯状态机占用期间(_climb_state!=none)一律不判脱轨:
                    # 平台模式起跳瞬间光点弓线离折线±2px带宽→误判脱轨→_fall_lockout→_reset_climb把爬梯
                    # 状态机清掉,真机表现为"上不去/抓不住梯子";自由模式无本线程所以无事,平台打怪上梯
                    # 必须与自由模式同流程(先跑跳一次、不成功再直跳)就得先拆掉这把误杀的锁。
                    # 真掉台(走下台缘)发生在_climb_state='none',照常检测;归位上梯期间_fall_home_target
                    # 非None,已被下一行第一个条件排除,不受本豁免影响。
                    if (self._fall_home_target is None and not getattr(self, '_slope_high_mode', False)
                            and getattr(self, '_climb_state', 'none') == 'none'):
                        _mmp = getattr(self, '_player_map_pos', None)
                        if _mmp is not None:
                            if not getattr(self, '_fall_land_waiting', False):
                                # [用户2026-10-14]未在等待:光点脱离任何勾选台绿线=脱轨→先关干净进等待,空中不规划
                                if not self._dot_on_any_platform(_mmp):
                                    self._fall_enter_land_wait(_mmp)
                            else:
                                # [用户2026-10-14]等待落地:贴绿线+Y连续稳定才规划,2.5s兜底强制
                                _on_pf = self._dot_on_any_platform(_mmp)
                                _landed, _forced = self._fall_land_wait_update(_mmp, _on_pf)
                                if _landed or _forced:
                                    self._fall_land_waiting = False
                                    self._fall_begin_and_run(_mmp)
            except Exception as _e:
                _debug_log("[掉台归位·检测线程异常] %s: %s" % (type(_e).__name__, _e))
                # 异常也要确保归位状态被清掉,避免主线被永久挂起
                try:
                    self._release_all_keys()
                    self._fall_path_segments = []
                    self._fall_cur_seg_idx = 0
                    self._fall_returning = False
                    self._fall_home_target = None
                    self._fall_land_waiting = False
                    self._set_b_lock_enabled(True, '掉台归位异常退出·重锁开主线')
                except Exception:
                    pass
                time.sleep(0.2)
            # ★[2026-11-11 用户定稿改2] 归位【检测】节拍: 空闲时 500ms 一次;
            #   一旦接管(归位执行中/等落地)保持 20Hz —— 否则空中规划、落地判断会被拖慢。
            time.sleep(0.05 if (self._fall_returning or self._fall_land_waiting) else 0.5)

    def _start_fall_detect(self):
        """启动独立归位检测线程(幂等:已在跑则不重复启动)。"""
        if self._fall_detect_thread is None or not self._fall_detect_thread.is_alive():
            self._fall_detect_stop = False
            self._fall_detect_thread = threading.Thread(target=self._fall_detect_loop, daemon=True)
            self._fall_detect_thread.start()
            _debug_log("[归位检测] 检测+执行线程已启动")

    def _stop_fall_detect(self):
        """停止独立归位检测线程(置stop开关,daemon线程自行退出)。"""
        self._fall_detect_stop = True

    def _fall_return_tick(self):
        """掉台归位·状态返回(用户2026-10-12重构:归位执行已搬到检测线程_fall_detect_loop,本方法只返回_fall_returning状态让_aux_busy暂停主线)。
        检测线程脱轨后独占执行:关锁→松键→回最近台2/5→重锁→恢复主线。本方法只确保检测线程在跑、并返回归位状态。
        返回True=正在归位(主循环应暂停主线),False=正常/已归位(主线运行)。只在平台模式生效,自由模式不碰。"""
        self._start_fall_detect()   # 幂等确保独立检测+执行线程在跑(脱轨即刻介入)
        if not getattr(self, '_running', False):
            if self._fall_returning:
                self._fall_returning = False
            self._fall_land_waiting = False
            return False
        # ★[2026-11-11 用户「归位不用开关,台子模式默认打开」] 用归位专用口径:
        #   手动模式没勾台也按方案全部台兜底, 不再因为忘勾就整条闸掉。
        _sel = self._fall_platform_ids()
        # 无台可归(自由全图/方案里没有台): 不做掉台归位;若之前在归位则收尾退出
        if not _sel or not self.platforms:
            if self._fall_returning:
                self._release_all_keys()
                self._reset_climb()
                self._fall_returning = False
                self._fall_land_waiting = False
                self._fall_home_pf_id = None
                self._fall_home_target = None
            return False
        # 归位执行全在检测线程,这里只返回状态(主线通过_aux_busy暂停)
        return self._fall_returning

    def _fall_begin_and_run(self, mmp, force_pf_id=None):
        """脱轨归位主流程(检测线程调用,用户2026-10-12重做):
        关主线/关锁/松键/清跨层状态→反推路径→本线程直接发键走回目标台5/2→到达后清锁重锁开主线。
        [2026-10-22 定时休息] force_pf_id: 指定目标台(显示编号1基)，用于"主动归位到休息台/打怪台"。
        ★真归位与主动归位走的是【同一条流程】(等落地→规划→走梯→到达检测)，这里只换"目标台哪来"，
          不另写寻路、不另写爬梯 —— 上梯上不去的根因就是绕过了"等落地"那一步。"""
        _sel_ids = self._active_platforms()
        _sel_pfs = [pf for pf in self.platforms if (pf.get('id', 0) + 1) in _sel_ids]
        if force_pf_id is None:
            force_pf_id = getattr(self, '_fall_force_pf_id', None)
        if force_pf_id is not None:
            # 指定目标台（显示编号1基，与选台面板/UI口径一致）：
            # 它必须在 platforms 里
            # （勾选与否都允许——休息台可能没被勾选，所以这段必须排在"没勾选台就return"之前）。
            # 复用同一套路径规划+爬梯+跨层，不新写寻路。
            target_pf = self._rest_pf_by_id(force_pf_id)
            if target_pf is None:
                _debug_log("[掉台归位] 指定目标台%d号不存在,放弃" % force_pf_id)
                return False
            _sel_pfs = [target_pf]   # 候选只留目标台（换次近台重试时不会跑去别的台）
            # [2026-10-22] 强制归位(定时休息)时，_fall_pick_target 的"换次近台"逻辑【必须禁用】——
            #   用户要求"把人物开到指定的平台"，换台就等于没到指定地方。
            #   规划不通时只能重试同一目标台（下面 while 里的换台分支已按 _forced 标志跳过）。
            _forced = True
        else:
            _forced = False
            if not _sel_pfs:
                return False
            target_pf = self._fall_pick_target(mmp, _sel_pfs, set())
        if target_pf is None:
            return False
        target = self._fall_pf_center(target_pf)
        if target is None:
            return False
        target_pf_id = target_pf.get('id')
        # === 目标台确定后:关干净(复用_fall_lockout;等待落地阶段已关过一次,这里幂等再关) ===
        self._fall_home_pf_id = target_pf_id
        self._fall_home_target = target
        self._fall_path_target_pf_id = target_pf_id
        self._fall_lockout('脱轨归位·关锁怪')
        _debug_log("[掉台归位] 落稳后规划,目标%d号台(%.0f,%.0f),开始路径归位" % (target_pf_id + 1, target[0], target[1]))
        # === 规划+执行(用户2026-10-12定):规划失败/段卡住/走完未到,都按最新光点重新规划;最多规划4次防死循环;正常走到到达为止,不设总超时
        #     (用户2026-10-12删梯子拉黑:梯子段失败不再拉黑换路,直接按最新光点重规划) ===
        _arrived = False
        _attempt = 0
        _MAX_PLAN = 4
        _bad_pf_ids = set()   # 规划不通的台加黑→换次近台重试(用户2026-10-19:最近台不通不能死磕,没更多候选才还给原台)
        while not self._fall_detect_stop and getattr(self, '_running', False):
            _now_mmp = getattr(self, '_player_map_pos', None) or mmp
            segs = self._fall_plan_path(_now_mmp, target_pf)
            if not segs:
                _attempt += 1
                if _attempt >= _MAX_PLAN:
                    _debug_log("[掉台归位] 规划%d次仍无可用路径(梯子/台连不上),停止归位" % _attempt)
                    break
                # 最近台规划不通→按最新光点加黑换次近台;没有更多候选=全都试过,还给原台重试
                # [2026-10-22 定时休息] 强制归位时【不换台】——用户要求开到"指定的平台"，
                #   换台就等于没到地方。只把该台加黑(避免死磕同一条不通的边)然后重试原台。
                _bad_pf_ids.add(target_pf.get('id'))
                if not _forced:
                    _next_pf = self._fall_pick_target(_now_mmp, _sel_pfs, _bad_pf_ids)
                else:
                    _next_pf = None
                if _next_pf is not None and _next_pf.get('id') != target_pf.get('id'):
                    _nt = self._fall_pf_center(_next_pf)
                    if _nt is not None:
                        target_pf = _next_pf
                        target_pf_id = target_pf.get('id')
                        target = _nt
                        self._fall_home_pf_id = target_pf_id
                        self._fall_home_target = target
                        self._fall_path_target_pf_id = target_pf_id
                        _debug_log("[掉台归位] 目标台无可用路径,改攻次近台%d号台(%.0f,%.0f)" % (
                            target_pf_id + 1, target[0], target[1]))
                    else:
                        _bad_pf_ids.discard(target_pf.get('id'))
                else:
                    _bad_pf_ids.discard(target_pf.get('id'))
                self._release_all_keys()
                self._reset_climb()
                _debug_log("[掉台归位] 第%d次规划无路径,0.3秒后按最新光点重新规划" % _attempt)
                time.sleep(0.3)
                continue
            self._fall_path_segments = segs
            self._fall_cur_seg_idx = 0
            _debug_log("[掉台归位] 路径%d段(第%d次规划): %s" % (
                len(segs), _attempt + 1, self._fall_seg_desc(segs)))
            self._fall_run_segments(segs)
            _mmp2 = getattr(self, '_player_map_pos', None)
            _arr_ok = False
            _arr_why = "无光点"
            if _mmp2 is not None:
                _dpf2 = self._point_to_polyline_dist(
                    _mmp2[0], _mmp2[1], self._platform_points(target_pf))
                _y_ok = bool(_dpf2 <= FALL_ON_TOL)
                try:
                    _pflo, _pfhi = self._platform_x_range(target_pf)
                except Exception:
                    _pflo, _pfhi = (float(target[0]) - 5.0, float(target[0]) + 5.0)
                # ★★[2026-11-11 用户「归位到达目的地后 第一时间清锁/重锁/开主线, 现在等的太久了」]
                #   原判据: 光点X必须在【台中心±5】才算到达 → 爬梯落点/最后一段稍偏一点就判"没到",
                #   于是 _release_all_keys + 重新规划再走一遍(最多 _MAX_PLAN=4 轮) →
                #   人已经站在台上了还愣好几秒, 清锁/重锁/开主线全被推迟。
                #   改成【站上目标台绿线】即算到达: X 落在该台绿线左右端点范围内(±2 容差) + 光点贴绿线。
                #   与"回到台上继续打怪"的语义一致; 走路终点仍是台中心(_fall_pf_center), 不改寻路。
                _x_ok = ((float(_pflo) - 2.0) <= float(_mmp2[0]) <= (float(_pfhi) + 2.0))
                _arr_ok = bool(_y_ok and _x_ok)
                _arr_why = "光点x=%.0f 台范围[%.0f~%.0f] 离绿线%.1f" % (
                    float(_mmp2[0]), float(_pflo), float(_pfhi), float(_dpf2))
            if _arr_ok:
                _arrived = True
                break
            _debug_log("[掉台归位] 未判到达(%s) → 第%d次重规划" % (_arr_why, _attempt + 1))
            # 走完未到 或 某段卡住超时:松键按最新光点重新规划(不拉黑,用户2026-10-12)
            _attempt += 1
            if _attempt >= _MAX_PLAN:
                _debug_log("[掉台归位] 规划%d次仍未到达目标台,停止归位" % _attempt)
                break
            self._release_all_keys()
            self._reset_climb()
            _debug_log("[掉台归位] 第%d次未到达目标台,按最新光点重新规划路径" % _attempt)
        # === 归位结束:松键+清状态+清锁重锁+开主线 ===
        self._release_all_keys()
        self._reset_climb()
        self._fall_path_segments = []
        self._fall_cur_seg_idx = 0
        self._fall_returning = False
        self._fall_home_pf_id = None
        self._fall_home_target = None
        self._fall_path_target_pf_id = None
        self._fall_land_waiting = False
        # [2026-10-22 定时休息] 强制归位(去休息台)时【不要自动开锁】——
        #   用户原话: "时间到了后,关锁,清锁,松全部键,开归位功能去目标平台,检测到了后就停止,等待时间过"
        #   → 去休息台的路上必须一直关着; 回打怪台(用户原话"再开锁 开主线 打怪")才开。
        #   原来的真归位是"脱轨了回自己台"→ 结束必然重锁开主线,那个语义在主动归位里不成立。
        #   所以: 强制归位时只松键清状态, 锁与主线的开关交给调用方(定时休息状态机)按阶段决定。
        if force_pf_id is None:
            self._set_b_lock_enabled(True, '掉台归位完成·清锁重锁开主线' if _arrived else '掉台归位中断·重锁开主线')
        _debug_log("[掉台归位] %s%s" % ("到达目标台归位完成" if _arrived else "未到达归位中断",
                                     "" if force_pf_id is None else "(强制归位·锁交调用方控制)"))
        return _arrived



# ---- 依赖常量(与 dt_main.py 同值) ----
FALL_DROP_LAND_MS = 1200
FALL_JUMP_MAX_TRIES = 3
FALL_JUMP_TAKEOFF_MAP_PX = 2
FALL_JUMP_VERIFY_MS = 700
FALL_ON_TOL = 2
FALL_WAIT_LAND_TIMEOUT_MS = 2500
FALL_WALK_OFFLINE_DIST = 4
FALL_WALK_OFFLINE_MS = 1000
JUMP_DOWN_LAND_STABLE_MS = 180
LADDER_MM_STILL_DX = 0.5
LADDER_TOP_ARRIVE_TOL = 1
PLATFORM_GAP_MAX_TRIES = 2
PLATFORM_GAP_SAME_FLOOR_DY = 8
PLATFORM_GAP_TAKEOFF_INSET = 3
PLATFORM_GAP_TELEPORT_MAP_D = 40
PLATFORM_GAP_VERIFY_MS = 700
VK_DOWN = 0x28
VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_UP = 0x26
