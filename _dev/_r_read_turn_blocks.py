# -*- coding: utf-8 -*-
"""改前读原文: _rule_blocked 签名 + 起手/按住/攻击模块关 三处让路文案调用块 + wait支."""
import io

DT = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()


def show(a, b, tag):
    print('\n========== %s (%d-%d) ==========' % (tag, a, b))
    for k in range(a - 1, min(len(DT), b)):
        print('  %6d| %s' % (k + 1, DT[k][:150]))


show(39596, 39622, 'A) _rule_blocked 签名与打法')
show(44610, 44634, 'B) 按住态: 转向让路 + 攻击模块关')
show(44832, 44852, 'C) 起手态: 转向让路')
show(41758, 41800, 'D) _attack_micro_move 的 ok/wait/turn 三支')
