# -*- coding: utf-8 -*-
"""兜底哨 L2 验证: stub dt_main 依赖后 import 真 unstick_mod, 喂假 bot 打四场景。
A 未运行=不干预; B 一切新鲜=不干预; C 空转锁31s=强清一套+限频; D 心跳停9s+残按=强松+强清。
(阈值2026-11-25定稿: 兜底①30s 兜底②8s 限频30s)"""
import sys, types, time, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_stub = types.ModuleType('dt_main')
_GRAB = {}
for _n, _v in [("FALL_DEV_HOLD_MS", 800), ("FALL_DEV_OFF_PATH_PX", 30),
               ("LADDER_STUCK_DOT_DY", 5), ("LADDER_STUCK_MS", 2000),
               ("LADDER_STUCK_X_TOL", 8), ("LOG_RED", ""),
               ("SLOPE_HIGH_DOWN_BLOCK_MS", 1200), ("VK_DOWN", 40),
               ("VK_LEFT", 37), ("VK_RIGHT", 39), ("VK_UP", 38),
               ("_GRAB_STATS", _GRAB), ("random", __import__('random')),
               ("time", time), ("user32", None)]:
    setattr(_stub, _n, _v)
LOGS = []
_stub._debug_log = lambda *a, **k: LOGS.append(str(a[0]) if a else '')
sys.modules['dt_main'] = _stub

import unstick_mod as um


class Hub:
    def __init__(self): self.n = 3; self.cleared = 0
    def targets(self): return ['m'] * self.n if self.n else []
    def clear(self): self.n = 0; self.cleared += 1


class Bot:
    def __init__(self):
        self._running = True; self._b_lock = None; self._b_lock_time = 0
        self._dmg_last_hit_ms = 0; self._hp_last_seen_ms = 0
        self._atk_hold_vk = None; self._atk_hold_win_until = 0
        self._monster_hub = Hub(); self._b_hp_confirmed = True
        self._vital_last_boxes = [1]; self._vital_miss_count = 2
        self._vital_hits_hp = [1]; self._vital_hits_dmg = [1]
        self._damage_hit_boxes = [1]; self._hp_last_seen_ms = 0
        self._dmg_last_hit_ms = 0; self._vital_hp_boxes = [1]
        self._vital_dmg_hit_ms = 1; self._vision_scan_cache = {'x': 1}
        self._vision_scan_cache_t = 9.0; self._combat_decision_packet = {'p': 1}
        self._fb_last_t = 0.0; self.drops = []; self.rels = []
    def _game_parked(self): return getattr(self, '_parked', False)
    def _b_lock_drop(self, reason=''):
        self.drops.append(reason)
        # 模拟唯一出口门开常态(42993: 清锁+相位); 门拦回场景见 BotGate
        self._b_lock = None
        self._b_lock_tier = None
    def _release_atk_hold(self, force=False):
        self.rels.append(force); self._atk_hold_vk = None


# [2026-11-25 刀C] 清账清单已收 dt_main 唯一定义, 桩绑盘上真码(不抄写复刻第二份)
_src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         'dt_main.py'), encoding='utf-8').read()
_f0 = _src.index('def _flush_combat_caches(self):')
_f1 = _src.index('\n    def ', _f0)
_ns = {}
exec(compile(_src[_f0:_f1], 'dt_main清账函数真码', 'exec'), _ns)
Bot._flush_combat_caches = _ns['_flush_combat_caches']

ms = lambda: time.time() * 1000.0
ok = True
def chk(tag, cond):
    global ok
    print(('PASS ' if cond else 'FAIL ') + tag)
    ok = ok and cond

# A: 未运行 → 全程不动
b = Bot(); b._running = False
LOGS[:] = []; um._fb_watchdog(b)
chk('A 未运行不干预', not LOGS and not b.drops and b._monster_hub.n == 3)

# B: 锁新鲜+心跳新鲜 → 不动
b = Bot(); now = ms()
b._b_lock = (5, 5); b._b_lock_time = now - 3000
b._dmg_last_hit_ms = now - 2000; b._hp_last_seen_ms = now - 1000
_GRAB['t_main'] = time.time() - 1.0
LOGS[:] = []; um._fb_watchdog(b)
chk('B 新鲜不干预', not LOGS and not b.drops and b._monster_hub.n == 3)

# C: 空转锁31s → 强清+限频第二拍不动
b = Bot(); now = ms()
b._b_lock = (5, 5); b._b_lock_time = now - 31000
b._dmg_last_hit_ms = now - 31000; b._hp_last_seen_ms = now - 31000
_GRAB['t_main'] = time.time()
LOGS[:] = []; um._fb_watchdog(b); n1 = len(LOGS)
chk('C1 空转锁触发', n1 == 1 and '空转锁' in LOGS[0] and b.drops == ['兜底哨'])
chk('C2 清单整套清光', b._monster_hub.n == 0 and b._vital_hp_boxes == []
    and b._damage_hit_boxes == [] and b._vision_scan_cache is None
    and b._combat_decision_packet is None and not b._b_hp_confirmed
    and b._b_lock is None and '弃怪池3' in LOGS[0])
um._fb_watchdog(b)
chk('C3 30s限频不再动', len(LOGS) == 1)

# D: 心跳停9s+残按+无锁 → 强松+强清
b = Bot(); b._b_lock = None; b._fb_last_t = 0.0
b._atk_hold_vk = 0x41; b._atk_hold_win_until = ms() - 5000
_GRAB['t_main'] = time.time() - 9.0
LOGS[:] = []; um._fb_watchdog(b)
chk('D1 心跳停触发', len(LOGS) == 1 and '心跳停' in LOGS[0])
chk('D2 残按强松', b.rels == [True] and b._atk_hold_vk is None)
chk('D3 缓存整套清', b._monster_hub.n == 0 and b._vision_scan_cache is None
    and b._combat_decision_packet is None)

# E: 心跳从没刷过(=0) → 兜底②绝不发(11-19 同纪律)
b = Bot(); _GRAB['t_main'] = 0.0; b._atk_hold_vk = 0x41
LOGS[:] = []; um._fb_watchdog(b)
chk('E t_main=0不发', not LOGS and b.rels == [])

# F: 空转锁+残按+清锁被门拦回(锁冻结) → 本拍仍: 缴械+数据整套清, 锁暂留, 不崩
class BotGate(Bot):
    def _b_lock_drop(self, reason=''):
        self.drops.append(reason)      # 模拟 _lock_frozen 拦回: 只留痕不清锁
b = BotGate(); now = ms()
b._b_lock = (5, 5); b._b_lock_time = now - 31000
b._dmg_last_hit_ms = now - 31000; b._hp_last_seen_ms = now - 31000
b._atk_hold_vk = 0x41; _GRAB['t_main'] = time.time()
LOGS[:] = []; um._fb_watchdog(b)
chk('F1 门拦回本拍缴械+清数据', b.rels == [True] and b._atk_hold_vk is None
    and b._monster_hub.n == 0 and b._vital_hp_boxes == []
    and b._vision_scan_cache is None)
chk('F2 锁暂留待下拍(开门后30s复看必清)', b._b_lock == (5, 5) and b.drops == ['兜底哨'])
# F3: 把限频钟拨回(模拟30s后复看; 开门后 stub drop 清锁) → 二拍清锁
b = Bot(); now = ms()
b._b_lock = (5, 5); b._b_lock_time = now - 31000
b._dmg_last_hit_ms = now - 31000; b._hp_last_seen_ms = now - 31000
b._fb_last_t = ms() - 31000.0
LOGS[:] = []; um._fb_watchdog(b)
chk('F3 限频过后再触发且清锁', b._b_lock is None and len(LOGS) == 1)

# G: parked(游戏后台暂停)+空转锁料 → 不介入(后台=正常暂停不是死机, park闸)
b = Bot(); now = ms()
b._b_lock = (5, 5); b._b_lock_time = now - 31000
b._dmg_last_hit_ms = now - 31000; b._hp_last_seen_ms = now - 31000
b._parked = True; _GRAB['t_main'] = time.time() - 30.0
LOGS[:] = []; um._fb_watchdog(b)
chk('G parked不介入', not LOGS and not b.drops and b._monster_hub.n == 3)

print('ALL PASS' if ok else 'HAS FAIL')
