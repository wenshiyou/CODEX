# -*- coding: utf-8 -*-
"""两贞准入闸 L2 行为核(2026-11-22 用户拍板"持续二贞识别到才入怪表"; 11-23 尺子归位=贞号相邻)。
真 MonsterPool 直接喂检出, 断言: 单贞闪检终身进不了表 / 连报两贞才可见 /
户口只查证不凑框(反证) / 贞号尺与墙钟毫秒无关 / 窗内移动同款 / clear 清户口 / 聚类tags无扰。"""
import sys
sys.path.insert(0, r'G:\DeskTools_src')
from monster_pipeline import MonsterPool

FAILS = []


def ck(name, cond):
    print(('OK   ' if cond else 'FAIL ') + name)
    if not cond:
        FAILS.append(name)


def box(cx, cy, half=20):
    return (cx - half, cy - half, cx + half, cy + half, 0.9)


A = box(500, 300)
B = box(1200, 300)
T0 = 1_700_000_000_000.0

# F1/F2 正证: 首贞不入表, 连报第二贞才入表
p = MonsterPool()
r1 = p.update([A], T0)
ck('F1 首贞检出: 表为空(闪检/首现一律晚一贞)', r1 == [] and len(p) == 0)
r2 = p.update([A], T0 + 100)
ck('F2 连报两贞: 第二贞入表1条(真怪可见, 仅晚一贞)', len(r2) == 1 and r2[0] == A)

# F3 断一贞再出现: 重新积累(第3贞无检出→户口空; 第4贞再现仍不入, 第5贞才入)
p = MonsterPool()
p.update([A], T0)
p.update([A], T0 + 100)          # 已入表
p.update([], T0 + 200)           # 断一贞
r4 = p.update([A], T0 + 300)
ck('F3a 消失一贞后再现: 不当帧入表(要重新连报)', r4 == [])
r5 = p.update([A], T0 + 400)
ck('F3b 再连报第二贞: 恢复入表', len(r5) == 1)

# F4 ★[2026-11-23 尺子归位] "持续"按贞号相邻判, 不再按墙钟毫秒: 真机B轮约370ms/贞(debug.log
#    检测轮27~31/10秒实测), 旧300ms尺把户口每贞判过期→怪表96%空(空表轮26/27)。新尺必须活得。
p = MonsterPool()
p.update([A], T0)
r = p.update([A], T0 + 400)
ck('F4 两贞墙钟隔400ms(真机节奏级): 贞号相邻=持续, 入表(根因修复复现位)', len(r) == 1)

# F5 同款尺=面板怪物关联窗(默认100): 窗内移动算同款, 传送出窗算新框
p = MonsterPool()
p.update([box(500, 300)], T0)
r = p.update([box(560, 320)], T0 + 100)   # dx=60 dy=20 窗内
ck('F5a 第二贞中心移动(60,20)在关联窗内: 同款入表', len(r) == 1)
p = MonsterPool()
p.update([box(500, 300)], T0)
r = p.update([box(700, 300)], T0 + 100)   # dx=200 出窗
ck('F5b 第二贞中心跳(200,0)出关联窗: 当新框不入表', r == [])

# F6 clear 清户口: 入表后 clear, 同框再现首贞仍空
p = MonsterPool()
p.update([A], T0)
p.update([A], T0 + 100)
p.clear()
r = p.update([A], T0 + 200)
ck('F6 clear后户口清零: 重启后从头连报两贞才算数', r == [])

# F7 反证(核心, 区别于旧续命): 上帧有户口、当帧无检出 → 表必空, 旧框绝不被塞进来
p = MonsterPool()
p.update([A], T0)
p.update([A], T0 + 100)          # A 在表
r = p.update([], T0 + 200)
ck('F7 当帧无检出: 表立空(户口只查证不凑框, 非续命复活)', r == [] and p.entries() == [])

# F8 两只真怪连报两贞都入表; 同帧碎片(<=40)仍并一簇
p = MonsterPool()
frags = [box(500, 300), box(515, 300), box(1200, 300)]   # 前两个相距15=同簇
p.update(frags, T0)
r = p.update(frags, T0 + 100)
cx = sorted(((b[0] + b[2]) // 2 for b in r))
ck('F8 两贞后: 碎片并簇1条+独立怪1条=表2条', len(r) == 2 and cx == [500, 1200])

# F9 tags/显示字段无扰: entries 带 tids/ncl, 供视野窗绘制同源(显示=已准入=可锁)
p = MonsterPool()
p.update([A], T0, tags=[(500, 300, 7)])
p.update([A], T0 + 100, tags=[(500, 300, 7)])
e = p.entries()
ck('F9 准入后条目字段齐(tids含模板号) 显示与锁同源', len(e) == 1 and 7 in e[0]['tids'] and e[0]['ncl'] == 1)

# F10 ★[2026-11-23] 墙钟多大都不算数, 只看贞号: 相邻两贞隔5秒(期间无update)照样=持续。
#      停摆真断账不在这把尺上——B侧怪扫停分支hub.clear()清户口承接(=F6同场景)。
p = MonsterPool()
p.update([A], T0)
r = p.update([A], T0 + 5000)
ck('F10 贞号相邻+墙钟5秒: 入表(停摆保护由clear闸承接, 不在此尺)', len(r) == 1)

print('---')
print('FAILS=%d' % len(FAILS))
sys.exit(1 if FAILS else 0)
