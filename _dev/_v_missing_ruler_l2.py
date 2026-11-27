# -*- coding: utf8 -*-
# ★[2026-11-23 L2] 升级线丢失判据归位真点(用户定稿: 升级是升级、预测是预测、找到真点才接替预测)。
# 从 dt_main.py _get_player_screen_pos 原文截取判据行+三阶段机器主段真码驱动, 断言:
# 接管喂预测点(_sp非None)+识别没打中真锚 -> 必升 白框->黄框->全窗口(旧判据死锁复现为反证);
# 识别打中真锚 -> 不判丢/复位/黄框锚=真点; 判据全文只读 _role_pos_src 不再读 _sp。
import io, sys, textwrap, types

SRC = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf8').read()

# 判据行(新)
A1 = "            _now_missing = (str(getattr(self, '_role_pos_src', 'none') or 'none') == 'none')"
assert SRC.count(A1) == 1, '判据行不唯一'
CRIT = A1.strip()
# 旧判据行(仅用于反证卷, 不在盘上)
CRIT_OLD = "_now_missing = (_sp is None)"

# 主段: 从三阶段计时起点到丢点诊断
A2 = '        _search_range_ms = float(P.get("search_range_sec", 2.0)) * 1000.0'
B2 = '        # 融合预测框不在此清空:每帧开头已计算设置(正常定位时也显示)'
i = SRC.index(A2); j = SRC.index(B2, i)
assert SRC.count(A2) == 1 and SRC.count(B2) == 1, '主段锚点不唯一'
SEG = textwrap.dedent(SRC[i:j])

BODY = (
    "def tick(self, crit, tr, P, frame, now, _sp, _fpx, _fpy, _frw, _frh, _tp_fp_active, last):\n"
    "    " + CRIT.replace('\n', '\n    ') + "\n"
    "    if crit == 'old':\n        " + CRIT_OLD + "\n"
    "    " + SEG.replace('\n', '\n    ') + "\n"
    "    return tr.get('_search_stage', 0), _md, _boxes\n"
)

LOGS = []
ns = {'_debug_log': lambda m, **kw: LOGS.append(m), 'time': __import__('time')}
exec(compile(BODY, '<missing_ruler>', 'exec'), ns)
tick = ns['tick']

FAILS = []
def ck(name, cond):
    print(('OK   ' if cond else 'FAIL ') + name)
    if not cond:
        FAILS.append(name)

def mkself(src_val):
    s = types.SimpleNamespace()
    s._role_pos_src = src_val
    s._far_range_cfg = lambda: (500, 100, 20)
    s._pred_state = lambda now: 'run'
    return s

P = {'thr': 0.62, 'maxmove': 48, 'research': 350, 'faststep': 1.5, 'search_range_sec': 2.0, 'rx': 180, 'ry': 120}
FRAME = types.SimpleNamespace(shape=(720, 1280, 3))

def fresh_tr(anchor=(640, 470)):
    return {'last': anchor, '_last_anchor_pos': anchor, '_last_anchor_t': 0.0,
            '_search_stage': 0, '_search_stage_t': 0.0, '_missing': False,
            '_missing_dur': 0.0, '_missing_last_t': 0.0, '_last_missing_t': 0,
            'last_full': 0.0}

T0 = 1_700_000_000_000.0

# ── T1 正证·新判据: 预测喂着发布基点(_sp=(700,500)永非None)+识别没打中真锚 -> 必须逐级升 ──
tr = fresh_tr()
stages = []
t = T0
_ = None
s = mkself('none')
while t < T0 + 4000:
    t += 200
    _, md, boxes = tick(s, CRIT and 'new', tr, P, FRAME, t, (700, 500), 700, 500, 60, 40, False, tr['last'])
    stages.append((t - T0, tr.get('_search_stage'), round(md), boxes and (boxes[0] is None if boxes[0] else 0)))
ck('T1a 1.5秒后升过黄框(段内出现stage1)', any(st == 1 for (_, st, _, _) in stages))
ck('T1b 3.5秒后升全窗口stage2', tr.get('_search_stage') == 2)
ck('T1c 累计丢失时长真走了(>=3400ms)', float(tr['_missing_dur']) >= 3400)
ck('T1d 全窗口档搜索框=None(全图重匹配生效)', tick(s, 'new', tr, P, FRAME, t + 200, (700, 500), 700, 500, 60, 40, False, tr['last'])[2] == [None])
ck('T1e 丢点诊断日志打出(真机[寻怪·丢点]将不再0条)', any('寻怪·丢点' in m for m in LOGS))

# ── T2 反证·旧判据同输入死锁(复现11-18~今症状: 恒不升) ──
LOGS2 = []
ns['LOGS2'] = None
old_ns = dict(ns); old_ns['_debug_log'] = lambda m, **kw: LOGS2.append(m)
exec(compile(BODY, '<old>', 'exec'), old_ns)
tr2 = fresh_tr()
t2 = T0
s2 = mkself('none')
for _ in range(20):   # 4秒, 与T1同输入
    t2 += 200
    old_ns['tick'](s2, 'old', tr2, P, FRAME, t2, (700, 500), 700, 500, 60, 40, False, tr2['last'])
ck('T2a 旧判据同输入4秒: stage恒0(死锁复现=本刀要治的病)', tr2.get('_search_stage') == 0 and float(tr2['_missing_dur']) == 0.0)
ck('T2b 旧判据下诊断日志0条(与debug.log实测0条吻合)', not any('寻怪·丢点' in m for m in LOGS2))

# ── T3 判据只看真锚不看发布基点: 识别打中(name)但发布基点暂为None -> 不判丢 ──
tr3 = fresh_tr(anchor=(650, 471))
s3 = mkself('name')
st3, md3, boxes3 = tick(s3, 'new', tr3, P, FRAME, T0 + 200, None, 700, 500, 60, 40, False, (650, 471))
ck('T3a 真锚在=不丢失(_missing=False)', tr3['_missing'] is False and md3 == 0.0)
ck('T3b 黄框锚(最后基点)用真点更新', tr3['_last_anchor_pos'] == (650, 471))

# ── T4 找回真点即复位: stage2数帧后命中 -> 回stage0, 持续回现400ms清账 ──
tr4 = fresh_tr()
s4 = mkself('none')
t4 = T0
for _ in range(20):
    t4 += 200
    tick(s4, 'new', tr4, P, FRAME, t4, (700, 500), 700, 500, 60, 40, False, tr4['last'])
ck('T4a 前置: 已升满stage2', tr4['_search_stage'] == 2)
s4._role_pos_src = 'name'
last_new = (612, 466)
tr4['last'] = last_new
t4 += 200
tick(s4, 'new', tr4, P, FRAME, t4, last_new, 612, 466, 60, 40, False, last_new)
ck('T4b 命中真点当帧: 复位stage0(找到真点才接替预测, 主循环37658采信链不动)', tr4['_search_stage'] == 0 and tr4['_missing'] is False)
t5 = t4
for _ in range(3):   # 持续回现600ms>400ms
    t5 += 200
    tick(s4, 'new', tr4, P, FRAME, t5, last_new, 612, 466, 60, 40, False, last_new)
ck('T4c 持续回现>=400ms: 累计丢失彻底清零(真找回)', float(tr4['_missing_dur']) == 0.0)
ck('T4d 黄框锚跟上真人真点', tr4['_last_anchor_pos'] == last_new)

# ── T5 同源尺核实: 盘上判据行只读_role_pos_src; 三阶段主段内不再有 _sp is None 类判丢 ──
ck('T5a 判据全文=_role_pos_src, 无_sp判丢残留', '_role_pos_src' in CRIT and '_sp' not in CRIT)
seg_body = SRC[i:j]
ck('T5b 主段无第二处判丢(_now_missing只在判据行赋值)', seg_body.count('_now_missing =') == 0 and SRC.count("_now_missing =") == 3)
ck('T5c defer/瞬移接管两分支判据未碰(False/True硬值仍在)', '_now_missing = False' in SRC and '_now_missing = True' in SRC)
ck('T5d 预测线未碰: _anchor_ok仍按发布基点(并行不互斥)', "_anchor_ok = (_sp is not None)" in SRC)

print('---')
print('FAILS=%d' % len(FAILS))
sys.exit(1 if FAILS else 0)
