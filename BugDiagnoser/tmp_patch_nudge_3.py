# -*- coding: utf-8 -*-
"""精对点动上限 5 -> 3 (用户: 改成三轮不要五轮)。步长仍 100/80/50(第1/2/3步), 第3步后不齐即 realign。"""
import io
PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()
reps = [
    ("        if getattr(self, '_pa_nudge', 0) >= 5:\n",
     "        if getattr(self, '_pa_nudge', 0) >= 3:\n"),
    ("点动满5次不齐->realign。",
     "点动满3次不齐->realign。"),
    ("_debug_log('[爬梯·精对] 点动5次仍 adx%.1f 对不准(光点%.0f,梯%.0f)->realign' % (adx, px, lx))\n",
     "_debug_log('[爬梯·精对] 点动3次仍 adx%.1f 对不准(光点%.0f,梯%.0f)->realign' % (adx, px, lx))\n"),
    ("self._ladder_mm_realign(py, now_ms, '精对微移5次不齐')\n",
     "self._ladder_mm_realign(py, now_ms, '精对微移3次不齐')\n"),
]
for old, new in reps:
    n = src.count(old)
    assert n == 1, "锚点命中%d次(应1): %r" % (n, old[:48])
    src = src.replace(old, new, 1)
assert "'_pa_nudge', 0) >= 3" in src and "点动满5次" not in src
io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK: 精对点动上限 5->3 (步长 100/80/50 三次)")
