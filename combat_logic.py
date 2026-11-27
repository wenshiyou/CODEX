# -*- coding: utf-8 -*-
"""
打怪决策核心（纯逻辑，可脱离游戏用合成数据单元测试）。
只负责"选哪只 / 往哪走 / 什么状态"，不碰底层检测/移动/存活。
底层积木（检测/移动/跨层/平台判定）由调用方注入，本模块保持纯净、可测。

设计要点：
- 技能射程 skill_range = 走近/站定/施放的唯一主判据（法师按 COMBAT_NEAR_RANGE=350）。
- 一次只测一边（probe_side，1=右 -1=左）：某边有怪就去打，不是原地不停测。
- 同一层内：技能射程内(tier0)优先，其次500同平台(tier1)，每档内距离最近优先。
- 本层无怪才去跨层 / 待机。
  锁定目标本帧脱检(列表里没有)绝不对旧坐标空打，立刻从列表重选真实存在的最近怪(用户2026-09-07)。
"""

_LAST_SELECT_DIAG = {}   # 临时诊断(定位后删除)

# 锁定最短维持时长(ms)：锁定一只怪后至少稳定打这么久，不被其他怪抢目标(用户2026-09-07：锁定最少1秒一次)
# 【2026-09-10停用·保留常量】用户定稿"锁了就钉死、只被技能范围内近怪替换",不再有"满1秒才允许换簇"的动态换簇,此常量当前无引用。

# === 群怪换簇阈值(用户2026-09-09旧方案,2026-09-10停用·保留常量) ===
# 旧:锁簇满1秒后另一簇"更多≥3只且更近"就动态换过去。新定稿(用户2026-09-10):首次选定第一群后钉死,不管另一侧变得更多/更近
# 都不换,先打完第一群(该簇清空/drop)再重选;走向范围外怪途中仅被"技能范围内能直打近怪"替换。故下列阈值当前无引用。
GROUP_SWITCH_NEAR = 200     # (停用)当前簇与另一簇"到人物最近距离差"≤200 才允许换簇
GROUP_SWITCH_FAR = 300      # (停用)距离差≥300 绝不换
GROUP_SWITCH_MIN_MORE = 3   # (停用)另一簇比当前簇多≥3只才算"更多"

# 跨层X滞回带宽(px): ★[2026-11-26] 本尺原配「要不要上梯必须先进X范围内再判」(09-11)那道门槛,
# 该门槛今日已随 CROSS_X_MAX 一并退场(见 build_buckets 内定稿注释) → 本常量现【零引用】。
# 挂账#48 待清: 未经用户点头不删、也不擅自接进判档, 只留此说明。
CROSS_X_HYST = 30

# 【用户2026-09-17定稿·跨层(要梯子/下跳)唯一条件;2026-09-18修正】cross高度线不写死,一律按面板自定义的
# "这套打法实际够得着的高度"判定,与主线执行层(high_slope跳高段/_below2下台段)同一口径:
# 上方=跳高打上限slope_jump_y_max(没开跳高/跳高打空降级=主攻上带attack_y_up),下方=attack_y_down;群攻再按aoe_y放宽。
# 超过该可达带=原地/跳高都够不到=cross走梯子/下跳。
# ★[2026-11-26 用户定稿·跨层不再有X差门槛] 旧 CROSS_X_MAX=300(09-17「走到端点才跨层」时代的水平走近闸)
#   已随该机制一并退场: X 向把关唯一归 platform_lock_x_fn(09-26 动态可锁窗, 台端外留100px),
#   跨层时机唯一归巡游「4~6s计时到→停稳→放大→选台」(combat_core 的 wait_expand 段), 判档不再看 X 多大。
# ★[2026-11-13 用户目标「不抖动」] 射程边界滞回(小地图px): 已在射程内站定打(tier='in')时,
#   怪要走出射程线 CAST_HYST_PX 以上才判"走远"改 pursue。取 4: 小于怪框半宽(±8~15)、
#   大于光点整数化抖动(1~2px), 既能压住边界逐帧翻转, 又不会把真走掉的怪留在原地空打。
CAST_HYST_PX = 4
# ★★[2026-11-20用户「写死的40~50不需要了,就按面板上面的怪物关联窗来」]
#   "这一帧这个框是不是我锁的那只"(锁维持/框对齐/要不要换目标——全仓 12 处都从这里取数)唯一一把尺
#   = 面板「怪物关联窗」(dt_main._mon_pool_win, 20-300, 默认100, ui_pages/feature.py 弹窗可改并落盘)。
#   同时作废两把旧数: ①写死的 LOCK_TOL_X/Y=40/50 ②config 键 lock_tol_x/lock_tol_y ——后者全仓只有
#   dt_main 读盘一处、面板上从来没有对应控件(ui_pages 全文无 lock_tol 字样), 等于从没生效过的空头承诺。
#   副作用如实记在这里: 默认100比原来的Y容差50宽, 上下贴得极近的两只可能被当成同一只; 真机若因此打不平,
#   把面板关联窗调回 50 一档就行——尺只有这一把, 改它一处全生效。
# ★[2026-11-20用户「把半秒去掉」] 脱检毫秒尺(LOCK_GRACE_MS 500 / GRACE_IN_RANGE_MS 300 / grace_floor)
#   整条退役: 射程外当帧没认出锁着的那只, 照"最后一次识别到的位置"顶多久不再由任何时间说了算,
#   只听面板「失帧清怪」的次数(实装 combat_core #147/#651, 次数满→锁消失→全局重选)。
_LOCK_WIN = 100


def set_lock_win(v):
    """面板「怪物关联窗」→ 唯一容差。非法值保持原值, 不让一次坏输入把尺调没。"""
    global _LOCK_WIN
    try:
        if v is not None:
            _LOCK_WIN = max(5, int(v))
    except Exception:
        pass


def lock_tol():
    """唯一容差出口: (X容差, Y容差)——两个分量都取面板怪物关联窗那一个数。"""
    return (_LOCK_WIN, _LOCK_WIN)


def in_lock_window(pt_a, pt_b, win=None):
    """★★[2026-11-27 用户定稿·"是不是同一只"唯一算点(两点版)] 两点是否落在同一个关联窗【方框】内:
    横差<=窗 且 竖差<=窗(窗=面板「怪物关联窗」, 只有一个值故框是正方形, 宽=高)。
    用户原话: 「一个框本来就是有宽有高, 为一个完整的框」→ 按框判, 不按"横竖相加"判。
    (旧 dt_main._locked_entry_miss 用 |dx|+|dy|<=win = 把方框四角切掉成菱形: 正左右能容到窗值,
     斜45°只容到 0.707×窗值 → 斜向走位系统性多计失帧 → 提前放锁换怪; 本出口是收口后的唯一定义。)
    win 显式给值时用它(判死侧 target_state 走自己的喂值口), 不给则取唯一出口 lock_tol()。"""
    if win is None:
        _wx, _wy = lock_tol()
    else:
        _wx = _wy = max(0, int(win))
    try:
        return (abs(int(pt_a[0]) - int(pt_b[0])) <= _wx
                and abs(int(pt_a[1]) - int(pt_b[1])) <= _wy)
    except Exception:
        return False


def boxes_in_lock_window(lock_pos, boxes):
    """★★[2026-11-27 用户定稿·唯一算点(框表版)] 当贞怪框里, 落进锁点关联窗【方框】的有哪些。
    返回 (命中数, 最近框或None, 最近框中心(cx,cy), 中心距) —— 中心距只用于"窗内多只时取最近",
    不是"算不算同一只"的第二把尺(判同一只只看 in_lock_window 那一个方框)。
    口径(用户 11-27 定稿逐条):
      · 窗内的怪都算同一只 → 给同一个框续坐标(不置 new_target、不重开失帧账);
      · 窗内出现两只以上 → 这里不定锁谁, 只交最近那只给锁, 换不换由锁的既有规则说
        (同方向且更近才跟上换锁; 跨侧或同侧更远都不跟 —— 用户 11-27 定稿);
      · 窗内一只都没有 → 命中数 0, 由调用方按贞 +1 失帧, 攒到面板「失帧清怪」才放锁(尺按贞不按毫秒)。"""
    if lock_pos is None:
        return 0, None, None, None
    _wx, _wy = lock_tol()
    try:
        _lx, _ly = int(lock_pos[0]), int(lock_pos[1])
    except Exception:
        return 0, None, None, None
    _hit = 0
    _best = None
    _bd = None
    for _b in (boxes or []):
        try:
            _cx = (int(_b[0]) + int(_b[2])) // 2
            _cy = int(_b[3])
        except Exception:
            continue
        if abs(_cx - _lx) > _wx or abs(_cy - _ly) > _wy:
            continue                      # 不在同一个框里 = 不是同一只
        _hit += 1
        _d = abs(_cx - _lx) + abs(_cy - _ly)
        if _bd is None or _d < _bd:
            _bd, _best = _d, _b
    if _best is None:
        return _hit, None, None, None
    return _hit, _best, ((int(_best[0]) + int(_best[2])) // 2, int(_best[3])), _bd


# ★[2026-11-20用户「把半秒去掉」] 这里原来是脱检宽限的两套毫秒数(GRACE_IN_RANGE_MS=300 贴身 /
#   GRACE_MIN_MS=500 范围外, 外加 grace_floor() 按 YOLO 慢档抬门限)与面板写入函数 set_grace()
#   ——全仓没有任何调用方给 set_grace 喂值, 只有 dt_main 一句注释说"面板可改"。整条随毫秒尺一并删除,
#   不再保留半死的出口: 顶多久只认面板「失帧清怪」次数。


SLOPE_DROP_GRACE_MS = 1000  # 跳高打专用drop宽限:起跳→腾空→攻击完整循环约1秒,窗内不按平地"一帧无血伤就drop"

# 平台模式(单台single+多台multi同一分支,用户2026-09-26最终定稿)锁怪范围=打怪范围:
# X=台子绿线左右端点各延伸面板技能范围skill_range(端点随台不同、延伸值固定;主文件platform_lock_x_fn动态判台,用户2026-10-12起紫点X换算兜底已删);
# Y=人物基点向上PLATFORM_Y_UP(50)、向下PLATFORM_Y_DOWN(20),值固定;XY同时满足才锁。自由random不用平台带、不受限。
PLATFORM_Y_UP = 50      # 平台锁怪Y带·人物基点向上50(怪脚Y在[py-50,py];用户2026-10-14:上50下20)
PLATFORM_Y_DOWN = 20    # 平台锁怪Y带·人物基点向下20(怪脚Y在[py,py+20])


def set_platform_y(up=None, dn=None):
    """★[2026-11-11 用户「面板上有值的就以面板为主」] 平台锁怪Y带改由面板
    attack_y_up/attack_y_down 决定(原来模块常量写死, 与自由模式两套标准)。"""
    global PLATFORM_Y_UP, PLATFORM_Y_DOWN
    try:
        if up is not None:
            PLATFORM_Y_UP = max(5, abs(int(up)))
        if dn is not None:
            PLATFORM_Y_DOWN = max(5, abs(int(dn)))
    except Exception:
        pass


def _mk(state, target, direction, dist, cross_candidates=None, group=None, tier=None):
    return {"state": state, "target": target, "direction": direction, "dist": dist,
            "cross_candidates": cross_candidates or [], "group": group, "tier": tier}


def _dir_to(cx, px):
    """目标相对人物的水平方向：右/左/None(正对)"""
    if cx > px + 3:
        return "right"
    if cx < px - 3:
        return "left"
    return None


def _in_band(cy, py, y_up, y_down):
    """怪脚Y是否落在相对人物的[上容差,下容差]带内(向上为负)；y_up=None=不限制"""
    if y_up is None:
        return True
    return -y_up <= (cy - py) <= y_down


def best_group_window(px, py, rows, radius, dual):
    """群怪优先·在池内怪 rows=[(x_gap,cx,cy)] 中找"X跨度≤2*radius 能罩最多怪"的最佳窗。

    群攻框以人物为中心、左右各 radius(双向近身技能两侧同时出伤害)，故一簇的X跨度≤2R才存在站位一次罩住。
    选窗优先级：罩怪数多 → 窗内离人物最近距离小(省路) → Y更贴合 → X更靠左(确定性)。
      dual=True(双向技能): 走位点=窗X中点(人物站怪群正中间,两侧都罩进左右各R)，ty=窗内Y最贴的怪；
      dual=False(单向技能): 走位点=窗内离人物最近的那只怪(贴一侧打)。
    返回 (target=(tx,ty), size, near_d, side) ；rows空返回None。O(N²)，N=同池怪(通常<30)=微秒级。
    """
    if not rows or not radius or radius <= 0:
        return None
    pts = sorted(rows, key=lambda r: r[1])           # 按cx升序
    n = len(pts)
    best = None
    for i in range(n):
        j = i
        while j < n and pts[j][1] - pts[i][1] <= 2 * radius:
            j += 1
        win = pts[i:j]
        size = len(win)
        near = min(abs(w[1] - px) for w in win)      # 窗内离人物最近的X距离
        yfit = min(abs(w[2] - py) for w in win)      # 窗内最贴的Y差
        left_x = min(w[1] for w in win)
        key = (-size, near, yfit, left_x)
        if best is None or key < best[0]:
            best = (key, win, size, near)
    _, win, size, near = best
    if dual:
        # 双向：不强制几何正中心,直接选窗内【最靠近群X中心的真实怪】当锁定点(用户2026-09-09:选个在群中心的怪即可)。
        # 窗X跨度≤2R,中心怪到窗两端各≈半宽≤R,人物走到它处即站怪群中间、左右各R罩住整簇;且锁定点是真怪,血条/伤害/空怪判定照常。
        _mid = (min(w[1] for w in win) + max(w[1] for w in win)) // 2
        r = min(win, key=lambda w: (abs(w[1] - _mid), abs(w[2] - py), w[0]))
        target = (r[1], r[2])
    else:
        r = min(win, key=lambda w: (w[0], abs(w[2] - py)))            # 窗内离人物最近的怪
        target = (r[1], r[2])
    mean_x = sum(w[1] for w in win) // len(win)
    side = 'right' if mean_x > px + 3 else ('left' if mean_x < px - 3 else None)
    return target, size, near, side


def build_buckets(px, py, monsters, selected_platforms, skill_range,
                  attack_y_up, attack_y_down,
                  group_priority=False, aoe_y_up=None, aoe_y_down=None,
                  allow_cross=True, metric=None,
                  slope_y_up=None, combat_mode='random',
                  allow_cross_up=True, allow_cross_down=True,
                  platform_lock_x_fn=None, same_greenline_fn=None,
                  other_platform_ok_fn=None,
                  slope_keep_cx=None, slope_keep_cy=None):
    """按"这套打法实际够得着的高度"把怪分三档(用户2026-09-23定稿,与主线high_slope同一口径):
      · 同层档 cand(元素(x_gap,cx,cy)):站直/走近/原地主攻够得到——
          上方 |dy|<=attack_y_up(主攻上沿,开跳高也只给主攻带100,不含跳高段);
          下方 dy<=attack_y_down。(★2026-11-26: 原「以及 X差>=CROSS_X_MAX 的远处怪先水平走近」一条已随
          该门槛退场——X 远近不再影响判档, 只影响走多远; X 向把关唯一归 platform_lock_x_fn。)
      · 跳高档 slope_rows(是cand坐标的子集标记):开跳高(slope_y_up非None)且 attack_y_up<|dy|<=slope_y_up、
          的上层怪——必须high_slope跳-打-跳,站着主攻够不到但跳高够得到(2026-11-26起不再受X差门槛限制)。
      · 跨层 cross:跳高都够不着(|dy|>slope_y_up,或没开跳高却超主攻带)、下方超下带——走梯子/下跳
          (2026-11-26: 删去原「X差<CROSS_X_MAX」条件, 上层怪只要Y超可达带即入 cross, 不受X多远限制)。
    同层档非空时上层怪一律不参选(用户:同层清空才去跳高/跨层),从根上杜绝同层/上层混池逐帧抢锁。
    返回 (cand, cross, cast_range, slope_rows, eff_up, eff_down)。
    (★2026-11-26 订正: 原文案漏写 eff_up/eff_down 两项, 与实装 return 不同步。)"""
    cast_range = max(1, int(skill_range))   # ★[2026-10-30 用户定稿] 去掉4/5打折:直接用全射程,怪一进射程就打,不再多走近
    cand = []
    cross = []
    slope_rows = []
    _pool_y_up = attack_y_up
    _pool_y_down = attack_y_down
    if group_priority and aoe_y_up is not None:
        _pool_y_up = max(_pool_y_up, aoe_y_up)
        if aoe_y_down is not None:
            _pool_y_down = max(_pool_y_down, aoe_y_down)
    # === 两套打怪规则(用户2026-09-24):同一套分桶代码按 combat_mode 收窄同层Y带/跨层方向,random逐行等价现状 ===
    #  random 自由全图:同层带=面板(群攻放宽)、双向可跨层、跳高照开;
    #  single(单台)/multi(多台)=平台模式同一分支(用户2026-09-26最终定稿):锁怪范围=打怪范围,
    #    Y=人物基点上60/下20(固定)、X=动态左右锁怪距离(随光点在台上位置,台端外只留100窗口px容差,platform_lock_x_fn回调),跳高全关;
    #    唯一区别是跨台cross——single全关(上下层怪都不锁),multi仅放行"还有更高/更低选中台"的方向(allow_cross_up/down)。
    if combat_mode in ('single', 'multi'):
        eff_up, eff_down = PLATFORM_Y_UP, PLATFORM_Y_DOWN
        eff_slope = None
        # ★★[2026-11-13 用户「只要选择的台子内的怪都可以锁; 本台子没有怪时可以锁非本台子的怪,
        #   锁到非本台的怪就把坐标给坐标巡路带人跨过去」] 平台模式跨台通道不再按模式关死:
        #   本台优先由 pick_from_buckets 的分档保证(plane 非空时不看 cross), 这里只负责让别台怪
        #   有资格进 cross 桶(见下面 238-244)。原 single 写死 True→False 就是「锁不到别台怪」的限制。
        cross_up = cross_down = True
    else:
        eff_up, eff_down = _pool_y_up, _pool_y_down
        cross_up = cross_down = bool(allow_cross)
        eff_slope = slope_y_up
    for (x1, y1, x2, y2, _score) in monsters:
        _mt = metric.get((x1, y1, x2, y2)) if metric else None
        if _mt is not None:
            cx, cy, x_gap, dy = _mt
        else:
            cx = (x1 + x2) // 2
            cy = y2
            x_gap = abs(cx - px)
            dy = cy - py
        # ★[2026-11-19用户·修范围内有框不打] 攻击范围内(X≤射程 且 Y在主攻带)的怪【无条件进同层桶】:
        #   此刻就能打到,不该被"同线判不到(None)"丢进跨层桶→同层桶空→范围内接管不运行→近怪不锁不打。
        #   绿线/跨层判定只负责【范围外】的怪(追/跨),范围内的怪直接可锁可打。
        if (x_gap <= skill_range
                and (_pool_y_up is None or -dy <= _pool_y_up)
                and (_pool_y_down is None or dy <= _pool_y_down)):
            cand.append((x_gap, cx, cy))
            continue
        # 同一条绿线=同平台(用户2026-10-19定稿):怪和人同一条录制绿线(哪怕坡上Y差大、X在300外)也进同层档
        # cand——走过去打(pursue靠近到射程cast),不被平台锁怪X窗口丢弃、不按屏幕Y带判成跨层cross。
        # 只在三态明确True时改写;False/None维持下面原X窗口/Y带判定,逐行等价不变。
        # ★★[2026-11-11 用户定稿·平台模式判层只认绿线] 选了台子: 怪在不在本层 = 是否同一条录制绿线,
        #   完全不看 Y 差(上层怪框底只高 40~50px, 拿 60 的 Y 带判会把上层当同层 → 锁上层)。
        #   绿线 True=本台→同层档; False/None=不在本台→同层档不收, 多台才可能作为跨层候选。
        if combat_mode in ('single', 'multi') and same_greenline_fn is not None:
            # ★★[2026-11-13 用户定稿·锁怪规则] 「只要选择的台子内的怪都可以锁; 优先锁本台的;
            #   本台没有怪时可以锁非本台的怪; 锁到非本台的怪就把怪的坐标给坐标巡路跨过去」。
            #   所以三分类(用户 2026-11-26 二次定稿): 【本台的】→True 进同层档 cand(照旧, 优先);
            #   【别的台子的】→False 进跨台候选 cross(上/下由 dy 交给 pick 的 cross 档统一处理),
            #   由 pick 出 state=cross, 再由 dt_main 平台复核把坐标喂坐标巡路带人过去;
            #   【绿线判不出】→None 不当"空中怪"看(本图无悬空怪, 判不出=那条线没录到/吸附超5px的上层怪),
            #   落下面 :290 起的 Y 带分档【兜底判台】接手, 见 :254 段说明。
            #   仍受锁怪X窗口 platform_lock_x_fn 约束, 不锁屏外/太远的怪; 本台优先由分档保证。
            _gl = same_greenline_fn(cx, cy)
            if _gl is True:
                # ★[2026-11-21 用户「打怪时只打选择了台子上的怪」] 同线True档也过现成勾选闸
                #   other_platform_ok_fn(与下面False档同源, 不起第二套口径): 人站在未勾选台上时
                #   "同台怪"也不进同层档。闸不过直接continue丢弃——防下面自由档把这只怪重新接回(绕闸)。
                if other_platform_ok_fn is None or other_platform_ok_fn(cx, cy):
                    cand.append((x_gap, cx, cy))
                continue
            if _gl is False:
                # 判明不同台 = 别的台子 → 只进跨台候选 cross(仍受动态锁怪X窗 + 勾选台双闸约束),
                #   由 pick 出 state=cross, 再交坐标巡路带人过去(用户 11-13/11-26 定稿)。
                if ((platform_lock_x_fn is None or platform_lock_x_fn(cx, cy, px))
                        and (other_platform_ok_fn is None or other_platform_ok_fn(cx, cy))):
                    cross.append((x_gap, cx, cy))
                continue
            # ★★★[2026-11-26 二次返工·用户三分类定稿] 怪只分三类: 本台的 / 别的台子的 / 空中的。
            #   _gl is None 的含义是【我的绿线算不出来】(那条线没录到、X 出跨度、或吸附超 5px),
            #   【不等于空中怪】——本图实测根本没有悬空怪, 判不出的一定是站在某个台子上的怪(多为上层)。
            #   我早先两版都错: 先归成 cross(把判不出直接当别台), 后改成 continue 丢弃(等于把上层怪禁在
            #   门外, 正是"有怪不锁上层"的成因)——本笔退掉丢弃, None 落回下面 :285 起的【现成 Y 带分档】
            #   兜底判台: 主攻带内→同层cand; 超上带且可上跨→cross(锁上后由 dt_main 把坐标交坐标巡路跨台);
            #   超下带且可下跨→cross; 三档都进不去(不可上跨又不可下跨)→才归"空中", 本图无此怪。
            #   ⇒ 不新增任何判定, 只是让判不出的怪继续走它原本 10-19 契约就该走的兜底腿; 兜底腿本身不删。
            #   回滚梯: 退本刀 git checkout 71bd2037 -- combat_logic.py ; 退绿线三刀 6121405a 。
        # 自由模式(random): 无台子概念, 绿线 True 仍算同层档(同一条路=可走过去打)。
        #   ★加了 combat_mode 限定: 平台模式在 :239 已算过 _gl 且 True 支已 continue, 这里再调一次回调
        #   = 同一结论算两遍(违"一个结论只在一个地方算"), 且让判不出的怪每帧多跑一遍投影+折线距离。
        #   平台模式的 True/False 在上面闭合, 只有 None 落到下面 Y 带分档兜底, 与本腿无关。
        if combat_mode not in ('single', 'multi') and same_greenline_fn is not None and same_greenline_fn(cx, cy) is True:
            cand.append((x_gap, cx, cy))
            continue
        # 锁怪X范围(用户2026-09-26最终定稿·动态):平台模式(single/multi)回调platform_lock_x_fn(cx,cy,px),
        # 按人物光点在当前台绿线上的位置动态给左右可锁窗口距离(台端外只留100px技能容差),
        # 怪窗口X差超过所在侧可锁距离=别台/屏外怪,直接不锁(从源头不锁别台、不追不瞬移出台)。
        # 自由random不传回调(None),整段跳过=全图最近口径不变。上下层交由Y带+cross门处理。
        if combat_mode in ('single', 'multi') and platform_lock_x_fn is not None:
            if not platform_lock_x_fn(cx, cy, px):
                continue
        # ★[2026-11-26 用户定稿·拆除跨层X门槛] 原此处 `if x_gap >= CROSS_X_MAX: cand.append; continue`
        #   整段退场: 它是 09-17/09-18「巡游走到端点(20~25px)才判跨层」时代的产物, 而跨层时机已于
        #   2026-11-26 改为「行走4~6s计时到→停稳→放大→选台」(见 combat_core 巡路『清台一轮』段),
        #   本闸没跟着退, 且那句 continue 会跳过【下面整段 Y 带分档】(dy<0 的主攻/跳高/上层cross,
        #   与 dy>=0 的下带/下跳cross) → 上层怪(实测 Y差250、X差355~506)一律被塞进同层走近档,
        #   物理上进不了 slope/cross = 用户报的「上面有怪、识别到了、不锁、不算路径」直接成因
        #   (真机 20:31 段 [选锁诊断] cross=0 恒零即此)。
        #   现行 X 把关唯一归上面 platform_lock_x_fn(09-26 用户定稿·动态可锁窗, 台端外留100px),
        #   不再叠第二把固定 300 尺; Y 向可达仍由主攻带/跳高带/cross 带决定, X 再远也照常判档。
        # ★★[2026-11-27 用户定稿·两套判台不能并存] 下面这段 Y 带分档自此【只服务自由打怪 random】。
        #   用户原话: 「这二个判断模式是没有办法一起用的」/「台子模式你是让他在兜底, 但是他实际是在
        #   乱触发, 经常人物乱动」/「你把这个Y差的绑定到自由打怪上好吧, 不要让他在台子上生效」。
        #   真机实证(本轮 debug.log, 非推演, 三角度复核过):
        #     ① slope 分档非零拍=0(有值的 23 拍全为 0)——本腿在台子模式从未产出过有用的跳高档;
        #     ② 绿线门"判不出"整轮仅 4 条, 门因全是【怪台算不出】, 且样例 锚差-11/-52/-127 明显是没
        #        吸附到绿线的背景误检; ③ cross 档的语义=「锁上后把坐标交坐标巡路跨台」(本文件 :250
        #        注释原文), 所以凭空塞进 cross 等于凭空造出跨台目标 → 真机就是那串
        #        [跨层] 跨台出发 目标台id1 走法=先跳高 → [上梯] 光点与梯底不重合(差8px) 的乱跑。
        #   ⇒ 台子模式判台唯一尺=录制绿线: True=本台的→同层档(优先锁), False=别的台子的→跨台档
        #     (锁上后交坐标巡路带过去, 怪在哪目标点定在哪), 两支已在上方闭合; None=给不出归属=
        #     不介入(《章程》归位铁律: 介入之前必须先有目标, 目标须落在同一几何口径上), 不用第二把
        #     尺硬造。"看到怪就锁"由绿线 True/False 两支承担, 不靠本腿兜底。
        #   random 一支下方原口径逐行未动(没有绿线可吃, 本来就只能按屏幕 Y 带分主攻/跳高/跨层)。
        if combat_mode != 'random':
            continue
        if dy < 0:
            _ay = -dy
            _within = eff_up is not None and _ay <= eff_up
            if _within:
                cand.append((x_gap, cx, cy))                          # 同层:主攻带内站直/走近能打
            elif eff_slope is not None and _ay <= eff_slope and (
                    slope_keep_cy is not None and abs(cy - slope_keep_cy) <= 15):
                # 跳高档=主攻够不到、跳高够得到;同高度的怪(锁怪Y±15px内)整层豁免沿用跳高判定。
                cand.append((x_gap, cx, cy))                          # 同层档占位(供维持匹配)
                slope_rows.append((x_gap, cx, cy))                    # 跳高:主攻够不到、跳高够得到
            else:
                if cross_up:
                    cross.append((x_gap, cx, cy))                     # 跨层上层→梯子
        else:
            _within = (eff_down is None or dy <= eff_down)
            if _within:
                cand.append((x_gap, cx, cy))
            else:
                if cross_down:
                    cross.append((x_gap, cx, cy))                     # 下方超下带→下跳/下梯
    return cand, cross, cast_range, slope_rows, eff_up, eff_down


def pick_from_buckets(px, py, cand, cross, cast_range,
                       group_priority=False, group_radius=0, aoe_dual=False,
                       slope_rows=None, skill_range=None, side_anchor_x=None,
                       nearest_first=False):
    """无锁定/需要让位时选一只当前最优怪。严格分档优先级(用户2026-09-23):
       同层直打档plane(技能范围内>走近) → 跳高档slope(同层清空才选) → 跨层cross → idle。
    slope_rows: build_buckets 返回的跳高怪(坐标是cand子集);为空=没开跳高/无跳高怪,退化为纯同层逻辑。
    nearest_first(2026-10-30,默认False=旧行为):
       排序键由 (|Y差|, X距离) 换成 (X距离, |Y差|) —— 用户规则「找怪时选最近的方向」。
       为什么直打必须要:YOLO 给整只怪框,Y稳,先比Y差=先选同层合理;直打给的是碎片框,
       y2 是"部位底边",同一层两只怪 Y 能差 40~100 → 先比Y会把近的排除掉、选到更远的。"""
    _skeys = set((r[1], r[2]) for r in (slope_rows or []))
    plane = [r for r in cand if (r[1], r[2]) not in _skeys] if _skeys else list(cand)
    def _side(rows):
        # 方向锚点同侧过滤:同侧有怪只在同侧延续(射程外限同方向,不许窜对面);同侧当帧一只都没有 →
        # 直接放给全量重选。
        # ★[2026-11-20用户「把半秒去掉」] 原来这里还带一条"换向宽限未满(allow_switch=False)就返回[]
        #   → 本轮不横穿、站住idle等恢复",那等于又叠了一把按毫秒的尺。射程外"照最后一次识别到的位置
        #   顶着走"已在 select_combat_target 上层兜住,能走到本函数说明锁已放手/旧目标不可用,
        #   应当场全量重选而不是站住等时间 → 该分支连同 allow_switch 形参一并删除。
        if side_anchor_x is None:
            return rows
        _want_right = side_anchor_x > px
        _ss = [r for r in rows if (r[1] > px) == _want_right]
        return _ss or rows
    if plane:
        in_attack_rows = [r for r in plane if r[0] <= cast_range]
        if group_priority and group_radius and group_radius > 0:
            gw = best_group_window(px, py, plane, group_radius, aoe_dual)
            if gw is not None:
                (tx, ty), gsize, gnear, gside = gw
                in_win = [r for r in in_attack_rows
                          if abs(r[1] - tx) <= group_radius and abs(r[2] - ty) <= group_radius]
                if in_win:
                    return _mk('cast', (tx, ty), gside, min(r[0] for r in in_win),
                               group=(tx, ty, gsize), tier='in')
                near_plane = [r for r in plane if r[0] <= cast_range]
                if not near_plane:
                    return _mk('pursue', (tx, ty), gside, gnear,
                               group=(tx, ty, gsize), tier='out')
        # ★★[2026-11-20 用户「射程内的怪不分方向, 是你自己不执行到位」] 同侧锚【不再作用于射程内档】。
        #   原这里有一行 `in_attack_rows = _side(in_attack_rows)`, 是同一口径漏改的第三处:
        #   select_combat_target 早就改完了 —— :408-411 范围内接管"纯最近直接锁了打"、
        #   :441-447 注释明写"范围内出现怪接管:不分方向/前后都可以"。
        #   这里却还留着 11-20 早先"先锁同方向不左右横跳"的过滤 → 锚侧只要有怪, 对侧/身后
        #   刚刷出来、此刻就在射程内能当场打到的怪【整批进不了候选】= 有怪不锁、身边新怪切不回来。
        #   「不许窜到对面」归射程外管: 下面走近档 _side(plane) 与跨层 _side(cross) 照旧过,
        #   走近段换更近的怪仍要求同一侧(select_combat_target :482), 两处都不动。
        if in_attack_rows:
            in_attack_rows.sort(key=(lambda r: (abs(r[2] - py), r[0])) if not nearest_first
                                else (lambda r: (r[0], abs(r[2] - py))))
            d, cx, cy = in_attack_rows[0]
            return _mk('cast', (cx, cy), _dir_to(cx, px), d, tier='in')
        plane.sort(key=(lambda r: (abs(r[2] - py), r[0])) if not nearest_first
                   else (lambda r: (r[0], abs(r[2] - py))))
        _po = _side(plane)
        if _po:
            d, cx, cy = _po[0]
            return _mk('pursue', (cx, cy), _dir_to(cx, px), d, tier='out')
        # ★[2026-11-20「把半秒去掉」] _side 已不再返回空表(同侧一只都没有时放全量),plane 非空必出怪;
        #   真一只怪都没有才会落到下面的跳高档。
    # 同层档清空 → 选跳高档(开跳高且有跳高怪):X<=技能射程原地high_slope跳打,否则先水平走近
    if slope_rows:
        _sl = sorted(slope_rows, key=lambda r: (abs(r[2] - py), r[0]))
        d, cx, cy = _sl[0]
        if skill_range is not None and d <= skill_range:
            return _mk('slope', (cx, cy), _dir_to(cx, px), d, tier='slope')
        return _mk('pursue', (cx, cy), _dir_to(cx, px), d, tier='slope')
    if cross:
        cross.sort(key=lambda r: (abs(r[2] - py), r[0]))
        _co = _side(cross)
        if _co:
            d, cx, cy = _co[0]
            return _mk('cross', (cx, cy), _dir_to(cx, px), d, cross, tier='cross')
        # 同上:cross 非空必出一只(同侧优先,同侧没有放全量);整表为空才落到末尾 idle。
    return _mk('idle', None, None, None)


def select_combat_target(px, py, monsters, selected_platforms, skill_range, far_range,
                         target_cx, target_cy, target_alive,
                         attack_y_up=None, attack_y_down=None, allow_cross=True,
                         now=0, lock_time=0, lock_tier=None,
                         group_priority=False, group_radius=0,
                         aoe_y_up=None, aoe_y_down=None, aoe_dual=False,
                         metric=None, slope_y_up=None,
                         combat_mode='random',
                         allow_cross_up=True, allow_cross_down=True,
                         side_anchor_x=None, platform_lock_x_fn=None,
                         same_greenline_fn=None, other_platform_ok_fn=None,
                         nearest_first=False,
                         require_y_for_cast=False):
    """决策核心:build_buckets 三档分桶 → 维持当前锁定 → pick_from_buckets 选新。

    分档(用户2026-09-23定稿,治同层/跳高混池逐帧换锁):
      · plane 同层档(Y在主攻带,站直/走近能打)非空:一切决策只在plane档,跳高/跨层怪不参选;
      · plane 清空才进 slope 跳高档;slope 锁定后【钉死】——本帧仍在怪表就一心跳打,不被同层新刷怪打断,
        判死(无血无伤drop)/脱检才放手(让high_slope跳-打-跳完整做完,不再刚起跳就被换锁重置);
      · slope 也空才 cross 走梯子。
    每帧怪表/坐标/距离全用当帧最新,无冻结坐标、无黑名单、无预选next。
    ★[2026-11-20用户「把半秒去掉」] 原入参 lock_grace_ms / grace_limit_ms 与内部 _gl 已整条删除:
      射程外当帧没认出锁着的那只 → 先在同方向找别的真框(找到就换过去),同方向也没有才照
      "最后一次识别到的位置"顶着走(只走不打);顶多久不再由任何毫秒决定,只听面板「失帧清怪」
      的次数(实装 combat_core #147/#651, 次数满→锁消失→全局重选)。
    """
    cand, cross, cast_range, slope_rows, eff_up, eff_down = build_buckets(
        px, py, monsters, selected_platforms, skill_range,
        attack_y_up, attack_y_down, group_priority, aoe_y_up, aoe_y_down,
        allow_cross, metric, slope_y_up,
        combat_mode, allow_cross_up, allow_cross_down, platform_lock_x_fn,
        same_greenline_fn=same_greenline_fn,
        other_platform_ok_fn=other_platform_ok_fn,
        slope_keep_cx=target_cx, slope_keep_cy=target_cy)

    _skeys = set((r[1], r[2]) for r in slope_rows)
    plane = [r for r in cand if (r[1], r[2]) not in _skeys]
    plane_in_range = [r for r in plane if r[0] <= cast_range]
    # ★[2026-11-19用户·修锁换不过来] 范围内接管【最优先】,不依赖旧锁在不在同层桶:
    #   旧锁在范围外(追远怪/旧锁落跨层桶) 且 当帧范围内有怪 且 未出手(由core _sw把关) → 直接锁最近开打。
    #   原来只在locked_in分支里接管,旧锁被判到跨层桶时接管不运行→近怪有框不锁不打。
    # ★[2026-11-20用户·怪跑进小窗锁来不及反应] 接管不再要求"旧锁X在范围外":同侧怪走近时旧锁X仍在范围内
    #   旧条件不成立→等miss满才换=慢。改判"旧锁不是范围内这只"(容差外)即立即接管最近范围内怪。
    _ltx0, _lty0 = lock_tol()
    _old_is_inr = any(abs(r[1] - target_cx) <= _ltx0 and abs(r[2] - target_cy) <= _lty0
                      for r in plane_in_range) if target_cx is not None else False
    if target_cx is not None and plane_in_range and not _old_is_inr:
        _inr = sorted(plane_in_range, key=lambda r: (r[0], abs(r[2] - py)))
        _d0, _x0, _y0 = _inr[0]
        return _mk('cast', (_x0, _y0), _dir_to(_x0, px), _d0, tier='in')
    global _LAST_SELECT_DIAG
    _LAST_SELECT_DIAG = dict(tcx=target_cx, tcy=target_cy, alive=target_alive,
                             cand=len(cand), slope=len(slope_rows), cross=len(cross),
                             plane=len(plane), ltier=lock_tier, nf=nearest_first)
    _anchor_x = target_cx if target_cx is not None else side_anchor_x  # drop当帧target清空,用上一锁X做方向锚

    if target_cx is not None:
        locked_in = None        # 本帧仍在同层/跳高桶cand里
        locked_is_slope = False
        locked_cross = None     # 本帧落到跨层桶cross里
        _tx, _ty = lock_tol()      # ★[2026-11-13] 提到循环外: 别台怪只进 cross 时 cand 可能为空,
                                   #   原写法 _tx 只在 cand 循环里赋值 → cross 匹配段 UnboundLocalError(实测)
        for row in cand:
            if abs(row[1] - target_cx) <= _tx and abs(row[2] - target_cy) <= _ty:
                locked_in = row
                locked_is_slope = (row[1], row[2]) in _skeys
                break
        if locked_in is None:
            for row in cross:
                if abs(row[1] - target_cx) <= _tx and abs(row[2] - target_cy) <= _ty:
                    locked_cross = row
                    break

        if locked_in is not None:
            ld, lx, ly = locked_in
            # ★★[2026-11-11 用户定稿·射程内接管] 锁定那只在射程外(向远怪移动途中):
            #   · 只有当帧【射程内出现怪】才换锁 —— 且当帧就锁它开打(不等下一帧);
            #   · 同侧优先(当前锁那侧/方向锚点那侧), 同侧内最近优先;
            #   · 射程内一只都没有 → 继续追原来那只, 不换锁。
            if not locked_is_slope and ld > cast_range:
                _inr = [r for r in plane if r[0] <= cast_range]
                if _inr:
                    # ★[2026-11-19用户] 范围内出现怪接管:不分方向/前后都可以,纯最近直接锁了打。
                    _inr.sort(key=lambda r: (r[0], abs(r[2] - py)))
                    _d0, _x0, _y0 = _inr[0]
                    return _mk('cast', (_x0, _y0), _dir_to(_x0, px), _d0, tier='in')
            if locked_is_slope:
                # 【slope钉死】跳高目标本帧仍在:X进技能射程就一心slope跳打,否则pursue走近;
                # 不看同层档有没有新怪(同层怪等这只跳打判死/脱检后再选),high_slope动作不被打断。
                if skill_range is not None and ld <= skill_range:
                    return _mk('slope', (lx, ly), _dir_to(lx, px), ld, tier='slope')
                return _mk('pursue', (lx, ly), _dir_to(lx, px), ld, tier='slope')
            # ★★[2026-11-04 直打·拆死锁①] require_y_for_cast(仅直打):站定打(cast)必须【X进射程 且 Y在主攻带】。
            #   原口径只看X:怪Y差93(超主攻上带65)也返回cast → 主线cast=站定不走、出手门又判Y超带不按键
            #   → 不打/不走/不跳,且attacked恒False永不drop = 死锁。Y超带一律不许cast:
            #   Y在跳高带→slope(跳-打-跳);否则pursue(走近/交跨层)。其它支线require_y_for_cast=False,一行不变。
            # ★★[2026-11-13 用户目标「不抖动」·边界滞回] 射程线是单阈值: 怪在射程线上下 1px 抖动时
            #   cast(站定打)↔pursue(走近) 逐帧翻转 —— L2 实测 19/19 帧全翻(见 _dev/_verify_dither2.py),
            #   真机表现=人一走一停、方向键反复按松。口径: 已在射程内站定(上帧 tier='in')时,
            #   离开射程要超过 CAST_HYST_PX 才算真走远; 从射程外进来仍按原阈值(不放宽进场)。
            _rng = cast_range + (CAST_HYST_PX if lock_tier == 'in' else 0)
            if ld <= _rng and (not require_y_for_cast or (-eff_up <= (ly - py) <= eff_down)):
                # 【plane·in】本帧确在技能范围内:钉死站定打,判死(drop)/脱检才换,不被任何远处怪带走
                return _mk('cast', (lx, ly), _dir_to(lx, px), ld, tier='in')
            if require_y_for_cast and ld <= _rng:
                _dyl = ly - py
                if _dyl < 0 and slope_y_up is not None and (-_dyl) <= slope_y_up:
                    return _mk('slope', (lx, ly), _dir_to(lx, px), ld, tier='slope')
                return _mk('pursue', (lx, ly), _dir_to(lx, px), ld, tier='out')
            # 【plane·out 走近段】同层档近身(技能范围内)没怪时:
            # ★[2026-11-20用户「同方向有更近的怪也换到更近的怪上」] 这里原写死"走近段锁死:不换方向、
            #   咬住原来那只"(11-11口径), 现改为三条同时满足才当场换:
            #     ① 与当前锁【同一侧】(射程外只认同方向, 不许窜到对面);
            #     ② 在关联窗【以外】(abs(X差)<=容差 且 abs(Y差)<=容差 = 同一只的换框, 不算另一只);
            #     ③ 当帧真框且离人比当前锁更近(r[0]=X距离)。
            #   不满足就继续追原来这只。挨得极近的两只被关联窗认成同一只 → 不会逐帧来回换
            #   (用户: 这么一点距离忽略不计, 这点抖动可以接受)。
            if not plane_in_range:
                _better = [r for r in plane
                           if r[0] > cast_range and r[0] < ld
                           and (r[1] > px) == (lx > px)
                           and not (abs(r[1] - lx) <= _tx and abs(r[2] - ly) <= _ty)]
                if _better:
                    _better.sort(key=lambda r: r[0])
                    _bd, _bx, _by = _better[0]
                    return _mk('pursue', (_bx, _by), _dir_to(_bx, px), _bd, tier='out')
                return _mk('pursue', (lx, ly), _dir_to(lx, px), ld, tier='out')
        elif locked_cross is not None:
            # 跨层途中:同层档或跳高档任一可达就落pick先打(不必爬梯);两者都空才维持cross走梯子
            if plane or slope_rows:
                pass
            else:
                _d, cx, cy = locked_cross
                return _mk('cross', (cx, cy), _dir_to(cx, px), _d, cross, tier='cross')
        else:
            # ★★[2026-11-26 用户定稿·判台只认绿线] 平台模式(单台/多台同一分支):旧锁本帧【已不在同一条
            #   录制绿线上】=目标在别的台(人物跨层/掉台/越线回退都算), 不管它是否还活着都不许续
            #   cast/pursue 对别台空打、更不许瞬移出台 —— 立即落 pick 按当帧怪表重选:
            #   同台plane空、跨台cross也空 -> idle/巡游; 多台cross有选中台怪才走跨台。自由模式不受此限。
            #   原判据拿 Y 带(-eff_up<dy<eff_down) 判"在不在本台", 属绿线定稿前的第二套口径, 两处都错:
            #   坡上同台怪 Y 差大被误判成别台(踢掉能打的锁), 平地别台怪 Y 差小反被续锁空打。
            #   现统一走 same_greenline_fn(与 build_buckets 同一回调、同一真身 _monster_same_greenline)。
            if combat_mode in ('single', 'multi') and same_greenline_fn is not None \
                    and same_greenline_fn(target_cx, target_cy) is not True:
                return pick_from_buckets(px, py, cand, cross, cast_range,
                                         group_priority, group_radius, aoe_dual,
                                         slope_rows=slope_rows, skill_range=skill_range,
                                         side_anchor_x=_anchor_x, nearest_first=nearest_first)
            # 锁定目标本帧从怪表脱检(YOLO漏帧/特效遮挡/硬裁)。
            # 仍活着(target_alive=血条或伤害数字在)就按上帧档位续锁续打,跳打/原地打都不打断;
            # 真死了(血条、伤害都没)才落pick重选最近(表空=idle),绝不沿旧坐标空打。
            if target_alive:
                # ★[直打修复·nearest_first门控] 不盲信旧lock_tier:怪可能从同层跑到高处(碎片点Y变了,
                #   上面locked_in的Y<=50容差找不到)。在cand里按X找它当前点,用实际Y重新定档——
                #   当前在slope带→转slope跳高打,在平地带→cast。其它模式(nearest_first=False)沿用旧逻辑。
                _cur_row = None
                if nearest_first:
                    for _r in cand:
                        if abs(_r[1] - target_cx) <= lock_tol()[0]:
                            if _cur_row is None or abs(_r[1] - target_cx) < abs(_cur_row[1] - target_cx):
                                _cur_row = _r
                if _cur_row is not None:
                    _cd0, _cx0, _cy0 = _cur_row
                    if (_cx0, _cy0) in _skeys:
                        return _mk('slope', (_cx0, _cy0), _dir_to(_cx0, px), _cd0, tier='slope')
                    # ★[2026-11-04 直打·拆死锁②] 直打:按X找到的这点若Y不在主攻带,同样不许cast
                    #   (它是碎片/别层点,Y超带=站定也打不到),Y在跳高带→slope,否则pursue。
                    if require_y_for_cast and not (-eff_up <= (_cy0 - py) <= eff_down):
                        _dy1 = _cy0 - py
                        if _dy1 < 0 and slope_y_up is not None and (-_dy1) <= slope_y_up:
                            return _mk('slope', (_cx0, _cy0), _dir_to(_cx0, px), _cd0, tier='slope')
                        return _mk('pursue', (_cx0, _cy0), _dir_to(_cx0, px), _cd0, tier='out')
                    return _mk('cast', (_cx0, _cy0), _dir_to(_cx0, px), _cd0, tier='in')
                if lock_tier == 'slope':
                    return _mk('slope', (target_cx, target_cy), _dir_to(target_cx, px),
                               abs(target_cx - px), tier='slope')
                # ★[2026-11-04 直打·拆死锁③] 真脱检(cand里按X也找不到):Y超主攻带的不许返回cast旧坐标。
                #   超带给cast=站定打一个够不着的旧坐标,又不出手→attacked恒False→lock_status永不drop
                #   →锁永不清 = 永久站桩。Y在跳高带→slope(跳-打-跳);否则pursue(交主线走位分支)。
                #   ★[2026-11-20用户「射程内可以锁缓存」] Y仍在主攻带内 → 照最后一次识别到的位置 cast:
                #   这条不依赖任何时间(毫秒尺已退役),什么时候放手只听面板「失帧清怪」次数与判死。
                if require_y_for_cast and not (-eff_up <= (target_cy - py) <= eff_down):
                    _dy2 = target_cy - py
                    if _dy2 < 0 and slope_y_up is not None and (-_dy2) <= slope_y_up:
                        return _mk('slope', (target_cx, target_cy), _dir_to(target_cx, px),
                                   abs(target_cx - px), tier='slope')
                    return _mk('pursue', (target_cx, target_cy), _dir_to(target_cx, px),
                               abs(target_cx - px), tier='out')
                return _mk('cast', (target_cx, target_cy), _dir_to(target_cx, px),
                           abs(target_cx - px), tier='in')
            # 判死/无反馈脱检(用户2026-09-24定稿,治"锁背景/旧cross钉死呆住"):
            #  旧坐标仍在同层可出手位(X进停步线、Y在本模式同层带)→照原位补打一次("先打了再说"),
            #  出手满窗仍无血无伤由lock_status判drop换怪,最多空打一下、不连打背景;
            #  上层cross/超远/超同层带→不补;旧"判死cross无条件续旧坐标"已物理删(自我续命根因),
            #  落pick按当帧最新怪表重选:身边同层怪立刻接管,同层空且cross桶有怪重选一只cross,全空idle。
            # ★[2026-11-26 用户定稿·判台只认绿线] 平台模式"旧坐标还在不在本台"同样改走绿线唯一口径,
            #   不再拿 Y 带判台(与本笔上面那处、build_buckets 三处同一回调同一真身, 一处一义);
            #   绿线判不到(None)按【不在本台】处理=不补打, 落 pick 重选, 绝不凭空沿旧坐标空打。
            #   自由模式无录制绿线, 仍按 Y 带 _in_band 判。
            if combat_mode in ('single', 'multi'):
                _gin_y = (same_greenline_fn is not None
                          and same_greenline_fn(target_cx, target_cy) is True)
            else:
                _gin_y = _in_band(target_cy, py, eff_up, eff_down)
            # 怪表完全空(这帧一只怪都没识别到)=真没怪/整帧漏检,落pick待机找怪、绝不凭空打;
            # 仅当帧怪表非空(周围有怪/锁定目标漏检或锁到背景)且旧坐标在同层技能位,才照原位补打一下确认。
            # 平台模式不做"原位补打":本台同台档plane空(怪表只剩X带/Y40已排除的别台怪)时,沿脸上旧坐标补打
            # 会被逐帧满足→对一闪而过的假目标/背景空打不死(真机02:28连续空打5秒根因)。平台直接落pick:同台
            # 当帧有怪选最新最近的cast,同台空→idle/巡游,绝不沿旧坐标续命。自由模式全图皆可打,怪表非空仍补一下。
            # 补打口径已固化:平台模式/直打一律不做"原位补打";自由模式怪表非空时沿旧坐标补一下确认。
            _rehit_ok = plane if combat_mode in ('single', 'multi') else monsters
            if _rehit_ok and abs(target_cx - px) <= cast_range and _gin_y:
                return _mk('cast', (target_cx, target_cy), _dir_to(target_cx, px),
                           abs(target_cx - px), tier='in')
            # ★[2026-11-20用户「把半秒去掉」] 顶多久不再由任何毫秒决定(原 LOCK_GRACE_MS/grace_floor 已删):
            #   ① 这一帧同方向还有真框 → 换成那帧真框(见下), 绝不用旧坐标盖住真框;
            #   ② 同方向一只真框都没有 → 照【最后一次识别到的位置】顶着走(只走不打,不会空打/钉尸体),
            #      顶多久只听面板「失帧清怪」次数(实装 combat_core #147/#651, 默认2次, 可调2-30):
            #      次数满→锁消失→落末尾 pick 全局重选。用户原话:"哪怕有一帧两帧不见,仍旧在那等,等人过去"。
            # 【方向滞回·用户定稿规则】旧锁是同层范围外(pursue)且本帧脱检、技能范围内又无怪可直打时,
            # 不许横穿到屏幕另一侧、仅因那边远怪Y差小几px就换锁(用户:范围外锁只被近身怪替换,不换另一方向
            # 仅近一点点的远怪;没近身怪就不换锁,免得左右抢)。只在旧目标【同侧】当帧范围外怪里选X最接近旧
            # 目标的一只延续走近;同侧一只不剩才照最后位置顶一程。延续的仍是当帧真实怪,不冻结坐标、不sleep。
            if not plane_in_range and abs(target_cx - px) > cast_range:
                _old_right = target_cx > px
                _same_side = [r for r in plane
                              if r[0] > cast_range and (r[1] > px) == _old_right]
                if _same_side:
                    _same_side.sort(key=lambda r: abs(r[1] - target_cx))
                    _sd, _scx, _scy = _same_side[0]
                    return _mk('pursue', (_scx, _scy), _dir_to(_scx, px), _sd, tier='out')
                # 同侧一只真框都没有 → 照最后一次识别到的位置顶着走(只走不打);放手时机=面板次数
                if lock_tier != 'cross':
                    return _mk('pursue', (target_cx, target_cy), _dir_to(target_cx, px),
                               abs(target_cx - px), tier='out')

    # 无锁定 / 让位 / 脱检判死:统一交 pick 按 同层→跳高→跨层 优先级选当前最优怪
    return pick_from_buckets(px, py, cand, cross, cast_range,
                             group_priority, group_radius, aoe_dual,
                             slope_rows=slope_rows, skill_range=skill_range,
                             side_anchor_x=_anchor_x, nearest_first=nearest_first)


def decide_alive(has_hp, has_dmg):
    """当前帧怪是否活着：血条 or 伤害数字，其一=True"""
    return bool(has_hp or has_dmg)


def lock_status(has_hp, has_dmg, hp_confirmed, attacked=False, can_strike=True, slope_guard=False):
    """根据存活证据决定锁定状态。

    返回 dict:
      alive: bool         当前帧是否认为怪活着（血条 or 伤害数字 其一）
      drop:  bool         是否应立即放弃锁定（换目标）
      hp_confirmed: bool  是否已确认过血条（命中过）
    attacked=True 表示 bot 已经对该目标出过手(且已过反馈窗口)；打了一下仍无血条无伤害 = 空怪/假怪 → 直接放弃。

    【2026-09-07 删除"锁满2.5秒无反馈就丢"的超时兜底】：进了可打范围直接打、由"出手后无反馈"判空怪，
    真怪打死由"血条连续2帧消失"判；射程外到不到得了归执行层防卡(不动→跳→放弃压侧)。任何按时间丢目标的
    逻辑都会让远怪"走到一半到点被丢→锁另一侧→来回横跳不打"，故不再保留任何锁定时长丢弃。
    """
    alive = decide_alive(has_hp, has_dmg)
    # 目标当前打不到(射程外/走近中,can_strike=False)时无法靠血条验证死活:范围外真怪血条时有时无,
    # 不因暂时没看到血条判死(避免走到一半丢锁→横跳);但若【已出手 attacked】仍无血条无伤害=
    # 确证空怪/背景/尸体照样drop。
    if not can_strike:
        if (has_hp or has_dmg) and not hp_confirmed:
            hp_confirmed = True
        if attacked and (not hp_confirmed) and not has_hp and not has_dmg and not slope_guard:
            return {"alive": False, "drop": True, "hp_confirmed": hp_confirmed}
        return {"alive": alive, "drop": False, "hp_confirmed": hp_confirmed}
    # 【规则②·用户2026-09-18定稿，真怪/空怪统一"一帧就换"】只要已经出手(attacked已在调用方含"出手后新帧+
    # POST_STRIKE反馈窗"双门,用的不是出手前旧帧)且这一帧【血条、伤害数字都没有】=怪打死了/空怪/背景,立刻drop,
    # 不再做"连续3帧没血条"计数(用户:没有血条也没有数字,一帧就换,要不会一直空打)。
    # 没出手(attacked=False:刚锁/还在走近/出手前摇)绝不丢——既不会误杀真怪,也不会钉着空框(走近到能出手自然会判)。
    drop = bool(attacked and not has_hp and not has_dmg and not slope_guard)
    # 首次见到血条或伤害数字 = 攻击命中确认(用户2026-09-21:二者出一即真怪)
    if (has_hp or has_dmg) and not hp_confirmed:
        hp_confirmed = True
    return {"alive": alive, "drop": drop, "hp_confirmed": hp_confirmed}


# ==========================================================================
# 决策3：这次放什么技能（主攻锁定目标优先；群攻=补充溅射，不抢主攻）
# ==========================================================================

def decide_attack(t_dist, skill_range, aoe_range, aoe_count, main_cd_ok, aoe_cd_ok):
    """决定本次技能动作。

    返回: 'main' 主攻 | 'aoe' 群攻 | 'none' 不施放
    规则：主攻只对"锁定目标在技能射程内且冷却OK"施放，绝不因群攻可放而放弃主攻；
          群攻仅当"范围内≥3只且冷却OK"时作为补充溅射。
    """
    if main_cd_ok and t_dist <= skill_range:
        return 'main'          # 主攻锁定目标优先，不被群攻抢占
    if aoe_cd_ok and aoe_count >= 3:
        return 'aoe'           # 群攻补充溅射（主攻冷却/目标拉远时才替补）
    return 'none'


# ==========================================================================
# 决策4：完整战斗tick编排（组合上面三块，输出这一刻该做什么）
# ==========================================================================

def combat_step(now, px, py, monsters, selected_platforms, skill_range, aoe_range, far_range,
                lock, hp_bars, has_dmg, main_cd_ok, aoe_cd_ok,
                lock_time, hp_confirmed,
                attacked=False, attack_y_up=None, attack_y_down=None, allow_cross=True,
                group_priority=False, group_radius=0,
                aoe_y_up=None, aoe_y_down=None, aoe_dual=False, can_strike=True, lock_tier=None,
                metric=None, slope_y_up=None,
                combat_mode='random',
                allow_cross_up=True, allow_cross_down=True,
                platform_lock_x_fn=None,
                same_greenline_fn=None, other_platform_ok_fn=None,
                nearest_first=False,
                require_y_for_cast=False):
    """组合 select_combat_target + lock_status + decide_attack，得到本tick完整的战斗决策。

    参数: 见各部分；now/lock_time 单位ms。
    返回 dict:
      state: 'idle'|'switch'|'pursue'|'cast'|'slope'|'cross'
      target: (cx,cy)|None
      direction: 'left'|'right'|None
      dist: int|None
      alive: bool          当前锁定目标是否存活
      drop: bool           是否应放弃当前锁定（怪已死/假怪）
      hp_confirmed: bool   是否已确认命中(见过血条)
      skill: 'main'|'aoe'|'none'   本次要施放的技能
    """
    lcx, lcy = (lock if lock else (None, None))
    # 用户2026-09-20定稿:判活血条区域=两部分并集。A=怪物基点X±35(Y在人物上方180px内,血条在怪头顶);
    # B=人物技能范围(人物X±skill_range,Y向上180px)。血条落A或B任一=打着怪/怪活着。垂直范围2026-09-20由150改180。
    has_hp = False
    if lock:
        for (bx, by, bw, bh) in hp_bars:
            bxc = bx + bw / 2
            byc = by + bh / 2
            in_a = (lcx - 35) <= bxc <= (lcx + 35) and (lcy - 150) <= byc <= (lcy - 55)   # A:怪物基点X前35~后35,Y基点上方55~150(排怪身体/近头顶背景)
            in_b = abs(bxc - px) <= skill_range and (py - 150) <= byc <= (py - 55)  # B:血条中心X离人物基点X不超过技能范围,Y基点上方55~150
            if in_a or in_b:
                has_hp = True
                break
    # 存活/空怪判定（仅已锁定）：血条连续2帧消失=打死；出手后无血条无伤害=空怪。不再有任何"锁定时长到点丢弃"。
    ls = {"alive": bool(lock), "drop": False, "hp_confirmed": hp_confirmed}
    if lock:
        # 【跳高打drop宽限】锁怪在slope高度带(主攻够不到、跳高够得到)且在完整循环窗内→不按平地判据drop,
        # 让起跳→腾空→攻击完整跑完;窗满仍无血伤,slope_guard自然变False,正常判空怪drop。
        _slope_guard = False
        if slope_y_up and lock[1] - py < 0:
            _ay0 = py - lock[1]
            if attack_y_up < _ay0 <= slope_y_up and (now - lock_time) < SLOPE_DROP_GRACE_MS:
                _slope_guard = True
        ls = lock_status(has_hp, has_dmg, hp_confirmed, attacked, can_strike, _slope_guard)
    # 停步出手线=技能射程4/5(与select_combat_target内一致):主攻走到这条线内才施放,(4/5,满射程]继续走近不站定空打
    cast_range = max(1, int(skill_range))   # ★[2026-10-30 用户定稿] 去掉4/5打折:直接用全射程,怪一进射程就打,不再多走近
    # 纯最近(用户2026-09-20):判死/无锁→本帧无锁落select,select内pick当帧最新怪表选最近,同帧0等待,不再预备怪顶替
    _dropped = bool(lock and ls["drop"])
    eff_lock = None if (_dropped or lock is None) else lock
    d = select_combat_target(px, py, monsters, selected_platforms, skill_range, far_range,
                            (eff_lock[0] if eff_lock else None),
                            (eff_lock[1] if eff_lock else None),
                            ls["alive"],
                            attack_y_up, attack_y_down,
                            allow_cross, now, lock_time, lock_tier, group_priority, group_radius,
                            aoe_y_up, aoe_y_down, aoe_dual,
                            metric=metric, slope_y_up=slope_y_up,
                            require_y_for_cast=require_y_for_cast,   # ★[2026-11-04 直打拆死锁] 站定打必须同时满足面板X+Y
                            combat_mode=combat_mode,
                            allow_cross_up=allow_cross_up, allow_cross_down=allow_cross_down,
                            # ★[2026-11-20] 原 lock_grace_ms/grace_limit_ms 两个入参随毫秒尺一起删除。
                            #   留话在这: 以后若再往 select_combat_target 加必填参数,必须同时改这里转发,
                            #   否则 combat_step 每帧 TypeError → 锁怪决策整条链停摆(2026-10-30 实机踩过)。
                            side_anchor_x=(lock[0] if lock else None),
                            nearest_first=nearest_first,  # ★[2026-10-30] 直打"找怪选最近"(默认False=旧行为)
                            platform_lock_x_fn=platform_lock_x_fn,
                            same_greenline_fn=same_greenline_fn,
        other_platform_ok_fn=other_platform_ok_fn)
    # 技能施放决策
    skill = 'none'
    if d['target'] is not None and d['dist'] is not None:
        aoe_count = 0
        for (x1, y1, x2, y2, _s) in monsters:
            mcx = (x1 + x2) // 2
            mcy = y2
            if abs(mcx - px) <= aoe_range and abs(mcy - py) <= aoe_range:
                aoe_count += 1
        skill = decide_attack(d['dist'], cast_range, aoe_range, aoe_count,
                              main_cd_ok, aoe_cd_ok)
    d['alive'] = ls['alive']
    d['drop'] = _dropped          # 旧current本帧是否被判死(善后判据;纯最近只放手当帧重选,不再给坐标拉黑)
    d['hp_confirmed'] = ls['hp_confirmed']
    d['skill'] = skill
    d['cross_candidates'] = d.get('cross_candidates', [])
    d['tier'] = d.get('tier')   # in=技能范围内/out=同层范围外/cross=跨层,调用方回传作下一帧维持依据
    return d
