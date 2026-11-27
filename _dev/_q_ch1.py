# -*- coding: utf-8 -*-
"""识别→锁→打→空打→判死 链: 调用点取证(只读)
重点验 4 件事:
 ① 喂进 TargetState 的时间戳是什么基准(_now_det 抓帧戳 or 墙钟), 有没有混用
 ② _roll_round 的轮切换遇倒挂会不会卡住轮号(计贞不前进)
 ③ _b_lock 写入是否真收口(几处写、是否同帧一次)
 ④ 两把尺(失帧换怪/失帧清怪)+STRIKE_DEADLINE_MS 的接线与消费点
"""
import io
import re

DM = io.open('dt_main.py', encoding='utf-8').read().split('\n')
CC = io.open('combat_core.py', encoding='utf-8').read().split('\n')
TS = io.open('target_state.py', encoding='utf-8').read().split('\n')


def scan(tag, lines, pat, ctx=0, cap=14, fname=''):
    print('\n########## %s ##########' % tag)
    n = 0
    for i, l in enumerate(lines):
        if re.search(pat, l):
            s = l.strip()
            if s.startswith('#') or s.startswith('"""'):
                continue
            n += 1
            if n > cap:
                continue
            print('  %s%-6d| %s' % (fname, i + 1, s[:132]))
    if n == 0:
        print('  0 命中')
    elif n > cap:
        print('  (共 %d, 只列前 %d)' % (n, cap))


# ① 时间戳基准
scan('①a _now_det 赋值点(抓帧时刻从哪来)', DM, r'_now_det\s*=', 0, 8)
scan('①b 喂 TargetState 的实参', DM, r'\.(feed_monsters|feed_hp|feed_dmg|note_attack|note_strike|set_target)\(', 0, 24, 'dt ')
scan('①c combat_core 侧喂/问', CC, r'\.(feed_monsters|feed_hp|feed_dmg|note_attack|note_strike|set_target|dead\(|is_empty|dead_kind|attacking)', 0, 12, 'cc ')
scan('①d 墙钟 time.time 与判死同现的行', DM, r'(note_attack|note_strike|feed_dmg|feed_hp)\(.*time\.time', 0, 10)

# ② 轮切换
scan('② _roll_round 轮判定原文', TS, r'ROUND_TOL_MS|if self\._round_t and', 0, 6, 'ts ')

# ③ 锁写入收口
scan('③ _b_lock 全部写点', DM + CC, r'_b_lock\s*=\s*', 0, 26, 'mix')
scan('③b 锁唯一出口谓词', DM, r'def _b_lock_(drop|set|refresh)|_b_lock_drop\(', 0, 10)

# ④ 尺的接线
scan('④a 面板失帧换怪→set_miss_max', DM, r'set_miss_max\(', 0, 6)
scan('④b _vital_miss_max / _flat_lock_miss_max 读点', DM + CC, r'_vital_miss_max|_flat_lock_miss_max', 0, 18, 'mix')
scan('④c STRIKE_DEADLINE_MS', DM, r'STRIKE_DEADLINE_MS', 0, 8)
scan('④d _lock_miss_run(刀1防抖)', DM, r'_lock_miss_run', 0, 10)

# ⑤ 空打/伤害账
scan('⑤a 空打 日志点', DM, r'空打', 0, 12)
scan('⑤b ever_hp 消费(新怪宽限)', DM, r'ever_hp', 0, 12)
scan('⑤c _vital_boxes 定义与调用', DM, r'def _vital_boxes|_vital_boxes\(\)', 0, 10)
scan('⑤d 伤害原始检出/采信门', DM, r'伤害原始检出|采信门', 0, 8)

# ⑥ 当贞最新框
scan('⑥ _judge_pos 读写点', DM + CC, r'_judge_pos\s*=|_judge_pos\b', 0, 16, 'mix')
scan('⑥b _cand 对齐取最新框(2455d9e9)', CC, r'_cand', 0, 10, 'cc ')
