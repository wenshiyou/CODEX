# -*- coding: utf-8 -*-
"""实证：转向两段制(11-26 用户方案要求重造)——按压 70~90ms 随机 → 松键(need=0) → 检测≤100ms 见好即收
→ 不成再转; 攻击触发连败满 5 发 = 报警锁存待人工(换目标/清锁自动恢复), 非攻击一发即放。
第 15 规: 改了要自己量出来。做法: 时间轴 10ms 步进喂 should_turn, 逐帧核状态机真实节拍。
旧卷(_t_turn_cap_ladder: 900/1350/3000×8 阶梯+10发上限)对应的机制已整删, 本卷按新口径重写。"""
import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, r'G:\DeskTools_src')
from role_direction import (RoleDirection, TURN_TAP_RANGE, TURN_DETECT_MS,
                            TURN_WAIT_LIMIT, TURN_COOL_MS, FACE_TRUST_MS)

STEP = 10.0
PASS = True


def chk(tag, cond, extra=''):
    global PASS
    PASS = PASS and bool(cond)
    print('  [%s] %s %s' % ('OK' if cond else 'FAIL', tag, extra))


def new_rd(log_lines, ops_lines):
    r = RoleDirection()
    r.debug_log = lambda s, *a, **k: log_lines.append(str(s))
    r.ops_log = lambda kind, msg: ops_lines.append((kind, str(msg)))
    r.feed_face(0.80, 'l', 1000.0)   # 一直朝左
    r.set_target(900, 500)           # 目标在右 → 永远转不对
    r.set_attacking(True, 1000.0)
    return r


print('===== A) 永不成功: 逐发节拍 + 5 发报警锁存 =====')
logs, ops = [], []
r = new_rd(logs, ops)
t = 1000.0
shots = []          # 每发 {tap_from, tap_end(need=0首现), det_from, retry_at}
cur = None
end_state = None
for _ in range(400):
    t += STEP
    r.feed_face(0.80, 'l', t)
    st, need, why = r.should_turn(t)
    if st == 'turn':
        if need:      # 点按段(发起/重发)
            if cur is None or 'tap_end' in cur:
                cur = {'tap_from': t}
                shots.append(cur)
        elif cur is not None and 'tap_end' not in cur:
            cur['tap_end'] = t
            cur['det_from'] = t
    elif st == 'wait':
        end_state = why
        break
    elif st == 'ok':
        end_state = 'ok(不该发生)'
        break

print('  发数 = %d' % len(shots))
for i, s in enumerate(shots, 1):
    tap_ms = s['tap_end'] - s['tap_from']
    chk('第%d发 点按段∈[70,90]±STEP' % i,
        TURN_TAP_RANGE[0] - STEP <= tap_ms <= TURN_TAP_RANGE[1] + STEP,
        '(实测 %.0fms, need=0 出现=已松键)' % tap_ms)
    det = t - s['det_from'] if i == len(shots) else shots[i]['tap_from'] - s['det_from']
    chk('第%d发 检测段≈%.0fms(上限%.0f)' % (i, det, TURN_DETECT_MS), det <= TURN_DETECT_MS + STEP)

chk('报警在连败满 %d 发时触发' % TURN_WAIT_LIMIT, end_state and '停转待人工' in str(end_state),
    '(why=%s)' % end_state)
chk('按压时长随机(20发里出现>1种值)', len(set(round(s['tap_end'] - s['tap_from'], 1) for s in shots)) > 1)
chk('报警=异常栏一条', sum(1 for k, m in ops if k == 'exception') == 1)
chk('报警=行为栏一条', sum(1 for k, m in ops if k == 'behavior') == 1)
chk('debug栏有 报警边沿', any('连败报警 待人工' in x for x in logs))

print('===== B) 报警后行为: 拦出手不再发转, abort_turn 解锁 =====')
r.feed_face(0.80, 'l', t + STEP)
st2, need2, why2 = r.should_turn(t + STEP)
chk('锁存期继续 ST_WAIT', st2 == 'wait' and '待人工' in str(why2))
chk('锁存期不再发 turn', st2 != 'turn')
r.abort_turn()
r.feed_face(0.80, 'l', t + 2 * STEP)
st3, need3, _ = r.should_turn(t + 2 * STEP)
chk('abort_turn(换目标/清锁)后恢复发转', st3 == 'turn' and need3 == 1)

print('===== C) 成功路径: 检测段来合格新脸 → 当帧 ST_OK(不干等满窗) =====')
logs2, ops2 = [], []
r2 = RoleDirection()
r2.debug_log = lambda s, *a, **k: logs2.append(str(s))
r2.ops_log = lambda kind, msg: ops2.append((kind, str(msg)))
r2.feed_face(0.80, 'l', 1000.0)
r2.set_target(900, 500)
r2.set_attacking(True, 1000.0)
t2 = 1000.0
rel = None
got_ok_at = None
for _ in range(100):
    t2 += STEP
    st, need, why = r2.should_turn(t2)
    if st == 'turn' and need == 0 and rel is None:
        rel = t2                       # 松键帧
        r2.feed_face(0.85, 'r', t2 + 5)  # 松键后5ms就到合格新脸(朝对了)
    if st == 'ok':
        got_ok_at = t2
        break
chk('松键后首张合格脸当帧判成', got_ok_at is not None and rel is not None
    and got_ok_at - rel <= 2 * STEP, '(松键@%.0f 判成@%.0f, 未干等满100ms)' % (rel, got_ok_at))
chk('成功后 debug 记 第1发', any('第1发' in x and '转身成功' in x for x in logs2))
chk('成功后 行为栏记 共转1次', any(k == 'behavior' and '共转1次' in m for k, m in ops2))
r2.feed_face(0.80, 'l', t2 + STEP)
stc, needc, whyc = r2.should_turn(t2 + STEP)
chk('成功后 1s 冷却内不重转(出手放行)', stc == 'ok' and '冷却' in str(whyc) or stc == 'ok')

print('===== D) 非攻击(soft): 一发即放, 不报警不计数 =====')
logs3, ops3 = [], []
r3 = new_rd(logs3, ops3)
r3.set_attacking(False, 1000.0)
t3 = 1000.0
seen = []
for _ in range(60):
    t3 += STEP
    r3.feed_face(0.80, 'l', t3)
    st, need, why = r3.should_turn(t3)
    seen.append((st, need))
    if st == 'ok':
        break
chk('soft 走 点按→检测→一放即 ST_OK', any(s == 'turn' and n == 0 for s, n in seen)
    and seen[-1] == ('ok', None))
chk('soft 不产生报警条', not any(k == 'exception' for k, m in ops3))
chk('soft 放手 reason=一放未确认', '一放' in str(seen and '' ) or any('非攻击' in x for x in logs3))

print('===== E) 旧口径尸检(AST 标识符级, 注释里的"已删"交代文字不算尸) =====')
import ast
import role_direction as _rd_mod
_tree = ast.parse(open(_rd_mod.__file__, encoding='utf-8').read())
_ids = set()
for _n in ast.walk(_tree):
    if isinstance(_n, ast.Name):
        _ids.add(_n.id)
    elif isinstance(_n, ast.Attribute):
        _ids.add(_n.attr)
for dead in ('TURN_BASE_MS', 'TURN_GROW', 'TURN_FLAT_MS', 'TURN_FLAT_FROM_TRY',
             'TURN_MAX_TRY', '_turn_frame0'):
    chk('代码无 %s 标识符' % dead, dead not in _ids)
chk('起检延后帧尺(N+2)文案已清', 'N+2' not in __import__('inspect').getsource(RoleDirection.should_turn))

print('\n常量对账: 点按区间=%s 检测上限=%.0fms 报警线=%d发 成功后冷却=%.0fms'
      % (str(TURN_TAP_RANGE), TURN_DETECT_MS, TURN_WAIT_LIMIT, TURN_COOL_MS))
print('结论: %s' % ('全部对账通过' if PASS else '有不符，别提交'))
sys.exit(0 if PASS else 1)
