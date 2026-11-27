# -*- coding: utf-8 -*-
"""[2026-11-27 ③-a] 包目标源统一成锁 —— 钉 combat_core 发包口与锚包口。

用户原话:「用改包发锁」(方案要求.txt 第2条)。
本卷只干一件事: 证明 _combat_decision_packet['target'] 从此【只来自锁】,
以及 dist 与 target 同源、只按水平X(全链一把尺, 不留第二套)。

覆盖:
  1 源码钉: 发包口有"有锁发锁/无锁兜底裸点"这一行, target/dist 都吃 _pkt_pt。
  2 行为(真片段 exec, 不抄判据):
     2a 锁与决策层裸点是两只 → target 必须等于锁(不是裸点)。
     2b 换锁被拦那帧(锁不动、裸点已换) → target 照发锁 = 换锁失败就不换目标。
     2c 丢锁当帧(锁=None) → target 回退裸点, 且绝不为 None(否则主线 :45805 解包炸)。
     2d dist = abs(target.X - px), 只按X; Y 差再大也不许进 dist。
     2e 锁点为浮点/整点混合 → 发出去是 int, 主线解包不炸。
  3 反向对照: 把 target 换回裸点 → 立刻不同号 = 证明"发锁"确由本笔带来, 非巧合。
  4 锚包口(:249)同一把尺 + 全文件把Y加进dist的写法残留=0。
"""
import io
import os
import re
import sys
import textwrap

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'combat_core.py')
FAILS = []


def chk(name, got, want):
    if got == want:
        print('  PASS %s: 得到=%r' % (name, got))
    else:
        print('  FAIL %s: 得到=%r 应为=%r' % (name, got, want))
        FAILS.append(name)


L = io.open(SRC, encoding='utf-8').read().split('\n')

print('== 1. 源码钉: 发包口只认锁 ==')
_i = [n for n, x in enumerate(L) if '_pkt_pt = self._b_lock if self._b_lock else _tgt' in x]
chk('1a 唯一取值行存在(有锁发锁/无锁兜底)', len(_i), 1)
i0 = _i[0]
seg = '\n'.join(L[i0:i0 + 30])
chk('1b target 吃 _pkt_pt', ("'target': _pkt_pt" in seg), True)
chk('1c dist 由同一个 _pkt_pt 现算', ("'dist': (abs(int(_pkt_pt[0]) - int(px)) if _pkt_pt else 0)" in seg), True)
chk('1d 旧写法"target: _tgt"已从发包口消失', ("'target': _tgt," in seg), False)
chk('1e 旧写法"dist: _dl.get"已从发包口消失', ("'dist': _dl.get('dist')" in seg), False)

print('== 2. 行为: 真片段 exec(不抄判据) ==')
# 片段 = 从取值行到字典闭合('t': time.time()) —— 盘上原文, 逐字执行
_j = next(n for n in range(i0, i0 + 40) if "'t': time.time()}" in L[n])
CHUNK = textwrap.dedent('\n'.join(L[i0:_j + 1]))


class FakeSelf(object):
    def __init__(self, lock):
        self._b_lock = lock
        self._combat_decision_packet = None


def run(lock, tgt, px, dl=None):
    import time as _t
    s = FakeSelf(lock)
    ns = {'self': s, '_tgt': tgt, 'px': px, 'time': _t,
          '_dl': dl if dl is not None else {'state': 'cast', 'tier': 'in', 'dist': 999,
                                            'cross_candidates': None, 'group': None,
                                            'alive': True, 'hp_confirmed': True},
          '_drop': False, '_new_target': False, '_has_dmg': True, '_attacked': True,
          '_in_skill': True, '_empty_monster': False}
    exec(compile(CHUNK, 'pkt', 'exec'), ns)
    return s._combat_decision_packet


LOCK = (1000, 520)        # 锁上那只(当贞最新)
BARE = (660, 300)         # 决策层这帧挑的另一只 + 它的旧dist=999
_r = run(LOCK, BARE, 800)
chk('2a 锁与裸点是两只 → 发锁', _r['target'], LOCK)
chk('2a2 包dist跟着锁现算(不再用裸点那只的999)', _r['dist'], 200)

_r2 = run(LOCK, (1300, 520), 800)
chk('2b 换锁被拦那帧 → target 照发锁(换锁失败就不换目标)', _r2['target'], LOCK)
chk('2b2 dist 也按锁算, 不按想换的那只', _r2['dist'], 200)

_r3 = run(None, BARE, 800)
chk('2c 丢锁当帧 → 回退裸点', _r3['target'], BARE)
chk('2c2 target 绝不为 None(护住主线解包)', (_r3['target'] is not None), True)

# 只按X: 锁与人 Y 差 900(明显别层), X 差 120 → dist 必须是 120, 不许把 Y 加进来
_r4 = run((920, 1420), BARE, 800)
chk('2d Y差900 也不进 dist(一把水平尺)', _r4['dist'], 120)

_r5 = run((1000.7, 520.3), BARE, 800)
chk('2e 浮点锁 → target 原样发、dist 取整不炸', (isinstance(_r5['dist'], int)), True)

print('== 3. 反向对照: 换回裸点立刻不同号 ==')
BAD = CHUNK.replace("'target': _pkt_pt", "'target': _tgt").replace(
    "'dist': (abs(int(_pkt_pt[0]) - int(px)) if _pkt_pt else 0)", "'dist': _dl.get('dist')")
import time as _T
s = FakeSelf(LOCK)
ns = {'self': s, '_tgt': BARE, 'px': 800, 'time': _T,
      '_dl': {'state': 'cast', 'tier': 'in', 'dist': 999, 'cross_candidates': None,
              'group': None, 'alive': True, 'hp_confirmed': True},
      '_drop': False, '_new_target': False, '_has_dmg': True, '_attacked': True,
      '_in_skill': True, '_empty_monster': False}
exec(compile(textwrap.dedent(BAD), 'bad', 'exec'), ns)
_old = s._combat_decision_packet
chk('3a 旧写法发出的是裸点(证明因果在本笔)', (_old['target'], _old['dist']), (BARE, 999))

print('== 4. 锚包口同一把尺 + 相加法残留 ==')
_a = [n for n, x in enumerate(L) if "'dist': abs(int(self._b_lock[0]) - int(ch[0]))," in x]
chk('4a 锚包口 dist 已收成只按X', len(_a), 1)
_resid = [n for n, x in enumerate(L)
          if re.search(r"'dist':\s*\(?abs\(.*?\)\s*\+\s*abs\(", x)]
chk('4b 全包 dist 把Y加进水平尺的写法残留', len(_resid), 0)
_resid2 = [n + 1 for n, x in enumerate(L) if '_b_lock[1]) - int(ch[1])' in x]
chk('4c 锚包旧的第二项(Y)已物理删除(不留注释尸体)', _resid2, [])

print('===== 结果: %d 项, 失败 %d =====' % (
    4 + 10 + 1 + 3, len(FAILS)))
if FAILS:
    print('失败项=' + repr(FAILS))
    sys.exit(1)
