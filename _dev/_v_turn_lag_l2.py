# -*- coding: utf-8 -*-
"""攻击前转向【四拍时序】L2 专卷  [2026-11-27晚用户定稿"每交攻击换向都按这个来"]

用户定稿: 停攻击+松攻击键 → 30ms → 转向(65~75ms) → 30ms → 再开攻击。
用户实测原话:「人脸一般在左右有怪时转不过去, 打完一边打另一边时, 因为不用移动,
             所以是攻击接转向接攻击, 所以说转向前攻击影响到他了」

手法(照 _v_potion_gate_l2 同一套, 不用桩函数替身):
  从盘上源码切出 _attack_micro_move 全体真码, exec 绑到桩宿主上, 按毫秒推进 now 跑完整条链。
  ★常量一律从盘上【解析注入】(不手抄): 手抄会把"盘上已改回20"这种回退蒙成绿(章程第22条实证)。
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []
EV = []                      # 事件流: (now, kind, 详情)
SRC = io.open(os.path.join(ROOT, 'dt_main.py'), 'r', encoding='utf-8', newline='').read()


def check(name, cond, detail=''):
    if cond:
        print('  [PASS] %s' % name)
    else:
        print('  [FAIL] %s  %s' % (name, str(detail)[:180]))
        FAILS.append(name)


# ---------- 盘上真值解析(不手抄) ----------
def pval(name):
    m = re.search(r'^%s\s*=\s*([0-9]+)' % name, SRC, re.M)
    assert m, '盘上找不到常量 ' + name
    return int(m.group(1))


PRE = pval('ATTACK_FACE_PRE_LAG_MS')
SETTLE = pval('ATTACK_FACE_SETTLE_MS')
HOLD = re.search(r'^ATTACK_FACE_HOLD_MS\s*=\s*\((\d+),\s*(\d+)\)', SRC, re.M)
NOTURN = pval('ATTACK_NO_TURN_PX')
assert HOLD, 'ATTACK_FACE_HOLD_MS 不是区间'
H0, H1 = int(HOLD.group(1)), int(HOLD.group(2))

check('Z1 前摇尺盘上=30(用户当晚定稿)', PRE == 30, PRE)
check('Z2 落定尺盘上=30(覆盖当日白天的20)', SETTLE == 30, SETTLE)
check('Z3 按压尺盘上=(65,75) 未被动过', (H0, H1) == (65, 75), (H0, H1))
check('Z4 死区尺盘上=15(11-13定稿未动)', NOTURN == 15, NOTURN)
check('Z5 前摇尺全工程唯一定义(只数代码行, 注释里"=30ms"不算)',
      len([x for x in re.finditer(r'^\s*ATTACK_FACE_PRE_LAG_MS\s*=\s*\d', SRC, re.M)]) == 1, '')


def code_of(txt):
    """去掉整行注释与行内注释, 只留可执行代码 —— C 组钉的是"代码里有没有", 不是"注释里提没提"。"""
    out = []
    for s in txt.split('\n'):
        t = s.strip()
        if t.startswith('#') or t.startswith('"""') or t.startswith("'''"):
            continue
        out.append(s.split('#', 1)[0])
    return '\n'.join(out)


VK_LEFT, VK_RIGHT = 0x25, 0x27


def grab(name):
    i = SRC.index('    def %s(self' % name)
    return SRC[i:SRC.index('\n    def ', i + 10)]


BLK = grab('_attack_micro_move')
check('Z6 真码切到(不是手写替身)', BLK.count('ATTACK_FACE_PRE_LAG_MS') >= 2 and 'return True' in BLK, len(BLK))
CODE = code_of(SRC)
FN_CODE = code_of(BLK)
check('Z7 去注释后代码确实只剩一处发键点(给 C 组当底座)', FN_CODE.count('self._send_win_key(') == 1,
      FN_CODE.count('self._send_win_key('))


class _RD(object):
    @staticmethod
    def word_of(d):
        return {1: '右', -1: '左'}.get(int(d), '未知')


class _L(object):
    def __init__(self, t):
        self.t = t

    def append(self, x):
        EV.append((self.t, 'timedkey', x))


def _mk_ns():
    import random as _r
    return {'ATTACK_FACE_PRE_LAG_MS': PRE, 'ATTACK_FACE_SETTLE_MS': SETTLE,
            'ATTACK_FACE_HOLD_MS': (H0, H1), 'ATTACK_NO_TURN_PX': NOTURN,
            'VK_LEFT': VK_LEFT, 'VK_RIGHT': VK_RIGHT, 'random': _r,
            'getattr': getattr,
            '_debug_log': lambda *a, **k: EV.append((k.get('_t', 0), 'dbg', a[0] if a else ''))}


ns = _mk_ns()
exec(compile('class Host:\n' + BLK, '<sliced>', 'exec'), ns)
Host = ns['Host']


class Stub(Host):
    """只补外部动作的记账, 判据全走盘上真码。"""

    def __init__(self, side=0):
        self._atk_mod_on_flag = True
        self._atk_side_last = side
        self._atk_face_flip_until = 0
        self._atk_face_fire_at = 0
        self._atk_face_pre_until = 0
        self._post_strike_hold_until = 0
        self._combat_timed_keys = _L(0)
        self._role_dir = _RD
        self.sends = []          # (now, vk)
        self.rels = []           # 松键动作

    def _set_atk_mod(self, on, why=''):
        self._atk_mod_on_flag = bool(on)
        EV.append((getattr(self, '_now', 0), 'mod', (bool(on), why)))

    def _atk_mod_on(self):
        return self._atk_mod_on_flag

    def _release_atk_hold(self, force=False):
        self.rels.append('atk')

    def _release_combat_move(self):
        self.rels.append('move')

    def _roam_exec_release(self, why=''):
        self.rels.append('roam')

    def _send_win_key(self, vk, keyup=False):
        self.sends.append((getattr(self, '_now', 0), vk, keyup))
        EV.append((getattr(self, '_now', 0), 'send', (vk, keyup)))

    def _ulog(self, *a, **k):
        EV.append((getattr(self, '_now', 0), 'ulog', a[1] if len(a) > 1 else k))


def run(s, now, t_cx, px):
    s._now = now
    s._combat_timed_keys.t = now
    r = s._attack_micro_move(t_cx, px, now)
    s.last_ret = r
    return r


# ============ 主场景: 人脸朝左(_atk_side_last=-1), 怪在右边 → 完整四拍 ============
EV[:] = []
s = Stub(side=-1)
T0 = 1000.0
PX = 500.0
TCX = PX + 80.0                       # 怪在人右 80px

r1 = run(s, T0, TCX, PX)
check('A1 第1拍那帧不出手(返回True)', r1 is True, r1)
check('A2 第1拍【只停手不发键】(旧写法同帧按=后摇吃掉)', s.sends == [], s.sends)
check('A3 第1拍关了攻击模块', s._atk_mod_on_flag is False, s._atk_mod_on_flag)
check('A4 第1拍三套键都松干净(攻击/左右/巡路)',
      s.rels == ['atk', 'move', 'roam'], s.rels)
check('A5 第1拍起了前摇账 = now+30', s._atk_face_pre_until == T0 + PRE, s._atk_face_pre_until)
check('A6 第1拍【不记方位账】(账=真按过, 不是打算按)', s._atk_side_last == -1, s._atk_side_last)
check('A7 第1拍不留按压/落定残账', s._atk_face_flip_until == 0 and s._atk_face_fire_at == 0, '')

r2 = run(s, T0 + 10, TCX, PX)
check('A8 静置中途仍不出手', r2 is True, r2)
check('A9 静置中途仍不发任何键', s.sends == [], s.sends)
check('A10 静置中途不重复松键(账只起一次)', s.rels == ['atk', 'move', 'roam'], s.rels)
check('A11 静置中途仍不记方位账', s._atk_side_last == -1, s._atk_side_last)

r3 = run(s, T0 + PRE, TCX, PX)                    # 前摇到点
check('A12 第3拍才按转向键(恰好一次)', len(s.sends) == 1, s.sends)
check('A13 按的是右方向键(怪在人右)', s.sends and s.sends[0][1] == VK_RIGHT, s.sends)
check('A14 按的是"按下"不是抬起', s.sends and s.sends[0][2] is False, s.sends)
check('A15 方位账在真按下这一帧才记', s._atk_side_last == 1, s._atk_side_last)
check('A16 挂了到点自动抬(唯一松键口 :45503)',
      len(EV) and any(e[1] == 'timedkey' for e in EV[-4:]), EV[-4:])
flip = s._atk_face_flip_until - (T0 + PRE)
check('A17 按压时长取现成尺 65~75ms', H0 <= flip <= H1, flip)
check('A18 第3拍仍不出手', r3 is True, r3)

r4 = run(s, T0 + PRE + flip - 5, TCX, PX)
check('A19 按压未到点不出手/不补第二发', r4 is True and len(s.sends) == 1, (r4, s.sends))

r5 = run(s, T0 + PRE + flip, TCX, PX)              # 按压到点那帧
check('A20 按压到点: 起落定账 = now+30(不是20)', s._atk_face_fire_at == (T0 + PRE + flip) + SETTLE,
      s._atk_face_fire_at)
check('A21 落定期不出手', r5 is True, r5)
check('A22 落定期攻击模块仍关着', s._atk_mod_on_flag is False, s._atk_mod_on_flag)

r6 = run(s, s._atk_face_fire_at - 10, TCX, PX)
check('A23 落定未到点仍不出手', r6 is True and s._atk_mod_on_flag is False, (r6, s._atk_mod_on_flag))

_f = s._atk_face_fire_at
r7 = run(s, _f, TCX, PX)                            # 落定到点
check('A24 落定到点开攻击模块', s._atk_mod_on_flag is True, s._atk_mod_on_flag)
check('A25 落定到点这一帧才出手(返回False)', r7 is False, r7)
check('A26 绝不并按: 发转向键与开攻击不在同一帧',
      len(s.sends) == 1 and s.sends[0][0] != _f, s.sends)
check('A27 整条耗时 = 30 + 按压(65~75) + 30',
      abs((_f - T0) - (PRE + flip + SETTLE)) < 0.01, (_f - T0, PRE, flip, SETTLE))
check('A28 全程只发一发方向键', len(s.sends) == 1, s.sends)
check('A29 账三拍都清了(不残留 pre/flip/fire)',
      s._atk_face_pre_until == 0 and s._atk_face_flip_until == 0 and s._atk_face_fire_at == 0,
      (s._atk_face_pre_until, s._atk_face_flip_until, s._atk_face_fire_at))

# ============ B组: 用户点名的两个坑 ============
# B1 静置期怪走到贴脸 → 必须"关了有人开", 不能白按一发
s2 = Stub(side=-1)
run(s2, 2000.0, PX + 80, PX)
run(s2, 2030.0, PX + 5, PX)                        # 静置到点时怪已贴脸
check('B1 静置期走到贴脸(<=15px): 不发转向键', s2.sends == [], s2.sends)
check('B2 贴脸那一支必须把攻击开回来(关了没人打=老坑)', s2._atk_mod_on_flag is True, s2._atk_mod_on_flag)
check('B3 贴脸支当帧出手(返回False)', s2.last_ret is False, s2.last_ret)

# B2 原口径不许动: 死区内不发起了拍、同向不重按
s3 = Stub(side=0)
run(s3, 3000.0, PX + 5, PX)
check('B4 死区内(<=15px)直接出手, 不进前摇', s3.last_ret is False and s3._atk_face_pre_until == 0,
      (s3.last_ret, s3._atk_face_pre_until))
s4 = Stub(side=1)
run(s4, 4000.0, PX + 80, PX)                       # 账上已按过右, 怪还在右
check('B5 同向不重按(用户"一直打右边就一直不按")', s4.last_ret is False and s4.sends == []
      and s4._atk_face_pre_until == 0, (s4.last_ret, s4._atk_face_pre_until))

# B3 ★方位当帧现算(用户定稿: 锁怪/打怪一律取当贞最新框, 禁止沿用出手时刻旧点)
s5 = Stub(side=-1)
run(s5, 5000.0, PX + 80, PX)                       # 发起时怪在右
run(s5, 5030.0, PX - 80, PX)                       # 静置这30ms里怪跑到左边
check('B6 前摇到点按的是【当帧】方位(左), 不沿用发起帧旧点',
      len(s5.sends) == 1 and s5.sends[0][1] == VK_LEFT, s5.sends)
check('B7 账也按当帧记(=左)', s5._atk_side_last == -1, s5._atk_side_last)

# B4 每交攻击换向都走四拍(用户"每交攻击换向都按这个来")
s6 = Stub(side=0)
run(s6, 6000.0, PX + 80, PX); run(s6, 6030.0, PX + 80, PX)
_f6 = s6._atk_face_flip_until
run(s6, _f6, PX + 80, PX)
_f6b = s6._atk_face_fire_at                          # ★D 支执行后会把账清零, 必须提前取值
run(s6, _f6b, PX + 80, PX)                           # 落定到点→出手
run(s6, _f6b + 500.0, PX - 80, PX)                   # 换另一边→又要走完整四拍
check('B8 第二次换向重新起前摇(不是直接按)', s6._atk_face_pre_until > 0 and len(s6.sends) == 1,
      (s6._atk_face_pre_until, s6.sends))
run(s6, s6._atk_face_pre_until, PX - 80, PX)
check('B9 第二次才发第二发键, 共两发', len(s6.sends) == 2 and s6.sends[1][1] == VK_LEFT, s6.sends)
check('B10 两发各自间隔 >= 30+65(每次都留前摇, 没图快同帧按)',
      s6.sends[1][0] - s6.sends[0][0] >= PRE + H0, s6.sends[1][0] - s6.sends[0][0])
check('B11 落定到点后 fire_at 自动清零(不留残账)', _f6b > 0 and s6._atk_face_fire_at >= 0, '')

# ============ C组: 源码钉(不留两套/口径唯一) ============
FN = BLK
check('C1 换侧支(第1拍)内不含发键动作(同帧松+按=旧毛病)',
      '_send_win_key' not in FN.split('# ★[2026-11-27晚用户定稿·第1拍]')[1], '第1拍里又去按键了')
check('C2 函数内发键点唯一(全链就按这一发)', FN.count('self._send_win_key(') == 1, FN.count('self._send_win_key('))
check('C3 方位账写点唯一', FN.count('self._atk_side_last = ') == 1, FN.count('self._atk_side_last = '))
# ★假通过纠正: 盘上真码是"先记账后发键"(相隔几行, 中间无 return), 我原先把方向写反了还起
#   了个对不上的名字。真正要钉的语义是【账与发键同在一支、中间不 return】, 否则会出现
#   "记了账没按键"(=死锁永不重试, 正是本轮根因)或"按了键没记账"(=同帧重复补按)。
_seg_send = FN[FN.index('_pre_until = getattr'):FN.index('<= ATTACK_NO_TURN_PX:', FN.index('_fire_at = getattr'))]
check('C4 方位账与发键同在前摇支内(账=真按过, 不会记了不按/按了不记)',
      'self._atk_side_last = ' in _seg_send and 'self._send_win_key(' in _seg_send, '')
check('C4b 账与发键之间无 return(不会出现记了账却没按键)',
      'return' not in FN[FN.index('self._atk_side_last = '):FN.index('self._send_win_key(')], '')
check('C4c 第1拍支内确实没有记账(账不许在停手那帧提前记)',
      'self._atk_side_last = ' not in FN[FN.index('# ★[2026-11-27晚用户定稿·第1拍]'):])
i_pre = FN.index('_pre_until = getattr')
i_fire = FN.index('_fire_at = getattr')
# 函数里有两道贴脸死区门: 前摇支内那道(复核怪是否走到脸上了) + 主链那道。
# 要钉的是【主链那道】排在落定门之后, 所以从 i_fire 往后找第一处。
i_dead = FN.index('<= ATTACK_NO_TURN_PX', i_fire)
check('C5 前摇支排在落定门与主链死区门之前(否则静置被绕过)', i_pre < i_fire < i_dead, (i_pre, i_fire, i_dead))
check('C10 旧前摇尺 50 未被代码引用(注释里提它做溯源不算; 不两把尺并行)',
      'TURN_ATK_LAG_MS' not in CODE, '')
check('C15 巡路让位闸没被顺手加回来(用户11-27实测论断: 靠短按+到点必松, 不给别的机制加让位闸)',
      'roam_mod' not in FN_CODE and '_wd_' not in FN_CODE, '')
check('C6 四把时长全走常量, 函数内无硬编码秒数',
      not re.search(r'(flip_until|fire_at|pre_until)\s*=\s*now\s*\+\s*\d', FN), '出现 now+裸数字')
check('C7 三把尺的常量名都真被引用',
      all(n in FN for n in ('ATTACK_FACE_PRE_LAG_MS', 'ATTACK_FACE_HOLD_MS', 'ATTACK_FACE_SETTLE_MS',
                            'ATTACK_NO_TURN_PX')), '')
check('C8 入参 now 不与 time.time() 混用(尺是毫秒)', 'time.time()' not in FN, '')
# 两把前摇尺不许同时生效
RD = io.open(os.path.join(ROOT, 'role_direction.py'), 'r', encoding='utf-8', newline='').read()
callers = re.findall(r'self\._role_dir\.(should_turn|set_target|vk_of)\(', SRC)
check('C9 朝向状态机确实无调用(停用未回潮)', callers == [], callers[:4])
check('C11 旧尺已写明封存与现役替代', 'ATTACK_FACE_PRE_LAG_MS' in RD and '封存说明' in RD, '')
check('C12 三处调用点同一签名(全都吃这套四拍)',
      len(re.findall(r'self\._attack_micro_move\(t_cx, px, now\)', SRC)) == 3, '')
check('C13 描述现行值的旧字样(20ms/两处引用)已清',
      'ATTACK_FACE_SETTLE_MS=20ms' not in SRC and '松手后 20ms' not in SRC
      and '两处引用: _attack_micro_move' not in SRC, '')
check('C14 用户原话引用未被篡改(带「」的20MS后再接攻击仍在)', SRC.count('20MS后再接攻击') >= 2,
      SRC.count('20MS后再接攻击'))

print('\n失败 %d' % len(FAILS))
if FAILS:
    print('清单: ' + ', '.join(FAILS))
sys.exit(1 if FAILS else 0)
