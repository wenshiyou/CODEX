# -*- coding: utf-8 -*-
# B-2 (roam_mod.py): 把 A-v2 的"前瞻<=6px无条件release交棒"换成【进梯子区交棒·同向不松/反向先松】,
# 阈值用 engine.ladder_band(±8 自动夹取), 触发用真梯X。命中唯一块才改, 否则中止; 幂等。
import io

F = 'roam_mod.py'
L = io.open(F, encoding='utf-8').read().split('\n')

if any('进梯子区(' in l and '交爬梯状态机' in l for l in L):
    print('SKIP: 已是 B-2 进梯子区版, 未改动')
    raise SystemExit(0)

starts = [i for i, l in enumerate(L) if 'A-v2·看模块合并前跨台' in l]
assert len(starts) == 1, '块首(A-v2注释)命中=%d(应1)' % len(starts)
start = starts[0]
assert L[start].lstrip().startswith('#'), '首行应是注释'
indent = L[start][:len(L[start]) - len(L[start].lstrip())]

logs = [i for i in range(start, len(L)) if '提前交棒上梯(交成熟状态机让4~5跑跳带可触发)' in L[i]]
assert len(logs) == 1, '旧日志行命中=%d(应1)' % len(logs)
end = logs[0] + 1
assert L[end].strip() == 'return True', '旧块日志后一行应为 return True'

old = '\n'.join(L[start:end + 1])
assert "getattr(self, '_use_ladder_early_arm', True)" in old, '旧块缺开关'
assert '_ad_base <= 6.0' in old, '旧块缺 <=6 阈值'
assert 'self._roam_exec_release()' in old, '旧块缺无条件release(需被换掉)'

NEW = (indent + '\n').join([])  # placeholder not used
lines = [
    indent + "# ★[2026-11-15 B·用户定稿不变量] 巡路里'路径要经过梯子'时: 一进【梯子区】就把人整体交给成熟爬梯状态机 _ladder_mm_goto_tick,",
    indent + "#   由它自动把人朝梯中间拉一小段(ad>5 朝梯走), 顺理串接 跑跳[4,5]→直跳→微移, 全程'无外力干涉'上梯:",
    indent + "#   ① _climb_state≠none 时漫游执行器被既有让位门挡住、不再抢键;",
    indent + "#   ② 交棒这一帧【同向就不松键】保惯性(治直跳勉强/机械), 只有【反向(已冲过梯X)才先松】再交, 免旧反向键+梯朝键两键互抵=原地抖;",
    indent + "#   ③ 梯子区半宽 engine.ladder_band=默认±8, 按同台绿线宽*0.45 与 相邻梯间距*0.5 自动夹取, 不吃穿窄台。",
    indent + "#   开关 _use_ladder_early_arm 关=回到旧'走到梯底 ROAM_ARRIVE_MAP_PX(1.5)才交棒'(那时 ad≈0, 跑跳带[4,5]从没被 goto_tick 路过)。",
    indent + "if getattr(self, '_use_ladder_early_arm', True):",
    indent + "    _arm_j = -1",
    indent + "    for _j in range(seg + 1, min(len(plan.acts), seg + 4)):",
    indent + "        if plan.acts[_j] == _rm.ACT_LADDER and all(",
    indent + "                plan.acts[_k] == _rm.ACT_WALK for _k in range(seg, _j)):",
    indent + "            _arm_j = _j",
    indent + "            break",
    indent + "        if plan.acts[_j] != _rm.ACT_WALK:",
    indent + "            break",
    indent + "    if _arm_j >= 0:",
    indent + "        _bx = float(plan.pts[_arm_j - 1][0]) if 0 <= _arm_j - 1 < len(plan.pts) else float(tx)",
    indent + "        _by = float(plan.pts[_arm_j - 1][1]) if 0 <= _arm_j - 1 < len(plan.pts) else float(ty)",
    indent + "        _eng = getattr(self, '_roam_engine', None)",
    indent + "        if hasattr(_eng, 'ladder_band'):",
    indent + "            _lx, _band = _eng.ladder_band(_bx, _by)",
    indent + "        else:",
    indent + "            _lx, _band = _bx, 8.0",
    indent + "        _ref_x = float(_lx) if _lx is not None else _bx",
    indent + "        _adx = _ref_x - float(pm[0])",
    indent + "        if abs(_adx) <= float(_band):",
    indent + "            _need = 0x27 if _adx > 0 else 0x25",
    indent + "            _cur = int(getattr(self, '_roam_exec_vk', 0) or 0)",
    indent + "            _kept = (_cur == _need)",
    indent + "            if not _kept:",
    indent + "                self._roam_exec_release()",
    indent + "            self._roam_seg = _arm_j",
    indent + "            _debug_log('[巡路] 进梯子区(±%.1f,离梯%.1f)→交爬梯状态机·%s' % (",
    indent + "                _band, abs(_adx), '同向不松键保惯性' if _kept else '反向先松再交'))",
    indent + "            return True",
]
io.open(F, 'w', encoding='utf-8', newline='\n').write('\n'.join(L[:start] + lines + L[end + 1:]))
print('OK: roam_mod 行 %d..%d 换为【进梯子区交棒·同向不松/反向先松】' % (start + 1, end + 1))
