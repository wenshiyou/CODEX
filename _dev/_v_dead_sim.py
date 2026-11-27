# [仿真·2026-11-22] 判死"攻击无血伤满5贞出1"在三出手节拍下是否真走得到
# 现场锚: 21:41:26~34 攻击键按住8秒、血伤扫描命中全0, 空帧恒0/5、判死=0 —— 计贞根本没走。
import sys
sys.path.insert(0, r'G:\DeskTools_src')
import target_state as TS

ROUND_MS = 100.0   # 检测轮
TICK_MS = 50.0     # 主线出手节拍

T0 = 1_700_000_000_000.0   # 必须用纪元毫秒量级: 模块把时间戳0当"从没攻过"(_at<=0 兜底)

def run(name, mode, dur_ms=1600.0):
    ts = TS.TargetState()
    ts.set_miss_max(5)
    ts.set_run(True)
    t = T0
    anchored = False
    next_round = T0
    next_tap = T0
    dead_at = None
    last_frames = -1
    frames_log = []
    while t < T0 + dur_ms:
        # —— 出手侧 ——
        if not anchored:
            ts.note_attack(t)
            ts.note_strike(t, side=1)          # 按下那一刀: 记攻击时刻+钉首刀锚
            anchored = True
        elif mode == 'hold_update':
            ts.note_attack(t)                  # 按住期间每帧刷(44633承诺的"每帧记真")
        elif mode == 'tap':
            if t >= next_tap:
                ts.note_attack(t)              # 短按节奏: 只在下按那一刻刷
                next_tap = t + 300.0
        # mode == 'press_only': 按住期间一个字不发(只有最初那一下)
        # —— 检测轮: 无怪框、无血条、无伤害 ——
        if t >= next_round - 1e-6:
            ts.feed_monsters([], now_ms=t)
            ts.feed_hp([], t)
            ts.feed_dmg(now_ms=t, dmg_boxes=[])
            f = getattr(ts, '_empty_frames', -1)
            if f != last_frames:
                frames_log.append((int(t), f))
                last_frames = f
            if ts.dead(t) == 1 and dead_at is None:
                dead_at = int(t - T0)
            next_round += ROUND_MS
        t += TICK_MS
    print('%-14s 首次出1=%s  空帧轨迹(相对时刻ms,值)=%s' % (
        name, ('%dms' % dead_at) if dead_at is not None else '从未',
        [(ft - int(T0), fv) for ft, fv in frames_log]))

run('按住每帧刷', 'hold_update')
run('短按300ms一下', 'tap')
run('按住但从不刷', 'press_only')
