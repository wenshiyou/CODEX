# -*- coding: utf-8 -*-
"""[2026-11-27] 锁红框尺子专卷 L2 —— 钉用户定稿:
   "红框就是怪框; 300MS是不需要的多余的; 没锁定时自生自灭按面板失帧清怪;
    锁住没轮到攻击也自动消失, 框消失后锁也消失; 被攻击过的锁跟判死那一波一起清"
A 组 = 盘上真码 _compute_locked_rect/_lock_bleed_alive 绑桩跑行为
B 组 = 源码级: 300ms 毫秒尺已绝迹, 补位只吃面板「失帧清怪」, 血伤守卫收成唯一一处
C 组 = 面板项本身没被顺手改(值域/配置键)
"""
import os
import sys
import types

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
os.chdir(ROOT)

PASS = 0
FAIL = []


def ck(name, ok, got=None):
    global PASS
    if ok:
        PASS += 1
        print('  PASS  %s' % name)
    else:
        FAIL.append(name)
        print('  FAIL  %s  ->%r' % (name, got))


DT = open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read()
CC = open(r'G:\DeskTools_src\combat_core.py', encoding='utf-8').read()


def grab(src, head):
    a = src.index(head)
    b = src.index('\n    def ', a)
    return src[a:b]


_rect_src = grab(DT, 'def _compute_locked_rect(self, lt):')
_bleed_src = grab(DT, 'def _lock_bleed_alive(self):')
_miss_src = grab(DT, 'def _lock_miss_full(self):')
_ns = {}
exec(compile(_rect_src, 'dt红框真码', 'exec'), _ns)
exec(compile(_bleed_src, 'dt血伤守卫真码', 'exec'), _ns)
exec(compile(_miss_src, 'dt脱检满贞判据真码', 'exec'), _ns)
_rect = _ns['_compute_locked_rect']
_bleed = _ns['_lock_bleed_alive']
_miss = _ns['_lock_miss_full']

BOX = (100, 100, 160, 180, 0.9)          # 脚点中心=(130,180)
LT = (130, 180)


def mk(**kw):
    d = dict(_monsters=[BOX], _locked_box_cache=None, _flat_lock_miss=0,
             _flat_lock_miss_max=2, _round_hp=False, _round_dmg=False)
    d.update(kw)
    ts = types.SimpleNamespace(round_hp=d['_round_hp'], round_dmg=d['_round_dmg'])
    s = types.SimpleNamespace(_target_state=ts)
    for k, v in d.items():
        if k not in ('_round_hp', '_round_dmg'):
            setattr(s, k, v)
    # 三个判据全绑盘上真码, 红框里没有任何抄写复刻
    s._lock_bleed_alive = lambda: _bleed(s)
    s._lock_miss_full = lambda: _miss(s)
    return s


print('=== A 组 真码行为: 红框什么时候画 ===')
s = mk()
ck('A0 没锁定 → 根本不画红框(与补位尺无关)', _rect(s, None) is None)

s = mk()
r = _rect(s, LT)
ck('A1 当贞配上锁框 → 画真框且缓存宽高', r == (100, 100, 160, 180)
   and s._locked_box_cache == (60, 80), (r, s._locked_box_cache))

s = mk(_monsters=[], _locked_box_cache=(60, 80), _flat_lock_miss=1, _flat_lock_miss_max=2)
ck('A2 脱检+没沾血伤+miss未满 → 补位画(漏一帧不闪断)',
   _rect(s, LT) == (100, 100, 160, 180), _rect(s, LT))

s = mk(_monsters=[], _locked_box_cache=(60, 80), _flat_lock_miss=2, _flat_lock_miss_max=2)
ck('A3 脱检+没沾血伤+miss满面板「失帧清怪」 → 红框消失(=用户②)',
   _rect(s, LT) is None, _rect(s, LT))

s = mk(_monsters=[], _locked_box_cache=(60, 80), _flat_lock_miss=9, _round_dmg=True)
ck('A4 脱检+本轮掉过伤害 → 补位继续画(等判死那一波随锁一起清=用户③)',
   _rect(s, LT) == (100, 100, 160, 180), _rect(s, LT))

s = mk(_monsters=[], _locked_box_cache=(60, 80), _flat_lock_miss=9, _round_hp=True)
ck('A5 只见到血条也算"还在"→ 红框续画(用户: 血条可以续框, 血条在框一直在)',
   _rect(s, LT) == (100, 100, 160, 180), _rect(s, LT))

s = mk(_monsters=[], _locked_box_cache=None, _flat_lock_miss=0)
ck('A6 无缓存宽高 → 兜底 (56,96) 仍能补位', _rect(s, LT) == (102, 84, 158, 180), _rect(s, LT))

s = mk(_monsters=[(0, 0, 20, 20, 0.5)], _locked_box_cache=(60, 80), _flat_lock_miss=0)
ck('A7 旁边别的框不算锁框(容差60/70)',
   _rect(s, LT) == (100, 100, 160, 180), _rect(s, LT))

ck('A8 跑完全程没造出 _locked_box_seen_t 这个账',
   not hasattr(s, '_locked_box_seen_t'))

print('=== B 组 源码级: 毫秒尺绝迹 + 尺子唯一 ===')
ck('B1 红框函数内已无 300 毫秒与 seen_t', '> 300' not in _rect_src
   and '_locked_box_seen_t' not in _rect_src)
ck('B2 补位改吃唯一判据 _lock_miss_full(函数内不再自带面板值比较)',
   'self._lock_miss_full()' in _rect_src and '_flat_lock_miss_max' not in _rect_src)
ck('B3 全工程 _locked_box_seen_t 引用=0(死变量没留下)',
   '_locked_box_seen_t' not in DT and '_locked_box_seen_t' not in CC)
ck('B4 血伤守卫收成一个唯一函数, 红框与放手门共用',
   'def _lock_bleed_alive(self):' in DT
   and 'self._lock_bleed_alive()' in _rect_src
   and '_bleed = self._lock_bleed_alive()' in CC)
ck('B5 combat_core 放手门不再就地写 round_hp or round_dmg',
   "bool(getattr(_tsG, 'round_hp', False))" not in CC)
ck('B6 唯一判据内部确实读面板项(尺子来源没变)',
   '_flat_lock_miss_max' in _miss_src and '_flat_lock_miss' in _miss_src, _miss_src[:90])
ck('B7 旧口径注释"锁定在红框就在"已从定义处撤走',
   '锁定在红框就在、不因YOLO漏帧消失' not in DT)
ck('B8 「家里有人」仍只读 round_dmg(没被顺手改成血 OR 伤)',
   'return bool(self._target_state.round_dmg)' in DT)
# ★用户 2026-11-27 定稿「血条可以续框, 没有别的用处; 有更近的也可以换锁」——我曾误在换锁口加守卫,
#   已回退。本条钉死: combat_core 里血伤守卫只许放手门一处调, 换锁两条口(:762/:767)不许沾它。
ck('B9 血伤守卫未渗进换锁口(全工程 combat_core 只放手门一处调用)',
   CC.count('_lock_bleed_alive()') == 1, CC.count('_lock_bleed_alive()'))
ck('B10 换锁正常消失线仍是"未出手+条目miss满"原样(没被加血条前置)',
   'and self._locked_entry_miss(_old) >= max(1' in CC
   and 'not self._lock_bleed_alive()\n                  and self._locked_entry_miss' not in CC)

print('=== C 组 面板项没被改动 ===')
ck('C1 面板「失帧清怪」默认值仍 2', 'self._flat_lock_miss_max = 2' in DT)
ck('C2 值域仍 2~30 封顶', 'self._flat_lock_miss_max = max(2, min(30, v))' in DT)
ck('C3 配置键名未动', 'cfg["flat_miss_max"] = self._flat_lock_miss_max' in DT)
ck('C4 面板「失帧换怪」setter 仍 2~20 封顶(血条那把尺未被牵连)',
   'self._vital_miss_max = max(2, min(20, v))' in DT)
import re as _re
_n_vital = [l.strip()[:70] for l in DT.splitlines()
            if _re.search(r'if _miss >= _n\b', l) and not l.strip().startswith('#')]
_n_flat = [l.strip()[:70] for l in (DT.splitlines() + CC.splitlines())
           if _re.search(r'_flat_lock_miss[^\n]*>=', l) and not l.strip().startswith('#')]
ck('C5 血条框消失判据全工程只一处比较(没多出第二个算点)', len(_n_vital) == 1, _n_vital)
ck('C6 脱检满贞比较全工程只剩 _lock_miss_full 内一处(原三处各写各的)',
   len(_n_flat) == 1, _n_flat)
ck('C7 放手门两个出口都改调唯一判据(等价, 只是不再重复表达式)',
   CC.count('self._lock_miss_full()') == 2, CC.count('self._lock_miss_full()'))

print('\n===== 失败 %d 项 =====' % len(FAIL))
for _f in FAIL:
    print('  FAIL -> %s' % _f)
print('PASS=%d FAIL=%d' % (PASS, len(FAIL)))
sys.exit(1 if FAIL else 0)
