# -*- coding: utf-8 -*-
"""自动加药总开关 L2 专卷  [2026-11-27用户定稿"要勾选了才生效，不勾选不管运行和不运行都不生效"]

口径（三条钉死）：
  A. 「启用自动吃药」不勾选时，HP/MP 自动吃药 与 药品1-5定时按键 两条发键路径【一步都不进】；
     且与 self._running 无关 —— 运行中、没运行，一律不生效。
  B. 缺省必须是关：引擎初值、potion_gate.json 读盘缺省、面板勾选框初值 三处全 False。
  C. 两条路径吃【同一个属性名】(同口径唯一)，且这面旗排在各自函数体的第一道门
     （不许排在 _running/_game_ready 之后，否则关着还在扫画面/读配置）。
  D. 反向不误伤：勾选后原有 _running / _game_ready / 回放让路 三道门一条没少。

手法：从盘上源码切出两个函数头部真码绑桩跑；越过总开关门就抛 Hit，据此判"进没进"。
"""
import os
import re
import sys
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def _slim(s, n=170):
    s = " ".join(str(s).split())
    return s[:n]


def check(name, cond, detail=''):
    if cond:
        print('  [PASS] %s' % name)
    else:
        print('  [FAIL] %s  %s' % (name, _slim(detail)))
        FAILS.append(name)


SRC = open(os.path.join(ROOT, 'dt_main.py'), 'r', encoding='utf-8').read()
PSRC = open(os.path.join(ROOT, 'ui_pages', 'potion.py'), 'r', encoding='utf-8').read()


class Hit(Exception):
    """越过了总开关门：说明这道门没拦住。"""


def slice_fn(def_marker, stop_marker, include_stop=False):
    i = SRC.index(def_marker)
    j = SRC.index(stop_marker, i)
    blk = SRC[i:(j + len(stop_marker))] if include_stop else SRC[i:j]
    return textwrap.dedent(blk)


# ---------- 切真码 ----------
# HP/MP 自动吃药：切到第一道门之后紧邻的 _pot_enabled_prev 读写段（桩里读它就抛）
AUTO_BLK = slice_fn('    def _check_auto_potion(self):',
                    'self._pot_enabled_prev = True', True)
# 药品1-5：切到 cfg = self._get_potion_config()（桩里调它就抛）
TIMED_BLK = slice_fn('    def _check_timed_potions(self):',
                     'cfg = self._get_potion_config()', True)


def build(blk, cls_name, pot_enabled_probe):
    ns = {'time': __import__('time'), 'random': __import__('random')}
    exec(compile(blk, '<sliced>', 'exec'), ns)
    fn = ns[cls_name] if cls_name in ns else None
    return fn


def make_stub(fn_timed, fn_auto, enabled, running, ready, al=False):
    """造一个最小宿主：越过总开关门即抛 Hit。"""

    class Stub(object):
        def __init__(self):
            self._auto_potion_enabled = enabled
            self._running = running
            self._game_ready = lambda *a, **k: ready
            self._al_running = al
            self._al_typing = False
            self.entered = []

        # --- 越过 timed 总开关门的探针 ---
        def _get_potion_config(self):
            self.entered.append('timed_cfg')
            raise Hit('timed 越过了总开关门，进到读药品配置')

        # --- 越过 auto 总开关门的探针：_pot_enabled_prev 用 property 读取即抛 ---
        @property
        def _pot_enabled_prev(self):
            self.entered.append('auto_scan')
            raise Hit('auto 越过了总开关门，进到血条/标志扫描段')

        def _add_log(self, *a, **k):
            pass

    s = Stub()
    s._timed = lambda: fn_timed(s)
    s._auto = lambda: fn_auto(s)
    return s


def run(path, s):
    """返回 ('blocked'|'entered'|'err', msg)"""
    try:
        (s._timed if path == 'timed' else s._auto)()
        return ('blocked', '没进门(正常返回)')
    except Hit as e:
        return ('entered', str(e))
    except Exception as e:
        return ('err', '%s: %s' % (type(e).__name__, e))


# ================= A组：不勾选一律不生效（与运行态无关） =================
fn_a = None
fn_t = None
_ns_a = {'time': __import__('time'), 'random': __import__('random')}
exec(compile(AUTO_BLK, '<auto>', 'exec'), _ns_a)
_ns_t = {'time': __import__('time'), 'random': __import__('random')}
exec(compile(TIMED_BLK, '<timed>', 'exec'), _ns_t)
fn_a = _ns_a['_check_auto_potion']
fn_t = _ns_t['_check_timed_potions']

for running in (False, True):
    for ready in (False, True):
        for al in (False, True):
            tag = 'running=%s ready=%s al=%s' % (running, ready, al)
            for path, fn in (('auto', fn_a), ('timed', fn_t)):
                s = make_stub(fn_t, fn_a, False, running, ready, al)
                st, msg = run(path, s)
                check('A 不勾选不发键 %s/%s (%s)' % (path, st, tag), st == 'blocked', msg)

# ================= B组：缺省全 False =================
check('B1 引擎初值 False',
      re.search(r'self\._auto_potion_enabled\s*=\s*False', SRC) is not None,
      'dt_main 里 _auto_potion_enabled 初值不是 False')
check('B2 读盘缺省 get("auto", False)',
      SRC.count('get("auto", False)') >= 1 and SRC.count('get("auto", True)') == 0,
      '仍有 get("auto", True) 缺省开')
check('B3 面板勾选框初值 False',
      re.search(r'_auto_potion_enabled",\s*True', PSRC) is None
      and re.search(r'_auto_potion_enabled",\s*False', PSRC) is not None,
      'potion.py 勾选框缺省仍为 True')
check('B4 全工程无 _auto_potion_enabled = True 残留',
      re.search(r'self\._auto_potion_enabled\s*=\s*True', SRC) is None, '有回潮')

# ================= C组：同口径唯一 + 门排第一道 =================
_reads = re.findall(r'getattr\(self,\s*"_auto_potion_enabled",\s*(True|False)\)', SRC)
check('C1 两条路径吃同一属性名', len(_reads) == 2 and set(_reads) == {'False'},
      '读到 %r，应为 2 处且全 False' % (_reads,))
check('C2 auto 门在函数体第一道',
      AUTO_BLK.index('_auto_potion_enabled') < AUTO_BLK.index('_pot_enabled_prev'),
      'auto 的旗标没排在最前')
check('C3 timed 门在 _running 之前(关着不扫画面)',
      TIMED_BLK.index('_auto_potion_enabled') < TIMED_BLK.index('self._running'),
      'timed 的旗标排在 _running 之后')
check('C4 旧文案"点运行才生效"在加药处已绝迹',
      '点运行才生效' not in SRC, '仍有残留')

# ================= D组：勾选后原有三道门不误伤 =================
s = make_stub(fn_t, fn_a, True, False, True)      # 开 + 未运行
st, msg = run('timed', s)
check('D1 勾选后仍要"运行"才发键', st == 'blocked', msg)
s = make_stub(fn_t, fn_a, True, True, False)      # 开 + 运行 + 画面没就绪
st, msg = run('timed', s)
check('D2 勾选后仍要画面就绪', st == 'blocked', msg)
s = make_stub(fn_t, fn_a, True, True, True, al=True)   # 开 + 回放中
st, msg = run('timed', s)
check('D3 勾选后回放期仍让路(不读配置)', st == 'blocked', msg)
s = make_stub(fn_t, fn_a, True, True, True)       # 开 + 运行 + 就绪 + 非回放
st, msg = run('timed', s)
check('D4 全条件满足时确实进得去', st == 'entered', '没进到读配置: %s' % msg)
s = make_stub(fn_t, fn_a, True, False, False)     # 开 + 未运行 → auto 该照扫(独立于运行态)
st, msg = run('auto', s)
check('D5 勾选后 HP/MP 保命仍独立于运行态存活', st == 'entered', msg)

print('\n失败 %d' % len(FAILS))
if FAILS:
    print('清单: ' + ', '.join(FAILS))
sys.exit(1 if FAILS else 0)
