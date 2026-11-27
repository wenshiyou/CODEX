# -*- coding: utf-8 -*-
"""[2026-11-22 用户拍板] 跨台腿坐标口径修正 + 面板'3~4秒'补口 的 L2 静态钉卷。
[2026-11-26 刀7适配] 中途跨台腿(决策包目标→即时喂跨台)整段废除, 跨层唯一出口=巡游端点腿
wait_expand→_pick_cross_target_platform。原钉"旧腿内部五步/限频/三条件闸"的 A2/A3/A6~A10/E1~E4
改为钉"旧腿删净 + 唯一出口仍在 + 选台器兜底(D组)保留"。只读文件做文本钉,不跑线程。预期: 全 PASS。"""
import ast
import io
import re
import sys

BASE = r'G:\DeskTools_src'
CC = io.open(BASE + r'\combat_core.py', encoding='utf-8').read()
FG = io.open(BASE + r'\ui_pages\fight.py', encoding='utf-8').read()
DM = io.open(BASE + r'\dt_main.py', encoding='utf-8').read()

ok = 0
bad = 0

def chk(name, cond):
    global ok, bad
    if cond:
        ok += 1
        print('PASS  %s' % name)
    else:
        bad += 1
        print('FAIL  %s' % name)

# ── A组: 中途跨台腿已整段废除(刀7), 跨层只走巡游端点腿 ──
chk('A1 旧直喂模式清零(不再拿_b_lock屏幕坐标当dest)',
    'float(_tgt[0]), float(_tgt[1]))' not in CC.replace(
        '_mp2 = self._screen_to_map(float(_tgt[0]), float(_tgt[1]))', ''))
chk('A2 中途跨台腿五步换算块已删净(_mp2/_pf2/_ctr2/_n2/_rc2/_goal2 全不在)',
    all(s not in CC for s in ('_mp2', '_pf2', '_ctr2', '_n2', '_rc2', '_goal2')))
chk('A3 跨台唯一喂点=wait_expand选台腿(_lay录点), 旧_goal2喂点已删',
    "m.feed('跨台', (_lay[0], _lay[1]), '主线选平台跨台')" in CC
    and 'float(_goal2[0])' not in CC)
chk('A4 来源串仍在(掉台让路闸/打断腿靠它判跨台中途)',
    CC.count('主线选平台跨台') >= 4)
chk('A5 选台腿原样保留(喂_lay录点未动)',
    "m.feed('跨台', (_lay[0], _lay[1]), '主线选平台跨台')" in CC)
chk('A6 旧跨台限频字段_cross_feed_warn_t已无写点(随腿删)',
    '_cross_feed_warn_t' not in CC and '不下发目标' not in CC)
chk('A7 旧"目标无效不介入"guard块(if _goal2 is None)已删',
    'if _goal2 is None:' not in CC)
chk('A8 旧同台异常判据串已删(不同线却归同台)',
    '怪归到人物同台' not in CC)
chk('A9 旧外层三条件闸已删(不同线+勾选台+未engaged)',
    'if _rsame_f is False and _on_sel_f' not in CC and '_rsame_f' not in CC)
chk('A10 跨台出发缩回仍只由唯一闸_far_lock_backoff_ok管(禁句随腿删, 闸仍在)',
    '_far_lock_backoff_ok' in CC)
chk('A11 combat_core 可解析(AST)',
    ast.parse(CC) is not None)

# ── B组: 面板字样补口(fight.py) ──
chk('B1 面板标题改口"3~4秒"',
    '"② 无怪3~4秒后自动扩大"' in FG)
chk('B2 弹窗说明文字改口"3~4秒"',
    '② 无怪3~4秒后自动扩大：X 左右各 / Y 上方 / Y 下方' in FG)
chk('B3 "1.5秒后自动扩大"全文件清零',
    '1.5秒后自动扩大' not in FG and '%.1f秒后自动扩大' not in FG)
chk('B4 死常量FAR_EXPAND_DELAY_SEC已物理删除',
    'FAR_EXPAND_DELAY_SEC' not in FG)
chk('B5 fight.py 可解析(AST)',
    ast.parse(FG) is not None)

# ── C组: 引擎口径未被误动 ──
chk('C1 dt_main 引擎常量注释仍在(3~4s口径说明尺)',
    'FAR_EXPAND_DELAY_MS = 3500' in DM)
chk('C2 掉台归位喂录点腿未动',
    "m.feed('巡坐标', _rp, '掉台归位')" in CC)
chk('C3 清台停点喂点腿未动',
    "m.feed('巡坐标', _dest, '清台停点(坐标巡路)')" in CC)

# ── D组: 选台腿兜底换算口径(刀7核实保留: 它在唯一出口wait_expand的选台器内, 非中途腿) ──
chk('D1 旧"屏幕坐标裸归台"清零(不再拿_t0直接喂_pf_of_dot)',
    'self._pf_of_dot((float(_t0[0]), float(_t0[1])))' not in CC)
chk('D2 兜底并正规口径: 先_screen_to_map(带紫k)再_pf_of_dot',
    "_mp0 = self._screen_to_map(float(_t0[0]), float(_t0[1]),\n                                                       kx=getattr(self, '_purple_k', None))" in CC
    and '_pf0 = self._pf_of_dot((float(_mp0[0]), float(_mp0[1])))' in CC)
chk('D3 兜底异常留痕不吞(换算/归台两处)',
    'B跨层目标屏幕坐标换算异常' in CC and 'B跨层目标归台异常' in CC)
chk('D4 正规循环同口径: 怪表→台换算也挂紫k(2026-11-26 修并入)',
    "_mp = self._screen_to_map(_cx, _cy, kx=getattr(self, '_purple_k', None))" in CC)
chk('D5 兜底日志与判据同步(屏幕+地图双数)',
    '屏幕(%d,%d)→地图(%d,%d)归台%d补候选' in CC)

# ── E组: 换算 k 源(刀7删feed腿后余2处: 选台正规循环+兜底, 全带紫k) ──
_idx = [m.start() for m in re.finditer(r'self\._screen_to_map\(', CC)]
_calls = [CC[i:i + 170] for i in _idx]
chk('E1 combat_core 内 _screen_to_map 调用全带kx(刀7后余2处, 裸调残留=0)',
    len(_calls) == 2 and all("kx=getattr(self, '_purple_k', None)" in c for c in _calls)
    and CC.count('_screen_to_map(float(_tgt[0]), float(_tgt[1]))') == 0)
chk('E2 kx 源统一=_purple_k(余2处; dt_main 判台腿同口径定义仍在)',
    CC.count("kx=getattr(self, '_purple_k', None)") == 2
    and "_screen_to_map(screen_x, screen_y, kx=getattr(self, '_purple_k', None))" in DM)
chk('E3 旧四源诊断线随腿删(跨台不下发诊断已不存在)',
    '(源: dot=%s pscreen=%s cxs=%s cys=%s pk=%s)' not in CC)
chk('E4 旧换算k来历注释随腿删(选台器口径注释D组仍在)',
    '唯一生产口 _kalman_sample' not in CC)
_e6 = re.search(r'def _screen_to_map\(self, screen_x, screen_y, kx=None\):', DM)
chk('E6 _screen_to_map 定义原样(kx=None 参数入口未动)', bool(_e6))

print('\n=== 钉卷结果: PASS %d / FAIL %d ===' % (ok, bad))
sys.exit(0 if bad == 0 else 1)