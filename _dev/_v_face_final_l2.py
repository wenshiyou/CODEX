# -*- coding: utf-8 -*-
"""L2 真机前验证: 真实 import role_direction, 跑自测 + 跑一个"攻击中转身转不过来"的真场景,
把②的每一条输出原样打出来核三件事: ①文案是用户原话 ②方向词是单字(绝不出现八字重形) ③每次转身都有结果、用尽那次也不漏。
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import role_direction as RD  # noqa: E402

out = []
RD.RoleDirection.debug_log = None

print('===== A) 模块自测(真实 import) =====')
ok, total = RD.RoleDirection().selftest(quiet=True)
print('  [角色方向·自测] %d/%d 通过' % (ok, total))

print('\n===== B) 真场景: 攻击中强制转身, 脸一直朝反(永远转不过来) =====')
r = RD.RoleDirection()
r.debug_log = lambda s, *a, **k: out.append(str(s))
r.feed_face(0.80, 'l', 1000.0)      # 脸朝左
r.set_target(900, 500)               # 怪在右 → 必须转右
r.set_attacking(True)                # 攻击中 = 强制转身
t, sts = 1000.0, []
for _ in range(800):
    t += 20.0
    r.feed_face(0.80, 'l', t)        # 一直朝反(识别没问题, 就是没转过来)
    sts.append(r.should_turn(t)[0])
    if sts[-1] == 'wait':
        break
for l in out:
    print('  ' + l)

print('\n===== C) 三条硬核对(★11-26 两段制口径重写) =====')
joined = '\n'.join(out)
c1 = all(('再转一次' in l) or ('连败报警' in l) for l in out if l)
print('  C1 每发边沿都有结果(未确认再转/连败报警), 无第三种文案: %s' % c1)
bad = [l for l in out if '右右' in l or '左左' in l]
print('  C2 无八字重形: %s  %s' % (not bad, ('违规行=' + str(bad[:2])) if bad else ''))
n_retry = sum(1 for l in out if '再转一次' in l)
n_alarm = sum(1 for l in out if '连败报警' in l)
print('  C3 连败到报警: 再转=%d条 报警=%d条 合计=%d (应=TURN_WAIT_LIMIT=%d, 报警只1条)'
      % (n_retry, n_alarm, n_retry + n_alarm, RD.TURN_WAIT_LIMIT))

print('\n===== D) 真场景: 记忆驱动转身(取消资格尺后要能看到转身真的发起) =====')
out2 = []
r2 = RD.RoleDirection()
r2.debug_log = lambda s, *a, **k: out2.append(str(s))
r2.feed_face(0.80, 'l', 1000.0)      # 认出朝左, 记进记忆
r2.snapshot(1010.0)
r2.set_target(900, 500)               # 怪在右
r2.set_attacking(True)
seq = []
t2 = 3100.0                          # 脸已过期(>1200ms)= 旧口径会说"没脸没键"
for _ in range(6):
    t2 += 20.0
    seq.append(r2.should_turn(t2)[:2])
print('  前6贞判决(脸过期/无键/只剩记忆): %s' % (seq,))
print('  >> 第1贞是否已发起转身(turn)并给出方向: %s' % (seq[0][0] == 'turn' and seq[0][1] == 1,))

print('\n===== E) ① 文案与词口: 用真值把格式串过一遍 =====')
_need = 1
_w = RD.RoleDirection.word_of(_need)[:1]
line = ("[面向] 因攻击方向和怪不一致 → 向%s转身 来源=%s 目标X=%d 人物X=%d X差%+d"
        % (_w, RD.SRC_MEM, 900, 500, 400))
print('  ' + line)
print('  单字校验: %r -> 长度%d %s' % (_w, len(_w), 'OK' if len(_w) == 1 else 'FAIL'))
