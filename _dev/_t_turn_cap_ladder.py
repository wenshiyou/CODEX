# -*- coding: utf-8 -*-
"""实证：转向按压时长的现行阶梯——第1发900/第2发1350/第3~10发一律3000（第 15 规：改了要自己量出来）。
做法：喂"脸一直是反的"，逐帧推进 should_turn，量每发从发起到判超时的实际毫秒数。"""
import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, r'G:\DeskTools_src')
from role_direction import (RoleDirection, TURN_BASE_MS, TURN_GROW,
                            TURN_MAX_TRY, TURN_FLAT_MS, TURN_FLAT_FROM_TRY)

STEP = 10.0
r = RoleDirection()
r.feed_face(0.80, 'l', 1000.0)
r.set_target(900, 500)      # 目标在右、脸报左 = 永远转不对，只能一路失败到顶
r.set_attacking(True)       # 攻击中 = 强制转向，才会走加长重试这条路

print('常量: 第1发=%.0f 倍率=%.2f 从第%d发起一律%.0fms 次数上限=%d'
      % (TURN_BASE_MS, TURN_GROW, TURN_FLAT_FROM_TRY, TURN_FLAT_MS, TURN_MAX_TRY))

t, last_try, start = 1000.0, None, None
durs, ends = [], []
for _ in range(20000):
    t += STEP
    r.feed_face(0.80, 'l', t)
    st, v, w = r.should_turn(t)
    if st == 'turn':
        if start is None:
            start, last_try = t, r._turn_try
        elif r._turn_try != last_try:
            durs.append(t - start); ends.append('重试'); start, last_try = t, r._turn_try
    elif st == 'wait' and w and '未成功' in w:
        durs.append(t - start); ends.append('到顶放手: ' + w); break

print('\n逐发实测(与公式对账):')
ok = True
for i, (d, e) in enumerate(zip(durs, ends), 1):
    theo = TURN_BASE_MS * (TURN_GROW ** (i - 1)) if i < TURN_FLAT_FROM_TRY else TURN_FLAT_MS
    good = abs(d - STEP - theo) <= STEP
    ok = ok and good
    print('  第%2d 发  实测 %6.0f ms   公式 %7.1f ms   %s   [%s]'
          % (i, d, theo, 'OK' if good else '??不符', e))
print('\n发数 = %d (应等于上限 %d)   总时长 = %.2f 秒   最长单发 = %.0f ms'
      % (len(durs), TURN_MAX_TRY, sum(durs) / 1000.0, max(durs)))
flat = [d for i, d in enumerate(durs, 1) if i >= TURN_FLAT_FROM_TRY]
print('第 %d 发以后是否全等于 %.0fms: %s' % (TURN_FLAT_FROM_TRY, TURN_FLAT_MS,
                                            '是' if len(set(flat)) == 1 and flat[0] == TURN_FLAT_MS else '否'))
print('结论: %s' % ('全部对账通过' if ok and len(durs) == TURN_MAX_TRY else '有不符，别提交'))
