# -*- coding: utf-8 -*-
"""[2026-11-24 巡游让位只认唯一闸·L2 自检]
真码抠 _far_lock_backoff_ok / _combat_reset_roam 挂 stub 跑行为, 再用结构断言证明"多的那一套"已拆净。
正: 该让位的场合(锁到+同线+进常规范围)仍让位, 复位字段一项不丢, cross_down 保护照旧;
反: 不该让位的场合(无锁/不同线/远怪/在 to_opposite 但够不着)一律不让位 —— 旧后门正是死在"在 to_opposite
    就作废"这一条上, 所以"to_opposite + 够不着"必须是【不让位】, 这是本次修复的正面判据。
"""
import ast
import io
import re
import sys

CC = r'G:\DeskTools_src\combat_core.py'
src = io.open(CC, encoding='utf-8', errors='ignore').read()
tree = ast.parse(src)
want = {'_far_lock_backoff_ok': None, '_combat_reset_roam': None, '_far_cross_down_pending': None}
for nd in ast.walk(tree):
    if isinstance(nd, ast.FunctionDef) and nd.name in want:
        want[nd.name] = ast.get_source_segment(src, nd)
for k, v in want.items():
    assert v, '没抠到 %s' % k
    assert v.lstrip().startswith('def %s' % k), '%s 抠错' % k

LOG = []
# ★[2026-11-24(二) 脚手架修复, 非产品码] 同 _t_reset_one: 出口引用了模块常量 HANDOVER_MIN_MS,
#   exec 命名空间必须带上, 否则 NameError。取盘上真值, 不写死。
_HB = float([ln.split('=')[1].split('#')[0] for ln in src.split('\n')
             if ln.startswith('HANDOVER_MIN_MS')][0])
ns = {'_debug_log': lambda *a, **k: LOG.append(str(a[0] if a else '')), 'time': __import__('time'),
      'HANDOVER_MIN_MS': _HB}
# get_source_segment 返回的片段 def 在第 0 列、函数体保留原 8 列缩进 → 直接 exec 即为模块级函数
exec(compile('import time\n' + want['_far_cross_down_pending'] + '\n\n'
             + want['_far_lock_backoff_ok'] + '\n\n' + want['_combat_reset_roam'],
             '<f>', 'exec'), ns)

FAIL = []
NEED = 0


def ck(name, ok, extra=''):
    global NEED
    NEED += 1
    print('%s %-58s %s' % ('[OK]' if ok else '[FAIL]', name, extra))
    if not ok:
        FAIL.append(name)


class S(object):
    # 真码挂到 stub 上(不复制任何判据逻辑)
    _far_lock_backoff_ok = ns['_far_lock_backoff_ok']
    _combat_reset_roam = ns['_combat_reset_roam']
    _far_cross_down_pending = ns['_far_cross_down_pending']
    def __init__(self, ph='to_opposite'):
        self._combat_decision_packet = {}
        self._same_line = True
        self._far_range_cfg_v = (300,)
        self._clear_phase = ph
        self._clear_dest = (118, 82)
        self._clear_dest_meta = {'far': (139, 81), 'stop_d': 23.0, 'dest': (118, 82)}
        self._clear_down_tid = 2
        self._clear_idle_t = 999.0
        self._clear_cut_done = True
        self._clear_expand_t = 123.0
        self._far_persist_expand = True
        self._on_target_layer = True      # 跨层闸可控: 是否已落到出发时锁存的那层绿线

    def _roam_monster_same_line(self, x, y):
        return self._same_line

    def _roam_on_target_layer(self):
        return self._on_target_layer

    def _far_range_cfg(self):
        return self._far_range_cfg_v


def lock(s, dist, same=True):
    # ★2026-11-26 随方案A补齐: 真机上包 target 与 _b_lock 同步出包, 桩必须同锁同包
    #   (旧桩只设包不设锁=模拟了真机不存在的"包活锁死"幽灵态, 当年闸不看锁故露不出来)
    s._b_lock = (700, 500)
    s._combat_decision_packet = {'target': (700, 500), 'dist': dist}
    s._same_line = same


# ---- 行为: 唯一闸正反 ----
s = S()
ck('Y1 无锁(决策包空) → 不让位', s._far_lock_backoff_ok() is False)
# ★回归钉(2026-11-26 幽灵复位): 包带旧 target 但锁已没(漏检宽限留包/判死当帧撕包窗口) → 一律不过闸
s._combat_decision_packet = {'target': (700, 500), 'dist': 100}
s._same_line = True
ck('Y1b 幽灵态(包有旧target·无锁) → 不过闸(不复位/不缩回/不让位)',
   s._far_lock_backoff_ok() is False)
lock(s, 500, same=False)
ck('Y2 锁到但不同线 → 不让位(保持放大继续走)', s._far_lock_backoff_ok() is False)
lock(s, 500, same=True)
ck('Y3 锁到+同线+远(500>300) → 不让位 ★本次要修的核心', s._far_lock_backoff_ok() is False)
lock(s, 200, same=True)
ck('Y4 锁到+同线+进常规范围(200<=300) → 让位', s._far_lock_backoff_ok() is True)

# ---- 行为: 跨层途中闸(11-24 用户「下跳的要下跳到绿线上重合才收」) ----
s = S('cross_down')
lock(s, 200, same=True)
s._on_target_layer = False
ck('Y4b 跨层途中(未落到目标层绿线) → 不放行: 保持放大、不让位',
   s._far_cross_down_pending() is True and s._far_lock_backoff_ok() is False)
s._on_target_layer = True
ck('Y4c 落到目标层绿线重合 → 同条件即放行(缩回/让位照常)',
   s._far_cross_down_pending() is False and s._far_lock_backoff_ok() is True)
s._on_target_layer = False
s._clear_down_tid = None
ck('Y4d 没锁存到层号(旧状态遗留) → 降级放行, 绝不让放大卡在半开',
   s._far_cross_down_pending() is False and s._far_lock_backoff_ok() is True)
s = S('to_opposite')
lock(s, 200, same=True)
ck('Y4e 平层巡游 → 跨层闸不参与, 仍只看 同线+常规范围',
   s._far_cross_down_pending() is False and s._far_lock_backoff_ok() is True)

# ---- 行为: 复位出口清得全 + 保护仍在 ----
s = S('to_opposite')
ck('Y5 复位(to_opposite) 返回 True=可清相位', s._combat_reset_roam('test') is True)
ck('Y6 复位后 phase/dest/meta/idle_t 清齐',
   s._clear_phase == '' and s._clear_dest is None and s._clear_dest_meta is None and s._clear_idle_t == 0)
ck('Y7 复位后 down_tid/expand_t/cut_done/persist_expand 一并清(手工那套删了不丢项)',
   s._clear_down_tid is None and s._clear_expand_t == 0 and s._clear_cut_done is False
   and s._far_persist_expand is False)
s = S('cross_down')
r = s._combat_reset_roam('test')
ck('Y8 复位(cross_down) 返回 False=不清相位', r is False)
ck('Y9 ★反证: cross_down 保护真生效(相位/进度未被抹)',
   s._clear_phase == 'cross_down' and s._clear_cut_done is True and s._clear_down_tid == 2)

# ---- 结构: 旧的那一套拆净 ----
# ★断言只针对【活代码】: 先剥注释(本轮修复把旧写法作为来历写进注释, 不剥会自己抓自己 —— 首轮 S1/S2/S3/S8
#   四条红就是这个原因, 逐行核对过命中全在 # 注释内, 不是产品残留)。
CODE = re.sub(r'#.*', '', src)
i0 = CODE.index('_eng_e = self._far_lock_backoff_ok()')
body = CODE[i0:]
seg = body[:body.index('_arr = getattr(self')]
ck('S1 后门彻底消失(活代码无 `or _ph == ...to_opposite`)',
   len(re.findall(r"or _ph == ['\"]to_opposite", CODE)) == 0)
ck('S2 让位前置不再看 _b_lock(唯一判据只剩 backoff)',
   re.search(r'_has_e(?!nemy)', CODE) is None,   # 注意: 裸 _has_e 不能被 _roam_has_enemy 子串冒充
   '命中=%s' % (re.findall(r'.{6}_has_e(?!nemy).{0,8}', CODE),))
ck('S3 让位入口只有一条: if _eng_e:', CODE.count('if _eng_e:') == 1 and '_eng_e = self._far_lock_backoff_ok()' in CODE)
ck('S4 让位块已彻底交棒唯一出口(手工清理与 _reset_e 中间变量一并退场, 11-24 收编)',
   '_reset_e' not in CODE and 'if _reset_e:' not in CODE)
ck('S5 锁怪进常规范围支: 手工清理已删, 只调唯一出口',
   CODE.count("self._combat_reset_roam('锁怪进常规范围')") == 1
   and "self._clear_phase = ''" not in CODE[CODE.index("self._combat_reset_roam('锁怪进常规范围')"):
                                          CODE.index("self._combat_reset_roam('锁怪进常规范围')") + 900])
ck('S6 诊断行已换现行尺(不再冒充 engaged 为让位判据)',
   'yield=%s' in CODE and 'engaged=%s' not in CODE)
ck('S7 _roam_enemy_engaged 正当用途未误删(刀7删feed腿后余下跳一处仍在)',
   CODE.count('self._roam_enemy_engaged()') == 1)
ck('S8 文案与判据同步(旧"够得着=%s"假信息已从活代码清除)', '够得着=%s' not in CODE)
ck('S9 clear_goal 原因串同步为新口径', '怪进常规范围→停巡游' in CODE)
ck('S10 让位块内不再有任何 _far_persist_expand 手工清零(缩回只由复位出口做)',
   '_far_persist_expand' not in seg)


print('\n===== 结果: %d 项, 失败 %d =====' % (NEED, len(FAIL)))
for f in FAIL:
    print('   FAIL ->', f)
sys.exit(1 if FAIL else 0)
