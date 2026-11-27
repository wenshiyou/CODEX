# -*- coding: utf-8 -*-
"""[2026-11-27] 判死清账口径专卷 L2
钉用户三条定稿:
  A 组 真函数行为: 用真 _flush_combat_caches 喂假 self, 验"清什么/留什么"边界
  B 组 源码时序: 出1当贞只登记, 兑现支排在登记支之前(空一贞才清)
  C 组 归属: 锁与面板锁红框走唯一清锁口; 有目标腿不再各清一套
全绿才算口径落地; 任何一条红=口径被改回去了。
"""
import io
import os
import sys
import types

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

PASS = 0
FAIL = []


def ck(name, cond, detail=''):
    global PASS
    if cond:
        PASS += 1
        print('  PASS  %s' % name)
    else:
        FAIL.append(name)
        print('  FAIL  %s  %s' % (name, detail))


def src(fn):
    with io.open(os.path.join(ROOT, fn), encoding='utf-8') as f:
        return f.read()


DT = src('dt_main.py')
LINES = DT.splitlines()


def seg(start_text, end_text, name='seg'):
    """按文本锚截取, 返回 (起始行号, 结束行号, 文本)。锚必须唯一命中。"""
    s = [i for i, l in enumerate(LINES) if start_text in l]
    e = [i for i, l in enumerate(LINES) if end_text in l and i > s[0]] if s else []
    if not s or not e:
        raise AssertionError('锚未唯一命中: %s (%r/%r)' % (name, start_text, end_text))
    return s[0], e[-1], '\n'.join(LINES[s[0]:e[-1] + 1])


# ============================================================
print('=== A 组 真函数行为: _flush_combat_caches 清/留边界 ===')
# 照本项目既有卷套路(参 _v_atk_turn_once_l2 头注): 不 import 5.7 万行 dt_main(有副作用),
# 而是从真源码抠出目标函数整段 exec —— 跑的仍是落库的那份代码, 属 L2。


def grab_func(src_text, name):
    ls = src_text.splitlines()
    s = None
    for i, l in enumerate(ls):
        if l.strip().startswith('def %s(' % name):
            s = i
            break
    if s is None:
        raise AssertionError('源码里找不到 def %s' % name)
    ind = len(ls[s]) - len(ls[s].lstrip())
    e = len(ls)
    for i in range(s + 1, len(ls)):
        t = ls[i]
        if t.strip():
            cur = len(t) - len(t.lstrip())
            if cur <= ind and t.lstrip().startswith('def '):
                e = i
                break
    return '\n'.join(l[ind:] for l in ls[s:e])


_flush_src = grab_func(DT, '_flush_combat_caches')
_ns = {}
exec(compile(_flush_src, '<flush>', 'exec'), _ns)
_flush = _ns['_flush_combat_caches']
ck('A0 抠出的确是落库那份函数体(含12项return, 且不写面板尺的值)',
   'def _flush_combat_caches' in _flush_src
   and 'self._monster_hp_bars = []' in _flush_src
   and '_vital_miss_max =' not in _flush_src
   and _flush_src.rstrip().endswith('_dc_hpb, _dc_rh)'))


class Hub(object):
    def __init__(self, tbl):
        self._t = list(tbl)
        self.cleared = 0

    def targets(self):
        return self._t

    def clear(self):
        self.cleared += 1
        self._t = []


def mkself(**kw):
    d = dict(_monster_hub=Hub([('m1',)]),
             _vital_last_boxes=[('b',)], _vital_miss_count=3,
             _vital_hits_hp=[('h',)], _vital_hits_dmg=[('d',)],
             _damage_hit_boxes=[('x', 1, 2, 3, 999)],
             _hp_last_seen_ms=111, _dmg_last_hit_ms=222,
             _vital_hp_boxes=[('v',)], _vital_dmg_hit_ms=333,
             _monster_hp_bars=[(1, 2, 3, 4)], _raw_hp_bars=[(5, 6, 7, 8)],
             # ↓ 用户口径"留着当贞的怪": 这三样连同忙档戳都不许被清
             _monsters=[('当贞怪',)], _monsters_metric={'k': 1},
             _raw_monsters=[('当贞原始',)], _last_monster_seen=456.0,
             # ↓ 清锁不归本函数
             _b_lock=(9, 9), _combat_locked_target=(8, 8))
    d.update(kw)
    return types.SimpleNamespace(**d)


s = mkself()
r = _flush(s)
ck('A1 返回12元组(旧10+面板血条+后台血条)', isinstance(r, tuple) and len(r) == 12,
   'got=%s' % (len(r) if isinstance(r, tuple) else r,))
ck('A2 怪框门面表已清', s._monster_hub.cleared == 1 and s._monster_hub.targets() == [])
ck('A3 血条四处全清(缓存/命中/面板显示/后台原始)', s._vital_hits_hp == [] and s._vital_hp_boxes == []
   and s._monster_hp_bars == [] and s._raw_hp_bars == [] and s._vital_last_boxes == [])
ck('A4 伤害两处+两戳全清', s._vital_hits_dmg == [] and s._damage_hit_boxes == []
   and s._hp_last_seen_ms == 0 and s._dmg_last_hit_ms == 0 and s._vital_dmg_hit_ms == 0)
ck('A5 失帧计数归零', s._vital_miss_count == 0)
ck('A6 当贞怪表未清(用户:留着当贞的怪)', s._monsters == [('当贞怪',)]
   and s._monsters_metric == {'k': 1} and s._raw_monsters == [('当贞原始',)])
ck('A7 检测忙档戳未动(属当贞侧账)', s._last_monster_seen == 456.0)
ck('A8 本函数不动锁(清锁唯一出口另有)', s._b_lock == (9, 9)
   and s._combat_locked_target == (8, 8))
ck('A9 返回元组第11~12项=面板血条/后台血条计数', r[10] == [(1, 2, 3, 4)]
   and r[11] == [(5, 6, 7, 8)], 'got=%r/%r' % (r[10], r[11]))

s2 = mkself(_monster_hub=Hub([]), _vital_last_boxes=[], _vital_hits_hp=[], _vital_hits_dmg=[],
            _damage_hit_boxes=[], _hp_last_seen_ms=0, _dmg_last_hit_ms=0, _vital_hp_boxes=[],
            _vital_dmg_hit_ms=0, _monster_hp_bars=[], _raw_hp_bars=[], _vital_miss_count=0)
r2 = _flush(s2)
ck('A10 账本全空时返回None且不动当贞怪表', r2 is None and s2._monsters == [('当贞怪',)]
   and s2._monster_hub.cleared == 0)
s3 = mkself(_monster_hub=Hub([]), _vital_last_boxes=[], _vital_hits_hp=[], _vital_hits_dmg=[],
            _damage_hit_boxes=[], _hp_last_seen_ms=0, _dmg_last_hit_ms=0, _vital_hp_boxes=[],
            _vital_dmg_hit_ms=0, _monster_hp_bars=[], _raw_hp_bars=[('只剩后台血条',)],
            _vital_miss_count=0)
ck('A11 只剩后台血条时也算非空(不能漏清这一族)', _flush(s3) is not None
   and s3._raw_hp_bars == [])

# ============================================================
print('=== B 组 源码时序: 出1当贞只登记, 空一贞兑现 ===')
i_reg = [i for i, l in enumerate(LINES) if '_dead_flush_pending = (_df_pub_t' in l]
i_pay = [i for i, l in enumerate(LINES) if '_dp_t, _dp_kind, _dp_fr, _dp_gt = self._dead_flush_pending' in l]
i_gate = [i for i, l in enumerate(LINES)
          if "if getattr(self, '_dead_flush_pending', None):" in l]
ck('B1 兑现支存在且用四元组解包(贞数/门限随登记存)', len(i_pay) == 1 and len(i_reg) == 1
   and len(i_gate) == 1, 'pay=%s reg=%s gate=%s' % (i_pay, i_reg, i_gate))
ck('B2 兑现门排在登记支【之前】(先兑现旧账再登记新账, 防覆盖丢)', i_gate[0] < i_reg[0],
   'gate=%s reg=%s' % (i_gate[0] + 1, i_reg[0] + 1))

# 登记支内部不得有清账动作
_, reg_end, reg_seg = seg("if _df_pub_t and _df_pub_t != getattr(self, '_dead_flush_pub_t', 0.0):",
                          '只登记不动账', 'reg')
_reg_code = '\n'.join(l for l in reg_seg.splitlines() if not l.strip().startswith('#'))
ck('B3 登记支内不调 _flush_combat_caches(注释/docstring提及不算调用)',
   'self._flush_combat_caches(' not in _reg_code, _reg_code[:120])
ck('B4 登记支内不调 _b_lock_drop', '_b_lock_drop(' not in reg_seg)
ck('B5 登记支内不撕决策包', '_combat_decision_packet = None' not in reg_seg)
ck('B6 登记支把发布戳/分类/连打贞数/门限一并存进待清账(分类尺不晚读)',
   'self._dead_flush_pending = (_df_pub_t, str(self._target_state.dead_kind' in reg_seg
   and '_dd_fr' in reg_seg and '_dd_gt' in reg_seg)

# 兑现支范围: 从兑现门到登记门
pay_txt = '\n'.join(LINES[i_gate[0]:i_reg[0]])
ck('B7 兑现支调唯一清单 _flush_combat_caches', '_flush_combat_caches()' in pay_txt)
ck('B8 兑现支同帧清锁(四个一起弃)', '_b_lock_drop(' in pay_txt)
ck('B9 兑现支同帧撕决策包', '_combat_decision_packet = None' in pay_txt)
ck('B10 兑现支当帧置空面板血条/伤害/锁(画面立刻认账)',
   '_ov["monster_hp_bars"] = []' in pay_txt and '_ov["damage_hit_boxes"] = []' in pay_txt
   and '_ov["locked_target"] = None' in pay_txt and '_ov["locked_rect"] = None' in pay_txt)
ck('B11 兑现支【不动】面板当贞怪框(留着当贞的怪)', '_ov["monsters"]' not in pay_txt)
ck('B12 兑现支内异常不静默(两条出口日志各带原因)',
   pay_txt.count('清缓存异常') + pay_txt.count('清锁/撕包异常') == 2
   and 'except Exception: pass' not in pay_txt)

# ============================================================
print('=== C 组 归属: 清锁口一处, 有目标腿不再各清一套 ===')
_, _, drop_seg = seg('def _b_lock_drop(self, reason=\'\'):', '只留下一贞'
                     if False else 'def _vision_loop', 'drop')
ck('C1 面板锁红框三兄弟收进唯一清锁口',
   'self._combat_locked_target = None' in drop_seg
   and 'self._combat_last_target_pos = None' in drop_seg
   and 'self._locked_box_cache = None' in drop_seg)
ck('C2 清锁口仍先过锁冻结门(未新增绕过)', '_lock_frozen()' in drop_seg)

# 有目标腿(收势块): 从 _dead_settle_pub_t 到 下一 def
i_set = [i for i, l in enumerate(LINES) if 'self._dead_settle_pub_t = _ds_pub_t' in l]
ck('C3 收势块唯一', len(i_set) == 1, 'got=%s' % i_set)
settle_seg = '\n'.join(LINES[i_set[0]:i_set[0] + 40])
end_mark = settle_seg.find('\n        elif ')
if end_mark > 0:
    settle_seg = settle_seg[:end_mark]
ck('C4 收势块不再清锁(已搬共同经过处, 不两套)', '_b_lock_drop(' not in settle_seg,
   settle_seg[:100])
ck('C5 收势块不再撕决策包', '_combat_decision_packet = None' not in settle_seg)
ck('C6 收势块仍保留空打上报(分类尺留原帧)', '_note_phantom_drop' in settle_seg)

# 旧日志文案不得残留
ck('C7 旧文案[判死清缓存]全工程无残留(文案与判据同步)', '[判死清缓存]' not in DT,
   '%d 处' % DT.count('[判死清缓存]'))
ck('C8 新文案三支齐(登记1条+兑现2条)', DT.count('[判死清账]') + DT.count('[判死清账·空一贞兑现]') >= 4)

# 当贞怪表不得被清单误清(源码级再钉一遍)
_, _, flush_seg = seg('def _flush_combat_caches(self):', 'def _b_lock_drop', 'flush')
ck('C9 源码级: 清单内无 _monsters/_monsters_metric/_raw_monsters/_last_monster_seen 赋值',
   'self._monsters = []' not in flush_seg and 'self._monsters_metric = {}' not in flush_seg
   and 'self._raw_monsters = []' not in flush_seg and 'self._last_monster_seen = 0' not in flush_seg)
ck('C10 源码级: 清单内不再有死变量的真引用(docstring里的考古说明无self.前缀, 不算)',
   'self._detect_last_monsters' not in flush_seg)
ck('C10b 死变量在工程里只剩文档提及, 全文件无任何 self. 前缀的真引用',
   'self._detect_last_monsters' not in DT)
_ix = [int(x) for x in __import__('re').findall(r'_dc\[(\d+)\]', DT)]
ck('C11 全工程 _dc[..] 索引最大<=11(12项元组; 越界只在判死当天才炸, 编译抓不到)',
   (max(_ix) if _ix else 0) <= 11, 'max=%s' % (max(_ix) if _ix else None))

print('')
print('===== 失败 %d 项 =====' % len(FAIL))
for _f in FAIL:
    print('  FAIL -> %s' % _f)
print('PASS=%d FAIL=%d' % (PASS, len(FAIL)))
sys.exit(1 if FAIL else 0)
