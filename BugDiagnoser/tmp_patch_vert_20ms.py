# -*- coding: utf-8 -*-
"""直跳起跳后时序=20ms 松左右+按↑; 跑跳时序原样不动(用户: 跑跳不要动)。
锚点断言, 命中唯一否则中止。"""
import io
PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()
OLD = "            _up_delay = 100   # 用户2026-09-28:按跳80ms+20ms等待=100ms后松左右按↑\n"
NEW = (
    "            # ★[2026-11-15 用户定稿] 直跳: 起跳后 20ms 即松左右+同时按↑(真人到脚下就直跳, 不拖); \n"
    "            #   跑跳: 时序【完全不动】(仍 100ms, 保住朝梯带速飞行窗口)。按跳型分别取, 间距/带速不受影响。\n"
    "            _up_delay = 100 if _is_run else 20\n"
)
n = src.count(OLD)
assert n == 1, "delay1 起跳时序锚点命中 %d 次(应1), 中止" % n
src = src.replace(OLD, NEW)
assert "100 if _is_run else 20" in src
io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK 直跳20ms(跑跳不动)")
