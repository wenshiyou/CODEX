# -*- coding: utf-8 -*-
"""Stage3-b 接线: 把跨层目标平台选择器按 O1=乙 插进清台一轮 wait_expand 放大满2秒那一刻。

口径(2026-11-15 定稿):
  同线有怪 -> ②直接打; 本线无怪 -> 巡游对面 -> wait_expand 放大满2s(=本层两边确认清光):
    ① 先问 _pick_cross_target_platform(): 有有怪的勾选别台 -> feed 跨台(该平台真实录点, 不看B锁)。
    ② 选择器 None -> 走【原有】向下切层探索(y_avg差>=12)。
  只动 wait_expand 里取下层点之前一处, 不新增相位, cross_down/to_opposite 骨架不动; 43861 不动。
带断言, 锚点命中唯一否则中止。
"""
import io
PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()

OLD = (
    "                if not getattr(self, '_clear_cut_done', False):\n"
    "                    _lp = self._clear_lower_platform_point()\n"
)
NEW = (
    "                # ★★[2026-11-15 Stage3-b 定稿·O1=乙 换层前先把本层左右清光→才跨别台]\n"
    "                #   放大满2s=本层两边已确认无同线怪。这一刻【先问选择器】: 有有怪的勾选别台就跨过去\n"
    "                #   (目标定在该平台真实录点、不看B锁; 到台后②同线有怪自动交回打怪)。\n"
    "                #   选择器 None(别台都没怪) -> 才走下面原有的向下切层探索(>=12)。原 cross_down 逻辑不动。\n"
    "                _mon = self._pick_cross_target_platform()\n"
    "                if _mon is not None:\n"
    "                    self._far_persist_expand = True\n"
    "                    m.feed('跨台', (_mon[0], _mon[1]), '主线选平台跨台')\n"
    "                    self._roam_phase_log('wait_expand',\n"
    "                                        '本层清完→跨到有怪别台(台%s)目标=(%d,%d)'\n"
    "                                        % (_mon[2], int(_mon[0]), int(_mon[1])))\n"
    "                    return\n"
    "                if not getattr(self, '_clear_cut_done', False):\n"
    "                    _lp = self._clear_lower_platform_point()\n"
)
n = src.count(OLD)
assert n == 1, "wait_expand 取下层点锚点命中 %d 次(应1), 中止" % n
src = src.replace(OLD, NEW)

assert "主线选平台跨台" in src and "_mon = self._pick_cross_target_platform()" in src
io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK Stage3-b: wait_expand满2s先问选择器跨有怪别台; 无则回落原向下切层(O1=乙)")
