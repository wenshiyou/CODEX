# -*- coding: utf-8 -*-
"""战斗打断复位【保住跨层进度】补丁 —— 按 BugDiagnoser gate 契约修三处(一次改全)。

契约(diag.py gate, FAIL): ②见怪复位(13993/13998/13999)、③池里有怪复位(14015/14017)、
击杀回调 _far_note_kill(34447/34448) 这三处"战斗打断"都把 _clear_phase/_clear_cut_done/
_clear_expand_t 清零 → 阶段 wait_expand/cross_down 每次从头再来 → cross_down 永远走不到
(真实日志差分: cross_down=0, wait_expand 进入1/成功0, 目的地翻转6次)。
修向(工具给的): 只在阶段不在 wait_expand/cross_down 时才清。

规矩: 每一处替换前都 assert 命中特征(行号漂/内容不符就整体中止、不写文件)。
"""
import io

P = r"C:\DeskTools_src\dt_main.py"
with io.open(P, encoding="utf-8") as f:
    L = f.read().split("\n")


def s(n):                      # 1基行号 → 原文
    return L[n - 1]


def chk(n, must, why):
    got = s(n).strip()
    assert must in got, "行%d 预期含 %r 实际=%r (%s)" % (n, must, got[:70], why)


# ── 先断言三处的形状(命中不了就中止) ──────────────────────────────────
chk(13993, "_clear_phase = ''", "②见怪复位")
chk(13998, "_clear_expand_t = 0", "②见怪复位")
chk(13999, "_clear_cut_done = False", "②见怪复位")
chk(14015, "_clear_phase = ''", "③池里有怪复位")
chk(14017, "_clear_cut_done = False", "③池里有怪复位")
chk(34447, "_clear_phase = ''", "击杀回调")
chk(34448, "_clear_cut_done = False", "击杀回调")

HELPER = """    def _combat_reset_roam(self, why):
        \"\"\"【战斗打断时的巡游复位唯一出口】只清"打怪相关"的, 跨层进度必须保住。
        ★[2026-11-15 BugDiagnoser gate 契约] 原来三处复位(②见怪进攻击范围 / ③池里有怪 /
          击杀回调 _far_note_kill)都直接 `_clear_phase=''` + 清 `_clear_cut_done`,
          于是阶段已经走到 wait_expand(已放大等刷新)或 cross_down(正在算/走下层)时,
          一有怪/一打死就把进度抹回起点 —— "到对面→攒2秒→切下层"每次从头再来,
          真实日志差分: cross_down=0、wait_expand 进入1/成功0、目的地翻转6次 = "不跨台"。
          工具给的修复方向: 只在阶段【不在】 wait_expand/cross_down 时才清。
        不在这里重复判"该不该让位"(那是调用方各自的守卫), 本函数只管"清哪些、留哪些"。\"\"\"
        _ph = getattr(self, '_clear_phase', '')
        self._far_persist_expand = False          # 放大保持: 打怪打断就收回常规, 这条照旧
        self._clear_idle_t = 0                    # 无怪计时清零(下轮重新攒 0.5s)
        if _ph in ('wait_expand', 'cross_down'):
            # 跨层进度保住: 不动 phase / expand_t / cut_done, 打完这一轮继续往下走
            _debug_log("[巡游复位] %s: 阶段=%s 保住跨层进度(不清 phase/cut_done)" % (why, _ph))
            return False
        self._clear_phase = ''
        self._clear_expand_t = 0
        self._clear_cut_done = False
        return True

"""

# ── 从后往前替换, 避免行号漂移 ────────────────────────────────────────
def ind(n):
    return len(s(n)) - len(s(n).lstrip())


i1, i2, i3 = ind(13993), ind(14015), ind(34447)

# 击杀回调 34447-34448
L[34447 - 1] = i3 * ' ' + "self._combat_reset_roam('击杀新一轮')"
del L[34448 - 1]

# ③ 池里有怪 14015-14017(14016 是 _clear_dest 保留注释行, 不动)
L[14015 - 1] = i2 * ' ' + "self._combat_reset_roam('池里有怪')"
del L[14017 - 1]

# ② 见怪进攻击范围 13993-13999: 用出口替换 phase/expand_t/cut_done 三行(13993/13998/13999)
L[13993 - 1] = i1 * ' ' + "self._combat_reset_roam('见怪进攻击范围')"
del L[13999 - 1]
del L[13998 - 1]

# 插入 helper: 放在 _roam_feed_goal 定义之前
anchor = None
for n, line in enumerate(L, 1):
    if line.strip().startswith("def _roam_feed_goal("):
        anchor = n
        break
assert anchor, "找不到 _roam_feed_goal 定义"
L.insert(anchor - 1, HELPER.rstrip("\n"))

with io.open(P, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(L))
print("OK: 三处战斗打断复位已收进 _combat_reset_roam, helper 插在 _roam_feed_goal 之前")
