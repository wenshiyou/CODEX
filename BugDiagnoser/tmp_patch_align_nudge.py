# -*- coding: utf-8 -*-
"""精对步进微移·通用接线(归位+跨台共用, 跑跳带不动, 可一键回退)。用户2026-11-15定稿。

移植旧 roam_legacy._fall_exec_ladder 阶段0 的节奏, 改成【每帧驱动、不 sleep 阻塞主循环】:
  settle150(松键停150ms) → measure(adx<=0.5进confirm, 否则点动一步 100/80/50ms) → nudge(按到点松)
  → nudge_pause(松100ms读点) → confirm(|adx|<=0.5 且 连续3帧不滑 且 Y到梯底<=1.5) → 放行直跳。
  点动上限5次不齐 → 交回 _ladder_mm_realign(原失败/放弃口径, 不新造)。
约束: 跑跳带(rj-1..rj=4..5)在上面先判、完全不动; 只在 ad<=4 且未对齐时接管; ad>4 仍走原 walk;
  对齐后置 _pa_aligned, 落回原直跳档(ad<1 / ad<=3停稳)。开关 _use_align_nudge 关=整段跳过=行为等于现在。
起跳(_ladder_mm_start_jump)后清 _pa_*(下次进梯要重新对)。状态量全用 getattr 默认, 不改 __init__。

多处带断言, 命中唯一否则整体中止不写文件。
"""
import io
PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()

# ── 1) 新增 _ladder_precise_align_tick: 插在 _ladder_mm_goto_tick 定义之前 ──────────
ANCHOR_FN = "    def _ladder_mm_goto_tick(self, px, py, now_ms, jump_key):\n"
NEW_FN = (
    "    def _ladder_precise_align_tick(self, px, py, now_ms, lx, lbot):\n"
    "        \"\"\"[2026-11-15 用户定稿] 帧驱动精对步进微移(移植旧归位 _fall_exec_ladder 阶段0, 不阻塞主循环)。\n"
    "        返回 True=本帧由本状态机处理(caller 直接 return, 不进直跳档);\n"
    "        返回 False=已对齐(_pa_aligned), caller 落回原直跳档(ad<1 / ad<=3停稳)。\n"
    "        只在 ad<=4 且开关开时被 _ladder_mm_goto_tick 调用; 跑跳带不经过这里。\n"
    "        节奏: 松键停150ms -> 每步点动(第1步100ms,第2步80ms,其后50ms)->松后固定停100ms读最新点\n"
    "        -> |adx|<=0.5 且连续3帧不滑且|光点Y-梯底|<=1.5 = 真停稳对齐 -> 放行直跳; 点动满5次不齐->realign。\"\"\"\n"
    "        if getattr(self, '_pa_aligned', False):\n"
    "            return False\n"
    "        adx = abs(float(px) - float(lx))\n"
    "        step = getattr(self, '_pa_step', '')\n"
    "        t0 = getattr(self, '_pa_t0', 0)\n"
    "        if step == '' or t0 == 0:\n"
    "            self._pa_step = 'settle150'\n"
    "            self._pa_t0 = now_ms\n"
    "            self._pa_nudge = 0\n"
    "            self._pa_ok = 0\n"
    "            self._key_up(VK_LEFT); self._key_up(VK_RIGHT)\n"
    "            return True\n"
    "        if step == 'settle150':\n"
    "            self._key_up(VK_LEFT); self._key_up(VK_RIGHT)\n"
    "            if now_ms - t0 >= 150:\n"
    "                self._pa_step = 'measure'; self._pa_t0 = now_ms\n"
    "            return True\n"
    "        if step == 'confirm':\n"
    "            self._key_up(VK_LEFT); self._key_up(VK_RIGHT)\n"
    "            _prev = getattr(self, '_pa_prev_x', px)\n"
    "            if (adx <= 0.5 and abs(float(px) - float(_prev)) <= LADDER_MM_STILL_DX\n"
    "                    and abs(float(py) - float(lbot)) <= 1.5):\n"
    "                self._pa_ok = getattr(self, '_pa_ok', 0) + 1\n"
    "            else:\n"
    "                self._pa_ok = 0\n"
    "            self._pa_prev_x = px\n"
    "            if self._pa_ok >= 3:\n"
    "                self._pa_aligned = True\n"
    "                self._pa_step = ''\n"
    "                return False\n"
    "            if now_ms - t0 > 800:\n"
    "                self._pa_step = 'measure'; self._pa_t0 = now_ms\n"
    "            return True\n"
    "        if step == 'nudge':\n"
    "            if now_ms >= getattr(self, '_pa_hold_until', 0):\n"
    "                self._key_up(getattr(self, '_pa_nvk', VK_LEFT))\n"
    "                self._key_up(VK_LEFT); self._key_up(VK_RIGHT)\n"
    "                self._pa_step = 'nudge_pause'; self._pa_t0 = now_ms\n"
    "            return True\n"
    "        if step == 'nudge_pause':\n"
    "            self._key_up(VK_LEFT); self._key_up(VK_RIGHT)\n"
    "            if now_ms - t0 >= 100:\n"
    "                self._pa_step = 'measure'; self._pa_t0 = now_ms\n"
    "            return True\n"
    "        # step == 'measure'\n"
    "        self._key_up(VK_LEFT); self._key_up(VK_RIGHT)\n"
    "        if adx <= 0.5:\n"
    "            self._pa_step = 'confirm'; self._pa_t0 = now_ms; self._pa_ok = 0; self._pa_prev_x = px\n"
    "            return True\n"
    "        if getattr(self, '_pa_nudge', 0) >= 5:\n"
    "            self._key_up(VK_LEFT); self._key_up(VK_RIGHT)\n"
    "            self._pa_step = ''\n"
    "            _debug_log('[爬梯·精对] 点动5次仍 adx%.1f 对不准(光点%.0f,梯%.0f)->realign' % (adx, px, lx))\n"
    "            self._ladder_mm_realign(py, now_ms, '精对微移5次不齐')\n"
    "            return True\n"
    "        _n = getattr(self, '_pa_nudge', 0)\n"
    "        _hold = 0.10 if _n == 0 else (0.08 if _n == 1 else 0.05)\n"
    "        _nvk = VK_RIGHT if lx > px else VK_LEFT\n"
    "        self._key_up(VK_LEFT if _nvk == VK_RIGHT else VK_RIGHT)\n"
    "        self._key_down(_nvk)\n"
    "        self._pa_nvk = _nvk\n"
    "        self._pa_hold_until = now_ms + int(_hold * 1000)\n"
    "        self._pa_nudge = _n + 1\n"
    "        self._pa_step = 'nudge'\n"
    "        return True\n"
    "\n"
)
assert src.count(ANCHOR_FN) == 1, "锚点1 goto_tick 命中%d次(应1)" % src.count(ANCHOR_FN)
src = src.replace(ANCHOR_FN, NEW_FN + ANCHOR_FN, 1)

# ── 2) goto_tick 里: 跑跳档之后、直跳档之前 插入接管 ──────────────────────────────
OLD2 = (
    "            return self._ladder_mm_start_jump('run', d, py, now_ms, jump_key, vx=approach)\n"
    "        # 直跳:ad<=3 且停稳(2帧+80ms)\n"
)
NEW2 = (
    "            return self._ladder_mm_start_jump('run', d, py, now_ms, jump_key, vx=approach)\n"
    "        # ★★[2026-11-15 用户定稿·精对微移通用(归位+跨台)] ad<=4 且开关开且未对齐 -> 帧驱动精对状态机,\n"
    "        #   对齐后才放行下面直跳档。跑跳带(4~5)在上面已先判、完全不动; 开关关=整段跳过=等于现在(可回退)。\n"
    "        if (getattr(self, '_use_align_nudge', True) and ad <= 4\n"
    "                and not getattr(self, '_pa_aligned', False)):\n"
    "            self._ladder_mm_prev_px = px; self._ladder_mm_prev_ad = ad\n"
    "            if self._ladder_precise_align_tick(px, py, now_ms, float(ld['x']), float(ld['y_bottom'])):\n"
    "                return False\n"
    "            # _pa_aligned 已置 True: 落到下面直跳档(ad<1 / ad<=3停稳)\n"
    "        # 直跳:ad<=3 且停稳(2帧+80ms)\n"
)
assert src.count(OLD2) == 1, "锚点2 run->vert 边界命中%d次(应1)" % src.count(OLD2)
src = src.replace(OLD2, NEW2, 1)

# ── 3) 起跳后清对齐标志(下次进梯要重新对) ────────────────────────────────────────
OLD3 = "        self._ladder_jump_phase = 'post_jump'\n"
NEW3 = (
    "        self._ladder_jump_phase = 'post_jump'\n"
    "        # ★[2026-11-15 精对微移] 起跳后清对齐态: 若没抓住重回goto, 下次到梯底要重新精对(不复用旧对齐)\n"
    "        self._pa_aligned = False\n"
    "        self._pa_step = ''\n"
    "        self._pa_t0 = 0\n"
    "        self._pa_nudge = 0\n"
    "        self._pa_ok = 0\n"
)
assert src.count(OLD3) == 1, "锚点3 post_jump 命中%d次(应1)" % src.count(OLD3)
src = src.replace(OLD3, NEW3, 1)

io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK: 精对微移通用接线(跑跳不动/开关可退/起跳后重对)已落地 dt_main.py")
