# -*- coding: utf-8 -*-
"""读回现状(含我未提交的改动): 起手支 / 按住支, 以及 _attack_micro_move 里 True 的全部出口."""
import io

DT = io.open('dt_main.py', encoding='utf-8', errors='replace').read().splitlines()


def show(a, b, tag):
    print('\n========== %s ==========' % tag)
    for k in range(a - 1, min(len(DT), b)):
        print('  %6d| %s' % (k + 1, DT[k][:146]))


show(44622, 44646, '按住支(我改过, 未提交)')
show(44848, 44884, '起手支(我改过, 未提交)')
show(41764, 41774, '_attack_micro_move 早退出口1-3(落定窗/贴身/出手后窗)')
show(41790, 41798, '出口4 wait + 出口5 _vk==0')
show(41820, 41832, '出口6 turn 返回True')
