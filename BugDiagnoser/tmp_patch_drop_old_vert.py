# -*- coding: utf-8 -*-
"""清掉 goto_tick 里"旧直跳档"(ad<=3 且 等still_frames>=2 + >=80ms)。
理由(用户2026-11-15): 现在直跳由精对微移保证 adx<=0.5 且真停稳后才放行, 这条"ad<=3+攒2帧+80ms"是多余的
旧路, 还逼"没攒够2帧就不跳"; 删掉后直跳只走下面 ad<1 档(对齐后基本1帧即跳)。跑跳带(4~5)不动。
带断言, 命中唯一否则中止。"""
import io
PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()
OLD = (
    "        # 直跳:ad<=3 且停稳(2帧+80ms)\n"
    "        if (ad <= 3 and self._ladder_mm_still_frames >= LADDER_MM_STILL_FRAMES\n"
    "                and now_ms - getattr(self, '_ladder_mm_last_move_t', 0) >= LADDER_MM_SETTLE_KEY_MS):\n"
    "            self._ladder_mm_align_phase = ''\n"
    "            self._ladder_mm_prev_px = px; self._ladder_mm_prev_ad = ad\n"
    "            return self._ladder_mm_start_jump('vert', d, py, now_ms, jump_key, vx=approach)\n"
)
NEW = (
    "        # ★[2026-11-15 用户定稿] 旧直跳档(ad<=3 且 攒2帧停稳+80ms)已删除: 直跳改由精对微移保证\n"
    "        #   adx<=0.5 且真停稳后, 走下面 ad<1 档一帧即跳(不再要求攒够2帧)。跑跳带(4~5)在上面、不动。\n"
)
n = src.count(OLD)
assert n == 1, "旧直跳档锚点命中%d次(应1), 中止" % n
src = src.replace(OLD, NEW, 1)
assert "旧直跳档(ad<=3" in src and "ad<=3 and self._ladder_mm_still_frames >= LADDER_MM_STILL_FRAMES\n                and now_ms - getattr(self, '_ladder_mm_last_move_t'" not in src
io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK: 旧直跳档(ad<=3+2帧)已清理, 直跳走 ad<1(精对后1帧即跳); 跑跳带不动")
