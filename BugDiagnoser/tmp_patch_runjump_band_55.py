# -*- coding: utf-8 -*-
"""带断言补丁: 跑跳带上限 rj -> rj+0.5 (用户2026-11-15: [4,5]放宽到[4,5.5])。
每处替换前 assert 命中且唯一, 不符即整体中止不写文件。只动 goto_tick 跑跳档+注释/docstring, 不碰直跳/精对/跑跳时序。
"""
import io, sys

P = r"C:\DeskTools_src\dt_main.py"
s = io.open(P, encoding='utf-8').read()
orig = s

def rep(old, new):
    global s
    n = s.count(old)
    assert n == 1, "锚点命中 %d 次(应1): %r" % (n, old[:60])
    s = s.replace(old, new)

# ① 跑跳档判定: 带上限 + 跨线前提 同步 rj -> rj+0.5
rep(
"        if ((rj - 1) <= ad <= rj\n"
"                and prev_ad is not None and prev_ad > rj\n"
"                and self._ladder_mm_approach_streak >= LADDER_MM_APPROACH_FRAMES\n"
"                and not getattr(self, '_ladder_no_more_runjump', False)):",
"        if ((rj - 1) <= ad <= rj + 0.5\n"
"                and prev_ad is not None and prev_ad > rj + 0.5\n"
"                and self._ladder_mm_approach_streak >= LADDER_MM_APPROACH_FRAMES\n"
"                and not getattr(self, '_ladder_no_more_runjump', False)):")

# ② 分带注释同步
rep(
"        # ---- 3) 对位分带(用户2026-09-28定稿):ad>rj walk,rj-1~rj跑跳,1-3停稳直跳,<1直接直跳 ----\n"
"        # 跑跳:rj-1<=ad<=rj 且朝梯移动中(间隔1,用户2026-09-29:间隔2改1,上限跟随面板rj)",
"        # ---- 3) 对位分带(用户2026-09-28定稿):ad>rj+0.5 walk,rj-1~rj+0.5跑跳,1-3停稳直跳,<1直接直跳 ----\n"
"        # 跑跳:rj-1<=ad<=rj+0.5 且朝梯移动中(上限跟随面板rj)\n"
"        # ★[2026-11-15 用户定稿] 跑跳带上限 rj→rj+0.5(rj=5时[4,5]放宽到[4,5.5]):\n"
"        #   实测主循环~25-45ms一拍、光点每拍走1~2px,旧1px带常被2px步进整条跨过→\"经常检测不到\"。\n"
"        #   放宽到1.5px带;跨线下降沿前提同步用rj+0.5,带内被交棒的仍走精对/直跳(不提前跳)。")

# ③ docstring 同步
rep(
"          ·跑跳=上一拍ad>rj、本拍ad<=rj的跨线下降沿 且 累计≥APPROACH_FRAMES拍朝梯移动",
"          ·跑跳=上一拍ad>rj+0.5、本拍ad<=rj+0.5的跨线下降沿(带[rj-1,rj+0.5],用户2026-11-15上限+0.5治1px带被2px步进跨过) 且 累计≥APPROACH_FRAMES拍朝梯移动")

assert s != orig
io.open(P, 'w', encoding='utf-8', newline='').write(s)
print("OK 跑跳带 [rj-1, rj] -> [rj-1, rj+0.5]  (rj=5 => [4, 5.5])")