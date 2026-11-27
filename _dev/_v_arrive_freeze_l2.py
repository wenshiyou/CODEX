# -*- coding: utf-8 -*-
"""刀16-E 落地冻结巡游(复用现成接管保持尺) —— L2 卷, 抽盘上真码。

用户 2026-11-26 两句原话是本卷验收标准:
  「每次上完梯跨层后的巡游给他冻结个一秒, 给重新清怪锁怪一个时间, 不要上去就乱跑」
  「坐标巡路的目标你不要清掉了」
所以本卷重点不是"挡没挡", 而是【挡的时候绝不能碰坐标巡路目标】, 且跨层动作不被延后。
"""
import re
import sys

DT = r'G:\DeskTools_src\dt_main.py'
CC = r'G:\DeskTools_src\combat_core.py'
results = []


def chk(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print('[%s] %s %s' % ('PASS' if cond else 'FAIL', name, detail))


def read(p):
    return open(p, encoding='utf-8').read()


_dt = read(DT)
_cc = read(CC)

# ---- 1. 冻结只落在"到新平台唯一收口"里, 且用的是现成尺(不硬编码秒数) ----
_m = re.search(r"def _reset_lock_after_arrival\(self, source=''\):(.*?)\n    def ", _dt, re.S)
chk('1 找到落地唯一收口函数体', bool(_m), '')
_body = _m.group(1) if _m else ''
chk('2 冻结设在收口函数内', '_mv_roam_block_t' in _body, '')
chk('3 复用现成尺 HANDOVER_MIN_MS(不硬编码 1000, 且带模块前缀)',
    'int(_now_arr) + combat_core.HANDOVER_MIN_MS' in _body, '')
chk('4 该尺=用户 11-24 定稿的 1 秒(HANDOVER_MIN_MS=1000)',
    re.search(r'HANDOVER_MIN_MS\s*=\s*1000', _cc) is not None, '')
chk('5 不再借道出发等待窗(不碰 _roam_patrol_deadline/_clear_idle_t)',
    '_roam_patrol_deadline' not in _body and 'self._clear_idle_t' not in _body, '')
chk('6 冻结行只在收口内出现一次(不在每帧路径刷它)', _body.count('_mv_roam_block_t =') == 1,
    'n=%d' % _body.count('_mv_roam_block_t ='))
chk('7 落地连发被现成冷却挡住(500ms 早退在冻结之前)',
    0 <= _body.find('return False') < _body.find('_mv_roam_block_t'), '')
chk('8 有异常栏留行(用户要能在异常栏看到今天这几项)',
    "log='exception'" in _body and '[落地冻结巡游]' in _body, '')

# ---- 9~13: 抽 _feed_dest 真码(巡游目标唯一喂入口), 验"挡时不清目标" ----
_i = _cc.index('def _feed_dest(pt, src):')
_blk = _cc[_cc.rfind('\n', 0, _i) + 1:]
_end = _blk.index("# ★★[2026-11-21 用户定稿「下层机制")
_blk = _blk[:_end]                              # 截到"切下层"专属分支之前(那是既有代码, 本卷不改它)
_blk = re.sub(r'^ {16}', '', _blk.split('\n', 1)[1], flags=re.M)   # 剥到函数体基准缩进
_hb_hit = [0]


def _dlog(*a, **k):
    # 拦下的那一支才会打 [切换保持] → 用它证明"没清目标"是拦出来的, 不是没跑到
    if a and isinstance(a[0], str) and a[0].startswith('[切换保持]'):
        _hb_hit[0] += 1


_ns = {'time': __import__('time'), '_debug_log': _dlog,
       'HANDOVER_MIN_MS': int(re.search(r'HANDOVER_MIN_MS\s*=\s*(\d+)', _cc).group(1))}


class _M(object):
    def __init__(self):
        self.feeds = []
        self.clears = []

    def feed(self, kind, pt, src):
        self.feeds.append((kind, pt, src))

    def clear_goal(self, why):
        self.clears.append(why)          # ← 一旦被调 = 目标被清, 本卷判红


_ns['m'] = _M()
exec('def feed_dest(self, pt, src, now_ms):\n' + '\n'.join('    ' + x for x in _blk.splitlines())
     + '\n    return None', _ns)
_fd = _ns['feed_dest']


class B(object):
    def __init__(self, block_at):
        self._mv_roam_block_t = block_at


# 落地那一刻: 按 dt_main 同法设尺。★真码 1913 行自己取 time.time()*1000, 不吃入参时间,
#   所以本卷必须用【真实时间基准】造尺(用 1970 年假基准会让 _hb_left 变成巨大负数, 闸根本不触发,
#   下面的"没清目标"就成了假绿 —— 第一版就是这么错的, 已被第 9 项抓出)。
import time as _T
_now = _T.time() * 1000.0
b = B(int(_now) + 1000)                          # 落地: 尺钉在 1 秒后
mm = _ns['m']
mm.feeds.clear()
mm.clears.clear()
_fd(b, (900, 400), '清台巡游', _now + 100.0)          # 冻结期内巡游想重新喂目标
chk('9 冻结期内: 巡游目标没被喂进来(不发巡游)', mm.feeds == [], str(mm.feeds))
chk('10 冻结期内: 【坐标巡路目标一个字节都没清】(用户红线)', mm.clears == [], str(mm.clears))
_n_before = len(mm.feeds)
_fd(b, (900, 400), '切下层', _now + 100.0)            # 同场试跨层动作
chk('11 跨层(切下层)不走巡游喂入、也没被清目标(这一秒不延后跨层)',
    len(mm.feeds) == _n_before and mm.clears == [],
    'feeds=%d clears=%d' % (len(mm.feeds), len(mm.clears)))
# ★闸必须真的响过: [切换保持] 这条 debug 行只在拦的时候打, 用它反证第 9~11 项不是"没跑到"
chk('11b 拦的那支确实执行过(不是时间基准错造成的假绿)',
    '[切换保持]' in _blk and _hb_hit[0] > 0, 'hb_hit=%d' % _hb_hit[0])

# 1 秒后放开(真等, 尺是墙钟尺)
_T.sleep(1.06)
mm.feeds.clear()
_fd(b, (900, 400), '清台巡游', _T.time() * 1000.0)
chk('12 过 1 秒后巡游自动恢复喂目标(不会永冻)', len(mm.feeds) == 1, str(mm.feeds))
chk('13 恢复后仍不清目标', mm.clears == [], str(mm.clears))

# 14 尺早过期的场景: 不依赖任何清零口
b2 = B(int(_now) - 1000)
mm.feeds.clear()
_fd(b2, (700, 300), '巡坐标', _T.time() * 1000.0)
chk('14 尺已过期→坐标巡路照常喂(尺只钉一次, 不越滚越远)', len(mm.feeds) == 1 and mm.clears == [],
    'feeds=%d clears=%d' % (len(mm.feeds), len(mm.clears)))

# ---- 15~16 常设防线: 跨模块常量必须带模块前缀 ----
# ★这条不是锦上添花: 实测犯过。dt_main:40 是 `import combat_core`(模块级, 不是 from import *),
#   而 HANDOVER_MIN_MS 定义在 combat_core:47。裸写 → py_compile 过、抽码卷也过(它只读文本),
#   真机一落地就 NameError, 且炸在收口函数中段 → 后面开锁/清锁/日志整段不执行。
_code_only = lambda s: '\n'.join(
    x for x in s.splitlines() if not x.strip().startswith('#'))   # 注释里的裸名无害, 不参与判红
_body_lines = [x for x in _code_only(_body).splitlines() if 'HANDOVER_MIN_MS' in x]
_bare = [x.strip() for x in _body_lines
         if re.search(r'(?<![\w.])HANDOVER_MIN_MS', x.replace('combat_core.HANDOVER_MIN_MS', ''))]
chk('15 冻结块内跨模块常量全部带 combat_core. 前缀(无裸名)', bool(_body_lines) and not _bare,
    '裸名行=%s' % _bare)
_all_bare = re.findall(r'(?<![\w.])(HANDOVER_MIN_MS)', _code_only(_dt).replace('combat_core.HANDOVER_MIN_MS', ''))
chk('16 dt_main 代码行无裸 HANDOVER_MIN_MS 残留', len(_all_bare) == 0, '出现=%d' % len(_all_bare))
# 定义源唯一性: 只许 combat_core 一处定义
_defs = re.findall(r'^HANDOVER_MIN_MS\s*=', _cc, re.M) + re.findall(r'^HANDOVER_MIN_MS\s*=', _dt, re.M)
chk('17 HANDOVER_MIN_MS 定义源全工程唯一(combat_core)', len(_defs) == 1, 'defs=%d' % len(_defs))

# ============ 18~28 选甲·按场合分档(2026-11-26「听你的改吧」+「上梯卡住有上梯解卡, 别冻」) ============
# 要害不是"冻得对不对"这一件事, 而是【白名单与实际调用点会不会悄悄脱钩】: source 是调用方手写的中文
# 文案, 谁改文案/加场合, 分档就静默失效(同 cross 那次"手写词表与契约不同步")。所以这里把六处调用点
# 逐一对账, 并且真 exec 分档码验行为 —— 光读文本验不出"同层场合其实还是改了尺"。
_pm = re.search(r'^ARRIVAL_ROAM_FREEZE_PREFIXES\s*=\s*\(([^)]*)\)', _dt, re.M)
chk('18 白名单常量存在(dt_main 常量区, 单一定义处)', bool(_pm), '')
_prefixes = tuple(x.strip().strip("'\"") for x in _pm.group(1).split(',') if x.strip()) if _pm else ()
chk('19 白名单恰为三项(横跳挂梯放弃已按用户"卡住归解卡"撤出)', len(_prefixes) == 3, str(_prefixes))

# 用全文正则而不是逐行: '爬梯保命超时收尾' 那处调用参数换行了, 逐行匹配会漏数(第一版就漏成 5 处)。
_calls = re.findall(r"self\._reset_lock_after_arrival\(\s*'([^']*)'", _dt)
chk('20 调用点恰好六处(新增落地场合没登记进来就红)', len(_calls) == 6, str(_calls))
_froze = [x for x in _calls if x.startswith(_prefixes)]
_nope = [x for x in _calls if not x.startswith(_prefixes)]
chk('21 白名单内场合=下跳落地/换台台号变化',
    sorted(_froze) == sorted(['下跳落地延迟150ms', '换台台号变化清锁重锁(台%d→台%d)']), str(_froze))
chk('22 白名单外场合=台子端点/边界拉回/横跳挂梯放弃/爬梯保命超时收尾',
    sorted(_nope) == sorted(['台子端点', '边界拉回', '横跳挂梯放弃', '爬梯保命超时收尾']), str(_nope))
# ★27 "梯到顶"不在 _calls 里(它是同一调用点 else 分支的值), 必须单独对账接线, 否则白名单里这项成空挂:
#    真到顶走 '梯到顶'(冻), 总超时保命走 '爬梯保命超时收尾'(不冻) —— 分名这一笔是用户本轮要求的落点。
chk('27 到顶处按现成结论 _arrive_why 分名接线(真到顶冻·保命超时不冻)',
    re.search(r"'爬梯保命超时收尾'\s*if\s*str\(_arrive_why\)\.startswith\('总超时'\)\s*else\s*'梯到顶'",
              _dt) is not None and '梯到顶' in _prefixes, '')
chk('28 卡住出口不许进白名单(冻结管不到解卡, 也不该占那一秒)',
    not any(k in _prefixes for k in ('横跳挂梯放弃', '保命超时', '总超时')), str(_prefixes))

# 23 分档门必须在: 设尺行不能退回无条件执行(否则 21/22 全对也白搭)
_bl = [x for x in _body.splitlines() if not x.strip().startswith('#')]
_ai = next((i for i, x in enumerate(_bl) if 'self._mv_roam_block_t =' in x), -1)
chk('23 设尺挂在 if _freeze_arr 门内(未退回无条件)',
    _ai > 0 and _bl[_ai - 1].strip() == 'if _freeze_arr:', repr(_bl[_ai - 1].strip()) if _ai > 0 else '未找到')
# 24 日志两个场合都在门外(不许把"没冻"这件事记成看不见)
_li = next((i for i, x in enumerate(_bl) if 'self._rlog_throttle' in x), -1)
chk('24 冻/不冻都留一行异常栏日志(单口不另开第二条)',
    _li > _ai and _bl[_li].strip().startswith("self._rlog_throttle('arrive_roam_hold',")
    and sum(1 for x in _bl if '_rlog_throttle' in x) == 1, 'n_log=%d' % sum(1 for x in _bl if '_rlog_throttle' in x))

# ---- 25~26 真 exec 分档码验行为(替身 self, 不碰真引擎) ----
_i2 = _body.find('_freeze_arr = ')
_seg = _body[_i2:_body.find('self._rlog_throttle')]
_seg = re.sub(r'^ {8}', '', _seg.rstrip(), flags=re.M)
_ccstub = type('cc', (), {'HANDOVER_MIN_MS': _ns['HANDOVER_MIN_MS']})
_ns2 = {'combat_core': _ccstub, 'ARRIVAL_ROAM_FREEZE_PREFIXES': _prefixes}
exec('def freeze(self, source, _now_arr):\n' + '\n'.join('    ' + x for x in _seg.splitlines())
     + '\n    return getattr(self, "_mv_roam_block_t", None)', _ns2)
_fr = _ns2['freeze']


class S(object):
    _mv_roam_block_t = 111          # 哨兵值: 不许被碰


_t0 = 5000000.0
_r_no = _fr(S(), '台子端点', _t0)
_r_no2 = _fr(S(), '边界拉回', _t0)
_r_no3 = _fr(S(), '横跳挂梯放弃', _t0)          # ★卡住出口: 用户明令不冻
_r_no4 = _fr(S(), '爬梯保命超时收尾', _t0)      # ★卡住出口: 用户明令不冻
chk('25 同层修正+卡住出口四场合: 尺一个字节都没改(仍哨兵值 111)',
    _r_no == 111 and _r_no2 == 111 and _r_no3 == 111 and _r_no4 == 111,
    '端点=%s 拉回=%s 挂梯=%s 保命=%s' % (_r_no, _r_no2, _r_no3, _r_no4))
_r_yes = _fr(S(), '梯到顶', _t0)
_r_yes2 = _fr(S(), '换台台号变化清锁重锁(台1→台3)', _t0)
_r_yes3 = _fr(S(), '下跳落地延迟150ms', _t0)
chk('26 该冻三场合: 尺按现成 1 秒钉上(带动态后缀的 source 也命中)',
    _r_yes == int(_t0) + _ns['HANDOVER_MIN_MS']
    and _r_yes2 == int(_t0) + _ns['HANDOVER_MIN_MS']
    and _r_yes3 == int(_t0) + _ns['HANDOVER_MIN_MS'],
    '到顶=%s 换台=%s 下跳=%s' % (_r_yes, _r_yes2, _r_yes3))

print('\n===== 结果: %d 项, 失败 %d =====' % (len(results), sum(1 for _, ok, _ in results if not ok)))
sys.exit(1 if any(not ok for _, ok, _ in results) else 0)
