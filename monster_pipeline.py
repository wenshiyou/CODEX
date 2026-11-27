# -*- coding: utf-8 -*-
"""怪物管线（MonsterPipeline）—— 独立功能模块·单一数据源。

★★[2026-11-18 拆怪池手术·定稿执行] 本文件去状态化：当帧怪框 = 唯一真相。
   用户拍板「最干净：有怪就打，没怪就不打」。
   ★[2026-11-25 用户口径「锁要锁及时，有怪一贞就锁上，不要等」→ 撤销 11-22"持续二贞识别到才入怪表"]
   准入闸已物理拆除：当帧检出当帧进表、当帧可锁。"唯一真相"依旧——表里只有当贞检出，
   旧"跨帧保留把没检出的框塞进当帧表"(20:43 风暴根洞)仍未复活：拆除的是"资格查证"，不是"续命"。
   - MonsterPool.update 内部无【续命型】跨帧状态：只做①同帧聚类(碎片合并距=面板「怪物关联窗」self._pool_win，11-23 并尺，旧写死 40 退役)
     ②每簇代表点=离人物最近，直接输出当帧表（当帧没检出的框永不出现在表里）。
     （旧③两贞准入的"户口查证"(挡首现框晚一贞进场)系延迟源，11-25 撤；代价=单贞闪检框可进表，
       由面板「失帧清怪」N贞放手兜底，用户表态可接受。）
   - 其余方法按"无状态"降级（保持签名，dt_main / monster_hub 零改动）：
       entries()/__len__/__bool__ → 当帧表；clear() → 清空当帧表；
       remove_by_tid()/remove_near()/set_miss_max() → 空操作；
       tid_at() → ★[2026-11-23 注释归位] 已随 A5 编号机制物理删除(本类没有这个方法, 活跃代码里只剩注释引用)；
       set_pool_win() → 保留，池内唯一尺的注入口：同帧碎片合并距的单一消费者（原第二消费者"两贞准入"11-25 已撤）。

【这个模块干什么】把 B 识别线程里「识别结果 → 同帧聚类 → 当帧怪表」这条数据流收口到一个模块，
对外一个入口。本模块【只看和想，不截图、不键鼠、不发键】；YOLO 推理在外部(dt_main)，每帧喂进来。

【边界】纯逻辑，仅依赖 threading，可离线单测；所有方法异常只影响自己，不向调用方抛。
"""

import threading

MODULE_NAME = "怪物管线"


class MonsterPool(object):
    """怪物池（去状态化版）：外部喂当帧检出点，内部同帧聚类后【直接】输出当帧怪表。线程安全。
    ★[2026-11-25 用户口径「锁要锁及时, 有怪一贞就锁上, 不要等」] 11-22 两贞准入闸撤销: 首现框当贞即进场。"""

    # ★★[2026-11-23 用户定稿·并尺] 同贞"同一只怪"的碎片合并距(连通距)不再写死 40,
    #   改吃面板「怪物关联窗」(self._pool_win, 20-300, 默认100) —— 全工程"算不算同一只"
    #   自此只有面板这一把尺(旧 11-13 规则5 的"与特征关联:40 同口径"随之作废)。
    #   相距 <= 窗 的检出点算同一只怪(只出 1 条代表); 相距 > 窗 = 两只真怪, 各出 1 条。
    #   同一把窗在 set_pool_win 注入(原"两贞准入②b"第二消费点已随准入闸 11-25 撤销退场)。


    def __init__(self):
        self._lock = threading.Lock()
        self._cur = []                       # 当帧条目 dict: rect/cx/cy/score/miss(恒0)/tids/ncl/...
        self._pool_win = 100                 # 面板「怪物关联窗」→ 仅作同帧碎片合并/几何最近参考
        # ★[2026-11-25 两贞准入撤销(用户"一贞就锁上,不要等")] 户口三字段(_prev/_prev_seq/_seq)
        #   系该闸专用, 闸亡字段亡, 整套物理删除——要看旧实现去 git 历史。

    # ---------------- 配置（外部面板传入）----------------
    def set_miss_max(self, n):
        """★去状态化后失帧计帧已删除 → 本方法变空操作（保留签名，dt_main 调用点零改动）。"""
        return

    def set_pool_win(self, n):
        """面板「怪物关联窗」像素（mon_pool_win，最小20）：★[2026-11-23 并尺] ①同帧碎片合并距(连通距)也吃它(旧写死40已删)。
        ★[2026-11-25] 原第二消费者"两贞准入"(11-22)已撤, 本窗自此只剩①单一消费点。"""
        with self._lock:
            try:
                self._pool_win = max(20, int(n))
            except Exception:
                pass

    # ---------------- 主入口：当帧聚类 + 取当帧怪表 ----------------
    def update(self, dets, now_ms, tags=None, lock=None, vital_pts=None, vital_band=None,
               px=None, py=None):
        """喂入当帧检出点，返回当帧怪表 [(x1,y1,x2,y2,score), ...]。

        dets: 当帧 YOLO 检出（含 5 元组，第5项=score）。
        tags: 可选特征标签 [(tcx,tcy,ttid), ...]，把模板号记到当帧簇上（仅供显示/诊断）。
        px, py: 人物位置（与 dets 同坐标系）——每簇代表点取【离人物最近】的碎片；None=取簇内第一个。
        lock / vital_pts / vital_band: ★保留在签名里（monster_hub.feed 透传），去状态化后
            【不再参与任何判定】——当帧框即唯一真相，不做跨帧续命/关联。
        """
        with self._lock:
            # ---- 解析本帧检出点 ----
            _pts = []
            for _b in (dets or []):
                try:
                    _x1, _y1, _x2, _y2 = int(_b[0]), int(_b[1]), int(_b[2]), int(_b[3])
                except Exception:
                    continue
                _pts.append({'rect': (_x1, _y1, _x2, _y2),
                             'cx': (_x1 + _x2) // 2, 'cy': (_y1 + _y2) // 2,
                             'score': float(_b[4]) if len(_b) > 4 else 0.9,
                             'tids': set()})
            # ★[2026-11-24 挂账说明·勿当成并尺漏改] tags/tids 这条【模板号】支线当前整条不通:
            #   唯一喂料口 dt_main 的 _monster_hub.feed(...) 从不传 tags(hub 只是 **kw 透传), 且模板结果
            #   _feat 两个分支都置空(匹配链已随 5c9d401f 删除、data/monster_templates 0 张 png, 待用户拍板恢复)
            #   → 下面那个写死的 40 永不执行, 它不参与当贞出表, 与 11-23 并尺是两回事, 所以不算漏改;
            #   全仓也核过没有 entries()/tids 的读取方。接口保留不删——将来恢复 OPENCV 识别源要用, 届时随那条后路一并定夺。
            if tags:
                for _t in tags:
                    try:
                        _tcx, _tcy, _ttid = int(_t[0]), int(_t[1]), int(_t[2])
                    except Exception:
                        continue
                    for _p in _pts:
                        if abs(_tcx - _p['cx']) <= 40 and abs(_tcy - _p['cy']) <= 40:
                            _p['tids'].add(_ttid)
            # ---- ① 同帧聚类：连通(曼哈顿<=面板「怪物关联窗」self._pool_win)的碎片点归一簇，一簇=一只怪 ----
            _clusters = []
            for _p in _pts:
                _hc = None
                for _c in _clusters:
                    if any(abs(_p['cx'] - _q['cx']) + abs(_p['cy'] - _q['cy'])
                           <= self._pool_win for _q in _c):
                        _hc = _c
                        break
                if _hc is None:
                    _clusters.append([_p])
                else:
                    _hc.append(_p)
            # ---- ② 每簇代表点 = 离人物最近的那个碎片；直接进当帧表(②b两贞准入 11-25 已撤) ----
            _cur = []
            for _c in _clusters:
                if px is not None and py is not None:
                    _r0 = min(_c, key=lambda _q: abs(_q['cx'] - int(px)) + abs(_q['cy'] - int(py)))
                else:
                    _r0 = _c[0]
                _tids = set()
                for _q in _c:
                    _tids |= _q['tids']
                _cur.append({'rect': _r0['rect'], 'cx': _r0['cx'],
                             'cy': _r0['cy'], 'score': _r0['score'], 'miss': 0, 'lt': now_ms,
                             'tids': _tids, 'n': 1, 'ntpl': len(_tids), 'ncl': len(_c)})
            # ---- ②b [2026-11-25 用户口径「锁要锁及时, 有怪一贞就锁上, 不要等」→ 11-22 两贞准入撤销] ----
            #   原闸: 当帧簇须在上贞"查户口"里有同款才进表 = 新怪最快【第二贞】才可见/可锁,
            #   正是"有怪不锁、它去巡游"的最大一截延迟(一贞≈370ms)。现当帧聚类直接出表:
            #   锁候选/判死三源/视野显示吃同一份当帧检出(唯一生成口不变, 机制依旧一套)。
            #   放弃的防护(如实留痕): 单贞闪检假框现也会进表并可被锁 → 最坏空打一贞,
            #   由面板「失帧清怪」N贞放手兜住; 用户已表态"背景当怪可不用处理", 延迟优先。
            self._cur = _cur
            # ---- 输出当帧表（本帧真检出, 无跨帧资格闸）----
            return [(_e['rect'][0], _e['rect'][1], _e['rect'][2], _e['rect'][3], _e['score'])
                    for _e in _cur]

    # ---------------- 外部维护（去状态化后多为空操作）----------------
    def clear(self):
        """清空当帧表（停/启动/切方案/停摆时调用）。
        ★[2026-11-25 两贞准入撤销] 原"户口一并清/停摆断账"随闸退场——池内已无跨帧状态可断。
        B线程 _scan_mon=False 分支(上梯精准/关怪扫)仍接这里, 停摆=表即刻全空。"""
        with self._lock:
            self._cur = []

    def remove_by_tid(self, tid):
        """★去状态化后无持久条目可删 → 空操作（保留签名，dt_main 调用点零改动）。"""
        return

    def remove_near(self, cx, cy, dx, dy, now_ms=None):
        """★去状态化后无持久条目可删 → 空操作（保留签名，dt_main / roam_mod 调用点零改动）。"""
        return

    # ---------------- 只读（绘制/诊断用）----------------
    def entries(self):
        """当帧条目只读快照列表；tids 转排序 tuple，避免外部改动内部状态。"""
        with self._lock:
            _out = []
            for _e in self._cur:
                _d = dict(_e)
                _d['tids'] = tuple(sorted(_e.get('tids') or set()))
                _out.append(_d)
            return _out

    def __len__(self):
        with self._lock:
            return len(self._cur)

    def __bool__(self):
        with self._lock:
            return bool(self._cur)
