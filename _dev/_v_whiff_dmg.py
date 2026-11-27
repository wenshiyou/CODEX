# -*- coding: utf-8 -*-
# 决定性探针: 空打 vs 命中, 只看"真伤害数字"(伤害命中/伤害N), 不看血条存在(那不代表掉血)。
# 判据: 同刻(同秒优先,否则最近<=ts)伤害数字>0 却记成空打 => 乙(识别漏报假空打);
#       该空打同刻伤害数字=0 => 甲(真没打中,打空/幽灵).
import re
FP = r"G:\DeskTools_src\debug.log"
raw = open(FP, "rb").read()
try:
    txt = raw.decode("utf-8")
except UnicodeDecodeError:
    txt = raw.decode("gb18030", "replace")

pat_ts = re.compile(r'^\[(\d\d:\d\d:\d\d)\]\s*(.*)')
scan_dmg = re.compile(r'\[血伤扫描\].*?伤害命中=(\d+)')          # 真伤害数字(扫描侧)
hb_dmg = re.compile(r'人物\S*\s+血条\d+\s+伤害(\d+)')            # 真伤害数字(行为心跳侧)

dmg_scan, dmg_hb = [], []           # (ts, dmgcount)
whiff_ts, hit_ts = [], []
for line in txt.splitlines():
    m = pat_ts.match(line)
    if not m:
        continue
    ts, body = m.group(1), m.group(2).strip()
    a = scan_dmg.search(body)
    if a:
        dmg_scan.append((ts, int(a.group(1))))
    b = hb_dmg.search(body)
    if b:
        dmg_hb.append((ts, int(b.group(1))))
    if '[空打]' in body:
        whiff_ts.append(ts)
    if '[攻击结算] 正常攻击' in body:
        hit_ts.append(ts)


def dmg_at(series, ts):
    same = [v for t, v in series if t == ts]
    if same:
        return max(same)
    prior = [(t, v) for t, v in series if t <= ts]
    return prior[-1][1] if prior else 0


def stat(label, tss):
    zero = nz = 0
    for ts in tss:
        d = max(dmg_at(dmg_scan, ts), dmg_at(dmg_hb, ts))
        if d > 0:
            nz += 1
        else:
            zero += 1
    print("%s 共%d: 同刻伤害数字>0=%d  ==0=%d" % (label, len(tss), nz, zero))
    return nz, zero


print("真伤害数字 = 血伤扫描[伤害命中] 或 行为心跳[伤害N], 取最大; 已剔除血条存在数\n")
nz_w, z_w = stat("空打", whiff_ts)
nz_h, z_h = stat("正常攻击", hit_ts)
print("\n===== 判读 =====")
print("空打里'同刻其实有伤害数字'占 %.0f%%  -> 这部分=乙(伤害落地却没记进本窗=识别漏报)" % (100 * nz_w / max(1, len(whiff_ts))))
print("空打里'同刻伤害数字=0'  占 %.0f%%  -> 这部分=甲(真没打中)" % (100 * z_w / max(1, len(whiff_ts))))
print("(对照)正常攻击里同刻伤害数字>0 应接近100%%=%d/%d, 验证指标有效" % (nz_h, max(1, len(hit_ts))))
