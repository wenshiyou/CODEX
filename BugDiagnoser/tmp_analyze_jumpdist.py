# -*- coding: utf-8 -*-
import io, re, collections
txt = io.open('debug.log', encoding='utf-8', errors='replace').read().splitlines()
run, vert = [], []
lock_x, lock_dot = [], []
arm = 0
for l in txt:
    m = re.search(r'起跳 人梯X差([0-9.]+)', l)
    if m:
        v = float(m.group(1))
        (run if '跑跳' in l else vert).append(v)
    m2 = re.search(r'锁定梯id=\S+ x=([0-9.\-]+) top=[0-9.\-]+ bot=[0-9.\-]+\(光点([0-9.\-]+),([0-9.\-]+)\)', l)
    if m2:
        lock_x.append(float(m2.group(1))); lock_dot.append(float(m2.group(2)))
    if '进梯子区' in l or '提前交棒' in l:
        arm += 1
def dist(name, arr):
    if not arr:
        print('%s: 0 条' % name); return
    c = collections.Counter(round(v) for v in arr)
    print('%s: n=%d  值分布(round)=%s  min=%.1f max=%.1f 中位=%.1f' % (
        name, len(arr), sorted(c.items()), min(arr), max(arr), sorted(arr)[len(arr)//2]))
dist('跑跳 起跳人梯X差(小地图px)', run)
dist('直跳 起跳人梯X差(小地图px)', vert)
print('本次日志里 我的B提前交棒/进梯子区 出现次数 =', arm)
if lock_x and lock_dot:
    diffs = [abs(a-b) for a, b in zip(lock_x, lock_dot)]
    print('锁定梯X 与 锁定时光点X 之差: n=%d max=%.1f 中位=%.1f 分布=%s' % (
        len(diffs), max(diffs), sorted(diffs)[len(diffs)//2],
        sorted(collections.Counter(round(d) for d in diffs).items())[:12]))
