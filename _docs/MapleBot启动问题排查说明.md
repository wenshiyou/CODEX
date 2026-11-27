# MapleBot 启动问题排查说明

> 目的：把反复出现的"双击 bat 起不来 / 闪退 / 报错"一次性讲清楚，存档备查。
> 适用范围：`maple_route_ui.py`（MapleBot 主程序）+ `run_learn_test.bat` 启动器。
> 最后更新：2026-10-18（新增 `ctypes.wintypes` 启动崩溃一条）。

---

## 一、正确的启动方式（唯一推荐）

**永远双击 `run_learn_test.bat`**，不要做下面这些：
- ❌ 用"运行调试.bat"（用的是系统 python，必秒退，已废弃）
- ❌ 用"跑测试.bat"（cd 指向旧目录 `MXD\maple_bot` v1，已废弃）
- ❌ 让对话里的 AI 工具帮你"启动"——工具隔离会话弹出的窗口到不了你的屏幕，还会自动往脚本灌 ESC 键导致 `run()` 收到 `key=27` 秒退。**AI 只能改代码、发文件，启动必须你自己双击。**

bat 做的事：① `taskkill` 杀掉残留 python（防双开/旧实例挡着）；② 校验 `E:\conda\envs\yolo26\python.exe` 在不在；③ 用它对的环境跑 `maple_route_ui.py`。

---

## 二、看起来像"出错"但其实正常的两种现象

| 现象 | 说明 | 怎么办 |
|------|------|--------|
| 窗口闪一下就没了 | 游戏（冒险岛怀旧服）以**管理员**权限运行，bot 也必须管理员，否则按键/加药全部无效。脚本检测到非管理员会**关掉当前窗口、弹 UAC 请求以管理员重启**——这就是"闪一下"。 | 在 UAC 弹窗点 **"是"**，它会重新以管理员身份打开。 |
| 双击后黑框一闪、没见 GUI | 同上提权重启；或脚本已正常启动但被别的窗口盖住。 | 等 1~2 秒看有没有 UAC；没有就到任务栏找 MapleBot 窗口。 |

---

## 三、反复出现过的真实故障（按发生顺序）

| # | 现象 | 根因 | 修复 | 提交 |
|---|------|------|------|------|
| 1 | 双击 bat 完全没反应 / 起不来 | `.bat` 是 **LF 换行**（跨平台生成时丢了 CRLF），中文 Windows 的 `cmd.exe` 按行解析 LF 会误读，命令没真正执行 | bat 重写为 **CRLF 行尾 + 纯 ASCII**，加 python 存在性校验 | `fd1ba37` |
| 2 | bat 里含中文时命令被打散、启动失败 | 中文 Windows 默认 GBK 读 bat，**UTF-8 无 BOM** 的中文会被第二字节误当成 `>`/`"` 冲散命令 | 生成 bat 用 UTF-8 BOM 或纯 ASCII（本项目 bat 纯 ASCII） | （用户级记忆已记） |
| 3 | 双击后窗口根本不弹，crash.log 报 `ModuleNotFoundError: No module named 'mss'` / `'cv2'` | 用了**系统 python**（无 mss/cv2），不是 conda 的 yolo26 环境 | 统一用 `E:\conda\envs\yolo26\python.exe`；旧 `运行调试.bat` 废弃 | — |
| 4 | **双击窗口起不来**，crash.log 报 `AttributeError: module 'ctypes' has no attribute 'wintypes'`（2026-10-18 新增的清理残留进程代码引入） | `import ctypes` **不会**自动挂上 `ctypes.wintypes` 子模块，必须显式 `import ctypes.wintypes`。AI 在工具里跑单测时因 pygame/numpy 间接 import 过该子模块"碰巧"不报错，你直接双击时没有这层副作用就崩在 import 期 | 第 8 行后补 `import ctypes.wintypes` | `bb41b8d` |

> 关键规律：第 4 条这类 bug 有个共性——**只在你真机双击路径暴露，AI 的测试路径碰巧不触发**（依赖 import 顺序/副作用）。详见第五节告诫。

---

## 四、自己排查的三步（下次再"起不来"照着做）

1. **看 `crash.log` 最新一段**（项目根目录）。脚本把未捕获异常都写这里。最新一段有 traceback 就照着发我；只有时间戳没报错 → 多半是 UAC 提权重启，看第二步。
2. **确认 python 路径在不在**：`E:\conda\envs\yolo26\python.exe` 存在吗？若 conda 环境被删/改名，bat 会红字提示路径找不到。
3. **确认以管理员运行**：游戏是管理员，bot 也必须管理员。双击后若没见窗口，先看有没有 UAC 弹窗被你忽略/点了"否"。

辅助手段（给 AI 用的，你不用管）：AI 可用 `E:\conda\envs\yolo26\python.exe -c "import maple_route_ui"` 做**无头 import 检查**——`__main__` 守卫把 GUI 隔离开了，import 不弹窗不卡，能直接抓出"import 期崩溃"（如第 4 条），比真机双击快得多。

---

## 五、给开发（AI）的告诫（避免再反复）

1. **每次改完 `maple_route_ui.py`，必须做无头 import 检查**：`python -c "import maple_route_ui"`，确保没有 import 期异常（模块级 `ctypes` 结构、全局变量、顶层调用等）。真机双击路径和测试路径 import 顺序不同，靠测试"能跑"不等于能启动。
2. **用到 `ctypes.wintypes` / `ctypes.cdll` 等子模块，必须显式 `import`**，不要依赖别的库间接带进来。
3. **bat 改动后必须确认 CRLF + 纯 ASCII**（含中文要 BOM），否则用户双击打不开。
4. **改前先 `git commit` 快照**，出事一键回退；改动只提交本地，不 push。
5. **别用工具帮用户启动 GUI**——这是结构性限制，不是偷懒。交付就发 `run_learn_test.bat` + `maple_route_ui.py` 两个文件，让用户自己双击。

---

## 六、当前状态（2026-10-18）

- `ctypes.wintypes` 崩溃（第 4 条）已修复并验证：无头 import 通过，单测 198 项全过；用户 09:46 双击已成功进入录制窗（debug.log 有录制拖画记录）。
- 若你再次遇到启动问题，优先贴 `crash.log` 最新一段，我按第三节对号入座。
