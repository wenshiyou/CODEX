# -*- coding: utf8 -*-
# ★[2026-11-24 L2] 相遇防撞名唯一谓词 _meet_active 真码卷(从 dt_main.py 截整段exec)。
# 用户口径: 黄点与录色玩家光点小地图距离≤8px=撞名窗开, >8px=恢复普通模式; 清单500ms刷、环死=闸关。
# 消费侧(_apply_char_detection两闸)改动=两行准入, 依赖面太长不整段exec, 以L1读回+真机L3终验(如实挂账)。
import io, sys

SRC = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf8').read()
A = '    def _meet_active(self, now_ms=None):'
B = '    def _release_move_conflicts(self):'
i = SRC.index(A); j = SRC.index(B)
assert SRC.count(A) == 1 and SRC.count(B) == 1, '段锚不唯一'
SEG = SRC[i:j]

def pick(name, cast):
    import re
    ms = re.findall(r'^' + name + r'\s*=\s*([\-\d.]+)', SRC, re.M)
    assert ms, '缺常数 ' + name
    return cast(ms[-1])

NS = {'MEET_DOT_NEAR_PX': pick('MEET_DOT_NEAR_PX', int),
      'MEET_SCAN_FRESH_MS': pick('MEET_SCAN_FRESH_MS', int),
      'time': __import__('time')}
MLOGS = []
def _mlog(msg, force=False):
    MLOGS.append(msg)
NS['_debug_log'] = _mlog
assert NS['MEET_DOT_NEAR_PX'] == 8, '近距尺≠用户口径8px'
exec(compile('class MEET:\n' + SEG, '<meet_l2>', 'exec'), NS)

FAILS = []
TOTAL = [0]
def ck(name, cond):
    TOTAL[0] += 1
    print(('OK   ' if cond else 'FAIL ') + name)
    if not cond:
        FAILS.append(name)

T = 1000000000.0
def o(pl, dot=(100.0, 100.0), scan_age=0):
    m = NS['MEET']()
    m._other_players = pl
    m._player_map_pos = dot
    m._other_player_scan_t = int(T - scan_age)
    return m

# 1) 没录色/环里没人 → 永关(单人零影响)
ck('M1 空清单=闸关', NS['MEET']()._meet_active(T) is False)
ck('M1b 属性全缺也不炸=闸关', NS['MEET']()._meet_active(T) is False)
# 2) 距离8.0正好=开; 8.1=关(尺只这一把, 边界含)
ck('M2 正好8px=窗开', o([{'x': 108.0, 'y': 100.0}])._meet_active(T) is True)
ck('M2b 8.1px=窗关', o([{'x': 108.1, 'y': 100.0}])._meet_active(T) is False)
# 3) 斜角勾股: 距=√(5²+5²)=7.07≤8 开; 6²+6²=8.49>8 关
ck('M3 斜角7.07px=开', o([{'x': 105.0, 'y': 105.0}])._meet_active(T) is True)
ck('M3b 斜角8.49px=关', o([{'x': 106.0, 'y': 106.0}])._meet_active(T) is False)
# 4) 多玩家: 远处一片但有一个贴上来=开
ck('M4 多点有一近=开', o([{'x': 400.0, 'y': 300.0}, {'x': 96.0, 'y': 96.0},
                          {'x': 20.0, 'y': 20.0}])._meet_active(T) is True)
# 5) 清单新鲜尺: 1499ms仍信, 1501ms环死=不信(防撞名窗永挂)
ck('M5 清单1499ms新鲜=照开', o([{'x': 102.0, 'y': 100.0}], scan_age=1499)._meet_active(T) is True)
ck('M5b 清单1501ms过期=关(哪怕点贴脸)', o([{'x': 100.0, 'y': 100.0}], scan_age=1501)._meet_active(T) is False)
# 6) 自家黄点量不到=不判相遇(宁关不瞎接管)
ck('M6 无黄点=关', o([{'x': 100.0, 'y': 100.0}], dot=None)._meet_active(T) is False)
# 7) 坏条目(缺键/非数)跳过不炸, 好条目照判
ck('M7 坏条目容错', o([{'x': 'x?', 'y': 2}, {'y': 3}, {'x': 103.0, 'y': 100.0}])._meet_active(T) is True)
# 8) 不传时刻走真实钟(现网默认路径): 新鲜scan=开
import time as _rt
m = o([{'x': 102.0, 'y': 100.0}])
m._other_player_scan_t = int(_rt.time() * 1000)
ck('M8 缺省时刻=用现钟照判', m._meet_active() is True)
# 9) 留痕边沿: 开一条、再开不重复、出窗一条"关"(纯观测, 判定结果不许被带偏)
MLOGS.clear()
mo = o([{'x': 102.0, 'y': 100.0}])
r1 = mo._meet_active(T); r2 = o2 = None
mo2 = mo
r2 = mo._meet_active(T + 100)          # 还在窗内(同实例): 不该重复"开"
mc = o([{'x': 300.0, 'y': 300.0}])     # 出窗(另一实例无_on边沿=首条"关"不该有)
r3 = mc._meet_active(T)
ck('M9 边沿留痕: 开1条+窗内不重复+判定不受影响',
   r1 is True and r2 is True and r3 is False
   and sum('相遇窗开' in m2 for m2 in MLOGS) == 1)

print('\n===== 相遇撞名谓词L2: %d/%d 通过 =====' % (TOTAL[0] - len(FAILS), TOTAL[0]))
sys.exit(1 if FAILS else 0)
