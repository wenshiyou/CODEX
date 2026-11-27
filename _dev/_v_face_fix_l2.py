# -*- coding: utf-8 -*-
"""转向兜底腿 L2 专卷  [2026-11-28 用户定稿: 怪物空打 + 人怪方向不一致 → 解卡线程介入]

用户三条口径(本卷按最终版钉死):
  ①「什么是空打, 不就是打怪没有伤害数字出来吗」→ 吃 whiff 现成口径, 不许新算
  ②「改成对象是怪物的空打, 然后人脸和怪的方向不一致时就介入」→ 两条同时成立才登记/介入
  ③「放在解卡线程上, 时时监测着」「一秒够了」→ 50ms 一拍常驻 + 冷却 1000ms

手法(吸取本轮全部教训, 逐条都有对应钉):
  · logger_hub 侧直接 import 真实模块(同一份码, 不切块) —— 最强;
  · dt_main / unstick_mod 侧切【盘上真源码】exec, 常量一律【解析注入】不手抄(教训: user32 未注入=假通过);
  · 判"代码里有没有做某事"必须先 bare() 剥 docstring 与注释(教训: 日志文案里的「_b_lock=None」被读成动锁);
  · 桩里【不放】复位口替身, 真码函数直接 setattr 到桩类(教训: 替身会顶掉真码=用桩判卷);
  · 末尾 Z/E9 组做桩自证: 抽掉注入符号, 异常路径必须被走到.
跑法: & G:\\conda\\envs\\yolo26\\python.exe -X utf8 _dev\\_v_face_fix_l2.py
"""
import inspect
import io
import os
import random as _R
import re
import sys

ROOT = r'G:\DeskTools_src'
sys.path.insert(0, ROOT)
FAILS = []
LOGS = []


def ck(name, cond, detail=''):
    if cond:
        print('  [OK]   %s' % name)
    else:
        print('  [FAIL] %s  %s' % (name, str(detail)[:170]))
        FAILS.append(name)


def rd(p):
    return io.open(os.path.join(ROOT, p), 'r', encoding='utf-8').read()


def bare(src):
    """剥 docstring 再剥注释, 只留可执行语句。
    ★不剥就会把日志文案当成代码: 监测函数的 _debug_log 里写着「无锁怪(_b_lock=None)」,
      反向钉"不许动锁"因此误报过一轮(那是判卷缺陷, 不是代码缺陷)。"""
    s = re.sub(r'""".*?"""', '', src, flags=re.S)
    s = re.sub(r"'(?:[^'\\]|\\.)*'", "''", s)          # 单引号串: getattr(self, '_b_lock', None)
    s = re.sub(r'"(?:[^"\\]|\\.)*"', '""', s)          # 双引号串: 日志文案里也写着 _b_lock=None
    return re.sub(r'#[^\n]*', '', s)


DM, UN = rd('dt_main.py'), rd('unstick_mod.py')
import logger_hub as HUB                                  # noqa: E402  真实模块


def pval(txt, name):
    m = re.search(r'^%s\s*=\s*(\d+)' % name, txt, re.M)
    assert m, '盘上找不到常量 ' + name
    return int(m.group(1))


COOL = pval(UN, 'FACE_FIX_COOLDOWN_MS')
STALE = pval(UN, 'FACE_FIX_STALE_MS')
PRE = pval(DM, 'ATTACK_FACE_PRE_LAG_MS')
SET = pval(DM, 'ATTACK_FACE_SETTLE_MS')
NOTURN = pval(DM, 'ATTACK_NO_TURN_PX')
HOLD = re.search(r'^ATTACK_FACE_HOLD_MS\s*=\s*\((\d+),\s*(\d+)\)', DM, re.M)


def grab(txt, header, endmark=None):
    i = txt.index(header)
    j = txt.find('\n    def ', i + 10) if header.lstrip().startswith('def') and header.startswith('    ') \
        else txt.find('\ndef ', i + 10)
    if endmark:
        k = txt.find(endmark, i)
        if 0 <= k < j or j < 0:
            j = k
    return txt[i:j if j > 0 else len(txt)]


WATCH = grab(UN, '\ndef _face_fix_watch(self):')
RESET = grab(DM, '    def _face_fix_reset(self', '\n    def _attack_micro_move(')
MICRO = grab(DM, '    def _attack_micro_move(self, t_cx, px, now):')
RECMARK = grab(DM, '    def _record_whiff_mark(self', '\n    def ')
WBARE = bare(WATCH)

print('\n=== Z组 桩自证(先证明这套桩不是假绿) ===')
ck('Z1 冷却尺盘上=1000(用户「一秒够了」)', COOL == 1000, COOL)
ck('Z2 新鲜期盘上=1500(3个500ms窗)', STALE == 1500, STALE)
ck('Z3 冷却尺唯一定义, 且 dt_main 不拿它做运算(不留第二把)',
   len(re.findall(r'^FACE_FIX_COOLDOWN_MS\s*=\s*\d', UN, re.M)) == 1
   and not re.search(r'FACE_FIX_COOLDOWN_MS\s*[><=+\-*/)]', DM),
   re.findall(r'.{12}FACE_FIX_COOLDOWN_MS\s*[><=+\-*/)]', DM))
ck('Z4 四拍三把尺没被本笔动过(30/65~75/30/15)',
   (PRE, SET, NOTURN) == (30, 30, 15) and (int(HOLD.group(1)), int(HOLD.group(2))) == (65, 75),
   (PRE, HOLD.groups(), NOTURN))
ck('Z5 四段真码都切到(不是手写替身)',
   '_face_whiff_rev_t' in WATCH and 'self._atk_side_last = 0' in RESET and '_face_fix_cmd' in MICRO
   and 'obj_word' in RECMARK, '')
ck('Z6 切出的块里确有盘上常量名(exec 用的就是这份)',
   'FACE_FIX_COOLDOWN_MS' in WBARE and 'ATTACK_FACE_PRE_LAG_MS' in bare(MICRO), '')
ck('Z7 bare() 真的能剥掉文案(否则 B4 那类误报还在): 日志那句已不在 WBARE',
   '_b_lock=None' not in WBARE and 'self._b_lock' not in WBARE, '')


class _Tm(object):
    """可控时钟(毫秒语义, 与真 time.time()*1000 同尺), 让冷却/新鲜期可精确复现。"""

    def __init__(self):
        self.t = 1000000.0

    def time(self):
        return self.t / 1000.0


_T = _Tm()


def mk_watch(with_debug=True):
    # ★注入符号必须齐: 真码 except 里用的是裸名 format_exc(module 级 from traceback import),
    #   卷不注入就会 NameError, 被真码自己的 except 吞掉 → 假通过(_v_reanchor 那轮的 user32 同型教训)
    ns = {'time': _T, 'FACE_FIX_COOLDOWN_MS': COOL, 'FACE_FIX_STALE_MS': STALE,
          'format_exc': __import__('traceback').format_exc}
    if with_debug:
        ns['_debug_log'] = lambda *a, **k: LOGS.append((a[0] % a[1:]) if len(a) > 1 else a[0])
    exec(compile(WATCH, '<unstick _face_fix_watch>', 'exec'), ns)
    return ns['_face_fix_watch']


watch = mk_watch(True)

def mk_watch_cool(cool, stale=STALE):
    """同一份盘上真码, 只换注入的尺 —— 用来证明判卷吃的是注入值, 不是卷里手抄的数。"""
    _n = {'time': _T, 'FACE_FIX_COOLDOWN_MS': cool, 'FACE_FIX_STALE_MS': stale,
          'format_exc': __import__('traceback').format_exc,
          '_debug_log': lambda *a, **k: LOGS.append((a[0] % a[1:]) if len(a) > 1 else a[0])}
    exec(compile(WATCH, '<unstick w2>', 'exec'), _n)
    return _n['_face_fix_watch']


class W(object):
    def __init__(self):
        self._face_whiff_rev_t = 0
        self._face_fix_cmd = 0
        self._face_fix_last_t = 0
        self._face_fix_diag_t = 0
        self._face_fix_err_t = 0
        self._b_lock = (100, 200)
        self._atk_side_last = 1


print('\n=== A组 解卡线程介入条件(50ms一拍常驻) ===')
s = W()
_T.t = 500000.0
s._face_whiff_rev_t = 500000.0 - 100.0
r = watch(s)
ck('A1 事实新鲜+锁怪在+账非0+冷却过 → 介入(返回True)', r is True, r)
ck('A2 介入只置令, 不自己清账(账仍非0=主线去清)', s._face_fix_cmd > 0 and s._atk_side_last == 1,
   (s._face_fix_cmd, s._atk_side_last))
ck('A3 置令同时起冷却账', s._face_fix_last_t > 0, s._face_fix_last_t)
ck('A4 事实吃一发即清(不重复触发)', s._face_whiff_rev_t == 0, s._face_whiff_rev_t)
ck('A5 介入日志可定位(带事实年龄与现账值)', any('[兜底调转]' in x for x in LOGS), LOGS[-1:])
LOGS[:] = []
ck('A6 同一事实再来一拍不介入(已被吃掉)', watch(s) is False and s._face_fix_cmd > 0, '')
# ★测冷却前必须先把令清零(模拟主线已消费), 否则撞的是"不叠加"那条门, 测不到冷却。
s._face_fix_cmd = 0
s._face_whiff_rev_t = _T.t - 10.0
ck('A7 冷却未到(1秒内)有新事实也不介入(用户「一秒够了」)', watch(s) is False and s._face_fix_cmd == 0,
   s._face_fix_cmd)
ck('A7b 冷却未到【不吃事实】(否则这发空打证据被白白作废, 冷却一过没人再报)', s._face_whiff_rev_t > 0,
   s._face_whiff_rev_t)
_T.t = 500000.0 + COOL + 1
s._face_whiff_rev_t = _T.t - 10.0
ck('A8 冷却一到(>1000ms)立即可再次介入', watch(s) is True and s._face_fix_cmd > 0, s._face_fix_cmd)

s2 = W()
_T.t = 700000.0
s2._face_whiff_rev_t = 700000.0 - (STALE + 50.0)
ck('A9 事实陈旧(超3个窗没再报)→ 不介入(人已不出手, 转脸无意义)', watch(s2) is False, '')
ck('A9b 陈旧事实不被介入逻辑改动(由新鲜期自己过期)', s2._face_whiff_rev_t > 0 and s2._face_fix_cmd == 0, '')

s3 = W()
_T.t = 800000.0
s3._face_whiff_rev_t = 800000.0 - 50.0
s3._b_lock = None
ck('A10 无锁怪(目标无效)→ 根本不介入(规矩1 介入前先有目标)', watch(s3) is False, '')
ck('A10b 无锁怪时既不置令也不改账', s3._face_fix_cmd == 0 and s3._atk_side_last == 1, '')
ck('A10c 无锁怪时【不清事实】(否则目标回来后还得再等一次空打)', s3._face_whiff_rev_t > 0, '')
LOGS[:] = []
s3._face_fix_diag_t = 0                       # 模拟限频窗已过(A10 那条已打过)
for _ in range(10):
    watch(s3)
ck('A11 "为什么不介入"日志限频(10拍只1条, 不许刷屏)',
   len([x for x in LOGS if '不介入' in x]) == 1, len([x for x in LOGS if '不介入' in x]))

s4 = W()
_T.t = 900000.0
s4._face_whiff_rev_t = 900000.0 - 50.0
s4._atk_side_last = 0
ck('A12 账本就是0(没"转过")→ 不介入(硬置令=白走一整拍四拍)', watch(s4) is False, '')
ck('A12b 这种情况下顺手吃掉陈旧事实(不留成触发源)', s4._face_whiff_rev_t == 0 and s4._face_fix_cmd == 0, '')

s5 = W()
_T.t = 950000.0
s5._face_whiff_rev_t = 950000.0 - 50.0
watch(s5)
s5._face_fix_cmd = 999.0                      # 模拟上一道令还没被主线消费
s5._face_fix_last_t = 12345.0                 # 哨值: 被改写就露馅
LOGS[:] = []
ck('A13 令未消费时不叠加(防方位账被反复作废)', watch(s5) is False, '')
ck('A14 不叠加时不刷冷却尺(冷却不会被无限顺延)', s5._face_fix_last_t == 12345.0, s5._face_fix_last_t)
ck('A14b 不叠加时令保持第一道原值', s5._face_fix_cmd == 999.0, s5._face_fix_cmd)

_z = W()
_z._face_whiff_rev_t = _T.t             # 新鲜事实, 其余介入条件全满足
ck('Z8 ★桩自证: 注入的冷却尺改成 99999999 → 同一份码同一场景立刻不介入'
   '(证明跑的是盘上真码且吃注入值; 常量若手抄在卷里, 这条会红)',
   mk_watch_cool(99999999.0)(_z) is False and _z._face_fix_cmd == 0, _z._face_fix_cmd)
ck('Z8b 同一份 self 换回盘上那把 1000ms 的尺就又介入(注入通路有效, 没写死)',
   watch(_z) is True and _z._face_fix_cmd > 0, _z._face_fix_cmd)
_zz = W()
_zz._face_whiff_rev_t = _T.t - 10.0
ck('Z8c 把新鲜期改成 -1 → 事实当场算陈旧, 不介入(同理证明 STALE 也走注入)',
   mk_watch_cool(COOL, -1.0)(_zz) is False, '')

print('\n=== B组 监测函数只置令、绝不发键(反向钉, 全部先剥文案) ===')
ck('B1 无任何发键/松键动作(键权唯一出口在主线)',
   not any(x in WBARE for x in ('_send_win_key', '_release_atk_hold', '_release_combat_move',
                                '_roam_exec_release', '_press_game_key', 'keybd', 'SendInput')), '')
ck('B2 不直接写方位账(清账必须走唯一复位口)', 'self._atk_side_last' not in WBARE, '')
ck('B3 不调复位口(置令/消费分家, 旁路线程不动主线账)', '_face_fix_reset' not in WBARE, '')
ck('B4 不给锁赋值(只读 _b_lock 判目标有效)', not re.search(r'self\._b_lock\s*=[^=]', WBARE), '')
ck('B4b 不调唯一松锁口(不许借兜底把锁松掉)', '_b_lock_drop' not in WBARE, '')
ck('B5 不改攻击模块/不改阶段/不动巡路',
   '_set_atk_mod' not in WBARE and '_climb_state' not in WBARE and '_roam' not in WBARE, '')
ck('B6 异常不许静默吞(有 except 就有报警与限频)',
   '兜底调转·异常' in WATCH and '_face_fix_err_t' in bare(WATCH.replace(
       "if time.time() * 1000.0 - float(getattr(self, '_face_fix_err_t', 0) or 0) >= 5000:", '')), '')
class _Boom(object):
    """任何属性读取都抛 —— 模拟监测内部出意外(如某本账被别的会话改名)。"""

    def __getattr__(self, k):
        raise RuntimeError('boom:' + k)


LOGS[:] = []
_esc = None
try:
    watch(_Boom())                       # 任何属性读取都抛(模拟账本被改坏/半初始化)
except Exception as _ex:
    _esc = _ex
ck('B7 事实记录: self 属性异常会从本函数抛出(内层限频也依赖 getattr(self), 兜不住这种异常)',
   _esc is not None, type(_esc).__name__ if _esc else '没抛')
_lna = UN.index('\ndef _unstick_loop(self):') + 1
_lnb = UN.find('\ndef ', _lna)
_LOOPSRC = UN[_lna:_lnb if _lnb > 0 else len(UN)]
ck('B7b ★链路钉(真机安全性): 调用点外有外层 except, 且必落一条异常日志 → 线程不死、不静默(规矩5达标)',
   '_face_fix_watch(self)' in _LOOPSRC and 'except Exception as _e' in _LOOPSRC
   and '[解卡线程] 异常' in _LOOPSRC, '')
ck('B7c 外层接住后还会 _unstick_reset 复位, 且复位自身也有兜(不会二次抛出把线程带走)',
   '_unstick_reset' in _LOOPSRC.split('[解卡线程] 异常')[1][:200], '')
ck('B7d 本函数内层 except 的限频+报警写法在位(正常 self 下走这条, 50ms 一拍不刷屏)',
   '[兜底调转·异常]' in WATCH and "'_face_fix_err_t'" in WATCH and '>= 5000' in WATCH, '')
ck('B7e 待拍板: 外层那条异常报警【无限频】—— 若内层兜不住(如B7那种异常源), 会 50ms一条刷屏',
   not re.search(r'\[解卡线程\] 异常[^\n]*\n\s*if .*>=', _LOOPSRC), '')

# ============ ② 事实登记 ============
_ns2 = {'time': _T}
exec(compile('class _H:\n' + RECMARK, '<dt _record_whiff_mark>', 'exec'), _ns2)
rec = _ns2['_H']._record_whiff_mark


class M(object):
    def __init__(self):
        self._whiff_marks = []
        self._face_whiff_rev_t = 0


print('\n=== C组 登记条件(用户最终口径: 怪物空打 + 方向不一致) ===')
_T.t = 2000000.0
m = M()
rec(m, None, '', '空打 左边 人怪方向相反 对象是怪物', '相反', '怪物')
ck('C1 相反 + 怪物 → 登记事实时刻', m._face_whiff_rev_t == 2000000.0, m._face_whiff_rev_t)
ck('C2 pos=None 也登记(排在 pos 门之前; 只有预览红框才需要 pos)', m._whiff_marks == [], m._whiff_marks)
for _obj, _nm in (('血条', 'C3 对象是血条的空打'), ('伤害', 'C3b 对象是伤害的空打')):
    m = M()
    _T.t += 1
    rec(m, (300, 400), '#161', 'msg', '相反', _obj)
    ck('%s → 不登记(用户「改成对象是怪物的空打」)' % _nm, m._face_whiff_rev_t == 0, m._face_whiff_rev_t)
m = M()
_T.t += 1
rec(m, (300, 400), '#161', 'msg', '一致', '怪物')
ck('C4 方向一致 → 不登记(一致不是问题)', m._face_whiff_rev_t == 0, '')
m = M()
_T.t += 1
rec(m, (300, 400), '#161', 'msg', '', '怪物')
ck('C5 纯上/下比不了(空串) → 不登记(比不了 ≠ 不一致)', m._face_whiff_rev_t == 0, '')
m = M()
_T.t += 1
rec(m, (300, 400), '#161', 'msg')
ck('C6 旧调用方少传两参: 不抛 + 不登记 + 预览标记照写(向后兼容)',
   m._face_whiff_rev_t == 0 and len(m._whiff_marks) == 1, (m._face_whiff_rev_t, m._whiff_marks))
m = M()
_T.t += 1
rec(m, (300, 400), '#161', 'msg', '相反', '怪物')
ck('C7 有 pos 时预览标记与事实同时写(没把既有功能改坏)',
   len(m._whiff_marks) == 1 and m._face_whiff_rev_t > 0, (len(m._whiff_marks), m._face_whiff_rev_t))
ck('C8 登记函数内绝不发键/不清账/不置令(只记一个时刻)',
   not any(x in bare(RECMARK) for x in ('self._send_win_key', 'self._atk_side_last', 'self._face_fix_cmd')),
   '')

# ============ ③ logger_hub 真模块 ============
print('\n=== D组 hub 侧结构化传值与归一收口(import 真模块) ===')
ck('D1 归一逻辑全工程只剩一份(在 _obj_norm 里)',
   len(re.findall(r'not in \("怪物", "血条", "伤害"\)', rd('logger_hub.py'))) == 1, '')
ck('D2 归一口行为与原两份复制逐字等价(空/None/非法都算怪物)',
   [HUB._obj_norm(x) for x in ('怪物', '', None, '垃圾', '伤害')]
   == ['怪物', '怪物', '怪物', '怪物', '伤害'], '')
ck('D3 收口后落盘文案未变(仍含 对象是怪物 / 人怪方向相反)',
   '对象是怪物' in HUB._atk_parts('空打', '怪物', None, 10, 10, '左边', '右', .6, '#1', '')
   and '人怪方向相反' in HUB._atk_parts('空打', '怪物', None, 10, 10, '左边', '右', .6, '#1', ''), '')
ck('D4 面板精简版同步未坏(向相反 + 怪)',
   '向相反' in HUB._atk_parts_ui('空打', '怪物', None, 10, 10, '左边', '右', .6, '#1', ''), '')


class HubStub(HUB.LoggerHub):
    def __init__(self):
        HUB.LoggerHub.__init__(self, log_max=20, script_dir=ROOT)
        self.sink_args = []
        self.dbg = []
        self.debug_log = lambda *a, **k: self.dbg.append((a[0] % a[1:]) if len(a) > 1 else a[0])
        self.rlog = lambda *a, **k: None
        self._whiff_sink = self._sink

    def _sink(self, pos, feat, msg, align_rel='', obj_word=''):
        self.sink_args.append((pos, feat, msg, align_rel, obj_word))


def _w(h, align, obj, word):
    h.whiff(0.6, (300, 400), 1, 7, '', align=align, drive=obj, dir_word=word, px=10, py=10)


h = HubStub()
_w(h, '右', '怪物', '左边')
ck('D5 方向结论结构化传出(第4参=相反), 与面板"人怪方向相反"同一次 _dir_rel',
   h.sink_args[0][3] == '相反', h.sink_args[:1])
ck('D6 对象结论结构化传出(第5参=怪物), 走同一归一口', h.sink_args[0][4] == '怪物', '')
h = HubStub()
_w(h, '右', '', '左边')
ck('D7 drive 为空 → sink 收到"怪物"且面板也写"对象是怪物"(两把尺风险已锁死)',
   h.sink_args[0][4] == '怪物' and '对象是怪物' in h.sink_args[0][2], h.sink_args[0][4])
h = HubStub()
_w(h, '左', '怪物', '左边')
ck('D8 方向一致时 sink 收到"一致" → 主程序不登记', h.sink_args[0][3] == '一致', '')
h = HubStub()
_w(h, '上', '怪物', '上边')
ck('D8b 纯上下 → sink 收到空串, 不参与兜底', h.sink_args[0][3] == '', repr(h.sink_args[0][3]))


def _argc(s):
    d, n = 0, 1
    for ch in s:
        if ch in '([':
            d += 1
        elif ch in ')]':
            d -= 1
        elif ch == ',' and d == 0:
            n += 1
    return n


_sc = re.search(r'self\._whiff_sink\(([^\n]*?)\)\n', rd('logger_hub.py'))
n_actual = _argc(_sc.group(1)) if _sc else 0
n_formal = len(inspect.signature(rec).parameters) - 1
ck('D9 whiff 实参个数 == 登记函数形参个数(去self) → 不会因 TypeError 被吞',
   n_formal == n_actual == 5, (n_formal, n_actual))


class BadSink(HubStub):
    def _sink(self, pos, feat, msg):            # 故意少两形参, 复现参数漂移
        raise TypeError('boom')


hb = BadSink()
_w(hb, '右', '怪物', '左边')
ck('D10 形参不匹配时【不再静默吞】: 报警落到 debug', any('空打钩子异常' in x for x in hb.dbg), hb.dbg[:1])
ck('D10b 报警带异常类型与可定位提示(光"异常"两字不够定位)',
   any('TypeError' in x and '形参' in x for x in hb.dbg), '')
for _ in range(10):
    _w(hb, '右', '怪物', '左边')
ck('D11 连抛 10 窗, 异常报警仍只 1 条(限频真生效)',
   len([x for x in hb.dbg if '空打钩子异常' in x]) == 1, len([x for x in hb.dbg if '空打钩子异常' in x]))
ck('D12 空打主日志未被本笔破坏(每窗仍落一条 [空打])',
   len([x for x in hb.dbg if x.startswith('[空打]')]) >= 11, len([x for x in hb.dbg if x.startswith('[空打]')]))

ck('D13 hub 那本限频账也在唯一初值点登记了(不许 getattr 默认裸跑, 与 F9 同一口径) ',
   'self._whiff_sink_err_t = 0' in rd('logger_hub.py')
   and rd('logger_hub.py').index('self._whiff_sink_err_t = 0')
   < rd('logger_hub.py').index('_now_e - int(getattr(self'), '')
ck('D14 初值行只此一处(hub 侧不留第二个写初值的地方)',
   rd('logger_hub.py').count('self._whiff_sink_err_t = 0') == 1, '')

# ============ ④ 主线消费点 ============
print('\n=== E组 主线消费令(只在没有四拍在飞时动手) ===')


class _RD(object):
    @staticmethod
    def word_of(d):
        return {1: '右右', -1: '左左'}.get(int(d), '未知')


class Bot(object):
    """桩 self: 只给外部动作与账本初值。★桩里【不放】_face_fix_reset 与 _attack_micro_move,
       这两个由下面从盘上真码 setattr 进来 —— 放了替身就等于用桩判卷。"""

    def __init__(self, side=1):
        self._atk_side_last = side
        self._atk_face_pre_until = 0
        self._atk_face_flip_until = 0
        self._atk_face_fire_at = 0
        self._post_strike_hold_until = 0
        self._face_fix_cmd = 0
        self._combat_timed_keys = []
        self._role_dir = _RD()
        self._random = _R
        self.sent = []
        self.rel = []
        self.on = True

    def _set_atk_mod(self, on, why=''):
        self.on = bool(on)

    def _atk_mod_on(self):
        return self.on

    def _release_atk_hold(self, force=False):
        self.rel.append('atk')

    def _release_combat_move(self):
        self.rel.append('move')

    def _roam_exec_release(self, why=''):
        self.rel.append('roam')

    def _send_win_key(self, vk, keyup=False):
        self.sent.append((vk, keyup))

    def _ulog(self, *a, **k):
        LOGS.append(('ulog', a))


_R.randint = lambda a, b: 70
_ns3 = {'time': _T, 'ATTACK_FACE_PRE_LAG_MS': PRE, 'ATTACK_FACE_SETTLE_MS': SET,
        'ATTACK_FACE_HOLD_MS': (65, 75), 'ATTACK_NO_TURN_PX': NOTURN,
        'VK_LEFT': 0x25, 'VK_RIGHT': 0x27, 'random': _R,
        '_debug_log': lambda *a, **k: LOGS.append((a[0] % a[1:]) if len(a) > 1 else a[0])}
_rn = dict(_ns3)
exec(compile('class _H:\n' + RESET, '<dt reset>', 'exec'), _rn)
_true_reset = _rn['_H']._face_fix_reset            # 未绑定真码函数(第一参就是 self)
_mn = dict(_ns3)
exec(compile('class Host:\n' + MICRO, '<dt micro>', 'exec'), _mn)
Bot._face_fix_reset = _true_reset
Bot._attack_micro_move = _mn['Host']._attack_micro_move

ck('E9 ★桩自证: 桩上这两个方法就是盘上真码函数对象(替身没有顶掉它)',
   Bot.__dict__['_face_fix_reset'] is _true_reset and '_atk_side_last = 0' in RESET, '')
ck('E9b 真码复位口只做两件事: 账清0 + 留可定位痕(不发键不碰时序账)',
   'self._atk_side_last = 0' in RESET and '[兜底调转]' in RESET
   and '_send_win_key' not in bare(RESET) and '_atk_face_flip_until' not in bare(RESET), '')
ck('E9c dt_main 里复位口只定义一次(不留第二个清账口子)',
   len(re.findall(r'def _face_fix_reset\(self', DM)) == 1, '')

LOGS[:] = []
b = Bot(side=1)
b._face_fix_cmd = 12345.0
r = b._attack_micro_move(780.0, 700.0, 3000000.0)
ck('E1 有令+三账全空 → 经真码复位口把方位账清成0', b._atk_side_last == 0, b._atk_side_last)
ck('E2 令被消费清零', b._face_fix_cmd == 0, b._face_fix_cmd)
ck('E3 复位口真码被调到(出现 [兜底调转] debug)', any('[兜底调转]' in x for x in LOGS), LOGS[-1:])
ck('E4 清账后同一拍同向豁免失效 → 起第1拍(不出手)', r is True and b._atk_face_pre_until > 0, (r, b._atk_face_pre_until))
ck('E5 第1拍只停手不发键(四拍口径未被兜底改写)', b.sent == [] and len(b.rel) >= 2, (b.sent, b.rel))
LOGS[:] = []
b2 = Bot(side=1)
b2._face_fix_cmd = 1.0
b2._atk_face_flip_until = 4000000.0 + 70           # 四拍正在飞(键还按着)
r2 = b2._attack_micro_move(780.0, 700.0, 4000000.0)
ck('E6 四拍在飞(按压账非0)时【不消费令】(半途清账=并按风险)', b2._face_fix_cmd == 1.0, b2._face_fix_cmd)
ck('E6b 不消费时方位账保持不变', b2._atk_side_last == 1, b2._atk_side_last)
ck('E6c 不消费时照旧走原时序(本帧仍不出手, 等按压到点)', r2 is True, r2)
b3 = Bot(side=0)
b3._face_fix_cmd = 1.0
b3._attack_micro_move(780.0, 700.0, 5000000.0)
ck('E7 账本就0 → 清令但不空跑复位(不发无谓四拍)', b3._face_fix_cmd == 0 and b3.sent == [], '')
b4 = Bot(side=1)
b4._face_fix_cmd = 0
r4 = b4._attack_micro_move(780.0, 700.0, 6000000.0)
ck('E8 无令时一切照旧(同向豁免仍直接出手, 兜底不干扰常态)', r4 is False and b4.sent == [], (r4, b4.sent))

print('\n=== F组 接入位置与链路钉 ===')
_la = UN.index('\ndef _unstick_loop(self):') + 1      # +1 跳过自身 def 行, 否则切片把自己也当"下一个函数"截空
_lb = UN.find('\ndef ', _la)
LOOP = UN[_la:_lb if _lb > 0 else len(UN)]            # _unstick_loop 是本文件最后一个函数
assert '_face_fix_watch(self)' in LOOP and 'while getattr' in LOOP, '切到的不是主循环体'
i_park = LOOP.index('if self._game_parked():')
i_watch = LOOP.index('_face_fix_watch(self)')
# ★锚必须是完整语句, 不能用裸名: 挂载行上方的注释里就写着「原地打怪态(_inplace_running=True)」,
#   裸名 index 会命中注释(已第三次栽在"文案/代码不分"), 于是把正确的落位判成落错。
i_inplace = LOOP.index("or getattr(self, '_inplace_running', False)")
i_tp = LOOP.index("if getattr(self, '_combat_tp_pending', None) is not None")
ck('F1 挂在 _game_parked 之后(没运行不空转)', i_park < i_watch, (i_park, i_watch))
ck('F2 ★挂在原地打怪早退【之前】(用户要治的正是原地态, 挂后面一次都不执行)',
   i_watch < i_inplace, (i_watch, i_inplace))
ck('F2c 三道早退的 continue 一个没动(挂前面≠把门拆了)',
   LOOP.count('continue') >= 6 and "getattr(self, '_climb_state', 'none') != 'none'" in LOOP,
   LOOP.count('continue'))
ck('F2b 也挂在瞬移核对早退之前(兜底与瞬移无关)', i_watch < i_tp, (i_watch, i_tp))
ck('F3 三道早退原样保留(没为兜底拆 11-12 那道防抢键的门)',
   all(x in LOOP for x in ('_combat_tp_pending', '_climb_state', '_fall_returning', '_inplace_running')), '')
ck('F4 监测调用在 while 之内(=50ms一拍常驻), 且全循环只挂这一处(不留第二个驱动点)',
   LOOP.index('while getattr') < i_watch
   and LOOP.count('_face_fix_watch(self)') == 1 and UN.count('def _face_fix_watch') == 1,
   (LOOP.index('while getattr'), i_watch, LOOP.count('_face_fix_watch(self)')))
ck('F5 每拍 sleep(0.05) 未被动过', 'time.sleep(0.05)' in LOOP, '')
ck('F6 方位账写点全工程只两处(前摇支记账 + 唯一复位口)',
   len(re.findall(r'self\._atk_side_last\s*=', DM)) == 2, re.findall(r'self\._atk_side_last\s*=\s*\S+', DM))
_MBC = bare(MICRO)
ck('F7 消费点不直接写账, 只调复位口(写点收口)',
   'self._face_fix_reset(' in _MBC and 'self._atk_side_last = 0' not in _MBC, '')
ck('F8 消费点排在同向豁免之前(否则豁免先出手, 令晚一拍才生效)',
   _MBC.index('_face_fix_cmd') < _MBC.index('_atk_side_last'), (_MBC.index('_face_fix_cmd'), _MBC.index('_atk_side_last')))
ck('F9 监测读的每本 _face_* 账都在 dt_main 有显式初值(不许 getattr 默认裸跑)',
   all(('self.%s = 0' % k) in DM for k in
       ('_face_whiff_rev_t', '_face_fix_cmd', '_face_fix_last_t', '_face_fix_diag_t', '_face_fix_err_t')),
   [k for k in ('_face_whiff_rev_t', '_face_fix_cmd', '_face_fix_last_t', '_face_fix_diag_t', '_face_fix_err_t')
    if 'self.%s = 0' % k not in DM])
ck('F10 兜底没另开发键路径(全工程 _send_win_key(_vk 仍一处)',
   DM.count('self._send_win_key(_vk, keyup=False)') == 1 and 'send_win_key' not in WBARE, '')
ck('F11 最终口径落进码了, 且未残留旧口径"两条即可"',
   "obj_word" in RECMARK and '不加"对象必须是怪物"' not in DM and '不按 drive' not in WATCH, '')
ck('F12 冷却只有一把尺(复位口/消费点都不读 COOL)',
   'FACE_FIX_COOLDOWN_MS' not in bare(MICRO) and 'FACE_FIX_COOLDOWN_MS' not in bare(RESET), '')

print('\n=== G组 端到端(空打→登记→置令→清账→下一拍四拍) ===')
LOGS[:] = []
_T.t = 8000000.0
hh = HubStub()
mb = Bot(side=1)
mb._face_whiff_rev_t = 0
hh._whiff_sink = lambda pos, feat, msg, align_rel='', obj_word='': rec(mb, pos, feat, msg, align_rel, obj_word)
_w(hh, '右', '怪物', '左边')           # 怪在人左, 脸朝右, 打的对象是怪物
ck('G1 面板口径"左怪右脸 + 怪物空打" → 事实落到主程序账上', mb._face_whiff_rev_t == 8000000.0,
   mb._face_whiff_rev_t)
mb._b_lock = (1, 1)
_T.t = 8000000.0 + 100.0
watch(mb)
ck('G2 一拍后解卡线程置令(主程序账还没动)', mb._face_fix_cmd > 0 and mb._atk_side_last == 1, '')
_T.t = 8000000.0 + 150.0
r = mb._attack_micro_move(620.0, 700.0, 8000000.0 + 150.0)
ck('G3 主线消费: 账作废 → 豁免失效 → 起第1拍(不发键不出手)',
   mb._atk_side_last == 0 and r is True and mb.sent == [], (mb._atk_side_last, r, mb.sent))
mb._attack_micro_move(620.0, 700.0, 8000000.0 + 150.0 + PRE)
ck('G4 静置30ms后第3拍真按左键(怪在人左 t_cx620<px700, 当帧现算)',
   mb.sent == [(0x25, False)], mb.sent)
ck('G4b 按的是左不是右(0x25=VK_LEFT; 若给成0x27 说明方位取反了)', 0x25 == 37, 0x25)
mb._attack_micro_move(620.0, 700.0, 8000000.0 + 150.0 + PRE + 70)
ck('G5 按压到点进落定, 攻击仍关着(第4拍前绝不开火)',
   mb.on is False and mb._atk_face_fire_at > 0, (mb.on, mb._atk_face_fire_at))
ck('G5b 落定期内不重复发键(按一次就够, 不许每拍补按)', len(mb.sent) == 1, mb.sent)
_T.t = 8000000.0 + 150.0 + PRE + 70 + SET
r = mb._attack_micro_move(620.0, 700.0, _T.t)
ck('G6 落定30ms后才开攻击并出手 → 整链: 空打→介入→四拍→打得到', r is False and mb.on is True, (r, mb.on))
ck('G7 全程只按一发方向键(兜底没造成双按)', len(mb.sent) == 1, mb.sent)
ck('G8 介入与出手都留了痕(排查看得见)',
   any('[兜底调转]' in x for x in LOGS) and any('[面向]' in x for x in LOGS), len(LOGS))
ck('G9 介入后方位账=左(-1) 与真按下的一致', mb._atk_side_last == -1, mb._atk_side_last)
mb._face_whiff_rev_t = _T.t
mb._face_fix_last_t = _T.t              # 冷却未到
ck('G10 刚介入过, 同一秒内再来一发事实不重复介入', watch(mb) is False and mb._face_fix_cmd == 0,
   mb._face_fix_cmd)

print('\n失败 %d' % len(FAILS))
if FAILS:
    print('清单: ' + ', '.join(FAILS))
sys.exit(1 if FAILS else 0)
