# -*- coding: utf-8 -*-
"""L0 编译 + L2 真实模块跑: 自测10场景必须全过, 并确认两条边沿日志真打得出、数值与判据一致."""
import py_compile
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
for f in ('dt_main.py', 'role_direction.py'):
    py_compile.compile(f, doraise=True)
print('L0 py_compile: dt_main.py / role_direction.py 通过')

import role_direction as R
r = R.RoleDirection()
ok, total = r.selftest()
print('L2 selftest(不改判定的硬证): %s/%s %s' % (ok, total, 'PASS' if ok == total else '*** FAIL ***'))

print('\n=== 现场演示: 攻击中强制转身、脸一直朝反 → 应打 1 条发起(调用方) + 4 条"不成功再转" + 用尽不谎报 ===')
lines = []
r2 = R.RoleDirection()
r2.debug_log = lambda s: lines.append(s)
r2.set_attacking(True, 1000.0)
r2.set_target(700, 500)                 # 怪在人右 → 需向右; 人朝左 → 要转身
print('  @1200 喂一张朝左的脸(与需方向相反) →', r2.should_turn(1200.0))
r2.feed_face(0.90, 'l', 1200.0)
last = None
for t in range(1300, 20001, 100):        # 每100ms 一问, 脸始终朝反(不给成功证据), 直走到用尽
    st = r2.should_turn(float(t))
    if st[0] != 'turn' and last == 'turn':
        print('  @%-6d 状态跳出转向 = %s' % (t, st))
    last = st[0]
print('\n  debug.log 将收到这几条:')
for s in lines:
    print('   ', s)
