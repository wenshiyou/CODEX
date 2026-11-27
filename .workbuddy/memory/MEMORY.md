# DeskTools 项目长期记忆（主线 `dev_pure_opencv`）

## 0 仓库与提交
- 开发目录 `C:\DeskTools_src`（git、debug.log/crash.log 都在这）；`E:\DeskTools_src` 只是存档副本，**禁止在那边改代码/提交**。
- 交付包 `D:\DeskTools\`（build.bat 的 OUT）；**打包打的是磁盘（含未提交改动）** → 打包前必看 `git status`。
- **提交隔离**：常有并行会话改同一个 `dt_main.py`，绝不整文件 `git add`；用 `git diff -- dt_main.py | git apply --cached` 只暂存自己的 hunk，不碰别人的改动，不 add `data/*.json`。
- 多行提交信息写临时文件 `-F`，**别用 heredoc**（Git-Bash 会把 `@` 带进 message 还吞空行）。
- 动手前 `git status`/`git diff`；有别人未提交改动 → 先打 `snapshot/...` 标签。不靠静态扫描批量删死代码（曾误删 571 行）。

## 1 用户定稿的硬纪律（永久）
- **方案先问**：加任何功能/开关/机制/限制/补偿前，先说明加什么、为什么，用户点头才动代码。
- **只对问题本身分析**：禁止拿「游戏没开/画面被挡/看不见/基点丢失/窗口不在前台」当解释。
- **模块独一性**：每个功能只有一个唯一模块，已有就调用它、绝不新加第二个、绝不重复计算。已知：`target_state.py`(有无怪/判死) `role_direction.py`(人物方向) `logger_hub.py`(日志) `combat_logic.py`(纯判定) `core/world_snapshot.py`(快照)。
- **从根上改**：不打补丁、不加闸/让路标志/兜底重试/诊断层，先找根因整块收口。样板 `f7219e7d`（巡路整块搬 `roam_mod.py`，dt_main 只留转发壳）。
- **防测谎**：看不清自己时绝不盲打（必须停手松键）；方向键贴身死区≥3px、不许高频翻转；任何改变按键行为的改动先按「反脚本会怎么看」审一遍。
- **原地打怪＝就五句话**：有怪就打/没怪就停；打一会去捡东西再回来打（先压方向键、后压捡物键）；掉台及时回上；**原地打超 90S 放不出技能**所以要隔一阵随机动一下（唯一目的＝打断计时）。别再往上加机制/开关/日志花样/诊断层。
- 交付物名字与内容不得出现 `MapleBot/MapleStory/冒险岛/QQdesktool`；启动器唯一 `DeskTools_run.bat`（纯 ASCII+CRLF，探测用 `findstr`，不得用 `find`）。

## 2 新 UI（PyQt6）
- 结构：`dt_ui_pyqt.py`(入口/RecSlot/_HintFloat) + `ui_common.py` + `ui_pages/{home,chat,feature,fight,potion,lie}.py`；页面模块级只 import `ui_common`，不碰 `dt_main`。
- **UI 线程绝不调含 `self.sct` 或 cv2 窗口的后端函数**：轻则 access violation 崩，重则不崩但污染抓屏 → F4/校准**静默全灭**。一律**请求式**：UI 只置标志（`_tri_cap_req`/`_selmap_req`/`_f4_req`/`_anchor_score_req`），后端主循环执行；**新标志必须加进 `RecSlot._PENDING_REQ_KEYS`**。小地图只用 `ui_common._ui_map_frame()`（纯 numpy、超 1.5s 返 None）。
- 抓屏一律 `self._grab(box)`，禁止 `self.sct.grab()`；日志出现 `BitBlt` ＝抓屏实例坏了，不是权限。
- PyQt6 槽/QTimer 里禁止裸调用或抛异常（`0xc0000409 / Qt6Core.dll BEX64`，crash.log 里干净无 traceback）→ 必须全程 try；`RecSlot` 占位槽兜底。
- **绝不闪老面板**：任何建主窗都走 `_create_main_win_offscreen()`（建窗后立刻挪 -2000 + SW_HIDE）。
- `OLD_PANEL_DRAW` **只能在 `draw()` 内部切**：小地图叠加层（平台绿线/台子编号/梯子线/归位路径/目标点/光点）全在 `draw()` 里合成进 `_map_display_ui`；主循环若整块跳过 draw → 用户就看到"叠加层全没了"。
- 新 UI 用 `rec._no_cv_hint_win=True` 让后端彻底不建 cv2 提示窗（建窗即抢前台＝游戏失焦、人物动不了）。
- 重启前先关旧实例确认只剩一个（`dt_ui_pyqt.py` 无单实例锁，起两个各装钩子各抓屏）。

## 3 热键（Win32 WH_KEYBOARD_LL）
- install 与 pump **必须同线程**；`SetWindowsHookExW` argtypes 必须模块级（否则 64 位 hMod 溢出线程死）；低级钩子 hMod 传 NULL；pump 缓冲用真 `MSG`(48B)，别用 `c_void_p`。
- F4 钩子线程**只置 `_f4_req`**，真校准由主循环执行（涉及 cv2/写盘）。
- 游戏前台按不动＝**UIPI**（游戏 High IL vs 我们 Medium）→ 只能以管理员运行。别再改钩子线程/RegisterHotKey/RawInput。

## 4 Windows / OpenCV / 加药
- cv2 窗口标题**必须纯 ASCII**（中文→`FindWindowW` 返回 None→保顶失效）；`win32gui/win32con` 必须顶层 import。
- 弹层事件优先级＝最后绘制最上层 ⇒ 事件最先判；底部 `y552~612`(x27~436) 是运行/停止带，浮层落进去必须先于它判。
- 加药：跨分辨率**学一次落盘** `data/hpmp_geo.json`（key `"WxH"`），尺寸变即作废旧缓存；检测框分母必须用**满槽宽**；`_hpmp_geo_put` 遇手动槽（hp_slot/mp_slot）直接 return；json 写盘必须"先 `dumps()` 成功再 `write()`"（否则中途炸会截断清空）；F4 离线识别**绝不写盘**。
- 后台起进程必须 `Start-Process` 独立进程（tee/& 会被会话回收）。

## 5 算法要点
- **测距**只用人物基点屏上坐标直线量，**绝不用小地图光点×k**（k 只用于缩放/投影）。
- 框回归根基＝本帧采信的 `_player_screen_pos`；基点丢→预测（光点走事实/全丢走占卜/再无冻结上帧），白框(预测) vs 黄框(基点)先逮到对方即回归。
- **方位唯一模块** `_combat_dir_word` + 唯一出口 `_mon_dir`，40 条带方位日志全经它。八方向＝Y 三档(`dy<=-90` 上 / `dy>=80` 下 / 中间带) × X 三档(`|dx|<=100` 不带左右 / 超出带左右) 组合。
- 自动登录 `_al_*`：每画面＝多特征框(任一命中=找到)+多点击框(录制序=执行序)；匹配取**命中总数最多**的画面；相对坐标点击。

## 6 实测纪律（有号场景）
- 游戏开着**绝不起源码面板**（`python dt_main.py` 有号场景永久禁用）；**别关黑色控制台窗**（进程立刻没）。
- 一次只动一个量：先打包版挂 10 分钟，再点运行 5~10 分钟。
- 被踢记时间＋当时动作发用户 → **号当场作废、绝不重登**。
