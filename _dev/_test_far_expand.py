# -*- coding: utf8 -*-
"""[2026-11-22 按新规重出] 寻怪范围两套值 + 放大唯一闸 端到端考卷。
前身是 10-25 的"打死怪→随机延时(0.3~1.5s)→扩大"考卷——该机制 11-18 退场、11-22 用户拍板
"改成 3~4 秒后放大，注释/提示/面板说明统一"，故本卷整体重写，旧题作废。

现行规则(用户定稿句):
  「巡游每段3~4秒…到停点没锁到怪→放大保持」
  「缩回=锁到的怪进常规寻怪范围(同层走近进框/跨层跨过去进框, 统一)」
  「0/空=第二套不启用」
考法: 摘磁盘真函数(combat_core.CombatCoreMixin)跑, 只喂面板真值口径, 不复制任何逻辑。
"""
import io, sys, os
sys.path.insert(0, r'G:\DeskTools_src')
import combat_core
from combat_core import CombatCoreMixin

ROOT = r'G:\DeskTools_src'
_ok = 0
_fail = 0
def check(name, cond, extra=""):
    global _ok, _fail
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, extra))
    if cond: _ok += 1
    else: _fail += 1

class Host(CombatCoreMixin):
    """只喂数据: 面板两套值 + 决策包 + 同线判定, 其余全用 mixin 真实现。"""
    def __init__(self, fc):
        self._fc = fc
        self._far_persist_expand = False
        self._combat_decision_packet = {}
        self._same_line = True
        self._log = []
    def _get_fight_config(self):
        return self._fc
    def _roam_monster_same_line(self, x, y):
        return self._same_line
    def _far_expand_log(self, want, why):
        self._log.append((want, why))

FC = {"far_range_x": 600, "far_range_y_up": 150, "far_range_y_down": 150,
      "far_range_x2": 2000, "far_range_y_up2": 0, "far_range_y_down2": 200}

print("=== [E组] 两套值取数(_effective_far_range 真函数) ===")
h = Host(dict(FC))
check("E1 未放大→常规第一套", h._effective_far_range() == (600, 150, 150),
      "r=%s" % (h._effective_far_range(),))
h._far_persist_expand = True
check("E2 放大保持+无锁→第二套逐项(X放大/Y上填0沿用常规/Y下用了)", h._effective_far_range() == (2000, 150, 200),
      "r=%s" % (h._effective_far_range(),))
h2 = Host({"far_range_x": 600, "far_range_y_up": 150, "far_range_y_down": 150,
           "far_range_x2": 300, "far_range_y_up2": 0, "far_range_y_down2": 0})
h2._far_persist_expand = True
check("E3 第二套比常规小→只变大不缩窄", h2._effective_far_range() == (600, 150, 150),
      "r=%s" % (h2._effective_far_range(),))
h3 = Host({"far_range_x": 600, "far_range_y_up": 150, "far_range_y_down": 150,
           "far_range_x2": 0, "far_range_y_up2": "", "far_range_y_down2": None})
h3._far_persist_expand = True
check("E4 第二套填0/空=不启用, 放大了也走常规", h3._effective_far_range() == (600, 150, 150),
      "r=%s" % (h3._effective_far_range(),))

print("=== [G组] 唯一闸串在取数链上(怪进常规框才收回, 统一) ===")
h = Host(dict(FC)); h._far_persist_expand = True
h._combat_decision_packet = {'target': (900, 300), 'dist': 1200}
check("G1 同层锁但1200>常规600(缩回怪就出表)→取数仍第二套", h._effective_far_range() == (2000, 150, 200)
      and h._far_persist_expand is True)
h._same_line = False
h._combat_decision_packet = {'target': (900, 300), 'dist': 100}
check("G2 别层锁(跨层途中, 距离近≠进框)→不缩, 仍第二套", h._effective_far_range() == (2000, 150, 200))
h._same_line = True
h._combat_decision_packet = {'target': (700, 300), 'dist': 300}
check("G3 怪进常规框(300<=600同线)→当场收回走常规+留痕", h._effective_far_range() == (600, 150, 150)
      and h._far_persist_expand is False and any('进常规范围' in w for _, w in h._log))
h._far_persist_expand = True
h._combat_decision_packet = {}
check("G4 收回后没锁又保持放大(下一段折返照常), 不因刚收回就锁死常规", h._effective_far_range() == (2000, 150, 200))

print("=== [S组] 旧口径字样全项目清零(用户: 0.3~1.5秒→3-4秒后放大, 注释/提示/面板统一) ===")
srcs = {}
for fn in ('dt_main.py', 'combat_core.py', 'combat_logic.py', 'roam_mod.py', 'ui_common.py', 'dt_ui_pyqt.py'):
    p = os.path.join(ROOT, fn)
    if os.path.exists(p):
        srcs[fn] = io.open(p, encoding='utf8').read()
BAD = ('0.3~1.5', '无怪1.5秒', '1.5秒后自动扩大', '连续1.5s无怪', 'WAIT(等随机延时', '有怪进表立刻收回')
for fn, s in srcs.items():
    hits = [b for b in BAD if b in s]
    check("S1 %s 无旧延时扩大字样" % fn, not hits, "命中=%s" % (hits,))
check("S2 面板第二套说明文字已是3~4秒口径",
      '巡游3~4秒到停点没找到怪自动扩大' in srcs['dt_main.py'])
check("S3 3~4秒每段时限真在代码里(出发+折返两处)",
      srcs['combat_core.py'].count('random.uniform(3000.0, 4000.0)') == 2)
check("S4 锁怪豁免裁剪仍走关联窗唯一出口(不写死数)",
      '_lkb = getattr(self, "_b_lock", None)' in srcs['dt_main.py']
      and 'combat_logic.lock_tol()' in srcs['dt_main.py'][srcs['dt_main.py'].index('_lkb = getattr'):][:900])

print()
print("结果：%d 通过 / %d 失败" % (_ok, _fail))
sys.exit(0 if _fail == 0 else 1)
