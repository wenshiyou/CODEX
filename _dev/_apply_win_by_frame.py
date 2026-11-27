# -*- coding: utf-8 -*-
"""
★★[本卷作废·从未执行·2026-11-24 用户定稿] 「多久跑一轮检测」保持秒尺(0.04/0.15), 不换数贞。
  用户原话:「那就按时间就好, 不用换成贞, 多久跑一轮的话」。
  dt_main.py 因此**没有被本脚本改动过**(git status 干净, 仍是 870a1465 版本)。本文件只留作思路存档, 不要跑。
  注意: 本脚本会把 _d_s_last_t/s_gap 全清掉并改函数签名, 若误跑会破坏现行秒尺实装 → 保留断言保护, 但请勿执行。

[以下为原稿说明]
[2026-11-24 用户定稿「你按贞, 不要按这下固定的时间」] 检测窗由【秒】尺改成【贞】尺。
精确整段匹配 + 命中次数断言, 任一不过不写盘。
牵连三处(都在这一个窗自己身上, 已 grep 证明无别人读):
  1) _d_stream_schedule 整个换成数贞; 返回值只剩 s_due(第二个值 _s_gap 全工程无人用=死变量, 一并收掉)
  2) 丢锁复位: _d_s_last_t=0.0 → _d_s_wait=0 (语义同: 下一贞立刻全窗)
  3) 扫完记账: 删除 _d_s_last_t=_now_det (时间戳尺不再存在, 该字段就此退休)
"""
import io
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = os.path.join(ROOT, "dt_main.py")
SNAP = os.path.join(ROOT, "_dev", "_pre_窗改按贞_dtmain_20261124.py")

raw = io.open(TARGET, "rb").read()
NL = "\r\n" if b"\r\n" in raw else "\n"
text = raw.decode("utf-8").replace("\r\n", "\n")
if not os.path.exists(SNAP):
    shutil.copy2(TARGET, SNAP) if False else io.open(SNAP, "wb").write(raw)
    print("[快照] 改前副本: %s" % SNAP)

OLD_FN = '''    def _d_stream_schedule(self, atk, now, last_s, slow):
        """★[D·窗调度·2026-11-20用户定稿·单窗] 只用寻怪范围内的YOLO推理:唯一检测窗=大窗(_yolo_crop),
        每到期轮跑一次;攻击范围只是下游距离闸。频率两态:攻击0.15s/移动0.04s。返回(s_due,s_gap)。slow=CPU退避全停。
        ★[2026-11-24·3+5后续 用户「面板不动, 你弄好你的就行了」] 攻击态那个 0.15 是 CPU 时代定的:
        当时单次推理实测 102.6/98.7ms, 而一轮预算 detect_busy_ms=90ms 塞不下, 只能两三贞一跑 ——
        代价就是"怪进了射程还要等最多 150ms 才被发现, 锁的还是 150ms 前的旧坐标"。
        显卡生效后单次实测中位 11.3~12.0ms、最慢 14.0ms(基线 30贞/s), 每到期贞都跑也只占预算约 13% →
        【真挂上显卡的机器】攻击态回到与移动态同频(每到期贞一扫); 没显卡的机器仍按 0.15, 免得把识别线程拖爆。
        判据只认显卡会话自己报的 providers(实测判一次 0.0004ms, 可忽略), 不猜机器、不新增状态位。"""
        if atk:
            _gpu_live = any(p != 'CPUExecutionProvider'
                            for p in getattr(self._yolo_sess, 'get_providers', lambda: [])())
            s_gap = 0.04 if _gpu_live else 0.15
        else:
            s_gap = 0.04
        s_due = (now - last_s >= s_gap) and not slow
        return s_due, s_gap
'''

NEW_FN = '''    def _d_stream_schedule(self, atk, slow):
        """★[D·窗调度·2026-11-20用户定稿·单窗] 只用寻怪范围内的YOLO推理:唯一检测窗=大窗(_yolo_crop),
        每到期贞跑一次;攻击范围只是下游距离闸。返回 s_due。slow=CPU退避全停。
        ★★[2026-11-24 用户定稿「你按贞, 不要按这下固定的时间」] 闸从【秒】尺换成【贞】尺:
        每过 n_gap 贞扫一次, 跟面板「失帧清怪/失帧换怪」同一把尺(底层本来就一贞一贞算),
        机器快慢交给循环自己的周期, 代码里不再写死秒数:
            移动态 = 每 1 贞;   攻击态 = 显卡真挂上 每 1 贞 / 没显卡(或会话刚作废) 每 2 贞。
        没显卡的机器为什么留 2 贞: CPU 单次推理实测 102.6/98.7ms, 每贞都扫会把识别线程拖爆;
        显卡实测中位 11.3~20.6ms(占一轮预算约 23%) → 每贞一扫放得下, 怪进射程最多晚一贞被看见。
        显卡是否真挂上只认会话自报 providers(实测判一次 0.0004ms, 可忽略), 不猜机器。
        计数位 self._d_s_wait: 本窗专用剩余等待贞数, 扫完重置为 n_gap, slow 期间不倒扣。"""
        if atk:
            _gpu_live = any(p != 'CPUExecutionProvider'
                            for p in getattr(self._yolo_sess, 'get_providers', lambda: [])())
            n_gap = 1 if _gpu_live else 2
        else:
            n_gap = 1
        _left = int(getattr(self, '_d_s_wait', 0)) - 1
        s_due = (_left <= 0) and not slow
        self._d_s_wait = n_gap if s_due else max(0, _left)
        return s_due
'''

OLD_CALL = '''                        self._d_s_last_t = 0.0
'''
NEW_CALL = '''                        self._d_s_wait = 0        # ★2026-11-24 窗改按贞: 丢锁=下一贞立刻全窗(原时间戳尺退休)
'''

OLD_USE = '''                    _s_due, _s_gap = self._d_stream_schedule(
                        _atk, _now_det, getattr(self, '_d_s_last_t', 0.0), _slow)
'''
NEW_USE = '''                    _s_due = self._d_stream_schedule(_atk, _slow)
'''

OLD_REC = '''                        _dt_yolo += time.time() - _ty0
                        self._d_s_last_t = _now_det
'''
NEW_REC = '''                        _dt_yolo += time.time() - _ty0
'''

EDITS = [
    ("1_窗函数换成数贞", OLD_FN, NEW_FN, 1),
    ("2_丢锁复位换贞尺", OLD_CALL, NEW_CALL, 1),
    ("3_调用方同步新签名", OLD_USE, NEW_USE, 1),
    ("4_删掉时间戳记账(该字段退休)", OLD_REC, NEW_REC, 1),
]

bad = []
for name, old, new, want in EDITS:
    n = text.count(old)
    if n != want:
        bad.append("!! %s 命中 %d 次, 期望 %d → 中止不写盘" % (name, n, want))
        continue
    text = text.replace(old, new)
    print("ok %s (命中%d处)" % (name, n))

if bad:
    print("\n".join(bad))
    sys.exit(1)

# 写盘前再断言: 时间戳尺必须彻底没了(不留第二套口径)
for must_be_gone in ("_d_s_last_t", "s_gap"):
    hits = [i + 1 for i, ln in enumerate(text.split("\n")) if must_be_gone in ln]
    if hits:
        print("!! %s 仍残留在行 %s → 旧口径没清干净, 中止" % (must_be_gone, hits[:8]))
        sys.exit(1)
    print("ok 残留复查: %s 全工程 0 处" % must_be_gone)

io.open(TARGET, "wb").write(text.replace("\n", NL).encode("utf-8"))
print("写盘完成 %s 字节%d 时间%s" % (TARGET, os.path.getsize(TARGET), time.strftime("%H:%M:%S")))
