# -*- coding: utf-8 -*-
"""能不能打（StrikeGate）—— 独立判定模块·纯逻辑·可离线单测。

【只回答一个问题】这一贞，这个目标点，能不能【起手打】。
  能打 → 把结论发给打怪模块，打怪模块自己按下攻击键；
  不能打 → 不许起手。正在按住的那只要不要松手，归判死模块(dead=1)管，与本案无关。

【判据（唯一一条）】★[2026-11-22 用户口径修订·"起手只按怪"]
  「要当前贞的怪才算: 攻击范围(atk_box)内有【当贞怪物框】且与目标点对齐 → 能打; 否则不许起手。」
  ★原 11-13 老口径「血伤范围内有血伤 或 攻击范围内有怪物, 其一即可」的第二条【血伤腿整条拆除】：
    ①它和最新口径冲突(起手只看当贞怪; 血伤的唯一权力在【判死】——打了没血伤才停手);
    ②主线喂给它的还是【未过血伤带/同侧筛选】的原始命中(真机 41626 现场), 放行面比看上去更宽;
    ③"漏检怪框时靠血伤续打"的担心不归本门——已经按住的那只不回本门重问(见下【为什么】),
      没按住时想再起手, 就该等当贞怪框(怪表现在还过两贞准入, 框更稳)。
  怪物框必须与【要打的这只】对齐(锁容差), 旁边另一个框不算。

【为什么不影响正在打的那只】本模块只拦"起手按下"。已经按住时，松手由判死的 1 决定，
  不会回头再问"能不能打"，所以不会出现"打一贞就得停"。

【边界】不发键、不截图、不改任何数据；纯判定，只吃传入参数，可离线单测。
  异常一律保守返回"不能打"，不向调用方抛。
"""

MODULE_NAME = "能不能打"

# 结论原因（写日志/诊断用，口径唯一，不许别处再造词）
WHY_MONSTER = "攻击范围内有怪物框"
WHY_NONE = "当贞攻击范围内没有与目标对齐的怪物框(起手只认怪, 11-22定稿)"


def _mon_cx(b):
    """怪框 (x1,y1,x2,y2,score) → 中心X。"""
    return (float(b[0]) + float(b[2])) / 2.0


def _mon_foot_y(b):
    """怪框 → 脚Y(框底)。口径同 combat_logic.py:229 `cy = y2`，与锁目标一致。"""
    return float(b[3])


def _in(px, py, cx, cy, box):
    """点(cx,cy)是否在以人物(px,py)为基点的范围 box=(X半宽, Y上, Y下) 内。"""
    xw, yup, ydn = float(box[0]), float(box[1]), float(box[2])
    if abs(cx - px) > xw:
        return False
    dy = cy - py                                   # 负=怪在上, 正=在下
    return (-yup) <= dy <= ydn


def can_strike(char, target, monsters=(), atk_box=None, match_tol=(40, 50)):
    """判定"这一贞能不能对这个目标起手打" → (ok, reason)。

    char:      (px, py) 人物基点（屏幕像素，与框同坐标系）
    target:    (cx, cy) 要打的点（当前锁/出手目标，脚Y口径）；None=没有目标
    monsters:  当贞怪表 [(x1,y1,x2,y2,score),...]，只放池当贞真检出(含11-22两贞准入后)
    atk_box:   攻击范围 (X半宽, Y上, Y下) = 面板 主攻·距离 / 主攻·上 / 主攻·下
    match_tol: (dx,dy) 怪框与【目标点】的对齐容差(=锁容差)：对不上就是别的怪，不许为它起手
    ★起手只看当贞怪框(11-22口径): 无编号、无旧怪冷却(A5)、无血伤第二腿(本条拆自 11-13 老口径)。
    """
    try:
        if not char or not target:
            return False, WHY_NONE
        px, py = float(char[0]), float(char[1])
        tx, ty = float(target[0]), float(target[1])
        # 攻击范围内有当贞怪物框（且必须就是【这一只】：与目标点对齐）
        for _b in (monsters or ()):
            _cx, _cy = _mon_cx(_b), _mon_foot_y(_b)
            if abs(_cx - tx) > float(match_tol[0]) or abs(_cy - ty) > float(match_tol[1]):
                continue                       # 旁边另一个框，不是要打的那只
            if atk_box and not _in(px, py, _cx, _cy, atk_box):
                continue                       # 对齐了但在攻击范围外
            return True, WHY_MONSTER
        return False, WHY_NONE
    except Exception:
        return False, WHY_NONE
