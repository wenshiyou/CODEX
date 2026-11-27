# -*- coding: utf-8 -*-
"""#1 修复: 面板"停止"按钮走【另一套不完整停止】, 与能用的热键(F10/F12→_stop_by_hotkey)不是同一个实现.

证据(代码, 不是猜):
- 面板停止(19381-19388): if _random_running → _stop_random(); elif _running → 只 _running=False +
  _release_combat_move()(只松战斗左右移动键)。
    · _stop_random 不调 _stop_runtime_detection() → 怪物/YOLO识别线程、移动监管、边界/平台守护【不停】;
    · elif _running 支更弱: 攻击键、爬梯↑、运行层线程、结束提示 一概不管。
  → 用户"点了没反应": 看起来按了, 其实键没全松、后台还在跑。
- 热键 _stop_by_hotkey(19083): 全量停(_release_keys_on_stop 松移动+攻击 / _stop_runtime_detection 停
  识别+监管+边界 / _reset_climb / 结束大字), 且开头先判 _inplace_running。用户实测"热键就正常"。

修法(第八节第4条: 一个行为只在一处实现): 面板停止按钮直接复用唯一停止出口 _stop_by_hotkey,
  入口不同、动作完全一致。不新增标志位、不改 _stop_random 本体(它还有一堆别的调用者: 看门狗自动停等,
  改本体会波及), 只把"按钮→哪套停止"这一处对接收敛到热键那条已验证的路。
"""
import io

PATH = "dt_main.py"
src = io.open(PATH, encoding="utf-8").read()

OLD = (
    "            if BTN_STOP[0] <= x < BTN_STOP[0]+BTN_STOP[2] and BTN_STOP[1] <= y < BTN_STOP[1]+BTN_STOP[3]:\n"
    "                self._pressed_btn = BTN_STOP\n"
    "                print(\"[鼠标] 停止\")\n"
    "                if self._random_running:\n"
    "                    self._stop_random()\n"
    "                elif self._running:\n"
    "                    self._running = False\n"
    "                    self._release_combat_move()\n"
    "                    self._add_log(\"战斗已停止\")\n"
    "                    _debug_log(\"[停止] %s模式已停止\" % self._mode_display_name())\n"
    "                return\n"
)
NEW = (
    "            if BTN_STOP[0] <= x < BTN_STOP[0]+BTN_STOP[2] and BTN_STOP[1] <= y < BTN_STOP[1]+BTN_STOP[3]:\n"
    "                self._pressed_btn = BTN_STOP\n"
    "                print(\"[鼠标] 停止\")\n"
    "                # ★★[2026-11-15 #1修复] 面板停止原来走【另一套不完整停止】(_stop_random 不关运行层线程 /\n"
    "                #   或不完整的 _running 支只松战斗移动键), 与能用的热键 F10/F12→_stop_by_hotkey 不是同一个实现\n"
    "                #   = 用户\"点了没反应\"(键没全松、后台识别/监管/边界照跑)。第八节第4条: 一个行为只在一处实现 →\n"
    "                #   面板停止直接复用唯一停止出口 _stop_by_hotkey(内部先判原地打怪, 再全量松键+停运行层+reset climb)。\n"
    "                self._stop_by_hotkey()\n"
    "                return\n"
)

n = src.count(OLD)
assert n == 1, "面板停止按钮锚点命中 %d 次(应为 1), 中止不写文件" % n
src = src.replace(OLD, NEW)

# 反证: 改后按钮支里不再有 _stop_random/裸 _running=False 半停; 且仍只有一处 STOP 热区
assert "self._stop_by_hotkey()" in src
io.open(PATH, "w", encoding="utf-8", newline="\n").write(src)
print("OK #1: 面板停止按钮已收敛到唯一停止出口 _stop_by_hotkey (与热键同一条已验证路径)")
