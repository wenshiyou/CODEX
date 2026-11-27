# -*- coding: utf-8 -*-
# 批10: 首页"攻击结算"整段重写(头部注释+主体一起换), 清批7b/7d/8/9 读值旧口径尸体.
# 说明: 注释只讲"作废前几批旧读法", 不把死标识符原样写回(旧实现看 git 历史), 以免污染全局清零反证.
# 格式(用户定): 攻击结算 {对象} {伤害N次|空打N次} 向{八方向} 人怪方向{一致|相反|比不了} 相似度X
# 全读结算窗 _atk_win 现成键; 八方向=st['dir'](_combat_dir_word short 唯一出口); 一致相反=_dir_rel(唯一比较出口).
# 不动 dt_main, 不新建 QTimer, 不新增判据.
import py_compile
FP = r"G:\DeskTools_src\ui_pages\home.py"
raw = open(FP, "rb").read()
assert raw.count(b"\n") - raw.count(b"\r\n") == 0, "行尾非纯CRLF"
lines = raw.split(b"\r\n")

# ---- 锚点(错位即停) ----
assert lines[1380].strip().startswith(b"tick_minimap"), "锚A: " + lines[1380][:60]      # L1381
assert "批7b]".encode() in lines[1381], "锚B: " + lines[1381][:60]                       # L1382 头
assert lines[1391].strip() == b"try:", "锚C: " + lines[1391][:60]                        # L1392
assert 'setText(u"攻击结算 -")'.encode() in lines[1413], "锚D: " + lines[1413][:60]      # L1414 占位
assert lines[1414].strip() == b"except Exception:", "锚E: " + lines[1414][:60]           # L1415

new = """        # ★[2026-11-23 批10 首页"攻击结算"一行·全读后端现成值·首页零判据]
        #   出口: 后端每 0.5s 的结算窗 logger_hub._atk_win —— 一检出出手就在/空打命中都在里面/停手归 None.
        #   作废前几批"从日志栏捞文案 + 连续空打窗数 + 含血条旧列名"的旧读法; 注释与判据同步(旧实现看 git 历史).
        #   刷新: 挂现成 100ms _tick 做 0.5s 时间门(ATK_WIN_MS=500 同尺), 不新建第二个 QTimer(机制唯一).
        #   全程 try: PyQt 槽抛异常=qFatal 闪退不留痕(本页 _sync_bound_ui 同一教训).
        #   字段(全读 _atk_win 现成键, 零新增计数/判据/方向计算):
        #     对象 = drive(_drv 仅 怪物/血条/伤害, 取空兜底"无"); 伤害 = hit(本窗见血帧数, 用户口径 18 是对的);
        #     空打 = n(本窗出手帧数, 仅 hit==0 时显); 八方向 = dir(_combat_dir_word short 纯字词, 前拼"向");
        #     一致/相反 = _dir_rel(dir, align)(后端唯一比较出口, align=role_direction.value_cn, 零换算;
        #       纯上下无左右分量→返回''→显"比不了", 不硬造第三种词); 相似度 = sim(怪物有值/血条伤害为"无").
        try:
            _now7 = time.time()
            if _now7 - _line_t[0] >= 0.5:
                _line_t[0] = _now7
                _lh7 = getattr(rec, '_loghub', None)
                _aw7 = getattr(_lh7, '_atk_win', None)
                if isinstance(_aw7, dict) and getattr(_lh7, '_run', False):
                    from logger_hub import _dir_rel
                    _obj7 = str(_aw7.get('drive') or '').strip() or u"无"
                    _hit7 = int(_aw7.get('hit', 0) or 0)
                    _n7 = int(_aw7.get('n', 0) or 0)
                    _cnt7 = (u"伤害 %d 次" % _hit7) if _hit7 > 0 else (u"空打 %d 次" % _n7)
                    _dw7 = str(_aw7.get('dir') or '').strip()
                    _rel7 = _dir_rel(_dw7, str(_aw7.get('align') or ''))
                    _seg = [
                        _obj7,
                        _cnt7,
                        (u"向" + _dw7) if _dw7 else u"向无",
                        (u"人怪方向" + _rel7) if _rel7 else u"人怪方向比不了",
                        u"相似度" + (str(_aw7.get('sim') or '').strip() or u"无"),
                    ]
                    lab_atk.setText(u"攻击结算  " + u"  ".join(_seg))
                else:
                    # 没在攻击(未出手/已停手/后端未run) → 只留占位(「不攻击就不用显示」).
                    lab_atk.setText(u"攻击结算 -")""".split("\n")
new = [l.encode("utf-8") for l in new]
lines[1381:1414] = new
out = b"\r\n".join(lines)

# ---- 反证1: 死代码标识符全局清零(L480 布局注释批7b/7c 保留合法, 故 批7b 不入清单) ----
for gone in (b"_whiff_streak", b"behavior_logs", b"_st7",
             "血伤".encode(), "正常攻击".encode(), "改走现成结算窗".encode(),
             "批8".encode(), "批9".encode(), "批7d".encode()):
    assert gone not in out, "旧痕迹仍在: " + repr(gone)
# ---- 反证2: 新出口到位, 伤害/空打合并为单处 setText(3→2) ----
assert out.count("from logger_hub import _dir_rel".encode()) == 1
assert b"_dir_rel(_dw7" in out
assert b"_atk_win" in out and "向".encode() in out and "_combat_dir_word".encode() in out
assert out.count(b"lab_atk.setText") == 2, "setText=%d" % out.count(b"lab_atk.setText")
# ---- 反证3: 布局装配未受影响(老 L480 布局注释仍在), 且未误删别的批10 ----
assert "批7c".encode() in out, "布局注释被误删"
assert out.count("批10".encode()) == 1, "批10 标记异常"
# ---- 反证4: 行尾纯CRLF ----
assert out.count(b"\n") - out.count(b"\r\n") == 0, "行尾污染"
open(FP, "wb").write(out)
back = open(FP, "rb").read()
assert back.count(b"lab_atk.setText") == 2
py_compile.compile(FP, doraise=True)
print("OK 批10 写入+py_compile 通过; 行数=%d CRLF=%d" % (len(back.split(b"\r\n")), back.count(b"\r\n")))
