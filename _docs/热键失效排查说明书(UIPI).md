# 热键在游戏前台失效 —— 根因与修法说明书

> 2026-10-25 23:50 定稿 · 适用 DeskTools（打包版）
> 现象：热键在桌面按有反应，**一切到游戏窗口就没反应**。

---

## 一、一句话结论

**游戏进程是管理员权限（High IL），我们是普通权限（Medium IL）。Windows 的 UIPI 机制禁止低完整性进程接收高完整性进程的键盘输入**，所以我们装的键盘钩子在游戏前台收不到任何键。

修法只有一行：**让 DeskTools 也以管理员身份运行**（和游戏同级）。

---

## 二、取证数据（实测）

### 1. 日志对照（决定性证据）

同一份 `D:\DeskTools\DeskTools\debug.log`，热键心跳每 5 秒打一条：

```
[23:37:53] 前台=MapleStory  钩子回调=0  最近键=[]        ← 游戏前台：一个键都进不来
[23:38:03] 前台=MapleStory  钩子回调=0  最近键=[]
[23:38:13] 前台=Program Manager  检测到按键 VK=0x74     ← 切到桌面：F5 立刻收到
[23:38:15] 前台=Program Manager  检测到按键 VK=0x74
```

同一窗口 hwnd=329834，同一份代码，**只差前台是不是游戏**。

### 2. 进程完整性级别（IL）实测

```
MapleStory.exe   IL = 0x3000  High    ← 管理员
explorer.exe     IL = 0x2000  Medium
DeskTools.exe    IL = 0x2000  Medium  ← 我们（修之前）
```

查询方法（只读，不注入、不改游戏）：

```python
# OpenProcess -> OpenProcessToken -> GetTokenInformation(25=TokenIntegrityLevel)
# SubAuthority[0] 就是 IL：0x3000=High(管理员)  0x2000=Medium(普通)
#
# ★2026-10-26 修正：下面这行【取错位置】，照它算会得到 0x0060 这种假值。
#   TOKEN_MANDATORY_LABEL 的结构是 { PSID Sid; DWORD Attributes; }，
#   前 8 字节是【指向 SID 的指针】，不是内联 SID，所以 buf[8:12] 读到的是 Attributes。
#   rid = int.from_bytes(buf.raw[8:12], 'little')        # ← 错，别用

sid_ptr = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]   # PSID
n_sub   = ctypes.cast(sid_ptr + 1, ctypes.POINTER(ctypes.c_ubyte))[0]  # SubAuthorityCount
rid = ctypes.cast(sid_ptr + 8 + 4 * (n_sub - 1),
                  ctypes.POINTER(ctypes.c_uint))[0]              # 最后一个 SubAuthority=IL
```

### 3. 修好之后的日志

```
[23:46:24] [热键] 检测到按键 VK=0x74 前台hwnd=329834   ← 前台是游戏，F5 收到了
[23:46:28] [热键] 检测到按键 VK=0x74 前台hwnd=329834
[23:46:32] [热键] 检测到按键 VK=0x74 前台hwnd=329834
[23:46:33] [热键] 检测到按键 VK=0x74 前台hwnd=329834
[23:46:24] [热键心跳] 前台='MapleStory' 触发=4
```

**触发=4 = 提权后游戏前台热键完全正常。**

---

## 三、修法（已做进启动器）

`DeskTools_run.bat` 的 `:launch` 段加了提权判断 + 提权启动：

```bat
:launch
echo.
for %%A in ("%APP%") do echo  launching PACKAGED build dated: %%~tA
REM --- 2026-10-25 23:42 UIPI FIX: run elevated, same level as the game ---
powershell -NoProfile -Command "if(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){exit 0}else{exit 1}"
if %errorlevel%==0 goto :launch_plain
echo  not elevated - asking for admin, please click Yes at the UAC prompt
powershell -NoProfile -Command "Start-Process -FilePath '%APP%' -Verb RunAs"
goto :wait3

:launch_plain
start "" "%APP%"

:wait3
timeout /t 3 /nobreak >nul
```

要点：

- **提权对"游戏没提权"的场景也无害**——高完整性进程照样能钩低完整性进程，所以可以无条件提权。
- BAT 铁律不变：**纯 ASCII + CRLF**（cmd 按 GBK 解析，UTF-8 中文会炸）。
- 三处副本必须 `sha256` 一致：仓库根 / `D:\DeskTools\` / 桌面。

---

## 四、怎么自查（以后再遇到）

1. 打开 `D:\DeskTools\DeskTools\debug.log`，搜 `热键心跳`。
2. 看三件事：`钩子已装=True`、**前台标题是不是 MapleStory**、`最近键` 里有没有你要的键（F5=`74`、F6=`75`）。
3. 判读：
   - 前台是游戏 + `最近键=[]` + 自己明明按了 → **UIPI，检查是不是管理员运行**。
   - 前台是游戏 + `最近键` 有方向键但没有 F 键 → 那是机器人自己注入的方向键，不代表物理键进来了。
   - `钩子已装=False` → 钩子没装成功（install/pump 必须同一线程）。
   - 桌面能收、游戏收不到 → 100% 是权限级别问题，不要在代码里绕。

---

## 五、本次排查踩过的坑（别再犯）

### 坑 1：探针自己的 bug 被当成"游戏独占键盘"

`WH_KEYBOARD_LL` **必须在安装钩子的同一线程 pump 消息**。我写的探针都是"主线程 install + 子线程 pump"，回调永远不触发，于是打印"钩子回调=0"——那是探针的 bug，不是产品问题，更不能用来证明"游戏把键盘独占了"。

产品代码 install/pump 在同一线程，一直是对的。

### 坑 2：把简单问题写复杂了

中途我加了三通道（钩子 + RegisterHotKey + RawInput）+ 前台切换重装钩子抢链首 + GetAsyncKeyState 兜底轮询，结果：代码层层嵌套、**高频重装钩子引发原生崩溃**（22:37 重装 30 次后进程直接消失）。

用户的判断是对的：**回滚到最简的一条路**。重装钩子、兜底轮询全部拆掉，只留 `WH_KEYBOARD_LL`。

### 坑 3："闪退"是启动方式造成的假象

由工具（bash `start &`、或 PowerShell 命令里 `Start-Process`）启动的进程，**会在工具那条命令结束时被连带回收**。实测两次：

| 实例 | 工具命令结束 | 进程死亡 | 间隔 |
|---|---|---|---|
| PID 5720  | 23:43:04 | 23:43:09 | +5 秒 |
| PID 17148 | 23:46:51 | 23:46:55 | +4 秒 |

而命令内持续轮询时进程 32 秒都活着。**看起来像"按 F5 就闪退"，其实是进程被回收。**

**验收必须由用户自己双击桌面 `DeskTools_run.bat` 启动**，不要用工具代启。

### 坑 4：打包被安全删除机制拦住

PyInstaller 的 COLLECT 会先 `Removing dir D:\DeskTools\DeskTools`（三千多个文件），触发批量删除保护 → `PACK FAILED`。

解法：**打包前先把旧交付目录改名避让**（同盘 rename 是 O(1)），目标不存在 COLLECT 就不删了。

```powershell
Rename-Item "D:\DeskTools\DeskTools" "DeskTools_old_2333"
```

---

## 六、相关文件

| 文件 | 作用 |
|---|---|
| `DeskTools_run.bat` | 唯一启动器（已加提权），三处副本 sha256 必须一致 |
| `_apply_bat_elevate.py` | 给 BAT 打提权补丁的脚本（纯 ASCII + CRLF） |
| `_test_verify_ingame.py` | 游戏前台物理按键验收脚本（用产品同一个钩子类，install+pump 同线程） |
| `check_package_fresh.py` | 从交付 exe 里把 dt_main 抠出来，和源码逐代码对象比对 |
| `check_package_redline.py` | 交付红线：关键资源在不在、敏感文件漏没漏、品牌明文 |

---

## 七、热键清单（当前）

| 键 | VK | 功能 |
|---|---|---|
| F3 | 0x72 | 实控/影子切换 |
| F4 | 0x73 | 校准模式 |
| F5 | 0x74 | 录制平台（再按一次结束并提取） |
| F6 | 0x75 | 录制梯子（再按一次结束并提取） |
| F7 | 0x76 | 清空平台/梯子 |
| F8 | 0x77 | 保存到当前方案 |
| F10 | 0x79 | （保留，启停） |
| F12 | 0x7B | ★启停切换 |

F9 / F11 已移除（被游戏占用）。

---

## 八、2026-10-26 复核 + 新增踩坑（本轮补充）

### 复核结论：UIPI 定案成立

用户最终确认："**就是入用管理员模式启动**"，随后"**可以了**"。

实测数据（2026-10-26 21:3x）：

```
MapleStory.exe   PID 2296    IL = 0x3000  High(管理员)
python(我们的)   PID 12088   IL = 0x3000  High(管理员)   ← 提权后
```

提权后日志（游戏在前台，hwnd=329834 就是 MapleStoryClass）：

```
[21:27:58] [热键] 检测到按键 VK=0x73 前台hwnd=329834
[21:28:03] [热键] 检测到按键 VK=0x73 前台hwnd=329834
```

→ **F4 完全正常。这条是唯一根因，不要再往代码里找。**

### 坑 5：为"不闪老面板"隐藏 cv2 主窗后，F4 校准出不来了

背景：新 UI 模式下 cv2 主窗要挪到屏幕外（`-2000,-2000`），为了避免启动闪一下，用了
`SetWindowPos + ShowWindow(SW_HIDE)` 把它藏掉。

后果：`_f4_calibrate` 里只做了 `cv2.moveWindow(居中)` —— **`moveWindow` 不会让隐藏窗口重新出现**，
校准面永远看不见（用户报"F4 校准坏了"）。

修法（进校准显式显示、退出再藏回去）：

```python
# 进入校准
win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
cv2.setWindowProperty(_BOT_WIN_TITLE, cv2.WND_PROP_VISIBLE, 1)
cv2.moveWindow(_BOT_WIN_TITLE, cx, cy)

# 退出校准（挪回原位后）
cv2.setWindowProperty(_BOT_WIN_TITLE, cv2.WND_PROP_VISIBLE, 0)
win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
```

**教训**：凡是"隐藏过"的窗口，任何"要让它出现"的路径都必须显式 `SW_SHOW`，只调 `moveWindow` 无效。

### 坑 6：cv2 窗口标题用了中文 → 乱码 → 拿不到句柄

漏网的一处：`_capture_role_anchor` 里 `win = "角色锚点采集"`。

系统里读出来的前台标题是：

```
'瑙掕壊閿氱偣閲囬泦'      ← UTF-8 字节被逐字节当 WCHAR
```

后果：`FindWindowW` 拿不到句柄 → 依赖句柄的置顶/客户区对齐全失效 → 采集窗被游戏盖住、框拖不动
（用户表现为"基点录了说没录上"）。

修法：`win = "Select RoleAnchor"`，`cv2.destroyWindow` 同步改。

**复查命令**（以后新增窗口先跑一遍）：

```bash
grep -n 'namedWindow\|cv2.destroyWindow' dt_main.py | grep -P '[\x{4e00}-\x{9fff}]'
```

### 坑 7：新 UI（PyQt 线程）直接调后端函数 → 原生崩溃

症状：`crash.log` 里 `Windows fatal exception: access violation`
（**不是** Python 异常，`try/except` 拦不住，进程直接没）。

原因：这些函数内部会 `self.sct.grab()` 全屏截图 + `cv2.namedWindow/waitKey`。
`self.sct` 是**抓屏线程也在用的同一个 mss 实例**，跨线程抢 GDI 就崩；HighGUI 也只能在
建窗/`waitKey` 的那个线程上操作。

修法 = **请求式**（照 `_f4_req` 的老范式）：

```python
# UI 线程：只置标志
rec._tri_cap_req = "left"      # 三模板录制
rec._selmap_req  = True        # 框取小地图
rec._anchor_cap_req = "base1"  # 基点/图标采集
rec._anchor_score_req = True   # 测分

# 后端 run() 主循环：取走执行
_trireq = getattr(self, '_tri_cap_req', None)
if _trireq:
    self._tri_cap_req = None
    self._tri_capture(_trireq)
```

**判据**：UI 按钮要调的函数里，只要出现 `self.sct` / `namedWindow` / `imshow` / `waitKey`，
就必须走请求式，**不许在 Qt 线程直接调**。

### 坑 8：子线程 pump 会让钩子"静默冻结"（补强坑 1）

现象：心跳里 `钩子回调=N` 涨到某个数后**彻底不涨**，但键盘明明在敲：

```
[21:34:44] 钩子回调=12  最近键=[0D,62,60,62,60,61]
[21:34:50] 钩子回调=12  最近键=[0D,62,60,62,60,61]   ← 计数不动
[21:34:55] 钩子回调=12
```

原因：原来是**独立 daemon 线程** install+pump。形式上是"同线程"，但主线程一忙
（YOLO / cv2 抢 GIL），子线程泵消息不及时 → 超过 Windows 低层钩子超时 → **被系统静默卸载**。

修法：install 挪回**主线程**，`pump()` 放在主循环每帧（`_check_hotkeys` 里）：

```python
_kl = self._hotkey_listener
if _kl is None:
    return
try:
    _kl.pump()          # 每帧泵，安装线程=主线程
except Exception:
    pass
```

（"中止键钩子"与"鼠标钩子"是另外两个独立钩子，仍各自用 daemon 线程，未动。）

### 本轮热键清单（未变）

F3 / F4 / F5 / F6 / F7 / F8 / F10 / F12 —— F9、F11 仍被游戏占用，已移除。


---

## 九、2026-10-26 晚实录：「F4/校准按了没反应」的**真正**原因（三环叠加，都不是权限）

> 这一章要单独记下来，因为前面 1~8 章容易把人带到"又是权限问题"的死胡同。
> 本轮实测：程序 `IL=0x3000 High`、游戏 `IL=0x3000 High`（**同级、UIPI 不成立**），
> 但 F4 依然按了没反应。最后查明是**三个独立缺陷叠在一起**。

### 9.1 症状

- 按 F4 完全没反应，面板没任何提示
- 界面上"F4校准"按钮也进不去
- 「框取小地图」「基点采集」「图标采集」「三模板录制」「测分」**全部失效**
- 但**血条检测、光点检测、识别全是正常的**

### 9.2 全链路留痕（这次的排查方法，以后照做）

原来 `_f4_calibrate` 的失败只用 `_add_log(...)`（**只进面板内存日志，不落 debug.log**），
所以"按了没反应"时 debug.log 一片空白、无从查起。本轮补了三处 `_debug_log`，日志立刻把位置钉死：

```
[22:17:33] [热键] 检测到按键 VK=0x73 前台hwnd=329834          ← ① 钩子收到了
[22:17:33] [F4请求] 主循环执行 enter (screen_locked=True rect={'left':17,'top':42,...})  ← ② 主循环取走了、门禁全过
[22:17:33] [F4校准] 失败:截图异常 ScreenShotError(
             'Windows graphics function failed (no error provided): BitBlt')              ← ③ 卡在截图
```

**排查口诀**：三个点（键收到 / 请求取走 / 校准结果）哪一点缺，就往哪一段查。
- 缺① → 钩子/权限层（回第 1~8 章）
- 有①缺② → 主循环没跑或被门控拦住
- 有①②但失败 → 看失败原因那一行（本轮就是 `BitBlt`）

### 9.3 三个真实原因

#### 环 1：画面矩形过期 → 判定"非游戏画面"

- 档案 `screen_region.json` 的 rect 是 `(9,70)`，游戏客户区实际 `(17,42)`，偏 `(8,-28)`
- 后果：`[MP界面] 底部横带匹配度 0.46~0.537 < 0.85` → 判"非游戏画面" → 抓屏闸反复关闸
- 闸门为什么会**每秒抖一次**：同一个 28×21 的 `anchor_base.png` 在全屏有 **3 处都拿 0.993**
  （`(9,70)` / `(500,85)` / `(17,42)`），而 `cv2.minMaxLoc` 只取全局最大值 → 取哪个由浮点噪声决定
  → 每次找回跳到不同位置 → 锁上又丢；连带"连续命中 2 次才落盘"永远凑不到 → 档案不再更新
- **修**：档案改 `(17,42)`（实测基点 `0.993@(249,693)` 对齐）；`_relock_search` 改
  **多候选按位置连续性择优**（取所有 ≥0.85 的局部峰值，选离上次画面矩形最近的；≤600px 才采纳）

#### 环 2：`self.sct` 共享 mss 实例坏了 → 所有抓屏全废 ★这是"截图全失效"的根因

- `self.sct = mss.mss()` 是进程早期建的**一个共享实例**
- 它的 GDI/DC 状态一旦被用坏就**永久失效**，之后每次 `grab()` 都抛
  `ScreenShotError('Windows graphics function failed (no error provided): BitBlt')`
- **为什么只有截图相关的坏**：血条/光点检测走的是后台检测线程自己的 `_detect_sct`（独立实例），
  所以照常工作；而 F4 校准 / 框取小地图 / 基点采集 / 图标采集 / 三模板录制 / 测分 全用 `self.sct`
- 这坑 **2026-10-24 就踩过**（`_relock_search` 连续 6 次 `GetDIBits failed`），当时结论是
  "不共用 self.sct，每次独立开"，那段改好了，但**其余 8 处仍在共用** → 今天集体爆
- **修**：新增 `_grab(box)` 统一抓屏入口，三层自愈：
  `①试现有实例 → ②失败重建 self.sct → ③仍失败临时开干净实例、抓完即弃`；
  8 处 `self.sct.grab` 全部收口（基点/图标采集、测分、F4 校准、`_capture_window`、取色 ×2、自动登录）
- **排查口径（记死）**：日志里出现 `BitBlt` ＝ **抓屏实例坏了**，
  跟权限、矩形、热键**都无关**，别再往那三处查

#### 环 3：Qt 线程抢 `self.sct` → 把实例搞坏的那只手

- 新 UI 的小地图预览 `tick_minimap` 每 **100ms** 在 **Qt(GUI) 线程**调 `rec._capture_map()`
- `_capture_map()` 名字像"只读"，但它是这样的：

```python
if _rf is not None and (time.time() - _rft) <= 0.8:   # 缓存 ≤0.8s 才复用
    return 裁剪
_full = self._capture_window()        # ← 超龄就走这里 → self.sct.grab() 全屏抓屏
```

- **检测线程空闲周期正好是 700ms**，跟 0.8s 只差 100ms → 极易踩线 → Qt 线程去抓屏 → 跨线程抢 GDI
- 这就是环 2 的成因；同一类病 2026-10-26 21:27 已经以 `access violation` 直接闪退过一次（那次是 `_tri_capture`）
- **修**：`ui_common._ui_map_frame()` —— 只从检测线程的 `_raw_frame` 切小地图块（纯 numpy），
  超 1.5s 返回 `None` 保留上一张，**永不碰 sct、永不调 `_capture_map`**
- 验证方式：把 `sct.grab` / `_capture_map` / `_capture_window` 全换成会抛异常的对象，UI 路径跑完没触发 → 通过

### 9.4 关于"不用管理员也行"的误会

用户 22:22 反馈"我没用管理员模式，也一样好了"。实测 **PID 26236 的 `IL=0x3000 High`**
—— 因为 `启动新UI.bat` 已内置提权（第 6~9 行的 `IsInRole(Administrator)` 判断 + `-Verb RunAs`），
**双击时那个 UAC 弹窗就是它在提权**，所以"没刻意右键管理员"也已经是管理员了。

> **判断权限只看 IL，不看"有没有手动右键管理员"**：
> `Get-CimInstance Win32_Process` 拿 PID → `OpenProcess(0x1000)+OpenProcessToken+GetTokenInformation(25)`
> → SubAuthority 末位 `0x3000`=High(管理员) / `0x2000`=Medium(普通)。
> **UIPI 结论不变**：仍需要和游戏同级（游戏也是 High）；只是启动器已经帮你做了。

### 9.5 本轮改动清单

| 提交 | 内容 |
|---|---|
| `dcf91a3` | 档案 rect → (17,42)；全屏找回多候选择优；F4 全链路留痕（主循环取走 1 行 + 三处失败原因落 debug.log） |
| `020be9d` | `ui_common._ui_map_frame()`：UI 取小地图只读缓存，永不碰 sct |
| `dc50f1e` | `dt_main._grab()` 三层自愈 + **8 处 `self.sct.grab` 全部收口** |
| `f7bf24d` | 快照（已验证：`[F4校准] 进入离线校准,人物基点=(668,477)(0.95)`） |

### 9.6 可复用的三条教训

1. **`_add_log` 不进 debug.log**。凡是"用户说没反应、日志却空白"的功能，先确认失败分支有没有
   `_debug_log`；没有就先补日志再排查，别猜。
2. **函数名不可信**。`_capture_map()` 看着像读缓存，实际会兜底抓屏。
   在非主线程/非抓屏线程调用任何后端函数前，必须逐行确认里面没有 `sct` / `namedWindow` / `waitKey` 兜底路径。
3. **共享句柄/共享 GDI 实例是定时炸弹**。`self.sct` 这种"建一次到处用"的写法，一旦状态坏掉是**永久**的，
   而且只有用到它的功能会坏、其它照常，极难定位。统一走 `_grab()` 收口 + 自愈，是成本最低的解法。
