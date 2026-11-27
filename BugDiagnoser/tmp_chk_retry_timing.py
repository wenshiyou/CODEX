# -*- coding: utf-8 -*-
"""算两笔账: ①fail_retry 实际时序(停100/微移60/发呆多久) ②光点速度→10ms一拍能否必中[4,5]带"""
import io, re, datetime

L = io.open('debug.log', encoding='utf-8', errors='replace').read().splitlines()
print('总行数', len(L))

def ts(l):
    m = re.match(r'\[?(\d{2}:\d{2}:\d{2}[.,]\d{3})', l)
    if not m:
        m = re.search(r'(\d{2}:\d{2}:\d{2}[.,]\d{3})', l)
    if not m:
        return None
    t = m.group(1).replace(',', '.')
    h, mi, s = t.split(':')
    return int(h)*3600 + int(mi)*60 + float(s)

# ① fail_retry / 重试 相关行
print('\n===== ① 重试(fail_retry)时序 =====')
rows = []
for i, l in enumerate(L):
    if '重试:' in l or '重试序列' in l or '微移3次' in l or '放弃回主线' in l:
        rows.append((i, ts(l), l.strip()[:150]))
for i, t, l in rows[-40:]:
    print(i, l)
# 相邻重试行间隔
print('\n-- 相邻重试行时间差(秒) --')
prev = None
for i, t, l in rows[-25:]:
    if t is not None and prev is not None:
        print('  +%.3fs  %s' % (t - prev, l[:80]))
    if t is not None:
        prev = t

# ② 光点X序列: 找"人梯X差"起跳行 + 附近TRACE光点
print('\n===== ② 起跳时的ad与光点速度 =====')
for i, l in enumerate(L):
    if '起跳 人梯X差' in l or ('跑跳' in l and '起跳' in l):
        print(i, l.strip()[:150])

# 从TRACE行提取光点坐标序列,算相邻帧速度
dotre = re.compile(r'光点[=:(（]*\(?(\d+\.?\d*)\s*[,，]\s*(\d+\.?\d*)')
seq = []
for i, l in enumerate(L):
    if 'TRACE' in l or '1-tick' in l:
        m = dotre.search(l)
        t = ts(l)
        if m and t is not None:
            seq.append((i, t, float(m.group(1)), float(m.group(2))))
print('\nTRACE光点样本数', len(seq))
if len(seq) > 10:
    dts, dxs = [], []
    for a, b in zip(seq, seq[1:]):
        dt = b[1] - a[1]
        if 0 < dt < 0.5 and abs(b[3]-a[3]) < 3:  # 同层连续帧
            dts.append(dt)
            dxs.append(abs(b[2]-a[2]))
    if dts:
        import statistics
        print('帧间隔中位 %.3fs (=%d ms)' % (statistics.median(dts), statistics.median(dts)*1000))
        moving = [dx/dt for dx, dt in zip(dxs, dts) if dx > 0.3]
        if moving:
            v = statistics.median(moving)
            step = v * statistics.median(dts)
            print('移动中速度中位 %.1f px/s → 每拍位移 %.2f px' % (v, step))
            print('跑跳带[4,5]宽1px: 每拍位移%.2fpx %s 1px带宽' % (step, '>' if step > 1 else '<='))
            if step > 0:
                print('单拍落进带内的概率≈ %.0f%% (1/%.2f), 还要连续2拍朝梯(approach_streak>=2)' % (min(100, 100/step), step))