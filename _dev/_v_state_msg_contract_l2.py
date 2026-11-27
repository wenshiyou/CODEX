# -*- coding: utf-8 -*-
"""[2026-11-26 重写] 决策包 state 上屏收口卷 —— 验「红字到底还打不打」，不再验「词表登记没登记」。

★为什么重写: 上一版 9 项全绿是【假绿】。它只静态查 cross 有没有进 if/elif 链,
  但真正的异常判据是另一条硬名单 `elif state is not None and state != 'cast'`。
  上轮把 cross 设成 _cstate_msg=None, 恰好让它继续掉进那条名单 → 真机 20:06 连刷 10 秒红字。
  教训(第二次犯, 必须固化): 抽真码进卷要断言【最终外部可见行为】——调了哪个口、
  进哪个栏、文案是什么、调了几次; 断言中间变量怎么写, 等于没验。

★防再次假绿的四道保险:
  1) 词表值从 dt_main 真源 exec 取(不手抄期望值) → 表改了卷自动跟着变
  2) 上屏代码体从 dt_main 真源抽出来 exec(不复制粘贴一份假实现)
  3) 每次 run 都收 exec 异常进 _ERR, T23 断言八档全跑零异常 → 空跑/NameError 当场红
  4) 文案逐字比对用户 2026-11-06 定稿原句 → 改一个字也红
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DT = os.path.join(ROOT, 'dt_main.py')
CL = os.path.join(ROOT, 'combat_logic.py')

R = []


def ck(name, ok, got=''):
    R.append((name, bool(ok), got))
    print('[%s] %s%s' % ('PASS' if ok else 'FAIL', name,
                         ('  <- ' + str(got)) if not ok else ''))


src = open(DT, encoding='utf-8').read()
lines = src.split('\n')

# ================= 1. 词表真源 =================
m = re.search(r'^COMBAT_STATE_MSG\s*=\s*\{(.*?)^\}', src, re.S | re.M)
ck('T1 词表存在且模块级唯一一份', bool(m) and src.count('COMBAT_STATE_MSG = {') == 1,
   '定义数=%s' % src.count('COMBAT_STATE_MSG = {'))
TABLE = {}
exe_err = ''
if m:
    ns = {}
    try:
        exec('_T = {%s}' % m.group(1), ns)
        TABLE = ns['_T']
    except Exception as e:
        exe_err = '%s: %s' % (type(e).__name__, e)
ck('T2 词表可 exec(引号/语法合法)', bool(TABLE), exe_err or str(len(TABLE)))

# ================= 2. 契约真源 =================
cl_src = open(CL, encoding='utf-8').read()
mc = re.search(r"state:\s*((?:'[a-z]+'(?:\|)?)+)", cl_src)
contract = re.findall(r"'([a-z]+)'", mc.group(1)) if mc else []
ck('T3 契约六档能从 combat_logic 真源解析', len(contract) == 6, str(contract))
ck('T4 表键集 == 契约全集(不多不少)', set(TABLE) == set(contract),
   '表=%s 契约=%s' % (sorted(TABLE), sorted(contract)))
ck('T5 词表无过时残留档(不留第二套旧口径)', not (set(TABLE) - set(contract)),
   str(sorted(set(TABLE) - set(contract))))

# ================= 3. 上屏代码体真源 =================
i0 = None
for i, ln in enumerate(lines):
    if "_st9 = _dl['state']" in ln:
        i0 = i - 1
        break
ck('T6 上屏段锚点可定位(语义锚, 不靠裸行号)', i0 is not None, str(i0))
body, i1 = [], None
if i0 is not None:
    for j in range(i0, min(i0 + 40, len(lines))):
        body.append(lines[j])
        if 'self._last_combat_state = _st9' in lines[j]:
            i1 = j
            break
seg = '\n'.join(body)
ck('T7 上屏段完整取到(有头有尾)', i1 is not None and len(body) > 12, '行数=%s' % len(body))
ck('T8 出口只用 _ulog, 零 _rlog 绕开归类', '_rlog(' not in seg and '_ulog(' in seg,
   'rlog=%s ulog=%s' % (seg.count('_rlog('), seg.count('_ulog(')))
ck('T9 旧硬名单 != cast 已拆除', "!= 'cast'" not in seg, '')
ck('T10 旧局部变量 _cstate_msg 全工程零残留', '_cstate_msg' not in src,
   '残留=%s' % src.count('_cstate_msg'))
_oo = re.findall(r"_[ru]log\(\s*(?:'[^']*'\s*,\s*)?[\"']无法解释", src)
ck('T11 旧红字文案的上屏出口已下线(注释讲来历不算)', len(_oo) == 0, '出口=%s' % (_oo,))
ck('T11b 该文案仅存在于注释(留史不复活)',
   all(l.strip().startswith('#') for l in src.split('\n') if '无法解释当前动作' in l), '')

# ================= 4. exec 真码 + 行为断言 =================
_calls = []
_err = []


class Self(object):
    _last_combat_state = None

    def _ulog(self, kind, msg, key=None, color=None, ttl_ms=5000):
        _calls.append((kind, msg, key))
        return True

    def _rlog(self, *a, **kw):        # 真码若还偷调旧口, 这里能抓到
        _err.append('_rlog 被调用(绕开归类)')


def run(state, dw0='右', t_dist=120, dx=5, dy=-40, last=None):
    del _calls[:]
    del _err[:]
    s = Self()
    s._last_combat_state = last
    g = {'COMBAT_STATE_MSG': TABLE, 'LOG_RED': (0, 0, 220)}
    code = re.sub(r'^ {8}', '', seg, flags=re.M)
    fn = 'def _f(_dl, _dw0, t_dist, _dx0, _dy0, self):\n' + \
        '\n'.join('    ' + x for x in code.split('\n'))
    ns = {}
    try:
        exec(fn, g, ns)
        ns['_f']({'state': state}, dw0, t_dist, dx, dy, s)
    except Exception as e:
        _err.append('%s: %s' % (type(e).__name__, e))
    return list(_calls), s._last_combat_state, list(_err)


c, last, e = run('cross')
ck('T12 ★cross 零上屏(本轮要根治的: 不再刷无法解释)', len(c) == 0 and not e,
   'calls=%s err=%s' % (c, e))
c, last, e = run('cast')
ck('T13 cast 零上屏(有意静默, 不算异常)', len(c) == 0 and not e, 'calls=%s err=%s' % (c, e))
c, last, e = run(None)
ck('T14 state=None 零调用且不抛', len(c) == 0 and not e, 'err=%s' % e)

c, last, e = run('pursue', dw0='左', t_dist=233)
ck('T15 pursue 文案与定稿原句一字不差',
   len(c) == 1 and c[0][0] == '行为' and c[0][1] == "射程外有怪 方位=左，正在靠近(距离233)" and not e,
   'got=%s err=%s' % (c, e))
c, last, e = run('slope', dw0='右', dx=37, dy=-88)
ck('T16 slope 文案带方位/X差/Y差(正负号在)', len(c) == 1 and c[0][0] == '行为'
   and c[0][1] == "跳起攻击 高处有怪 方位=右(X差+37 Y差-88)" and not e, 'got=%s' % (c,))
c, last, e = run('switch', dw0='左')
ck('T17 switch 原句 + 1参不误喂', len(c) == 1 and c[0][1] == "本侧无怪，切换锁定目标 方位=左" and not e,
   'got=%s' % (c,))
c, last, e = run('idle')
ck('T18 idle 0参分支不抛', len(c) == 1 and c[0][1] == "无目标，待机找怪中" and not e,
   'got=%s err=%s' % (c, e))

c, last, e = run('teleport')
ck('T19 契约外档 → 进异常栏', len(c) == 1 and c[0][0] == '异常', 'got=%s' % (c,))
ck('T20 异常文案写清责任方+合法集(用户: 写清楚一点)',
   bool(c) and c[0][0] == '异常' and 'combat_logic' in c[0][1]
   and 'idle|switch|pursue|cast|slope|cross' in c[0][1] and repr('teleport') in c[0][1],
   'msg=%s' % (c[0][1] if c else '',))

c, last, e = run('slope', last='slope')
ck('T21 同状态不重复上屏(去重仍生效)', len(c) == 0, 'calls=%s' % (c,))
c, last, e = run('cross', last='cast')
ck('T22 静默档也要更新 last(否则下帧重复判)', last == 'cross', 'last=%s' % (last,))

allok = True
miss = []
for st in ('pursue', 'slope', 'switch', 'idle', 'teleport'):
    cc = run(st)[0]
    if not cc or not cc[0][2]:
        allok = False
        miss.append(st)
ck('T23 每次上屏都带 key(hub 限频抓手真在用)', allok, str(miss))

allerr = []
for st in ('idle', 'switch', 'slope', 'pursue', 'cast', 'cross', 'teleport', None):
    allerr += run(st)[2]
ck('T24 ★八档全跑零异常留痕(防空跑假绿/防偷调旧口)', len(allerr) == 0, str(allerr[:2]))

ck('T25 有意静默只有 cast/cross 两档(不许把该说话的档捂掉)',
   sorted(k for k, v in TABLE.items() if v is None) == ['cast', 'cross'],
   str(sorted(k for k, v in TABLE.items() if v is None)))
ck('T26 静默两档确有专属行/专属分支(不是无声消失)',
   '需走梯子/瞬移跨层' in src and "state'] == 'cross'" in src.replace('"', "'"),
   '')
ck('T27 非静默档占位符个数与实参对得上', all(
    TABLE[k].count('%') == n for k, n in
    (('pursue', 2), ('slope', 3), ('switch', 1), ('idle', 0))), '')

bad = [x for x in R if not x[1]]
print('\n===== 结果: %d 项, 失败 %d =====' % (len(R), len(bad)))
sys.exit(1 if bad else 0)
