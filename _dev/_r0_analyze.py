# -*- coding: utf-8 -*-
"""R0 离线分析器: 读 debug.log 的 [R0] 行, 出"好几拍"ms 数与环占比 + G4 反应指标。
用法: python _dev/_r0_analyze.py [debug.log路径] [--atk-vk 0x41] [--rng 150] [--yup 60] [--ydn 30]
不传 --atk-vk 时跳过 G4 段, 只出各 vk 按键表(供识别攻击键)。只读, 不改任何文件。"""
import re
import sys
import statistics

LOG = r"G:\DeskTools_src\debug.log"
ATK_VK = None
RNG, YUP, YDN = 150, 60, 30
args = sys.argv[1:]
i = 0
while i < len(args):
    a = args[i]
    if a == '--atk-vk':
        ATK_VK = int(args[i + 1], 16) if args[i + 1].lower().startswith('0x') else int(args[i + 1]); i += 2
    elif a == '--rng':
        RNG = int(args[i + 1]); i += 2
    elif a == '--yup':
        YUP = int(args[i + 1]); i += 2
    elif a == '--ydn':
        YDN = int(args[i + 1]); i += 2
    else:
        LOG = a; i += 1

RE_DET = re.compile(r"\[R0\] det seq=(\d+) t=([\d.]+) cycle=(\d+) gear=(\S+) gap=([\d.]+) n=(\d+) dx=(\S+) dy=(\S+) pub=(\d+)")
RE_READ = re.compile(r"\[R0\] read seq=(\d+) t=([\d.]+) age=(-?\d+)")
RE_KEY = re.compile(r"\[R0\] key vk=0x([0-9A-Fa-f]+) (dn|up) seq=(\d+) t=([\d.]+) since_det=(-?\d+) since_read=(-?\d+)")
RE_PERF = re.compile(r"\[R0\] perf cpu=(\d+)% rss=(-?\d+)MB thr=(\d+)")

dets, reads, keys, perfs = [], [], [], []
with open(LOG, encoding='utf-8', errors='replace') as f:
    for line in f:
        if '[R0]' not in line:
            continue
        m = RE_DET.search(line)
        if m:
            dets.append(dict(seq=int(m[1]), t=float(m[2]), cycle=int(m[3]), gear=m[4],
                             gap=float(m[5]), n=int(m[6]),
                             dx=None if m[7] == '-' else int(m[7]),
                             dy=None if m[8] == '-' else int(m[8]), pub=int(m[9])))
            continue
        m = RE_READ.search(line)
        if m:
            reads.append(dict(seq=int(m[1]), t=float(m[2]), age=int(m[3]))); continue
        m = RE_KEY.search(line)
        if m:
            keys.append(dict(vk=int(m[1], 16), dir=m[2], seq=int(m[3]), t=float(m[4]),
                             sd=int(m[5]), sr=int(m[6]))); continue
        m = RE_PERF.search(line)
        if m:
            perfs.append(dict(cpu=int(m[1]), rss=int(m[2]), thr=int(m[3])))


def pct(vals, p):
    if not vals:
        return 0
    s = sorted(vals)
    return s[min(len(s) - 1, int(len(s) * p))]


def stat(name, vals, unit='ms'):
    if not vals:
        print("  %-22s 无样本" % name); return
    print("  %-22s n=%-5d 中位=%-7.0f p90=%-7.0f 最大=%-7.0f %s" % (
        name, len(vals), statistics.median(vals), pct(vals, 0.9), max(vals), unit))


print("=== R0 反应链分析 (%s) ===" % LOG)
print("样本: det=%d read=%d key=%d perf=%d" % (len(dets), len(reads), len(keys), len(perfs)))
print("\n[环1 检测周期] (怪信息新鲜度, 慢档=锁定态)")
for g in ('快', '慢'):
    stat("周期·%s档" % g, [d['cycle'] for d in dets if d['gear'] == g and d['cycle'] > 0])
print("\n[环2 检测→发布] pub")
stat("pub延迟", [d['pub'] for d in dets])
print("\n[环3 发布→主线读包] age")
stat("包龄", [r['age'] for r in reads if r['age'] >= 0])
print("\n[环4 读包→按键] 各vk按下事件")
vks = sorted({k['vk'] for k in keys if k['dir'] == 'dn'})
for vk in vks:
    ks = [k for k in keys if k['vk'] == vk and k['dir'] == 'dn']
    stat("vk=0x%02X since_det" % vk, [k['sd'] for k in ks if k['sd'] >= 0])
    stat("vk=0x%02X since_read" % vk, [k['sr'] for k in ks if k['sr'] >= 0])
print("\n[性能基线] (cpu多核可>100%%; rss看趋势防漏)")
stat("CPU", [p['cpu'] for p in perfs], '%')
rs = [p['rss'] for p in perfs if p['rss'] >= 0]
if rs:
    print("  RSS 首=%.0fMB 末=%.0fMB 峰=%.0fMB (末-首=%+.0fMB, 持续上涨=漏嫌疑)" % (
        rs[0], rs[-1], max(rs), rs[-1] - rs[0]))
stat("线程数", [p['thr'] for p in perfs], '个')

if ATK_VK is not None:
    print("\n[G4 怪进攻击范围→首次出手] (atk_vk=0x%02X rng=%d yup=%d ydn=%d)" % (ATK_VK, RNG, YUP, YDN))
    atk_dn = sorted([k['t'] for k in keys if k['vk'] == ATK_VK and k['dir'] == 'dn'])
    lat, close = [], []
    prev_in = False
    for d in sorted(dets, key=lambda z: z['t']):
        in_r = (d['dx'] is not None and abs(d['dx']) <= RNG and -YUP <= d['dy'] <= YDN)
        if in_r and not prev_in:
            nxt = [t for t in atk_dn if d['t'] <= t <= d['t'] + 5.0]
            if nxt:
                lat.append((nxt[0] - d['t']) * 1000.0)
                close.append(abs(d['dx']))
        prev_in = in_r
    stat("进范围→首击", lat)
    if close:
        print("  首击时最近怪|dx|: 中位=%.0f p90=%.0f (射程%d; 远小于射程=贴脸/过冲嫌疑)" % (
            statistics.median(close), pct(close, 0.9), RNG))
    print("  目标: ≤1检测周期+转身耗时; 过冲≤射程10%% (方案G4)")
else:
    print("\n[G4] 未传 --atk-vk, 跳过。从上面vk表认出攻击键后重跑带上它。")