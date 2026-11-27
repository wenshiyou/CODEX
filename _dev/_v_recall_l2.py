# -*- coding: utf8 -*-
# ★[2026-11-24 L2·体系重构刀①②] #73 基点挽回哨兵线程体真码卷(从 dt_main.py 截 _recall_loop 整段 exec)。
# 用户终口径: 挽回=最高权终极兜底(v2"三线持续5秒对不上→强制一次全屏人名对比" + 刀②「不管什么情况,
#   一直丢失不回最后都要能恢复」=lost不再豁免监控、名字不在场轨迹不合同样起表、线1读刀①干净名字线)。
# 本卷对审(只卷线程体——全屏对比执行在B线程名线, 不在本SEG):
#   A. 三线对得上(走路/名字跟人) = 零发令零起表; 名字不在场但轨迹不合 = 同样起表满5秒发令(刀②);
#   B. 对不上连续满5秒 → fullscan(账无pt); 4.8秒不发; 中途任何一拍对上=清零, 断续不满5秒不发;
#      发令后消费口不来时, 限频1000ms才允许第二本账(兜底不连烧);
#   C. 瞬移专链豁免保留; lost接管照兜; 新鲜门=faststep(过期线不当身份在场); 分数门已迁刀①写方;
#   D. 结构: 线程体不再引用污染变量_raw_char_pos/_role_track, 名字线写方唯一。
# 沙箱惯例(KEY_FACTS): ns必带线程体用到的【全部】模块常数(第3次翻车教训); 账类用独立实例。
import io, sys
sys.path.insert(0, r'H:\conda\envs\yolo26\Lib\site-packages')
import time as _real_time

SRC = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf8').read()
A = '    def _recall_loop(self):'
B = '    # ==================== 打怪区域·边界守护独立线程'
i = SRC.index(A); j = SRC.index(B)
assert SRC.count(A) == 1 and SRC.count(B) == 1, '段锚不唯一'
SEG = SRC[i:j]

def pick(name, cast):
    import re
    ms = re.findall(r'^' + name + r'\s*=\s*([\-\d.]+)', SRC, re.M)
    assert ms, '缺常数 ' + name
    return cast(ms[-1])          # 同名多次定义时以【运行时生效的末值】为准

NS = {
    'RECALL_TICK_MS': pick('RECALL_TICK_MS', int),
    'RECALL_LEDGER_MS': pick('RECALL_LEDGER_MS', int),
    'RECALL_MISMATCH_MS': pick('RECALL_MISMATCH_MS', int),
    'RECALL_DOT_MOVE_MIN': pick('RECALL_DOT_MOVE_MIN', float),
    'RECALL_C_MOVE_MIN': pick('RECALL_C_MOVE_MIN', float),
    'EXTRAP_DOT_WIN_MS': pick('EXTRAP_DOT_WIN_MS', int),
    'PURPLE_K_DEFAULT': pick('PURPLE_K_DEFAULT', float),
    'ROLE_TRACK_DEFAULT': {'thr': 0.6, 'maxmove': 100, 'faststep': 1.5},
}
import re as _re
_m = _re.search(r'^K_MIN, K_MAX = ([\-\d.]+), ([\-\d.]+)', SRC, _re.M)
assert _m, 'K_MIN/K_MAX 定义式变了'
NS['K_MIN'], NS['K_MAX'] = float(_m.group(1)), float(_m.group(2))
assert NS['RECALL_MISMATCH_MS'] == 5000, '对不上尺≠用户口径5秒'
_code_only = '\n'.join(_ln.split('#', 1)[0] for _ln in SEG.splitlines())
for _gone in ('RECALL_SEP_MS', 'RECALL_ADVANCE_MAX_MS', 'RECALL_CONFIRM_N', "'paste'", "'anchor'", "'advance'"):
    assert _gone not in _code_only, '线程体代码还引用已退役口径 ' + _gone
exec(compile('class RECALL:\n' + SEG, '<recall_l2>', 'exec'), NS)

T0 = 1000000000
LOGS = []

class FakeT:
    def __init__(s):
        s.t = float(T0)
        s.n = 0
        s.stop = 10 ** 9
    def time(s):
        return s.t / 1000.0
    def sleep(s, d):
        s.t += d * 1000.0

FAILS = []
TOTAL = [0]
def ck(name, cond):
    TOTAL[0] += 1
    print(('OK   ' if cond else 'FAIL ') + name)
    if not cond:
        FAILS.append(name)

def mk(dot_fn, sp_fn, rp_fn=None, score=0.9, tp='idle', freeze=None, running=True, k=16.4):
    o = NS['RECALL']()
    o._running = running
    o._random_running = False
    ft = FakeT()
    NS['time'] = ft
    o._pred_dot = lambda: dot_fn(int(ft.t))
    o._dot_hist_at = lambda tq: dot_fn(int(tq))
    o._purple_k = k
    def spf():
        t = int(ft.t)
        v = sp_fn(t)
        o._player_screen_pos = None if v is None else (float(v[0]), float(v[1]))
        return v
    def _rawrp():
        t = int(ft.t)
        v = rp_fn(t) if rp_fn else None
        o._name_line_t = t
        o._name_line_pos = None if v is None else (float(v[0]), float(v[1]))
    o._tick_sp = spf
    o._tick_rp = _rawrp
    o._player_screen_pos = None
    o._name_line_pos = None
    o._name_line_t = 0
    o._tp_fp_state = tp
    o._pred_freeze = freeze
    o._role_rec = {'params': {'thr': 0.6, 'maxmove': 100, 'faststep': 1.5}}
    o._role_track = {'score': score}
    o.LOGS = []
    def _dl(msg, force=False):
        o.LOGS.append(msg)
        LOGS.append(msg)
    NS['_debug_log'] = _dl
    o._debug_log = _dl
    return o, ft

def run_ticks(o, ft, n_ticks):
    o._recall_pts = []
    o._char_recall = None
    o._char_ban = None
    o._recall_mis_t0 = 0
    o._recall_hb_t = ft.time()
    o._recall_err_t = 0
    snap = []
    class Step(FakeT):
        def __init__(s, base):
            s.t = base.t
            s.n = 0
            s.stop = None
        def sleep(s, d):
            s.t += d * 1000.0
            s.n += 1
            o._recall_running = (s.n < n_ticks)
            o._tick_sp()
            o._tick_rp()
            snap.append(o._char_recall)
            ft.t = s.t
    step = Step(ft)
    NS['time'] = step
    o._recall_running = True
    o._tick_sp()
    o._tick_rp()
    o._recall_loop()
    NS['time'] = ft
    o._snap = snap
    return o

MS = lambda t: (int(t) - T0) // 20      # 拍号(每拍20ms; 5000ms=第251拍)

# ── A1 正常走路: 光点动+基点同向跟随+名字在头顶 → 三线全对=零起表零发令 ──
o = run_ticks(*mk(lambda tq: (100.0 + 5.0 * (tq - T0) / 200.0, 50.0),
                 lambda t: (300.0 + 70.0 * (t - T0) / 200.0, 200.0),
                 rp_fn=lambda t: (300.0 + 70.0 * (t - T0) / 200.0 + 20.0, 200.0)), n_ticks=200)
ck('A1 正常走路200拍=零发令(账=%s)' % (o._char_recall,), o._char_recall is None)
ck('A1 三线对得上=不起对不上表', int(getattr(o, '_recall_mis_t0', 0) or 0) == 0)

# ── A2 光点静+基点被拖走(名字原地): 轨迹+名字双线不合=起表, 但600ms<5秒不兜 ──
def sp2(t):
    d = MS(t)
    return (300.0, 200.0) if d < 6 else (300.0 + 40.0 * (d - 5), 200.0)
o = run_ticks(*mk(lambda tq: (100.0, 50.0), sp2, rp_fn=lambda t: (300.0, 200.0)), n_ticks=30)
ck('A2 一动一静600ms=零发令(账=%s)' % (o._char_recall,), o._char_recall is None)
ck('A2 轨迹监控行照记', any('轨迹异常' in m and '光点静基点动' in m for m in o.LOGS))
ck('A2 未发令不写ban', o._char_ban is None)

# ── A3 [刀②新语义] 名字不在场但轨迹形状撞(横向反向): 兜底正是"名字搜不到时翻全窗再找"——起表, 满5秒发令 ──
def sp3(t):
    d = MS(t)
    return (300.0, 200.0) if d < 6 else (300.0 + 40.0 * (d - 5), 200.0)
def dot3(tq):
    d = MS(tq)
    return (100.0, 50.0) if d < 6 else (100.0 - 4.0 * (d - 5), 50.0)
o = run_ticks(*mk(dot3, sp3, rp_fn=None), n_ticks=300)
ck('A3 名字不在场+轨迹不合300拍=满5秒发令(账=%s)' % (o._char_recall and o._char_recall['kind'],),
   bool(o._char_recall) and o._char_recall['kind'] == 'fullscan')
ck('A3 起表行照常留痕', any('开始对不上' in m for m in o.LOGS))

# ── B1 名字与基点分离4.8秒: 不许兜(「持续5秒以上」) ──
o = run_ticks(*mk(lambda tq: (100.0, 50.0), lambda t: (300.0, 200.0),
                 rp_fn=lambda t: (500.0, 200.0)), n_ticks=241)   # 241拍=4800ms+首拍
ck('B1 对不上4.8秒不兜(账=%s)' % (o._char_recall,), o._char_recall is None)
ck('B1 开始对不上行已记', any('开始对不上' in m for m in o.LOGS))

# ── B2 名字与基点分离满5秒: 唯一动手=fullscan(无pt, 位置由B线程当场全屏扫) ──
o = run_ticks(*mk(lambda tq: (100.0, 50.0), lambda t: (300.0, 200.0),
                 rp_fn=lambda t: (500.0, 200.0)), n_ticks=255)   # 第251拍须发
_rc = o._char_recall
ck('B2 满5秒发fullscan(账=%s)' % (_rc and _rc['kind'],), bool(_rc) and _rc['kind'] == 'fullscan')
ck('B2 fullscan不带位置(扫的结果才定位)(pt=%s)' % (_rc and _rc['pt'],), bool(_rc) and _rc['pt'] is None)
first = next((n for n, x in enumerate(o._snap) if x and x['kind'] == 'fullscan'), -1)
ck('B2 发令拍=起表后5.0秒±2拍(第%d拍, 20ms/拍)' % (first + 1,), abs(first - 250) <= 2)
ck('B2 假位进冷宫复用现成ban口', isinstance(o._char_ban, dict))
ck('B2 发令行写明5秒+全屏对比', any('fullscan' in m or '全屏人名对比' in m for m in o.LOGS)
   and any('5s' in m for m in o.LOGS))

# ── B3 断续对不上(2秒不合→名字位回到基点头顶0.4秒=对上清表→再不合4秒, 累计>5秒但不连续) → 不兜 ──
#   注: "对上一拍"必须三线全对——基点/光点保持静止, 只让名字发布位挪回来(基点瞬移反而会撞D1轨迹不合)。
def rp3x(t):
    d = MS(t)
    if 100 <= d < 120:
        return (310.0, 200.0)    # 名字挪回基点旁(10px≤门)=距离/轨迹/光点全对=清零拍
    return (500.0, 200.0)
o = run_ticks(*mk(lambda tq: (100.0, 50.0), lambda t: (300.0, 200.0),
                 rp_fn=rp3x), n_ticks=320)
ck('B3 对不上不连续满5秒=不兜(账=%s)' % (o._char_recall,), o._char_recall is None)

# ── B4 发令后消费口不来(B线程没跑这笔): 限频1000ms才第二本账, 不许100ms连烧全屏 ──
ledgers = []
o = run_ticks(*mk(lambda tq: (100.0, 50.0), lambda t: (300.0, 200.0),
                 rp_fn=lambda t: (500.0, 200.0)), n_ticks=320)
s = o._snap
ts = sorted({x['t'] for x in s if x and x['kind'] == 'fullscan'})
ck('B4 兜底限频: 两本账间隔≥1000ms(实际%s)' % ([int(b - a) for a, b in zip(ts, ts[1:])],),
   len(ts) < 2 or (ts[1] - ts[0]) >= 1000)

# ── C1 排除闸[刀②改造]: lost接管不再豁免(监控照跑照兜); 瞬移专链豁免保留; 分数门已迁刀①写方 ──
o = run_ticks(*mk(lambda tq: (100.0, 50.0), lambda t: (300.0, 200.0),
                 rp_fn=lambda t: (500.0, 200.0), freeze={'mode': 'lost'}), n_ticks=300)
ck('C1a lost接管中照样兜(21:08失明根因, 刀②撤场景闸)', bool(o._char_recall) and o._char_recall['kind'] == 'fullscan')
o = run_ticks(*mk(lambda tq: (100.0, 50.0), lambda t: (300.0, 200.0),
                 rp_fn=lambda t: (500.0, 200.0), tp='dash'), n_ticks=300)
ck('C1b 瞬移状态机驱动中不兜(用户点名豁免层, 保留)', o._char_recall is None)
# C1c 线程体不再读分数(_role_track零引用=门在写方, 见结构断言); 名字新鲜位不合→行为照兜与score无关
o = run_ticks(*mk(lambda tq: (100.0, 50.0), lambda t: (300.0, 200.0),
                 rp_fn=lambda t: (500.0, 200.0), score=0.5), n_ticks=300)
ck('C1c 发令只认"线新鲜+不合", 与线程内score无关(门在刀①写方)', bool(o._char_recall) and o._char_recall['kind'] == 'fullscan')
o = run_ticks(*mk(lambda tq: (100.0, 50.0), lambda t: (300.0, 200.0),
                 rp_fn=lambda t: None), n_ticks=300)
ck('C1d 名字位消失+轨迹全对=不起表不兜', o._char_recall is None and int(getattr(o, '_recall_mis_t0', 0) or 0) == 0)
# C1e 名字线过期(发布时刻超faststep=没在跟着刷): 新鲜门关 → 不起表
o1, ft1 = mk(lambda tq: (100.0, 50.0), lambda t: (300.0, 200.0),
             rp_fn=lambda t: (500.0, 200.0))
_orig_rp = o1._tick_rp
def _stale():
    _orig_rp()
    o1._name_line_t = T0 - 10 ** 7      # 位还在但时刻钉死=陈旧线
o1._tick_rp = _stale
o1 = run_ticks(o1, ft1, 300)
ck('C1e 名字线过期(>faststep)=不当身份在场, 不起表', o1._char_recall is None)

# ── D 结构断言[刀①②]: 旧口径退役+新线唯一 ──
ck('D1 场景闸退役: 线程体_no _in_lost绝迹', '_in_lost' not in _code_only)
ck('D2 线程体读净线: _name_line_pos在, 污染变量_raw_char_pos/_role_track零引用',
   '_name_line_pos' in _code_only and '_raw_char_pos' not in _code_only and '_role_track' not in _code_only)
ck('D3 名字线写方唯一(人物线程逐字过关处1处)',
   SRC.count('self._name_line_pos = tr["foot"]; self._name_line_t = now') == 1)

print('\n===== 挽回L2(体系重构刀①②·干净线+解盲·5秒兜底全屏对比): %d/%d 通过 =====' % (TOTAL[0] - len(FAILS), TOTAL[0]))
sys.exit(1 if FAILS else 0)
