# -*- coding: utf-8 -*-
"""把「原地打怪」的改动从混合工作树里择出来单独提交。

原理: mine = HEAD 重放我的14处编辑(带断言) ; 工作树 full = HEAD + 我的 + 主线会话的。
提交 mine 后把 full 原样写回, 主线会话未提交的改动一行不少地留在工作树。
任何断言不过 -> 不写文件, 直接中止。
"""
import subprocess, sys, os, shutil, difflib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DT = os.path.join(ROOT, "dt_main.py")
BAK = os.path.join(ROOT, "_dev", "_full_both_20261125.py")

def run(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")

head = run("git", "show", "HEAD:dt_main.py").stdout
assert head, "拿不到 HEAD 版本"
full = open(DT, encoding="utf-8").read()

# (旧串, 新串) —— 只点名原地段
EDITS = [
    ("主循环 54144 一见到", "主循环 _inplace_running 分流处一见到"),
    ("早就在 10279 清零了", "早就在 _start_inplace 清场段清零了"),
    ("同 10163 主线定稿口径", "同主线 _start_random 定稿口径"),
    ("_inplace_cands(9918-9957)", "_inplace_cands()"),
    ("原地全段 9959~11100 + inplace_mode.py",
     "原地全段 _start_inplace~_inplace_cast 一带 + inplace_mode.py"),
    ("本函数(9184 运行分流)", "本函数(主循环 _inplace_running 分流)"),
    ("已被 54106 的 _inplace_running 闸掉", "已被主循环 _inplace_running 分流闸掉"),
    ("旧顺序:9977 先置运行标志,中间还要起线程/激活窗口,10006 才设计时器",
     "旧顺序:先置运行标志,中间还要起线程/激活窗口,最后才设计时器"),
    ("主循环(54144)在这几百毫秒里", "主循环分流在这几百毫秒里"),
    ("绝不能挪到末尾:54144 靠", "绝不能挪到末尾:主循环靠"),
    ("回退动作全交给现成 _platform_retreat_tick 执行(自带松键清场/到位即松/卡死超时保护)。",
     "回退动作交给原地自己的 _inplace_retreat_tick(转调 inplace_mode.InplaceRetreat,非主线 _platform_retreat_tick),\n        它自带松键清场/到位即松/卡死超时保护。"),
    ("_inplace_turn_check(10841/10862,只看", "_inplace_turn_check(只看"),
    ("口径(与直打 41095~41185 完全一致,不另造一套):",
     "口径(与直打线 _combat_tick 完全一致,不另造一套):"),
    ("                    _groups = self._inplace_groups()\n                    self._inplace_gi = (self._inplace_gi + 1) % len(_groups)",
     "                    _groups = self._inplace_groups()\n                    if not _groups:\n                        return\n                    self._inplace_gi = (self._inplace_gi + 1) % len(_groups)"),
]

mine = head
for i, (o, n) in enumerate(EDITS, 1):
    c = mine.count(o)
    if c != 1:
        print("ABORT 编辑%d 命中 %d 次(应为1): %r" % (i, c, o[:48]))
        sys.exit(1)
    if o in n.replace(o, "@@"):
        pass
    mine = mine.replace(o, n, 1)
print("OK 14 处编辑全部唯一命中")

# 校验: mine 与 full 的差异 = 只剩主线会话那些块
sm = difflib.SequenceMatcher(None, mine.splitlines(), full.splitlines(), autojunk=False)
blocks = [op for op in sm.get_opcodes() if op[0] != "equal"]
print("mine->full 剩余差异块 = %d (应全是主线会话未提交的)" % len(blocks))
for tag, i1, i2, j1, j2 in blocks:
    a = " / ".join(x.strip()[:40] for x in mine.splitlines()[i1:i2]) or "(无)"
    b = " / ".join(x.strip()[:40] for x in full.splitlines()[j1:j2]) or "(无)"
    print("  L%d%s: %s\n      -> %s" % (j1 + 1, tag, a[:120], b[:120]))
    if "inplace" in a.lower() or "原地" in a or "_groups" in a:
        print("  !! 该块疑似仍属原地, 中止")
        sys.exit(1)

shutil.copyfile(DT, BAK)
open(DT, "w", encoding="utf-8", newline="").write(mine)
print("已写入 mine 版(原工作树备份 -> %s)" % os.path.basename(BAK))
print("净增行 = %d (预期 +3)" % (len(mine.splitlines()) - len(head.splitlines())))
