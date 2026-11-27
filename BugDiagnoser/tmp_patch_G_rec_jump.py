# -*- coding: utf-8 -*-
"""[2026-11-15 用户A方案] 录平台时按跳键→自动记跳跃标记。
带断言补丁: 每处替换前 assert 命中且唯一, 不符即整体中止不写文件。
改动:
  E1 __init__ 加 self._rec_jump_prev(跳键边沿跟踪)
  E2 加纯函数 _jump_kind_from_dirs(读按住方向键→kind, 便于L2单测)
  E3 _jump_marks_tick 顶部加"录制态·跳键下降沿自动记标记"(只在 recording_platform 生效,
     读按住键口径沿用瞬移 _on_tp_key_down 既有做法; 与打怪经过触发互不干扰)
触发侧左/右方向判定(21371~21381)实装已对, 本补丁不动, 另用L2用例钉住。
"""
import io, sys

PATH = r"C:\DeskTools_src\dt_main.py"
s = io.open(PATH, encoding="utf-8").read()

# ---------- E1: __init__ 边沿跟踪字段 ----------
old1 = (
    "        self._jump_add_req = None           # UI→后端:请求录一个点 {'kind':...}(用当帧光点坐标)\n"
    "        self._jump_clear_req = False        # UI→后端:请求清空全部跳跃标记\n"
)
new1 = (
    "        self._jump_add_req = None           # UI→后端:请求录一个点 {'kind':...}(用当帧光点坐标)\n"
    "        self._jump_clear_req = False        # UI→后端:请求清空全部跳跃标记\n"
    "        self._rec_jump_prev = False         # ★[2026-11-15 用户A]录平台时跳键上帧按住态(只在下降沿记一次)\n"
)
assert s.count(old1) == 1, "E1 anchor 命中 %d 次(应为1)" % s.count(old1)
s = s.replace(old1, new1, 1)

# ---------- E2: 纯函数 kind 判定(插在 _jump_marks_tick 之前) ----------
old2 = "    def _jump_marks_tick(self):\n"
assert s.count(old2) == 1, "E2 anchor 命中 %d 次(应为1)" % s.count(old2)
new2 = (
    "    @staticmethod\n"
    "    def _jump_kind_from_dirs(left, right, down):\n"
    "        \"\"\"★[2026-11-15 用户A方案]按跳那一刻正按住的方向键→跳跃标记 kind:\n"
    "        下优先(↓+跳=下跳), 否则左/右, 都没按=直跳。纯函数, 便于 L2 单测。\"\"\"\n"
    "        if down:\n"
    "            return 'down'\n"
    "        if left:\n"
    "            return 'left'\n"
    "        if right:\n"
    "            return 'right'\n"
    "        return 'straight'\n"
    "\n"
    "    def _jump_marks_tick(self):\n"
)
s = s.replace(old2, new2, 1)

# ---------- E3: tick 顶部录制态自动记标记 ----------
old3 = (
    "            if getattr(self, '_jump_clear_req', False):\n"
    "                self._jump_clear_req = False\n"
    "                self._jump_marks_clear()\n"
    "            now = time.time()\n"
)
assert s.count(old3) == 1, "E3 anchor 命中 %d 次(应为1)" % s.count(old3)
new3 = (
    "            if getattr(self, '_jump_clear_req', False):\n"
    "                self._jump_clear_req = False\n"
    "                self._jump_marks_clear()\n"
    "            # ★[2026-11-15 用户A方案·录平台时按跳键自动记标记]\n"
    "            #   人操作口径: 到点→先按住方向键→再按跳→跳完才松方向键;\n"
    "            #   故取\"按跳那一刻正按住的方向键\"定 kind(右=右跳/左=左跳/↓=下跳/都没按=直跳)。\n"
    "            #   只在 recording_platform 态生效, 与打怪经过触发(走方向穿越判定)互不干扰;\n"
    "            #   读按住键口径沿用瞬移按下边沿 _on_tp_key_down 的既有做法(key_pressed)。\n"
    "            try:\n"
    "                if getattr(self, 'recording_platform', False):\n"
    "                    _jvk = self._jump_vk()\n"
    "                    _jdown = bool(_jvk) and key_pressed(_jvk)\n"
    "                    if _jdown and not getattr(self, '_rec_jump_prev', False):\n"
    "                        self._jump_mark_add(self._jump_kind_from_dirs(\n"
    "                            key_pressed(VK_LEFT), key_pressed(VK_RIGHT), key_pressed(VK_DOWN)))\n"
    "                    self._rec_jump_prev = _jdown\n"
    "            except Exception:\n"
    "                pass\n"
    "            now = time.time()\n"
)
s = s.replace(old3, new3, 1)

io.open(PATH, "w", encoding="utf-8").write(s)
print("OK: E1/E2/E3 全部命中并写入")
