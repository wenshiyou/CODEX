# -*- coding: utf-8 -*-
# 批7d: 首页"攻击结算"那行读错列表 -> 改读宿主真列表 rec._behavior_logs。
# 纯显示层数据源指向纠错: logger_hub.behavior_logs 因 rlog() 有 _w_rlog 钩子(dt_main
# set_writers L3250 注册过 _rlog)在真机恒空, 导致这行永远停在占位"攻击结算 -"。
# 安全实装: 行尾纯CRLF校验 + old唯一匹配 + 双侧断言 + 反证 + py_compile, 任一不过即退出不写。
import py_compile, sys

FP = r"G:\DeskTools_src\ui_pages\home.py"
NL = b"\r\n"

data = open(FP, "rb").read()
crlf = data.count(NL)
lf_only = data.count(b"\n") - crlf
print("行尾: CRLF=%d 仅LF=%d" % (crlf, lf_only))
assert crlf > 0 and lf_only == 0, "行尾非纯CRLF, 停"

old = "                _bh7 = list(getattr(_lh7, 'behavior_logs', None) or [])"
old_b = old.encode("utf-8")
cnt = data.count(old_b)
print("old 命中=%d" % cnt)
assert cnt == 1, "old 不唯一/未命中, 停"

new_lines = [
    "                # ★[2026-11-23 批7d 修] 这行原读 _lh7.behavior_logs, 真机上恒空, 所以首页",
    "                #   那行永远停在占位『攻击结算 -』(用户『只有这四个字, 没内容』). 实证:",
    "                #   logger_hub.rlog() 一进来若 self._w_rlog 已注册就转交宿主并 return",
    "                #   (L503-505); 宿主 dt_main 在 set_writers(L3250)注册过 _rlog, 于是 hub 自",
    "                #   存的 behavior_logs 再也不被追加 = 我读错了列表. 真列表是宿主",
    "                #   rec._behavior_logs(每条{'t','msg','color','ts'}, dt_main L23004/23010; 首页",
    "                #   异常日志栏 L22238 渲染的也是它). 键名仍是 msg, 匹配词『空打/正常攻击』不动.",
    "                #   _lh7 保留: 下面 _whiff_streak/_atk_win 确实挂在 hub 上, 那俩没读错.",
    "                _bh7 = list(getattr(rec, '_behavior_logs', None) or [])",
]
new_b = NL.join(l.encode("utf-8") for l in new_lines)

data2 = data.replace(old_b, new_b)
assert data2.count(old_b) == 0, "替换后旧行仍在"
assert data2.count(new_b) == 1, "新块数异常"
assert (data2.count(b"\n") - data2.count(NL)) == 0, "改后行尾被污染"

open(FP, "wb").write(data2)

# 反证 + 编译
back = open(FP, "rb").read()
assert b"getattr(rec, '_behavior_logs', None) or [])" in back
assert b"_lh7, 'behavior_logs'" not in back
py_compile.compile(FP, doraise=True)
print("OK 写入+py_compile 通过; 改后CRLF=%d" % back.count(NL))
