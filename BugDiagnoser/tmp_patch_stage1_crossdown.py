# -*- coding: utf-8 -*-
"""Stage1: 下跳(cut到下层)判定收紧 —— 用户2026-11-15定稿.

口径:
  Q1 下跳只认"当前勾选台正下方、与当前台【小地图 y_avg】差 ≥12(屏上看不见下层)的那一层";
  Q2 没有勾选的台子绝不跳 → 整段删除原"下方无台→改跨最近其他台(含同层/向上)"兜底(13660-13690);
  Q4 识别不到/没勾 → 返回 None → 上层 wait_expand 保持放大原地等(左右台有怪由『有怪』分支正常去打,不空跑)。

证据(实装):
  _clear_lower_platform_point 现在用 `_y > _cur_y + 10.0` 选下一层, 且 not _lower 时跨"最近其他台"。
  route_022 实测相邻层差 15/11/4/11/3/5、梯跨度 11/15/19 → 阈值 10 会把"看得见"的相邻层也算成要跳,
  且兜底会把人跨到不该去的台, 与本次定稿冲突, 按第八节第5条整段删除, 不留半套。

落地: 带特征断言, 每处 assert 命中唯一, 不符整体中止不写文件(不按行号盲改)。
"""
import io
PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()

# ── 改1: 下一层落差阈值 10 → 12 ──────────────────────────────────────────────
OLD1 = "                if _y > _cur_y + 10.0:            # 更低的层\n"
NEW1 = "                if _y > _cur_y + 12.0:            # 更低的层(≥12 小地图px=屏上看不见下层才跳)\n"
assert src.count(OLD1) == 1, "锚点①落差阈值命中%d次(应1), 中止" % src.count(OLD1)
src = src.replace(OLD1, NEW1)

# ── 改2: 删除 not _lower 的"跨最近其他台"兜底, 改成报原因 + return None ──────────
OLD2 = (
    "            if not _lower:\n"
    "                # ★★[2026-11-13 用户「让他能跨台」] 下方没有台 ≠ 不能换台。\n"
    "                #   原实现直接 return None → 清台一轮卡在 wait_expand「放大等刷新」,\n"
    "                #   同层相邻台/上层永远不去 = 用户说的\"不能跨台\"。\n"
    "                #   兜底: 在勾选台里挑【非当前台、中心离人最近】的那一台(同层横移或向上都算),\n"
    "                #   路能不能走通交给绿线图: 走不通由执行器拉黑该边重算, 不在这里替它判断。\n"
    "                _others = []\n"
    "                for _pf2 in _sel_pfs:\n"
    "                    if _pf2.get('id') == _cur_id:\n"
    "                        continue\n"
    "                    _c2 = self._fall_pf_center(_pf2)\n"
    "                    if _c2 is None:\n"
    "                        continue\n"
    "                    _others.append((abs(float(_c2[0]) - float(dot[0]))\n"
    "                                    + abs(float(_c2[1]) - float(dot[1])), _c2, _pf2))\n"
    "                if _others:\n"
    "                    _others.sort(key=lambda t: t[0])\n"
    "                    _d0, _c0, _p0 = _others[0]\n"
    "                    # ★[2026-11-14 点阵] 台中心只用来\"挑哪一台\", 落点取该台真实录点(图节点)\n"
    "                    _n0 = self._roam_snap_node(self._platform_points(_p0), _c0[0], _c0[1])\n"
    "                    _t0 = _n0 if _n0 is not None else _c0\n"
    "                    self._rlog_throttle('clear_cross_other',\n"
    "                                        \"下方无台→改跨到最近的其他台(台%s) 目标=(%d,%d)\"\n"
    "                                        % (_p0.get('id'), int(_t0[0]), int(_t0[1])),\n"
    "                                        3000, log='behavior')\n"
    "                    return (float(_t0[0]), float(_t0[1]))\n"
    "                # 连别的台都没有: 仍按用户第5条报原因, 不静默当「已到点」\n"
    "                self._rlog_throttle('clear_lower_none',\n"
    "                                    \"换层不成立: 当前台下方没有台, 且勾选台里没有别的台可跨\",\n"
    "                                    3000, log='exception')\n"
    "                return None\n"
)
NEW2 = (
    "            if not _lower:\n"
    "                # ★★[2026-11-15 用户定稿「没选择的台子肯定不跳·下方无≥12落差勾选台就不跨」]\n"
    "                #   原兜底\"下方无台→改跨最近其他台(同层/向上都算)\"【整段删除】: 与本次口径冲突,\n"
    "                #   会把人跨到不该去的台。下跳【只认】当前勾选台正下方、y_avg 差 ≥12(屏上看不见)那一层;\n"
    "                #   够不着 / 没勾 / 差<12(屏上看得到, 无怪本就该原地等) → 一律 return None。\n"
    "                #   返回 None 后由上层 wait_expand 保持放大原地等(左右台有怪会被『有怪』分支正常去打,\n"
    "                #   不会空跑; 见 14147 起的 wait_expand 分支)。删除依据第八节第5条, 不留半套。\n"
    "                self._rlog_throttle('clear_lower_none',\n"
    "                                    \"不跨台: 当前台下方无 y_avg差≥12 的勾选台(看得见或没勾)→本层清完原地放大等\",\n"
    "                                    3000, log='behavior')\n"
    "                return None\n"
)
assert src.count(OLD2) == 1, "锚点②跨台兜底块命中%d次(应1), 中止" % src.count(OLD2)
src = src.replace(OLD2, NEW2)

# 反证: 兜底彻底没了, 阈值确实改成 12
assert "clear_cross_other" not in src, "仍残留 clear_cross_other 兜底"
assert "_y > _cur_y + 12.0" in src and "_y > _cur_y + 10.0" not in src.split("if not _lower")[0][-500:], "落差阈值未改成12"

io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK Stage1: 下跳只认下方 y_avg差≥12 的勾选台; 删除'跨最近其他台'兜底→无合格下层就原地放大等")
