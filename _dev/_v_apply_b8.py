# -*- coding: utf-8 -*-
# 批8 显示时效: 首页"攻击结算"行——停止出手后清回占位, 不挂旧记录。
# 红线: 只读现成 entry['ts'](dt_main L23005) 与 time.time() 求差, 绝不读运行/锁怪/发键状态。
# 安全实装: 4 处唯一短串替换 + 每处 count==1 断言 + 改后纯CRLF + 反证 + py_compile。
import py_compile

FP = r"G:\DeskTools_src\ui_pages\home.py"
data = open(FP, "rb").read()
crlf0 = data.count(b"\r\n"); lf0 = data.count(b"\n") - crlf0
assert crlf0 > 0 and lf0 == 0, "行尾非纯CRLF, 停"

def crlf(s):
    return s.strip("\n").encode("utf-8").replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")

pairs = []

# --- 1) 命中前先备好 _ts7 ---
pairs.append((
"""                _txt7 = u''
                for _e7 in reversed(_bh7[-12:]):""",
"""                _txt7 = u''
                _ts7 = 0.0          # ★批8 命中记录时间戳; 没命中留 0.0 → 判为已停
                for _e7 in reversed(_bh7[-12:]):"""))

# --- 2) 命中时记下该条 ts ---
pairs.append((
"""                        _txt7 = _m7
                        break""",
"""                        _txt7 = _m7
                        try:
                            _ts7 = float(_e7.get('ts') or 0.0)
                        except Exception:
                            _ts7 = 0.0
                        break"""))

# --- 3) 显示出门槛加新鲜度 ---
pairs.append((
"""                if _txt7:
                    _st7 = int(getattr(_lh7, '_whiff_streak', 0) or 0)""",
"""                # ★批8 新鲜度门槛(用户「停止后别挂着旧记录」): 仅当最近一条攻击记录距今 <=2.0s
                #   (≈4×ATK_WIN_MS=500, 连续出手时每0.5s出一条)才显示, 否则走下面 else 退回占位.
                #   只读现成 entry['ts'] 与 time.time() 求差, 绝不碰运行/锁怪/发键状态(红线).
                if _txt7 and (_now7 - _ts7) <= 2.0:
                    _st7 = int(getattr(_lh7, '_whiff_streak', 0) or 0)"""))

# --- 4) else 清回占位 ---
pairs.append((
"""                    lab_atk.setText(_txt7)
        except Exception:""",
"""                    lab_atk.setText(_txt7)
                else:
                    # ★批8 无攻击记录 / 最近一条已过时(停止出手>2s) → 退回占位, 不挂旧记录.
                    lab_atk.setText(u"攻击结算 -")
        except Exception:"""))

for i, (o, n) in enumerate(pairs, 1):
    ob, nb = crlf(o), crlf(n)
    c = data.count(ob)
    print("替换%d 命中=%d" % (i, c))
    assert c == 1, "替换%d 命中数!=1(%d), 停且不写" % (i, c)
    data = data.replace(ob, nb)

assert (data.count(b"\n") - data.count(b"\r\n")) == 0, "改后行尾被污染"
# 反证
assert b"_ts7 = float(_e7.get('ts')" in data
assert b"if _txt7 and (_now7 - _ts7) <= 2.0:" in data
assert b'lab_atk.setText(u"\xe6\x94\xbb\xe5\x87\xbb\xe7\xbb\x93\xe7\xae\x97 -")' in data
assert data.count(b"lab_atk.setText(_txt7)") == 1

open(FP, "wb").write(data)
back = open(FP, "rb").read()
py_compile.compile(FP, doraise=True)
print("OK 写入+py_compile 通过; 改后CRLF=%d" % back.count(b"\r\n"))
