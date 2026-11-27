# -*- coding: utf-8 -*-
"""L2 卷: 攻击前转向一次(2026-11-27 用户定稿, 角色方向模块暂停使用)

用户口径原文:
  「同向攻击不用多次转向, 不同方向攻击才转向」
  「按一次60MS的方向键再开始攻击, 不是同时按」
  「一直打右边也不需要重新按」
  「脸撞不歪的, 也不用去记了, 只要人和怪的方向没有变化, 就第一次按一次转向, 后面就不按了」
  「攻击前一次按 60-75MS 内的随机值」
  「60MS 抢不走的...会被抢走的是你一直压着不松」→ 巡路侧不加让位闸

验证等级: L2 —— 从 dt_main.py 抠出【真源码】整段 exec, 喂真常量/真时序, 不是抄写断言。
运行: & G:\conda\envs\yolo26\python.exe -X utf8 _dev\_v_atk_turn_once_l2.py
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DT = os.path.join(ROOT, 'dt_main.py')

R_OK = []
R_BAD = []


def ck(name, cond, got=None):
    if cond:
        R_OK.append(name)
    else:
        R_BAD.append('%s  得到=%r' % (name, got))
        print('  FAIL  %s  得到=%r' % (name, got))


SRC = io.open(DT, encoding='utf-8').read()
LINES = SRC.split('\n')

# ---------------- 抠真函数体 ----------------
i0 = None
for i, ln in enumerate(LINES):
    if ln.startswith('    def _attack_micro_move('):
        i0 = i
        break
ck('A0 找到 _attack_micro_move', i0 is not None, i0)
if i0 is None:
    print('===== 抠函数失败, 终止 =====')
    sys.exit(1)

i1 = i0 + 1
while i1 < len(LINES):
    s = LINES[i1]
    if s.startswith('    def ') or s.startswith('    class '):
        break
    if s.strip() and not s.startswith(' ') is False and re.match(r'^    # =+ 自动捡物', s):
        break
    i1 += 1
BODY = '\n'.join(LINES[i0:i1])
ck('A1 抠到的确是本函数(含签名)', BODY.startswith('    def _attack_micro_move'), BODY[:40])
ck('A2 函数体非空且>30行', len(BODY.split('\n')) > 30, len(BODY.split('\n')))

import textwrap  # noqa: E402
CODE = textwrap.dedent(BODY)

# ---------------- 源码钉: 旧判决口必须断干净 ----------------
ck('A3 不再调 should_turn', 'should_turn(' not in CODE)
ck('A4 不再调 set_target', 'set_target(' not in CODE)
ck('A5 不再调 vk_of', 'vk_of(' not in CODE)
ck('A6 不再吃 turning()', '.turning()' not in CODE)
ck('A7 按压时长吃 ATTACK_FACE_HOLD_MS(唯一尺)', 'random.randint(*ATTACK_FACE_HOLD_MS)' in CODE)
ck('A8 死区吃 ATTACK_NO_TURN_PX(现成15)', 'ATTACK_NO_TURN_PX' in CODE)
ck('A9 记忆账唯一=_atk_side_last(写一次)', CODE.count('self._atk_side_last = ') == 1,
   CODE.count('self._atk_side_last = '))
# ★[2026-11-28 兜底腿同步] A9 只数本函数体内, 管不到全工程: 兜底腿的复位口是第二个合法写点,
#   所以再加一把全工程尺, 并钉死"清账口只有一个函数"—— 否则哪天又冒出第三个 =0 也照绿。
ck('A9b 全工程记忆账写点恰为2处(前摇支记账 + 唯一复位口清账), 不留第三处',
   len(re.findall(r'self\._atk_side_last\s*=', SRC)) == 2,
   re.findall(r'self\._atk_side_last\s*=\s*[^=\n]{1,12}', SRC))
_zero_w = []
_p = 0
while True:
    _j = SRC.find('self._atk_side_last = 0', _p)
    if _j < 0:
        break
    _h = SRC.rfind('\n    def ', 0, _j)
    _m = re.match(r'\n    def (\w+)', SRC[_h:])
    _zero_w.append(_m.group(1) if _m else '?')
    _p = _j + 1
ck('A9c 把账清成0的地方只有 _face_fix_reset 一个函数(清账口唯一, 旁路不许直接清)',
   set(_zero_w) == {'_face_fix_reset'}, _zero_w)
ck('A9d 复位口本身只定义一次(不留第二个清账入口)',
   len(re.findall(r'def _face_fix_reset\(self', SRC)) == 1, '')
ck('A9e 监测/登记这两条旁路都没直接写账(置令-消费分家, 驱动权仍唯一)',
   'self._atk_side_last' not in io.open(os.path.join(ROOT, 'unstick_mod.py'), encoding='utf-8').read()
   and SRC.count('self._atk_side_last = ') == 2, '')
ck('A10 旧名 _atk_face_side 已无残留', '_atk_face_side' not in CODE)
ck('A11 松键交主循环唯一松键口(不自松)', '_combat_timed_keys.append' in CODE)
ck('A12 按下前关攻击', 'self._set_atk_mod(False' in CODE)
ck('A13 到点后开回攻击(关了有人开)', 'self._set_atk_mod(True' in CODE)
ck('A14 转向前松攻击', '_release_atk_hold(force=True)' in CODE)
ck('A15 转向前松左右', '_release_combat_move()' in CODE)
# 顺序钉 ★2026-11-27晚改口径: 旧三条钉的前提是【同一帧里先松后按】, 用户实测后定稿改为
#   四拍(松在第1拍, 按在第3拍, 中间隔 30ms 静置)→ 文本先后失去意义。改钉下面三条,
#   语义比旧的更强: 第1拍绝不发键 + 发键点唯一 + 前摇支不被贴身门绕过。
#   "松与按真的隔了 30ms"这件事由真跑侧 B1/B5 的时刻表来钉, 不靠文本位置。
_seg1 = CODE[CODE.find("# ★[2026-11-27晚用户定稿·第1拍]"):]
_i_send = CODE.find('self._send_win_key(_vk, keyup=False)')
ck('A16 第1拍支内不发方向键(松与按绝不同帧=四拍的根)', '_send_win_key' not in _seg1, _seg1[:60])
ck('A17 第1拍支内确实停了攻击并松了攻击/左右键(停手腿没缺)',
   all(x in _seg1 for x in ('_set_atk_mod(False', '_release_atk_hold(', '_release_combat_move()')), '')
ck('A18 发键点全函数唯一(不存在第二处"顺手补按")',
   CODE.count('self._send_win_key(_vk, keyup=False)') == 1, CODE.count('self._send_win_key(_vk, keyup=False)'))
ck('A19 前摇支排在主链贴身死区门之前(否则静置期被绕过=白等30ms)',
   0 <= CODE.find('_pre_until = getattr') < CODE.find('<= ATTACK_NO_TURN_PX:',
                                                       CODE.find('_fire_at = getattr')), '')

# ---------------- 真跑: 装一个假 self 喂时序 ----------------
VK_LEFT, VK_RIGHT = 0x25, 0x27
ATTACK_NO_TURN_PX = 15
ATTACK_FACE_HOLD_MS = (65, 75)          # ★2026-11-27 用户「65-75内的随机时间」
ATTACK_FACE_SETTLE_MS = 30              # ★2026-11-27晚 用户「+30MS后+再开攻击」(覆盖当日白天定稿的20)
ATTACK_FACE_PRE_LAG_MS = 30             # ★2026-11-27晚 用户「先停止攻击并松攻击键+30MS后+转向」(第2拍静置)
# 手抄值一旦与盘上脱钩, 卷会绿着放行错代码(章程第22条实证)。故先拿盘上真值对账再继续。
_d = re.search(r'^ATTACK_FACE_PRE_LAG_MS\s*=\s*(\d+)', SRC, re.M)
_e = re.search(r'^ATTACK_FACE_SETTLE_MS\s*=\s*(\d+)', SRC, re.M)
_f2 = re.search(r'^ATTACK_FACE_HOLD_MS\s*=\s*\((\d+),\s*(\d+)\)', SRC, re.M)
ck('K1 卷内手抄 PRE_LAG 与盘上一致', bool(_d) and int(_d.group(1)) == ATTACK_FACE_PRE_LAG_MS,
   (_d.group(1) if _d else None, ATTACK_FACE_PRE_LAG_MS))
ck('K2 卷内手抄 SETTLE 与盘上一致(盘上已改30, 卷不许还留20)',
   bool(_e) and int(_e.group(1)) == ATTACK_FACE_SETTLE_MS, (_e.group(1) if _e else None))
ck('K3 卷内手抄 HOLD 区间与盘上一致',
   bool(_f2) and (int(_f2.group(1)), int(_f2.group(2))) == ATTACK_FACE_HOLD_MS, '')


class FakeRng(object):
    def __init__(self, fixed=70):
        self.fixed = fixed
        self.calls = []

    def randint(self, a, b):
        self.calls.append((a, b))
        return self.fixed


class FakeRD(object):
    def word_of(self, d):
        return {1: '右右右右', -1: '左左左左'}.get(int(d), '未知未知')


class Host(object):
    def __init__(self, rng):
        self._random = rng
        self._atk_mod_on = True
        self._combat_timed_keys = []
        self._role_dir = FakeRD()
        self._sent = []          # [(vk, keyup)]
        self._mod_log = []       # [(bool, why)]
        self._released_move = 0
        self._released_atk = 0
        self._roam_rel = []
        self._ulog_calls = []
        self._post_strike_hold_until = 0
        # ★2026-11-27晚 补齐与真类同源的初值: 缺了它们, "第1拍不记账/不起按压账"会被 getattr
        #   读成 None 而误判成代码坏(真 dt_main 构造里这几笔都是有初值的)。
        self._atk_side_last = 0
        self._atk_face_flip_until = 0
        self._atk_face_fire_at = 0
        self._atk_face_pre_until = 0
        self._debug_lines = []

    def _set_atk_mod(self, on, why=''):
        self._atk_mod_on = bool(on)
        self._mod_log.append((bool(on), why))

    def _release_atk_hold(self, force=False):
        self._released_atk += 1

    def _release_combat_move(self):
        self._released_move += 1

    def _roam_exec_release(self, why=None):
        self._roam_rel.append(why)

    def _send_win_key(self, vk, keyup=False):
        self._sent.append((int(vk), bool(keyup)))

    def _ulog(self, *a, **k):
        self._ulog_calls.append(a)

    def _debug_log(self, *a, **k):
        self._debug_lines.append((a[0] % a[1:] if len(a) > 1 else a[0]))


def build(rng):
    LOG = []
    ns = {
        'ATTACK_NO_TURN_PX': ATTACK_NO_TURN_PX,
        'ATTACK_FACE_HOLD_MS': ATTACK_FACE_HOLD_MS,
        'ATTACK_FACE_SETTLE_MS': ATTACK_FACE_SETTLE_MS,
        'ATTACK_FACE_PRE_LAG_MS': ATTACK_FACE_PRE_LAG_MS,
        'VK_LEFT': VK_LEFT,
        'VK_RIGHT': VK_RIGHT,
        'random': rng,
        # dt_main 里 _debug_log 是【模块级函数】(非 self 方法), 真函数体裸名调用 → 必须注入,
        #   否则 NameError。留 LOG 以便钉日志文案与判据同步。
        '_debug_log': lambda *a, **k: LOG.append((a[0] % a[1:]) if len(a) > 1 else a[0]),
    }
    exec(compile(CODE, '<dt_main _attack_micro_move>', 'exec'), ns)
    fn = ns['_attack_micro_move']
    ns['_LOG'] = LOG

    def call(h, t_cx, px, now):
        h._cap_log = LOG
        return fn(h, t_cx, px, now)
    call.LOG = LOG
    return call


rng = FakeRng(70)
call = build(rng)

T0 = 1000000.0
h = Host(rng)

# B1 首次(记忆0) 怪在人右 100px → 应发一次右键、本帧不出手、关攻击
# ★2026-11-27晚 用户定稿四拍「先停止攻击并松攻击键+30MS后+转向+30MS后+再开攻击」,
#   并追加「每交攻击换向都按这个来」。旧卷 B1~B5 是按【同帧发键+落定20】的裸数字写死的,
#   现改成按时刻表驱动(数值全走变量), 以后再改尺不用回来改卷。
PRE = ATTACK_FACE_PRE_LAG_MS      # 第2拍 静置 30ms
SET = ATTACK_FACE_SETTLE_MS       # 第4拍 落定 30ms
FLIP = rng.fixed                   # FakeRng 恒定的按压时长(第3拍 65~75 中的定值)
r = call(h, 800, 700, T0)
ck('B1 首次换侧: 本帧不出手', r is True, r)
ck('B1b 第1拍【不按键】(旧口径同帧按=被攻击后摇吃掉, 用户实测后定为四拍)', h._sent == [], h._sent)
ck('B1c 攻击模块已关', h._atk_mod_on is False, h._atk_mod_on)
ck('B1d 松攻击1次', h._released_atk == 1, h._released_atk)
ck('B1e 松左右1次', h._released_move == 1, h._released_move)
ck('B1f 松巡路1次', len(h._roam_rel) == 1, h._roam_rel)
ck('B1g 记忆账第1拍不记(账=真按过这个方向, 不是"打算按")', getattr(h, '_atk_side_last', None) == 0,
   getattr(h, '_atk_side_last', None))
ck('B1h 第1拍还没吃按压时长尺(发键那一拍才吃)', rng.calls == [], rng.calls)
ck('B1i0 前摇账=T0+30', getattr(h, '_atk_face_pre_until', 0) == T0 + PRE,
   getattr(h, '_atk_face_pre_until', None))
ck('B1i1 第1拍不留按压/落定残账(旧账到点会放行=并按)',
   getattr(h, '_atk_face_flip_until', 0) == 0 and getattr(h, '_atk_face_fire_at', 0) == 0, '')
r = call(h, 800, 700, T0 + PRE - 1)
ck('B1m 静置差1ms: 仍不发键不出手(前摇未满不抢跑)', r is True and h._sent == [], (r, h._sent))
r = call(h, 800, 700, T0 + PRE)
ck('B1n 第3拍(静置到点)才发 VK_RIGHT', h._sent == [(VK_RIGHT, False)], h._sent)
ck('B1o 第3拍仍不出手', r is True, r)
ck('B1p 记忆账在发键这一帧翻成右', getattr(h, '_atk_side_last', None) == 1,
   getattr(h, '_atk_side_last', None))
ck('B1q 按压时长取自(65,75)区间', rng.calls[-1:] == [(65, 75)], rng.calls[-1:])
_fu = getattr(h, '_atk_face_flip_until', 0)
ck('B1i flip_until=按下+70(按下时刻=T0+30)', _fu == T0 + PRE + FLIP, _fu)
ck('B1j 定时松键账与 flip_until 同刻', h._combat_timed_keys == [(VK_RIGHT, T0 + PRE + FLIP)],
   h._combat_timed_keys)

# B2 按着期间再调 → 仍不出手, 且不重复发键
n_before = len(h._sent)
for k in range(1, 5):
    rr = call(h, 800, 700, T0 + PRE + k * 10)     # 按压期: T0+40..T0+70 (< T0+100 到点)
ck('B2 按压期间持续不出手', rr is True, rr)
ck('B2b 按压期间不重复发键', len(h._sent) == n_before, h._sent)

# B3 到点那一帧 → 只起落定账, 本帧【仍不出手】、攻击【仍关着】
#   ★2026-11-27 用户「按压完后 20MS后再接攻击」: 真机 20:48:15 松手后 6ms 就按攻击 = 空打暴增根因。
#   ★同日 23:5x 用户把落定收进四拍改成 30ms「+30MS后+再开攻击」, 本段值走 SET 变量。
n_before = len(h._sent)
r = call(h, 800, 700, T0 + PRE + FLIP)
ck('B3 到点帧: 仍不出手(落定中)', r is True, r)
ck('B3b 到点帧: 攻击模块还没开回', h._atk_mod_on is False, h._atk_mod_on)
ck('B3c 到点帧: flip_until 已清0', getattr(h, '_atk_face_flip_until', -1) == 0,
   getattr(h, '_atk_face_flip_until', None))
ck('B3d 到点帧: fire_at=到点+落定30', getattr(h, '_atk_face_fire_at', 0) == T0 + PRE + FLIP + SET,
   getattr(h, '_atk_face_fire_at', None))
ck('B3e 到点帧: 没有再发一次方向键', len(h._sent) == n_before, h._sent)
r = call(h, 800, 700, T0 + PRE + FLIP + SET - 1)
ck('B3f 落定差1ms: 仍不出手', r is True, r)
ck('B3g 落定未满: 攻击仍关着', h._atk_mod_on is False, h._atk_mod_on)
r = call(h, 800, 700, T0 + PRE + FLIP + SET)
ck('B3h 落定到点(30ms): 允许出手', r is False, r)
ck('B3h2 出手距第1拍整条 = 30+按压70+30(用户四拍总时长)',
   (T0 + PRE + FLIP + SET) - T0 == PRE + FLIP + SET, PRE + FLIP + SET)
ck('B3i 落定到点: 攻击模块开回', h._atk_mod_on is True, h._atk_mod_on)
ck('B3j 落定到点: fire_at 已清0', getattr(h, '_atk_face_fire_at', -1) == 0,
   getattr(h, '_atk_face_fire_at', None))
ck('B3k 落定到点: 不重复发方向键', len(h._sent) == n_before, len(h._sent))
ck('B3l 收尾日志与判据同步(含落定30ms, 文案不许还留20)', any('落定30ms' in x for x in call.LOG),
   [x for x in call.LOG if '朝向收尾' in x])

# B4 之后一直打右边 → 永不重按(用户「一直打右边也不需要重新按」)
n_before = len(h._sent)
seq = [call(h, 800, 700, T0 + 200 + k * 50) for k in range(6)]
ck('B4 同向连续6帧全部直接出手', all(x is False for x in seq), seq)
ck('B4b 同向期间零次发键', len(h._sent) == n_before, len(h._sent) - n_before)
ck('B4c 同向期间不关攻击', h._atk_mod_on is True, h._atk_mod_on)

# B5 换到左侧 → 再按一次
_T5 = T0 + 600
r = call(h, 600, 700, _T5)
ck('B5 换侧第1拍: 本帧不出手', r is True, r)
ck('B5b 换侧第1拍不按键(四拍: 每交攻击换向都先站30ms)', len(h._sent) == n_before + 0, h._sent)
ck('B5b2 前摇账已起', getattr(h, '_atk_face_pre_until', 0) == _T5 + PRE,
   getattr(h, '_atk_face_pre_until', None))
ck('B5b3 这一拍把攻击关了(停攻击)', h._atk_mod_on is False, h._atk_mod_on)
r = call(h, 600, 700, _T5 + PRE)
ck('B5c 静置到点才新增一次发键', len(h._sent) == n_before + 1, len(h._sent))
ck('B5b4 发的是 VK_LEFT', h._sent[-1] == (VK_LEFT, False), h._sent[-1])
ck('B5d 记忆账翻成左(-1)', h._atk_side_last == -1, h._atk_side_last)
_fu5 = getattr(h, '_atk_face_flip_until', 0)
r = call(h, 600, 700, _fu5)
ck('B5e 按压到点帧: 仍不出手(进落定)', r is True, r)
ck('B5e2 换侧后 fire_at 已起账', getattr(h, '_atk_face_fire_at', 0) == _fu5 + SET,
   getattr(h, '_atk_face_fire_at', None))
r = call(h, 600, 700, _fu5 + SET)
ck('B5e3 落定到点: 出手', r is False, r)
r = call(h, 600, 700, _fu5 + SET + 9)
ck('B5f 之后打左侧不重按', r is False and len(h._sent) == n_before + 1, (r, len(h._sent)))

# B6 死区: |X差|<=15 → 当正面直接打, 既不按也不改账
h2 = Host(rng)
# ★四拍版推进: 第1拍停手 → +30 发键 → 按压70 → 落定30 → 常态"同向直接打"
call(h2, 800, 700, T0)                        # 第1拍: 只停手不发键
call(h2, 800, 700, T0 + PRE)                  # 第3拍: 发 VK_RIGHT, flip_until=T0+PRE+FLIP
call(h2, 800, 700, T0 + PRE + FLIP)           # 按压到点: 起落定账 fire_at=+SET
call(h2, 800, 700, T0 + PRE + FLIP + SET)     # 落定到点: 攻击开回并出手
ck('B6a0 准备序列走完: 账全清且已按过一次',
   getattr(h2, '_atk_face_flip_until', -1) == 0 and getattr(h2, '_atk_face_fire_at', -1) == 0
   and getattr(h2, '_atk_face_pre_until', -1) == 0 and h2._sent == [(VK_RIGHT, False)],
   (h2._sent, h2._atk_face_flip_until, h2._atk_face_fire_at, h2._atk_face_pre_until))
ck('B6a1 准备序列走完: 记忆账=右 且攻击开回',
   h2._atk_side_last == 1 and h2._atk_mod_on is True, (h2._atk_side_last, h2._atk_mod_on))
n_before = len(h2._sent)
r = call(h2, 700 + 15, 700, T0 + 200)      # X差正好15 → 死区内(<=)
ck('B6 死区内(=15px): 直接出手', r is False, r)
r = call(h2, 700 - 15, 700, T0 + 260)      # 左侧15px 也在死区
ck('B6b 死区内另一侧(=-15px): 直接出手', r is False, r)
ck('B6c 死区内不发键', len(h2._sent) == n_before, len(h2._sent))
ck('B6d 死区内不改记忆账(仍=右)', h2._atk_side_last == 1, h2._atk_side_last)
ck('B6e 死区内不关攻击', h2._atk_mod_on is True, h2._atk_mod_on)

# B7 出死区立刻该按: 16px
r = call(h2, 700 + 16, 700, T0 + 320)
ck('B7 16px(出死区,同向): 不按', r is False, r)
_T7 = T0 + 380
r = call(h2, 700 - 16, 700, _T7)
ck('B7b -16px(出死区,换侧): 第1拍不出手', r is True, r)
ck('B7b2 第1拍不发键(四拍同款)', h2._sent == [(VK_RIGHT, False)], h2._sent)
ck('B7c 换侧第1拍【不翻记忆账】(账=真按过, 提前记=死锁永不重试的老根)',
   h2._atk_side_last == 1, h2._atk_side_last)
call(h2, 700 - 16, 700, _T7 + PRE)
ck('B7c2 静置到点才发左键并把账翻成左(-1)',
   h2._sent[-1] == (VK_LEFT, False) and h2._atk_side_last == -1, (h2._sent[-1], h2._atk_side_last))

# B8 记忆初值0 + 怪在左 → 首次也要按
h3 = Host(rng)
r = call(h3, 500, 700, T0)
ck('B8 首次且怪在左: 第1拍只停手不发键', r is True and h3._sent == [], (r, h3._sent))
call(h3, 500, 700, T0 + PRE)
ck('B8b 静置到点才按一次 VK_LEFT', h3._sent == [(VK_LEFT, False)], h3._sent)

# B9 松键账与按压时长同尺(到点自动抬, 不靠本函数自己松)
h4 = Host(FakeRng(65))
c2 = build(h4._random)
c2(h4, 900, 700, T0)
ck('B9a 第1拍不发键(换一套 rng 也走四拍, 说明四拍不依赖随机值)', h4._sent == [], h4._sent)
c2(h4, 900, 700, T0 + ATTACK_FACE_PRE_LAG_MS)
ck('B9 随机取到65时 flip_until=按下+65',
   h4._atk_face_flip_until == T0 + ATTACK_FACE_PRE_LAG_MS + 65, h4._atk_face_flip_until)
ck('B9b 定时松键同刻(唯一松键口负责抬)',
   h4._combat_timed_keys == [(VK_RIGHT, T0 + ATTACK_FACE_PRE_LAG_MS + 65)], h4._combat_timed_keys)
ck('B9c 本帧没有自行松键', all(up is False for _, up in h4._sent), h4._sent)

# ---------------- D组 2026-11-27 时序重排 + 晚四拍(前摇30/落定30) 源码钉 ----------------
# ★_i_dead 取【主链】死区门(= 落定门之后第一处), 不能用 find() 取第一处:
#   四拍在前摇支里也有一道"静置期怪走到贴脸"的复核门, 取第一处会把钉歪成"前摇支在死区门之后"。
_i_flip = CODE.find('if now < _flip_until:')
_i_fire = CODE.find("_fire_at = getattr(self, '_atk_face_fire_at', 0)")
_i_pre = CODE.find('_pre_until = getattr')
_i_dead = CODE.find('<= ATTACK_NO_TURN_PX:', _i_fire)
_i_hold = CODE.find("'_post_strike_hold_until'")
_i_same = CODE.find("_side == getattr(self, '_atk_side_last'")
ck('D1 落定支存在: fire_at = now + ATTACK_FACE_SETTLE_MS',
   '_atk_face_fire_at = now + ATTACK_FACE_SETTLE_MS' in CODE)
ck('D2 门次序: 按压门在死区门之前(按压期不被贴身门绕过)', 0 <= _i_flip < _i_dead, (_i_flip, _i_dead))
ck('D3 门次序: 落定门在主链死区门之前(30ms不被贴身门绕过)', 0 <= _i_fire < _i_dead, (_i_fire, _i_dead))
ck('D16 门次序: 前摇支排在落定门与主链死区门之前(否则静置30ms被绕过=白等)',
   0 <= _i_pre < _i_fire < _i_dead, (_i_pre, _i_fire, _i_dead))
ck('D4 门次序: 落定门在静置门之前', 0 <= _i_fire < _i_hold, (_i_fire, _i_hold))
ck('D5 门次序: 主链死区门仍在同向豁免之前(判据本身未动)', 0 <= _i_dead < _i_same, (_i_dead, _i_same))
ck('D5b "当帧现算方位"这一表达式只有一份写法, 且前摇支与同向豁免共用(不另起一套)',
   CODE.count('_side = 1 if float(t_cx) > float(px) else -1') == 2, CODE.count('_side = 1 if float(t_cx) > float(px) else -1'))
_seg_tp = CODE[CODE.find('if _flip_until:'):_i_pre]
assert CODE.find('if _flip_until:') >= 0 and _i_pre > CODE.find('if _flip_until:'), '到点支界标取错'
ck('D6 到点支只起落定账: 不开攻击、不放行出手(无 return False)',
   '_set_atk_mod(True' not in _seg_tp and 'return False' not in _seg_tp
   and 'return True' in _seg_tp and '_atk_face_fire_at = now + ATTACK_FACE_SETTLE_MS' in _seg_tp,
   _seg_tp.strip()[-90:])
ck('D7 落定到点才开攻击模块', CODE.find("_set_atk_mod(True, '转向完成')") > _i_fire,
   (CODE.find("_set_atk_mod(True, '转向完成')"), _i_fire))
_i_clr = CODE.find('self._atk_face_fire_at = 0\n        _flip = ')
ck('D8 换侧按压前先清 fire_at 残账(防并按)', _i_clr >= 0 or CODE.count("self._atk_face_fire_at = 0") >= 2,
   CODE.count("self._atk_face_fire_at = 0"))
_send = CODE.find('self._send_win_key(_vk, keyup=False)')
ck('D9 清 fire_at 在按下方向键之前', 0 <= CODE.rfind('self._atk_face_fire_at = 0', 0, _send) < _send)
ck('D10 唯一定义: dt_main 里 SETTLE 只定义一次', SRC.count('ATTACK_FACE_SETTLE_MS = ') == 1)
ck('D11 唯一尺值=30(用户当晚四拍覆盖当日白天的20)', 'ATTACK_FACE_SETTLE_MS = 30' in SRC)
ck('D17 前摇尺=30 且全工程只定义一次', SRC.count('ATTACK_FACE_PRE_LAG_MS = 30') == 1, '')
ck('D18 前摇尺没有第二把(代码里不引 role_direction 那把50)', 'TURN_ATK_LAG_MS' not in CODE, '')
ck('D19 第1拍支内不发键(源码侧再钉一次, 与真跑 B1b/B5b 同口径)',
   '_send_win_key' not in CODE[CODE.find('# ★[2026-11-27晚用户定稿·第1拍]'):], '')
ck('D12 HOLD 值已收到(65,75)', 'ATTACK_FACE_HOLD_MS = (65, 75)' in SRC)
ck('D13 旧值(60,75)全工程无残留', '(60, 75)' not in SRC and '(60,75)' not in SRC)
ck('D14 旧收尾文案已换(日志与判据同步)', '方向键到点已松' not in SRC)
ck('D15 未点名模块未被顺手改: 原地打怪尺仍(60,70)', 'INPLACE_FACE_FLIP_MS = (60, 70)' in SRC)

# ---------------- 全工程口径复查 ----------------
ck('C1 dt_main 里 should_turn 调用=0', 'self._role_dir.should_turn(' not in SRC)
ck('C2 dt_main 里 set_target 调用=0', 'self._role_dir.set_target(' not in SRC)
ck('C3 dt_main 里 vk_of 调用=0', 'self._role_dir.vk_of(' not in SRC)
ck('C4 dt_main 里 _turn_key_vk 已整删(不留死账)', '_turn_key_vk' not in SRC)
ck('C5 巡怪闸吃 flip_until', "_atk_face_flip_until', 0))" in SRC)
n_2 = SRC.count('random.randint(*ATTACK_FACE_HOLD_MS)')
ck('C6 按压时长两处引用同一把尺', n_2 == 2, n_2)
n_in = len(re.findall(r'random\.randint\(\*INPLACE_FACE_FLIP_MS\)', SRC))
ck('C7 原地打怪的尺未被攻击链抢用(仍3处)', n_in == 3, n_in)

print('\n===== 攻击前转向一次 L2: %d 项, 失败 %d =====' % (len(R_OK) + len(R_BAD), len(R_BAD)))
sys.exit(1 if R_BAD else 0)
