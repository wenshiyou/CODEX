# -*- coding: utf-8 -*-
# 批9: 首页"攻击结算"行改读后端现成结算窗 _atk_win/_whiff_streak, 不再从日志栏捞文案。
# 根因: 空打不进行为栏(只正常攻击 rlog log='behavior'; 空打要连续>=5才进异常栏),
#   所以旧读法一空打就捞不到 → 只剩占位"攻击结算 -"。正确出口是每0.5s的结算窗对象。
# 手法: 行号锚点切片替换(带首尾断言防错位) + 纯CRLF + 反证 + py_compile。只读现成值, 零新增判据。
import py_compile

FP = r"G:\DeskTools_src\ui_pages\home.py"
raw = open(FP, "rb").read()
assert raw.count(b"\n") - raw.count(b"\r\n") == 0, "行尾非纯CRLF"
lines = raw.split(b"\r\n")   # 0-based; 文件第N行 = lines[N-1]

# ---- 锚点校验(错位则立即停, 绝不瞎切) ----
assert lines[1395].strip() == b"_lh7 = getattr(rec, '_loghub', None)", "锚1(L1396)不符: " + lines[1395][:60]
assert "批7d 修".encode() in lines[1396], "锚2(L1397)不符: " + lines[1396][:60]
assert b'setText(u"\xe6\x94\xbb\xe5\x87\xbb\xe7\xbb\x93\xe7\xae\x97 -")' in lines[1429], "锚3(L1430)不符: " + lines[1429][:60]
assert lines[1430].strip() == b"except Exception:", "锚4(L1431)不符: " + lines[1430][:60]

new_block = """                # ★[2026-11-23 批9 改走现成结算窗, 不再从日志栏捞文案]
                #   作废批7d/批8 的"从 behavior_logs 捞长文案": 空打【不进行为栏】(只正常攻击
                #   rlog log='behavior'; 空打要连续>=5 才进异常栏 logger_hub L727), 所以一空打
                #   这行就捞不到 → 只剩占位"攻击结算 -"(你反复说「没内容」的真因).
                #   正确出口=后端每 0.5s 的结算窗对象 _atk_win: 一检出出手就在, 空打/命中都在里面,
                #   停手/未run 自动归 None. 直接读它, 不碰日志栏、不新增任何计数或判据.
                #   是否攻击 = _atk_win 是 dict 且 _run; 空打 = _whiff_streak>0(连续无血伤窗数,
                #   见血伤归零, 现成机制); 伤害 = _atk_win['hit'](本窗见血伤帧数, 每帧+=1, 现成值).
                _aw7 = getattr(_lh7, '_atk_win', None)
                if isinstance(_aw7, dict) and getattr(_lh7, '_run', False):
                    _st7 = int(getattr(_lh7, '_whiff_streak', 0) or 0)
                    if _st7 > 0:
                        lab_atk.setText(u"攻击结算  空打 %d 次" % _st7)
                    else:
                        lab_atk.setText(u"攻击结算  伤害 %d 次" % int(_aw7.get('hit', 0) or 0))
                else:
                    # 没在攻击(未出手/已停手/后端未run) → 只留占位, 不显示内容(「不攻击就不用显示」).
                    lab_atk.setText(u"攻击结算 -")""".split("\n")

new_block = [l.encode("utf-8") for l in new_block]
lines[1396:1430] = new_block   # 替换 L1397..L1430

out = b"\r\n".join(lines)
# 反证: 旧机制痕迹须消失, 新机制须就位
for gone in (b"_ts7", b"\xe6\x96\xb0\xe9\xb2\x9c\xe5\xba\xa6\xe9\x97\xa8\xe6\xa7\x9b",  # 新鲜度门槛
             b"behavior_logs', None", b"\xe6\x8d\x9e\xe7\x8e\xb0\xe5\x9c\xba", b"_bh7", b"_txt7"):
    assert gone not in out, "旧痕迹仍在: " + repr(gone)
assert out.count(b"_atk_win") >= 1 and b"_whiff_streak" in out and b"_run', False" in out
assert out.count(b"lab_atk.setText") == 3   # 空打/伤害/占位 三处
assert out.count(b"\n") - out.count(b"\r\n") == 0, "改后行尾污染"

open(FP, "wb").write(out)
back = open(FP, "rb").read()
assert back.count(b"lab_atk.setText") == 3
py_compile.compile(FP, doraise=True)
print("OK 批9 写入+py_compile 通过; 总行数=%d  CRLF=%d" % (back.count(b"\r\n") + 1, back.count(b"\r\n")))
