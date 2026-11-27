# -*- coding: utf-8 -*-
# 只读探针: 对齐 [空打] ↔ 同刻(最近) [打怪决策]状态/距离 ↔ 同刻血伤命中。全程不引用 相似度/编号(怪框无意义)。
# 目的: 区分 甲(出手时压根没在打锁定目标/pursue够不着) 与 乙(血伤命中晚于结算窗→假空打)。
import re

FP = r"G:\DeskTools_src\debug.log"
raw = open(FP, "rb").read()
try:
    txt = raw.decode("utf-8")
except UnicodeDecodeError:
    txt = raw.decode("gb18030", "replace")

pat_ts = re.compile(r'^\[(\d\d:\d\d:\d\d)\]\s*(.*)')
dec_pat = re.compile(r'\[打怪决策\]\s*状态=(\w+).*?锁定=\((\d+),\s*(\d+)\)\s*人物=\((\d+),\s*(\d+)\)\s*X差=(-?\d+)\s*Y差=(-?\d+)\s*距离=(\d+)')
scan_pat = re.compile(r'\[血伤扫描\].*?血条命中=(\d+)\s+伤害命中=(\d+)')
hb_pat = re.compile(r'人物\S*\s+血条(\d+)\s+伤害(\d+)')

decisions, scans, whiffs = [], [], []
for line in txt.splitlines():
    m = pat_ts.match(line)
    if not m:
        continue
    ts, body = m.group(1), m.group(2).strip()
    dm = dec_pat.search(body)
    if dm:
        decisions.append((ts, dm.group(1), int(dm.group(8))))
    sm = scan_pat.search(body)
    if sm:
        scans.append((ts, int(sm.group(1)), int(sm.group(2))))
    if '[空打]' in body:
        whiffs.append((ts, body))


def nearest(recs, ts):
    # 同 ts 优先, 否则取时间戳<=ts 的最近一条(同日字典序=时序)
    same = [r for r in recs if r[0] == ts]
    if same:
        return same[-1]
    prior = [r for r in recs if r[0] <= ts]
    return prior[-1] if prior else None


status_dist = {}
eth = 0          # 乙证据: 该空打同刻血伤扫描其实命中>0
jia_far = 0      # 甲证据: 出手时最近的打怪决策=非cast 或 距离很大
jia_pursue = 0
print("ts       最近决策/距离            同刻血伤命中(条/伤)   空打原文偏移")
for ts, body in whiffs:
    d = nearest(decisions, ts)
    s = nearest(scans, ts)
    st = d[1] if d else "?"
    di = d[2] if d else -1
    sh = (s[1], s[2]) if s else ("-", "-")
    off = re.search(r'偏移x=([+-]\d+)', body)
    off = off.group(1) if off else "?"
    status_dist[st] = status_dist.get(st, 0) + 1
    if s and (s[1] > 0 or s[2] > 0):
        eth += 1
    if d:
        if st != "cast":
            jia_far += 1
        if st == "pursue":
            jia_pursue += 1
    print("%s  %-5s 距=%-4s        血条%-3s伤害%-3s        x=%s" % (ts, st, di, sh[0], sh[1], off))

print("\n===== 汇总(共%d条空打, 不含怪框口径) =====" % len(whiffs))
print("最近打怪决策状态分布:", status_dist)
print("甲|非cast状态下出手:", jia_far, " 其中 pursue:", jia_pursue)
print("乙|同刻血伤扫描其实命中>0 却被判空打:", eth)
print("(乙若接近0→空打多为真没掉血; 乙大→血伤晚于窗的假空打占多数)")
