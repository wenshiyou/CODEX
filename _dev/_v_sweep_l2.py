# -*- coding: utf8 -*-
# ★[2026-11-22 用户定稿 L2] 巡游极限线折返 + 放大统一"锁到的怪进常规框才缩回"防回归。
# 口径(用户原话): 「20-25PX是巡游的极限值, 向左只能到这, 向右也只能到这」; 「中间还是以每段3-4秒来跑,
#   一样3-4秒后放大」; 「先到25PX就以25PX为准不再向边上去了, 下一个3-4秒直接向中间返回」;
#   「改成你说的可以, 怪进寻常范围内再缩回; 同层向怪移动到达寻常范围内后再缩回; 跨层也一样,
#   人跨层移动后进常规框才(从放大框)消失——统一好, 全部是这样」; 「没有找到怪前一直放大」。
import io, sys, random

SRC = io.open(r'G:\DeskTools_src\combat_core.py', encoding='utf8').read()
sys.path.insert(0, r'G:\DeskTools_src')
import combat_core

FAILS = []
def ck(name, cond):
    print(('OK   ' if cond else 'FAIL ') + name)
    if not cond:
        FAILS.append(name)

class Host(combat_core.CombatCoreMixin):
    def __init__(self):
        self._combat_decision_packet = {}
        self._b_lock = None            # ★2026-11-26 随方案A: 真锁旗标(闸内检对象)
        self._far_persist_expand = False
        self._norm_x = 600          # 常规寻怪X(面板第一套)
        self._same_line = True
        self._logged = []
    def _far_range_cfg(self):
        return (self._norm_x, 150, 150)
    def _roam_monster_same_line(self, x, y):
        return self._same_line
    def _far_expand_log(self, want, why):
        self._logged.append((want, why))

# ===== 行为1: 唯一缩回闸 _far_lock_backoff_ok =====
h = Host()
ck('B1 无锁→不缩(没找到怪前一直放大)', h._far_lock_backoff_ok() is False)
h._combat_decision_packet = {'target': (500, 300), 'dist': 250}
h._same_line = True
ck('B1b ★幽灵态(包带旧target·锁已没)→不缩不让位不复位(2026-11-26方案A回归钉)',
   h._far_lock_backoff_ok() is False)
h._b_lock = (500, 300)   # 真机"锁到"=包与锁同步; 桩缺锁=模拟了真机不存在的幽灵态
ck('B2 同层锁+dist250<=常规600→放行缩回', h._far_lock_backoff_ok() is True)
h._combat_decision_packet = {'target': (500, 300), 'dist': 700}
ck('B3 同层锁但dist700>常规600(缩回怪就出表)→不缩, 保持放大走近', h._far_lock_backoff_ok() is False)
h._combat_decision_packet = {'target': (500, 300), 'dist': 100}
h._same_line = False
ck('B4 别层锁(跨层途中)→不缩(等跨过去同线进框)', h._far_lock_backoff_ok() is False)

# ===== 行为2: 开关本体 _far_range_expand_on =====
h = Host(); h._far_persist_expand = True; h._b_lock = (500, 300)
h._combat_decision_packet = {'target': (500, 300), 'dist': 900}
ck('S1 放大保持+怪未进常规框→开关=开', h._far_range_expand_on() is True and h._far_persist_expand is True)
h._combat_decision_packet = {'target': (500, 300), 'dist': 300}
ck('S2 怪进常规框→当场收回(开关关+锁存清+留痕)',
   h._far_range_expand_on() is False and h._far_persist_expand is False
   and any('进常规范围' in w for _, w in h._logged))
h = Host(); h._far_persist_expand = False
h._combat_decision_packet = {'target': (500, 300), 'dist': 100}
ck('S3 未放大→开关=关(不因有锁自己翻开放大)', h._far_range_expand_on() is False)
h = Host(); h._far_persist_expand = True
h._last_monster_seen = 9e18; h._far_need_s = 999   # 旧"进表重抽/3-4s门槛"残留数据
ck('S4 旧门槛退场: 放大保持不受 _last_monster_seen/_far_need_s 影响', h._far_range_expand_on() is True)

# ===== 行为3: 停点=端点极限线 20~25PX(绝对, 与台长无关) =====
class DestHost(Host):
    def __init__(self, xs, dot):
        Host.__init__(self)
        self._pts = [(x, 100.0) for x in xs]
        self._dot = dot
    @property
    def _player_map_pos(self): return self._dot
    @_player_map_pos.setter
    def _player_map_pos(self, v): self._dot = v
    def _pf_of_dot(self, d): return {'id': 0}
    def _get_current_manual_platform(self): return {'id': 0}
    def _platform_points(self, pf): return self._pts
    def _platform_y_at_x(self, pts, x): return 100.0
    def _roam_snap_node(self, pts, tx, ty=None): return None
random.seed()
ds = [20.0, 25.0]
ok_span = True
for trial in range(40):
    for span in (120, 400, 1200, 3000):     # 短台长台一律: 只认绝对px
        dh = DestHost([0.0, float(span)], (float(span) / 2.0, 100.0))
        d = dh._roam_far_side_dest()
        if d is None:
            ok_span = False; break
        edge = span if dh._clear_dest_meta['far'][0] == span else 0.0
        dd = abs(d[0] - edge)
        if not (ds[0] - 1e-6 <= dd <= ds[1] + 1e-6):
            ok_span = False; break
    if not ok_span:
        break
ck('D1 四种台长(120/400/1200/3000)×40轮 停距全部落在端点内20~25PX(绝对px)', ok_span)
dh = DestHost([400.0, 0.0, 800.0], (700.0, 100.0))   # 人在右侧700 → 远端=左端0
d = dh._roam_far_side_dest()
ck('D2 人在右端, 远端自动=左端, 停点=左端+20~25px',
   d is not None and ds[0] <= d[0] <= ds[1] and dh._clear_dest_meta['far'][0] == 0.0)
dh = DestHost([400.0, 0.0, 800.0], (70.0, 100.0))    # 贴左极限线 → 远端翻到右
d = dh._roam_far_side_dest()
ck('D3 贴左极限线时远端翻到右端(到端折返的翻边判据同源)',
   d is not None and 800.0 - ds[1] <= d[0] <= 800.0 - ds[0])

# ===== 静态4: 结构钉 =====
ck('T1 旧口径三口子全退场: 下发即缩/台号变即缩/进表门槛 无残留',
   '目的地已定 → 放大收回' not in SRC and '_far_pf_id' not in SRC
   and '_far_need_s' not in SRC and '跨层目的地已下发→缩回' not in SRC
   and '目标已下发→立即缩回' not in SRC)
ck('T2 3~4s每段时限保留(出发+折返两处 uniform(3000,4000))',
   SRC.count('random.uniform(3000.0, 4000.0)') == 2)
ck('T3 到端折返分支在(算不出目的地才允许原地放大等)', '新段3~4s折返' in SRC and '折返算不出→原地放大等' in SRC)
ck('T4 停距算式=绝对20~25px 无台长百分比', 'stop_d = random.uniform(20.0, 25.0)' in SRC
   and 'uniform(0.20, 0.25)' not in SRC)
ck('T5 到达判据(+2px容差)与锁存(出发一次定死)未动', "d <= float(_meta.get('stop_d', 0.0)) + 2.0" in SRC)
ck('T6 persist=False 写点仅剩6处合法(唯一闸x3/轮界x2/掉台接管x1)',
   SRC.count('self._far_persist_expand = False') == 6)
print('---')
print('FAILS=%d' % len(FAILS))
sys.exit(1 if FAILS else 0)
