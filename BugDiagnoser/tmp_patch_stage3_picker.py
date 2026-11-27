# -*- coding: utf-8 -*-
"""Stage3-a: 跨层目标平台【纯选择器】 _pick_cross_target_platform —— 用户2026-11-15定稿。

只加一个纯函数(暂不接线 → 零行为变化): 由主线(今后在 _roam_feed_goal 调用)在"当前这条绿线没怪"时定目标平台。
口径:
  · 候选=勾选台里"不是当前所站台"的台; 该台【有怪(≥1)】才进候选(一只也算有怪);
  · 只有1个候选→直接选它(不评分);
  · 多个→key: 怪多优先 → 怪同取【其它玩家少】→ 再同取离人最近 → 再同台号小;
  · 落点=该台中心左右一个真实录点(_fall_pf_center→_roam_snap_node);
  · 没有任何"有怪的别台"→None(交回原流程); 全程【不看B锁】(整张怪表 _screen_to_map→_pf_of_dot 归台计数)。
依赖全是现成唯一口径: _active_platforms/_pf_of_dot/_fall_pf_center/_platform_points/_roam_snap_node/_screen_to_map
/ self._monsters / self._other_player_layer_count(Stage2)。带断言, 锚点命中唯一否则中止。
"""
import io
PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()

ANCHOR = "    def _return_platform_point(self):\n"
NEW_FN = (
    "    def _pick_cross_target_platform(self):\n"
    "        \"\"\"[2026-11-15 用户定稿·跨层目标由主线定、不看B锁怪] 当前这条绿线没怪时, 从【勾选台】里挑一个\n"
    "        '有怪的别台'作坐标巡路目标。规则: ≥1只怪就算有怪; 只有1个候选台直接上(不评分); 多个则\n"
    "        怪多→玩家少→离人近→台号小。落点=该台中心左右真实录点。没任何'有怪的别台'→None(交回原流程)。\n"
    "        怪→台: 整张 self._monsters 屏幕框 _screen_to_map→_pf_of_dot 归台, 不依赖 B 单一锁。\"\"\"\n"
    "        try:\n"
    "            dot = getattr(self, '_player_map_pos', None)\n"
    "            if not dot:\n"
    "                return None\n"
    "            _sel_ids = set(int(x) for x in (self._active_platforms() or []))\n"
    "            _sel_pfs = [p for p in (self.platforms or [])\n"
    "                        if isinstance(p, dict) and (int(p.get('id', 0)) + 1) in _sel_ids]\n"
    "            if not _sel_pfs:\n"
    "                return None\n"
    "            _cur = self._pf_of_dot((float(dot[0]), float(dot[1])))\n"
    "            _cur_id = _cur.get('id') if isinstance(_cur, dict) else None\n"
    "            _mon_cnt = {}\n"
    "            for _mb in (self._monsters or []):\n"
    "                try:\n"
    "                    _cx = (int(_mb[0]) + int(_mb[2])) / 2.0\n"
    "                    _cy = (int(_mb[1]) + int(_mb[3])) / 2.0\n"
    "                    _mp = self._screen_to_map(_cx, _cy)\n"
    "                except Exception:\n"
    "                    continue\n"
    "                if _mp is None:\n"
    "                    continue\n"
    "                _pf = self._pf_of_dot((float(_mp[0]), float(_mp[1])))\n"
    "                if not isinstance(_pf, dict):\n"
    "                    continue\n"
    "                _pid = _pf.get('id')\n"
    "                if _pid is None or _pid == _cur_id:\n"
    "                    continue\n"
    "                if (int(_pid) + 1) not in _sel_ids:\n"
    "                    continue\n"
    "                _mon_cnt[_pid] = _mon_cnt.get(_pid, 0) + 1\n"
    "            _cands = [(pid, n) for pid, n in _mon_cnt.items() if n >= 1]\n"
    "            if not _cands:\n"
    "                return None\n"
    "            _lyr_cnt = getattr(self, '_other_player_layer_count', {}) or {}\n"
    "            _pid_by_id = {p.get('id'): p for p in _sel_pfs}\n"
    "            if len(_cands) == 1:\n"
    "                _best_id = _cands[0][0]      # 只有一个候选台→直接上, 不评分\n"
    "            else:\n"
    "                def _key(t):\n"
    "                    _pid, _n = t\n"
    "                    _pfd = _pid_by_id.get(_pid)\n"
    "                    _ctr = self._fall_pf_center(_pfd) if _pfd else None\n"
    "                    if _ctr is not None:\n"
    "                        _near = abs(float(_ctr[0]) - float(dot[0])) + abs(float(_ctr[1]) - float(dot[1]))\n"
    "                    else:\n"
    "                        _near = 1e9\n"
    "                    return (-_n, _lyr_cnt.get(_pid, 0), _near, int(_pid))\n"
    "                _best_id = min(_cands, key=_key)[0]\n"
    "            _pfd = _pid_by_id.get(_best_id)\n"
    "            if _pfd is None:\n"
    "                return None\n"
    "            _ctr = self._fall_pf_center(_pfd)\n"
    "            if _ctr is None:\n"
    "                return None\n"
    "            _n0 = self._roam_snap_node(self._platform_points(_pfd), _ctr[0], _ctr[1])\n"
    "            _t = _n0 if _n0 is not None else _ctr\n"
    "            return (float(_t[0]), float(_t[1]), _best_id)\n"
    "        except Exception:\n"
    "            return None\n"
    "\n"
)
assert src.count(ANCHOR) == 1, "锚点(_return_platform_point)命中%d次(应1)" % src.count(ANCHOR)
src = src.replace(ANCHOR, NEW_FN + ANCHOR, 1)
io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK Stage3-a: 新增纯选择器 _pick_cross_target_platform(未接线, 零行为变化)")
