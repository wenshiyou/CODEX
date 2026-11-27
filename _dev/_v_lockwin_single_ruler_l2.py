# -*- coding: utf-8 -*-
"""回归卷: "是不是同一只"配对尺收成唯一算点(2026-11-27 用户定稿·②a-1)。

用户口径原话: 「正常是关联窗内的怪是算一只的, 除非同一贞有二只」「一个框本来就是有宽有高,
为一个完整的框」→ 关联窗 = 一个完整【方框】(横差<=窗 且 竖差<=窗), 不是"横竖相加"的菱形。

手法: 全部 import 真实模块、喂真值判(章程 L2), 不重抄判据; 并做 H 反向对照——
      把旧的相加法比法塞回去, 证明"斜向不一致"这件事的因果就在本笔收口上。
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import combat_logic                      # noqa: E402
import target_state                      # noqa: E402

ok = fail = 0


def chk(name, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  PASS %s' % name)
    else:
        fail += 1
        print('  FAIL %s  %s' % (name, extra))


WIN = 100
combat_logic.set_lock_win(WIN)
chk('唯一容差出口取面板值(%d)' % WIN, combat_logic.lock_tol() == (WIN, WIN), combat_logic.lock_tol())


def old_manhattan(a, b, w):
    """改前两处相加法的写法(菱形): dt_main._locked_entry_miss / target_state._in_band 旧口径"""
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1])) <= w


print('== 1. 按框判: 正方向/斜向/贴边/超窗 ==')
LOCK = (600, 500)
cases = [
    ('正右 窗内', (700, 500), True),
    ('正左 窗内', (500, 500), True),
    ('正上 窗内', (600, 400), True),
    ('斜45 60/60(相加法会误判成丢)', (660, 560), True),
    ('斜角 贴框边 100/100', (700, 600), True),
    ('横超 1px', (701, 500), False),
    ('竖超 1px', (600, 601), False),
    ('斜角外 140/140', (740, 640), False),
]
for nm, p, want in cases:
    got = combat_logic.in_lock_window(p, LOCK)
    chk('%s → %s' % (nm, want), got is want, '实得=%s' % got)

print('== 2. 斜向那组: 新算法说同一只, 旧相加法说不是(收口的真实差别) ==')
_S = (660, 560)
chk('新: 按框=同一只', combat_logic.in_lock_window(_S, LOCK) is True)
chk('旧: 相加法=判丢(故斜向多计失帧)', old_manhattan(_S, LOCK, WIN) is False)

print('== 3. 框表版: 命中数 / 窗内两只取最近 / 全空 ==')
BOX = lambda cx, cy: (cx - 10, cy - 30, cx + 10, cy)      # 工程口径: X=水平中心, Y=底边
box_center = lambda b: ((b[0] + b[2]) // 2, b[3])
merged = [BOX(640, 540), BOX(620, 510), BOX(1200, 500)]   # 前两只在窗内, 第三只在窗外
n, best, ctr, d = combat_logic.boxes_in_lock_window(LOCK, merged)
chk('窗内命中数=2(不把窗外的算进来)', n == 2, n)
chk('取的是最近那只(620,510)', ctr == (620, 510), ctr)
chk('中心口径=X水平中心/Y底边', box_center(BOX(620, 510)) == (620, 510), box_center(BOX(620, 510)))
n2, _, ctr2, _ = combat_logic.boxes_in_lock_window(LOCK, [BOX(1200, 900)])
chk('窗内一只都没有 → 命中0且无中心(调用方据此 +1 失帧)', n2 == 0 and ctr2 is None, (n2, ctr2))
n3, _, ctr3, _ = combat_logic.boxes_in_lock_window(None, merged)
chk('没有锁点 → 不配对(命中0)', n3 == 0 and ctr3 is None, (n3, ctr3))

print('== 4. 判死侧 target_state: 注入唯一算点后与锁侧同贞同答案 ==')
ts = target_state.TargetState()
ts.set_target(LOCK)
ts.set_win(mon_win=WIN, match_fn=combat_logic.in_lock_window)
agree = []
for nm, p, want in cases:
    _in = ts._in_band(p[0], p[1], vital=False)
    _lk = combat_logic.in_lock_window(p, LOCK)
    agree.append((nm, _in, _lk))
    chk('%s: 判死侧=%s 锁侧=%s 必须同号' % (nm, _in, _lk), _in == _lk == want, (_in, _lk, want))
chk('斜向那只判死侧不再单独攒空帧(与锁侧同号)',
    ts._in_band(660, 560, vital=False) is True)
chk('vital=True 仍一律放行(血伤不归属到某一只, 11-20定稿未破)',
    ts._in_band(9999, 9999, vital=True) is True)

print('== 5. 未注入时同形兜底(不另立第二套口径) ==')
ts2 = target_state.TargetState()
ts2.set_target(LOCK)
ts2.set_win(mon_win=WIN)
chk('兜底也是按框: 斜向仍算同一只', ts2._in_band(660, 560, vital=False) is True)
chk('兜底与注入结果逐点一致',
    all(ts2._in_band(p[0], p[1], vital=False) == ts._in_band(p[0], p[1], vital=False)
        for _, p, _w in cases))

print('== 6. 扫源码: 配对链上不许再有"横竖相加"的写法(旧口径残留=0) ==')
bad = []
for fn in ('dt_main.py', 'combat_core.py', 'combat_logic.py', 'target_state.py'):
    _inq = False                      # 跳过三引号文档串, 免得把"描述旧写法"的注释当成残留
    for i, x in enumerate(io.open(os.path.join(ROOT, fn), encoding='utf-8').read().split('\n')):
        t = x.strip()
        if t.count("'''") % 2 or t.count('"""') % 2:
            _inq = not _inq
            continue
        if _inq or not t or t.startswith('#'):
            continue
        if re.search(r'abs\([^()]*\)\s*\+\s*abs\([^()]*\)\s*<=', t):
            bad.append('%s:%d %s' % (fn, i + 1, t[:78]))
chk('配对链四文件无相加法残留', not bad, bad[:4])

print('== H. 反向对照: 把旧相加法塞回斜向判定 → 立刻与锁侧不同号(证因果在本笔) ==')
_lock_new = combat_logic.in_lock_window(_S, LOCK)
_dead_old = old_manhattan(_S, LOCK, WIN)
chk('旧口径下 锁侧说同一只 / 判死侧说不是 → 不同号', _lock_new is True and _dead_old is False,
    (_lock_new, _dead_old))
chk('新口径下两者同号', combat_logic.in_lock_window(_S, LOCK) == ts._in_band(660, 560, vital=False))

print('== 7. G13 取点统一"脚底": 高框怪不再因取中心而配不上 ==')
BIG = (590, 300, 610, 500)          # 大怪/远怪框: 高200, 脚在 500, 正对锁点(600,500)
ts4 = target_state.TargetState()
ts4.set_target(LOCK)
ts4.set_win(mon_win=60, match_fn=combat_logic.in_lock_window)
_y_foot = int(BIG[3])
_y_mid = (int(BIG[1]) + int(BIG[3])) // 2
chk('脚底口径: 这只框算"就是它"(命中)', ts4._in_band(600, _y_foot, vital=False) is True)
chk('中心口径: 同一只框会被判成"不是它"(差100>窗60)',
    ts4._in_band(600, _y_mid, vital=False) is False)
_src = io.open(os.path.join(ROOT, 'target_state.py'), encoding='utf-8').read()
chk('喂入处已改脚底: 盘上出现 int(_b[3]) 当怪Y',
    'self._in_band((int(_b[0]) + int(_b[2])) // 2, int(_b[3]))' in _src)
chk('旧的中心取法已从喂入处消失(不留第二套取点)',
    '(int(_b[1]) + int(_b[3])) // 2' not in _src)
_chk_src = io.open(os.path.join(ROOT, 'combat_logic.py'), encoding='utf-8').read()
chk('唯一算点默认仍走 lock_tol()(窗=面板一个值, 宽=高方框)',
    '_wx, _wy = lock_tol()' in _chk_src)

print('\n===== 结果: %d 项, 失败 %d =====' % (ok + fail, fail))
sys.exit(1 if fail else 0)
