# -*- coding: utf-8 -*-
"""巡游到端 修后扫条核验 v2(只读不改) —— A6/A7/A12/A13 四条按第一版踩到的坑改对:
A6 用函数真实行域(含 end_lineno), 并把"切下层遇本层可打的怪"那处手清单列为已知挂账, 不误判成本链缺陷;
A7 用 AST 查真调用(两文件都查), 注释/文档字符串里的名字不算;
A12 只看"让位/缩回"那条支用的尺, 别处的 engaged 门归各链记账;
A13 比对串两边都去空白。
"""
import ast
import io
import re

CC = io.open('combat_core.py', encoding='utf-8').read()
DM = io.open('dt_main.py', encoding='utf-8').read()
tree = ast.parse(CC)
tree_dm = ast.parse(DM)
P = F = 0


def chk(n, c, ev=''):
    global P, F
    if c:
        P += 1
        print('  [PASS] %-48s %s' % (n, ev))
    else:
        F += 1
        print('  [FAIL] %-48s %s' % (n, ev))


feed = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_roam_feed_goal')
reset = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_combat_reset_roam')
feed_seg = ast.get_source_segment(CC, feed)
reset_seg = ast.get_source_segment(CC, reset)
L = CC.split('\n')

# --- 行为两处 ---
line = [l for l in L if 'return d <= max' in l]
chk('A1 到端判据= stop_d + LEAD', len(line) == 1 and '+ FAR_STOP_LEAD_PX' in line[0],
    line[0].strip()[:70] if line else '无')
chk('A2 两文件均无 stop_d 减号写法',
    not re.search(r'stop_d[\'\(]?[^-\n]{0,12}-\s*FAR_STOP_LEAD_PX', CC) and
    not re.search(r'stop_d[^-\n]{0,12}-\s*FAR_STOP_LEAD_PX', DM),
    '(沿革注释用全角减号, 不计)')
kp = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == '_roam_dest_keeps_pair']
chk('A3 keeps_pair 只剩同段续跑 1 处调用', len(kp) == 1, '行=%s' % [c.lineno for c in kp])
_par = {}
for _n in ast.walk(tree):
    for _ch in ast.iter_child_nodes(_n):
        _par[_ch] = _n


def _host_of(_n):
    while _n is not None and not isinstance(_n, ast.FunctionDef):
        _n = _par.get(_n)
    return _n.name if _n else '(模块级)'


_dep_calls = [c for c in ast.walk(tree)
              if isinstance(c, ast.Call) and getattr(c.func, 'attr', '') == '_roam_far_side_dest']
dep = sorted(c.lineno for c in _dep_calls)
hosts = sorted({_host_of(c) for c in _dep_calls})
# ★[2026-11-25 用户口径·行号会漂, 不许把行号当判据] 原写法写死 dep==[2050,2126], 任何一次注释增删都会
#   把它改红(本次就被判死侧合并尺多出的 4 行 combat_core 注释误报成"目的地分叉")。改按【宿主函数】核验:
#   目的地只许在 _roam_feed_goal 内算两处(to_opposite兜底 + 主出发), 出现在别的函数才是真分叉。
chk('A3b 目的地只在 _roam_feed_goal 内算 3 处(兜底+撞线掉头+主出发; 别处=分叉)',
    len(dep) == 3 and hosts == ['_roam_feed_goal'], '行=%s 宿主=%s' % (dep, hosts))
chk('A3c 主出发支已无 or 复用式', re.search(r'keeps_pair\([^)]*\)\s*\n?\s*or\s*self\._roam_far_side_dest', CC) is None)

# --- 计时到停车支内容(刀8: 4~6s计时到=唯一停车判据) ---
m = re.search(r"if _now_p >= float\(getattr\(self, '_roam_walk_deadline', 0\) or 0\):\n((?:[ \t]+.*\n){1,14})", feed_seg)
blk = m.group(1) if m else ''
for nm, sub in (('清 dest', '_clear_dest = None'), ('成对清 meta', '_clear_dest_meta = None'),
                ('置保持放大', '_far_persist_expand = True'), ('交空目标', "m.clear_goal('行走计时到停点')"),
                ('置 wait_expand', "_clear_phase = 'wait_expand'"), ('return 收口', 'return')):
    chk('A4 计时到停车支 %s' % nm, sub in blk)
# --- 撞线掉头支内容(刀8: 撞极限线不停, 重算远端掉头续走) ---
m2 = re.search(r"if _arrived_far\(_dest\):\n((?:[ \t]+.*\n){1,8})", feed_seg)
blk2 = m2.group(1) if m2 else ''
chk('A4b 撞线支掉头重算远端', '_rev = self._roam_far_side_dest()' in blk2 and '_clear_dest = _rev' in blk2)
chk('A4c 撞线支不停车(无 wait_expand/无放大开关)', 'wait_expand' not in blk2 and '_far_persist_expand' not in blk2)

# --- A6 手抄清相位: 区分 出口内 / 切下层支(已知挂账) / 其它(真缺陷) ---
sites = [i + 1 for i, l in enumerate(L) if re.search(r"self\._clear_phase\s*=\s*''", l)]
in_reset = [x for x in sites if reset.lineno <= x <= reset.end_lineno]
cross_gate = [x for x in sites if feed.lineno <= x <= feed.end_lineno
              and any('切下层遇本层可打的怪' in L[y] for y in range(x - 1, max(0, x - 4), -1))]
other = [x for x in sites if x not in in_reset and x not in cross_gate]
chk('A6 出口之外只剩"切下层遇怪"那处手抄(已挂账), 无新增手抄', not other,
    '出口内=%s 切下层支=%s 其它=%s' % (in_reset, cross_gate, other))

# --- A7 退场机制: AST 真调用(两文件) ---
c1 = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == '_far_should_expand']
c2 = [n.lineno for n in ast.walk(tree_dm) if isinstance(n, ast.Call) and (
    getattr(n.func, 'attr', '') == '_far_should_expand' or getattr(n.func, 'id', '') == '_far_should_expand')]
chk('A7 _far_should_expand 无活调用(两文件 AST)', not c1 and not c2, 'cc=%s dm=%s' % (c1, c2))

# --- A8 贴边尺与停距尺 ---
min_side = float(re.search(r'^ROAM_MIN_SIDE_PX\s*=\s*([\d.]+)', DM, re.M).group(1))
smax = float(re.search(r'^FAR_STOP_MAX_PX\s*=\s*([\d.]+)', DM, re.M).group(1))
lead = float(re.search(r'^FAR_STOP_LEAD_PX\s*=\s*([\d.]+)', DM, re.M).group(1))
chk('A8 贴边门只作用于台长(span>=2×%g), 不拦停点' % min_side,
    'if span < 2.0 * ROAM_MIN_SIDE_PX' in CC and min_side < smax + lead,
    'span门=%g 停点外沿=%g' % (min_side, smax + lead))

# --- A9/A10 到端后不换端、复位只保 cross_down ---
we = feed_seg[feed_seg.index("== 'wait_expand'"):]
we = we[:we.index("if _ph == 'to_opposite'")]
chk('A9 wait_expand 支内不再算目的地(不空走)', 'self._roam_far_side_dest()' not in we, '支内长=%d' % len(we))
chk('A9b wait_expand 支保留"不换端"文案与松键', '不换端' in we and "m.clear_goal('到端无怪→原地放大等(不换端)')" in we)
chk('A10 复位只保 cross_down(wait_expand 由打完怪清)', "== 'cross_down'" in reset_seg and "'wait_expand'" not in reset_seg)

# --- A11 出发等待门(用户11-26: 没怪也不要当帧, 0.5~1s连续随机出发) ---
chk('A11 出发等待门0.5~1s连续随机(首帧定死, 到点才出发)',
    'self._roam_patrol_deadline = _now_c + random.uniform(500.0, 1000.0)' in feed_seg
    and "if _now_c < float(getattr(self, '_roam_patrol_deadline', 0) or 0):" in feed_seg)

# --- A12 让位/缩回这一把尺 ---
i_e = feed_seg.index("_eng_e = self._far_lock_backoff_ok()")
i_r = feed_seg.index("self._combat_reset_roam('怪进常规范围→让位打怪')")
tail = feed_seg[i_e:i_r]
after = feed_seg[i_r:i_r + 1200]
chk('A12 巡游让位支的闸=_far_lock_backoff_ok 且支内无 engaged',
    '_roam_enemy_engaged' not in tail and 'm.clear_goal(' in after,
    '支内长=%d engaged=%s 复位后有松键=%s' % (len(tail), '_roam_enemy_engaged' in tail, 'm.clear_goal(' in after))
chk('A12c ②支复位入口同一把尺(if self._far_lock_backoff_ok(): 紧在前)',
    0 < feed_seg.index('if self._far_lock_backoff_ok():') < feed_seg.index("self._combat_reset_roam('锁怪进常规范围')"))
bk = [i + 1 for i, l in enumerate(L) if '_far_lock_backoff_ok(' in l and not l.strip().startswith('#')]
chk('A12b 缩回/让位统一读这把尺(≥3处含定义)', len(bk) >= 3, '行=%s' % bk)
eng_other = [(i + 1, l.strip()[:56]) for i, l in enumerate(L)
             if 'self._roam_enemy_engaged()' in l and not l.strip().startswith('#')]
print('        (别链记账)仍在用 engaged 的其它门: %s' % eng_other)

# --- A13 唯一真源 ---
bad = []
for nm in ('FAR_STOP_MIN_PX', 'FAR_STOP_MAX_PX', 'FAR_NOFOLD_MIN_BAND_PX', 'FAR_STOP_LEAD_PX'):
    a = float(re.search(r'^%s\s*=\s*([\d.]+)' % nm, DM, re.M).group(1))
    b = float(re.search(r'^%s\s*=\s*([\d.]+)' % nm, CC, re.M).group(1))
    ov = ('combat_core.%s=%s' % (nm, nm)) in DM.replace(' ', '').replace('\t', '')
    if a != b or not ov:
        bad.append((nm, a, b, ov))
chk('A13 四常量 主值=兜底值 且 dt_main 覆盖块在位', not bad, str(bad))

# --- A14 到端→跨层 接通 ---
chk('A14 wait_expand 支内可发起下跳', "_clear_phase = 'cross_down'" in we)
chk('A14b wait_expand 支内可去跨台', '_lay' in we or '跨台' in we)

print('\n扫条结果: %d PASS / %d FAIL' % (P, F))
raise SystemExit(0 if F == 0 else 1)
