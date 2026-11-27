# DeskTools 项目长期记忆（主线 `dev_pure_opencv`）

工作目录 **`C:\DeskTools_src`**（活跃开发仓库，git 在此，debug.log/crash.log 也落这里）；交付包 `D:\DeskTools\`（build.bat 的 `OUT`，不改）。
★`E:\DeskTools_src` 是**存文件的存档副本**，不是开发目录——不要在那边改代码/提交（它的 git HEAD 停在 20ce3ea，与 C 盘不同步）。
★提交铁律：一律 `cd /c/DeskTools_src` 再 git（曾在 E 盘误提交过一次，虽然那次因无改动而失败）。
`main`/`backup_fullver_dotstate` 停在 09-29，打其它分支＝严重倒退。
全局铁律（改前快照/最小改动/方案先定）见用户级 MEMORY.md。详细坑单见 `_docs/`。

## 一、热键（Win32 低级钩子 WH_KEYBOARD_LL）
- **install 与 pump 必须同线程**（独立 daemon 线程 install+pump；主循环只 `get_events()`）。
- 坑：①`SetWindowsHookExW` argtypes 必须模块级（否则 64 位 hMod 溢出，线程死）；②低级钩子 hMod 传 NULL
  （传句柄→错误126）；③pump 缓冲用真 `MSG`(48B)，`c_void_p`(8B) 越界写坏堆；④回调只读 vk 入队 + `CallNextHookEx` 放行。
- 消费端：主循环 `_check_hotkeys()` → 同 vk 300ms 去重（只防抖动）。F4 钩子线程**只置标志** `_f4_req`，
  真正 `_f4_calibrate()` 由主循环执行（涉及 cv2/写盘，跨线程＝面板不刷新/窗口跑位）。
- **游戏前台按不动＝UIPI，不是代码**：游戏 High IL(0x3000)，我们 Medium(0x2000) → 收不到。修法只有以管理员运行
  （`启动新UI.bat` 已提权，纯 ASCII+CRLF，保留 `goto :plain` 不提权分支）。
  **别再为此改钩子线程 / 加 RegisterHotKey / RawInput / 重装钩子**（重装 30 次原生崩溃）。
- 排障：`debug.log` 的 `[热键心跳]`（前台 hwnd、触发数、回调数、最近 12 个 vk）；按 F4 必现 `73`。

## 二、双路兜底铁律
同一功能两条路径**绝不共用队列+去重表**（慢路假事件误杀快路真事件）。三件套：队列隔离 / 去重表隔离 /
慢路只在快路静默时补。**现只留钩子一条路**；主路永不去重。查"时好时坏"先翻旧日志同条件对照 hwnd+计数。

## 三、改动纪律
- 动手前 `git status` + `git diff`；有别人（豆包/千问）未提交改动 → **先提交快照**。
- **打包打的是磁盘不是仓库**（含未提交改动）→ 打包前必看 git status。
- 不靠静态扫描批量删死代码（曾误删 571 行回滚）；大批量删除逐项问用户。

## 四、Windows / OpenCV
- **cv2 窗口标题必须纯 ASCII**（中文→乱码→`FindWindowW` 返回 None→保顶与客户区对齐失效）。
- `win32gui`/`win32con` 必须**顶层 import**（局部 import + `except:pass` 吞 NameError → 保顶静默失效）。
- 弹层事件优先级＝"最后绘制=最上层 ⇒ 事件最先判"；底部 `y552~612` 是运行/停止专用带（x27~436），
  浮层落到这条带必须**先于它判定**；TAB 门控"绘制与事件同口径"（只做一半＝画得出点不动）。
  排查：`debug.log` 比对 `[DBG鼠标]` 与 `[DBG路由]`，缺后者＝`_on_mouse` 中间分支提前 return。
- 后台起进程必须 `Start-Process` 独立进程（tee/& 会被工具会话回收，无声退出码 0）。

## 五、跨分辨率 + 自动加药
- 按比例写死的常量只在实测分辨率有效 → **学一次、落盘、记住**（`data/hpmp_geo.json`，key=`"WxH"`）；
  顺序＝本尺寸学到→稳定缓存→写死比例（最后手段）。尺寸一变立刻作废旧缓存；只学真检测到的值；写盘节流。
- 机制：血/蓝槽整条按坐标分 100 份（基准=满槽）；检测框固定 6×10 竖框，左边线落 `槽左+槽宽×设定%`；
  框里完全没有红/蓝像素＝该补。**分母必须是满槽宽**（用当前填充宽＝永远判有血＝功能失效）。
- 手动框选：药水页右键点 HP%/MP% 输入框（标题 `Select HPSlot`/`Select MPSlot`）。
  **加功能优先找"不动画布"的入口**——用户极在意 UI 草图不改动。

## 六、交付物命名 + 启动器
- `MapleBot`/`MapleStory`/`冒险岛`/`QQdesktool` 这些词**交付物名字与内容都不得出现**；统一
  `DeskTools` / `DTOverlay_` / `DT_plans_v2` / `DT_plan_v1`。
- 启动器唯一来源 `DeskTools_run.bat`（仓库根＝`D:\DeskTools\`＝桌面，三处 sha256 一致），禁止另造。
  纯 ASCII+CRLF；探测用 `findstr /I /L /C:`（**不得用 `find /I`**，Git-Bash 的 find 是 GNU find→闸静默失效）。

## 七、实测纪律（有号场景）
1. 游戏开着时**绝不起源码面板**（`python dt_main.py` 在有号场景永久禁用）。
2. **别关黑色控制台窗**（CTRL_CLOSE 进程立刻没）；关程序用面板右上角 X。
3. 一次只动一个量：先打包版挂 10 分钟，再点运行 5~10 分钟。
4. 被踢记时间＋当时动作发用户 → **号当场作废、绝不重登**。

## 八、核心算法
- **测距**：只在游戏窗口用「人物基点屏上坐标」直线量 `√(Δx²+Δy²)`（跑取 |ΔX|、梯/跳取 |ΔY|）；
  **绝不用小地图光点×k 算距离**（k 只用于缩放/投影）。
- **框回归/黄框永不消失/赛马**：根基＝本帧采信的 `_player_screen_pos`；基点消失→预测（光点走事实通道、
  全丢走占卜、再无冻结上帧）；白框(预测) vs 黄框(基点)并行，先逮到对方即回归。
- 学习/预测只在死区有效，不能跨区。镜头检测：实时不平滑、滤 Y 轻微波动、判据看背景 X 变化。

## 九、自动登录录制回放（`_al_*`）
每张画面＝多特征框(任一命中=找到)+多点击框(录制顺序=执行顺序)+账号/密码/等待框+完成标记；
回放每 0.4s 截图→识别在哪张→账号→密码→点击→等 wait_ms→等画面切走→30s 不匹配=完成。
匹配取**命中总数最多**的画面（解决两步共享同一特征卡死）；相对坐标点击（锚=首个命中特征实时中心）。

## 十、★★新 UI（PyQt6）铁律——永久生效
- 结构：`dt_ui_pyqt.py`（入口/RecSlot/_HintFloat）+ `ui_common.py` + `ui_pages/{home,chat,feature,fight,potion,lie}.py`。
  设计令牌：灰 #f0f0f0 / 白卡 / 蓝 #0078d4 / 绿 #107c10 / 红 #e81123，frameless + 38px 白底标题栏。
  **页面模块级只 import ui_common，不碰 dt_main**。各页 import 不共享（QObject/QTimer 在 QtCore、
  QIcon/QPixmap 在 QtGui、QPushButton/QDialog/QListWidget 在 QtWidgets）；改完跑 6 页构建冒烟。
- **绝不闪"老面板"**（标题 `DeskTools` 的 cv2 画布窗）：`namedWindow` 那一刻窗就在屏幕出现，
  `moveWindow` 之前那一帧会被看到。统一入口 `_create_main_win_offscreen()`（建窗后立刻
  `SetWindowPos(-2000,-2000,NOSIZE|NOZORDER|NOACTIVATE)` + `ShowWindow(SW_HIDE)`）。
  **任何重建主窗口都必须走它**（run 里 4 处已收口；5996/6725 两处采集窗故意可见，别动）。
- **要闪老面板的功能一律改 Qt 实现**。已搬：三模板偏移弹窗；待搬：性能档/平台选择/打怪区编辑/手动学习。
- ★★**小地图叠加层全靠 `draw()` 产出，绝不是"老面板不要了就能整块停画"**（2026-11-11 13:45 实锤）：
  平台绿线 / 台子编号 / 梯子线 / 归位路径线 / 目标点 / 人物光点，全部在 `draw()` 里合成进 `map_display`，
  再存 `self._map_display_ui` + `_map_display_ui_t`。Qt 侧 `ui_common._ui_map_frame()` **优先读这份**
  （新鲜 ≤1.5 秒），读不到才回退 `_raw_frame` 原始裁剪（=没有叠加层），`ui_common:607` 还用
  `_is_composite` 判断"合成帧已画好光点、不用自画"。
  ⇒ `OLD_PANEL_DRAW` 只能在 **`draw()` 内部**切：`_map_display_ui` 交付 + 贴画布之后 `return frame`，
  后面的台子选择按钮/运行状态按钮/三栏日志区/偏移输入框/老弹窗才不画。
  **主循环绝不能写 `if _need_ui_draw and OLD_PANEL_DRAW:` 挡整块** —— 我自己这么干过，
  结果就是用户看到的"台编号、归位路径线、目标点全没了"（修于 `73ce9602`）。
  诊断口径：小地图只剩原始截图、没有任何绿线/编号 = `_map_display_ui` 没更新，先查 draw 是否被跳过。
- **对接优先，不新加不重写**：后端接口都现成，UI 只"调它"，不许另写识别/算法。反面教训：小地图光点我自创画法
  被连否，**定稿＝照抄老面板 `dt_main.py` 15205~15212**：红十字（横6px+竖6px）+半径2红实心点，
  数据源 `_player_map_pos`。红十字是刻意设计（正好压住游戏黄光点），不是"两个点"。
- **PyQt6 槽里绝不能抛异常**（闪一下就没；事件日志 `0xc0000409 / Qt6Core.dll BEX64`，**crash.log 里干净无 traceback**，
  因为是 `qFatal→abort` 不走 Python 异常链）。⇒ QTimer 回调/按钮槽/timeout 里必须全程 try，禁止裸
  `setattr(rec,...)`/`rec.xxx()`。修法＝`RecSlot` 安全占位槽（未加载时属性访问返回 `_NullBackend` 空壳，
  `attach()` 后转发真后端）→ 页面代码零改动，重启/重载后端也能复用。
- **UI 线程绝不能调含 `self.sct` 或 cv2 窗口的后端函数**：症状A＝`crash.log` 里 access violation（try 拦不住）；
  症状B（更阴）＝不崩但画面变脏 + **F4/校准全部静默失效**（截图被污染→底部横带匹配度<0.85 判非游戏画面→
  闸门反复关闸→`self.sct.grab` 失败→只写内存日志不落 debug.log）。
  `self.sct` 是抓屏线程共享 mss 实例，跨线程抢 GDI 就坏；cv2 HighGUI 只能在建窗/waitKey 线程操作。
  ⚠️ `_capture_map()` 也是雷（缓存超 0.8s 会走 `_capture_window()`→`sct.grab()`）→ UI 取小地图必须用
  `ui_common._ui_map_frame()`（只切检测线程 `_raw_frame`，纯 numpy，超 1.5s 返 None，永不碰 sct）。
  **正确姿势＝请求式**（照 `_f4_req` 老范式）：UI 只置标志（`_tri_cap_req`/`_selmap_req`/`_f4_req`/
  `_anchor_score_req`），后端主循环在 `run()` 取走执行。**新标志必须加进 `RecSlot._PENDING_REQ_KEYS` 白名单**。
  已改造：三模板录制、框取小地图、基点/图标采集、测分。核查过 `_open_learn_window`/`_bound_toggle_edit`/
  `_open_perf_dialog` 无 sct/cv2，纯标志位不用改。
  ★新增任何 UI 按钮/定时器，先 grep 目标函数有无 `self.sct`/`_capture_map`/`_capture_window`/`namedWindow`/
  `imshow`/`waitKey`，有就必须请求式或只读缓存。
- **抓屏一律 `self._grab(box)`，禁止 `self.sct.grab()`**：`self.sct` 被搞坏后永久抛
  `ScreenShotError('...BitBlt')` → F4/框取小地图/基点/图标/三模板录制/测分**全灭**，而血条检测照常
  （后台用自己的 `_detect_sct`）→ 极易误判成权限问题。`_grab()` 三层自愈：①试现有 ②重建 ③临时干净实例用完即弃。
  排查口径：日志出现 `BitBlt`＝抓屏实例坏了，**不是**权限/矩形/热键。
- **重启前必须先关旧实例，确认只剩一个再起**：`dt_ui_pyqt.py` 没有单实例锁（互斥体只在 `dt_main.__main__`），
  起两个会各装钩子、各抓屏，且同名 cv2 窗互相 FindWindow 骗到对方。查法：
  `Get-CimInstance Win32_Process -Filter "name='python.exe'" | Select ProcessId,CreationDate,CommandLine`
  只有一条 `dt_ui_pyqt.py` 才算干净。
- tk 生态活在后端主循环（每帧 `_tk_root.dooneevent`）：UI 不建 tk 窗、不弹 tk 文件对话框（走请求式）；
  禁止嵌套 `mainloop()` / 第二个 `tk.Tk()`。

## 十一、方案 vs 模式（2026-10-27 定稿）
- 完全独立两件事：**方案**＝一套地图+梯子数据（`data/plans.json` 的 map/plan）；**模式**＝只关打怪方式
  （台子=在录好的台子上打 / 自由=全图乱走打）。切模式不动方案数据。
- **保存一律以当前方案为准**，与模式无关（`_save()`→`_save_to_route(current_id)`）。
  UI 上分两段蓝字：`当前方案为：<方案名>；当前模式为：台子模式/自由模式`。

## 十二、建顶层窗 = 建窗即激活
任何"新建窗来提示"的方案，建窗那一刻就抢前台（`cv2.namedWindow` 尤甚；设 `WS_EX_NOACTIVATE` 是建窗之后，太晚）。
2026-10-27 实锤：后端 cv2 小窗 `RecHint` 是"按 F5 后游戏失焦、人物动不了"的真凶。
新 UI 用 `rec._no_cv_hint_win=True` 让后端**彻底不建**该窗，提示只由 Qt `_HintFloat`（`WA_ShowWithoutActivating`，
实测不抢焦点）显示。

## 十三、加药定位铁律（详见 `_docs/加药定位踩坑记录_2026-10-27.md`）
- 坐标体系：ClientToScreen 只在**录基点时用一次**；rect 由基点锚定日常维护；血条/蓝条/小地图/检测框
  全部＝窗口原点相对坐标**定死**（手动框定，三重保护不丢不覆盖不被改）。
- **MP 标志＝纯门槛**：只判在不在游戏内（找不到→本帧不加药），**永不参与坐标**（坐标偏移已永久禁用）；
  位置变了重录即更新 gate。
- **json 写盘**：必须"先 `dumps()` 成功再 `write()`"——`json.dump` 遇 set 中途炸会把文件截断清空
  （手动槽反复丢的终极真凶）；`default=` 兜 set。
- **用户标定与学习数据分层**：`_hpmp_geo_put` 遇手动槽（hp_slot/mp_slot）直接 return，学习永不覆盖用户层；
  `slot_w` "只涨不跌"会被别的红块撑爆（167 vs 真实 107）。
- **F4 离线识别绝不写盘**：`_detect_minimap(force=True)` 原会自动 `_save_region`，F4 每进一次冲掉手动小地图
  ＝"F4 小地图和面板不同步"真凶；已改 force 跳过写盘。
- **老面板守卫**：非校准态 cv2 画布露头 → 5 秒内自动挪出屏幕+隐藏（露出＝抓屏抓到自己＝全部错位）；
  退出校准先藏后画（`_force_hide_main_win`）；OpenCV 的 `imshow` 会**自动重建**被 X 关掉的窗口。
- **点 X 确认框**：Qt 弹窗必须**无 parent 独立顶层**（parent 最小化＝弹了看不见）+ 非阻塞 `show`；
  点 X 后**绝不重建**校准窗。
- 热路径日志也是代码：变量不存在一样炸（NameError 会中断整段加药链，已修）。


## 防测谎纪律（2026-11-02 08:43 用户定稿，永久生效）
游戏有防脚本/防挂机机制，**市面工具的常见特征一律不得出现**：
- 看不清自己（人点丢失）时继续按攻击/方向键=盲打 → 绝不允许，必须停手松键（08:42二次测谎后已回退2c01e1b）
- 方向键高频翻转（贴身0死区时怪点抖±几px左右反复连按）→ 贴身死区保留≥3px
- 固定间隔/固定节奏按键 → 新功能一律带随机容错
- 新增任何会改变按键行为的改动前，先按「反脚本会怎么看这个行为」审一遍再实装
只改识别/节流/内部状态（不发键）的改动不涉及测谎风险。


## 方案先问纪律（2026-11-02 11:50 用户定稿，永久生效）
- 以后要加任何东西（功能/开关/机制/限制/补偿），必须先问用户，说明加什么、为什么。
- 解决问题的方案必须先报给用户确认，点头后才动代码；不许自定方案直接实装。
- 反面案例：10:40 为治"冲过头"自行加碎步巡游（短步+停顿），11:50 用户"太明显了"撤掉（54fec08后续提交）。


## 直接对问题本身分析（2026-11-02 15:57 用户定稿，永久生效）
- 用户报问题时，只准对着问题本身分析、提方案、修代码。
- 禁止扯「游戏没打开/画面被挡/看不见/基点丢失/窗口不在前台」这类外部归因来解释问题。
- 违者视同违「方案先问纪律」，同样严重。
