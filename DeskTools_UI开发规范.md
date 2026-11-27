# DeskTools PyQt6 UI 开发规范（并行开发版）

> 本规范是多人/多线并行开发 UI 的统一标准。**改前必读，严格照做。**
> 维护人：wenwen ｜ 适用范围：`E:\DeskTools_src` 的 PyQt6 前端（`dt_ui_pyqt.py` / `ui_common.py` / `ui_pages/*`）。

---

## 0. 一句话目标

用 **PyQt6** 做控制面板，UI 与后端 `dt_main.MinimapRouteRecorder` **同进程直连**（无 js_api 桥、无 WebView2 依赖）。
首页由 wenwen 完成；其余页面（特征录制 / 打怪 / 药品 / 聊天 / 测谎）由各开发者按本规范**并行**完成，互不改同一文件。

---

## 1. 架构与线程模型（必须遵守）

| 线程 | 职责 | 规则 |
|---|---|---|
| **T0** UI 主线程 | `QApplication.exec()`，只管控件/重绘 | **绝不**在此线程跑耗时操作 |
| **T1** BotWorker(QThread) | 跑 `recorder` 长任务（运行/识别/弹窗等） | 所有 recorder 方法都走它，**信号回传**结果 |
| **T2** 页面内 QTimer(100ms) | 读 `rec._latest_frame` → QLabel 画小地图 | 轻量、不阻塞；帧为 BGR numpy |

- 后端对象叫 `rec`（即 `MinimapRouteRecorder` 实例），由主程序创建后通过 `build(rec, ctx)` 传入每个页面。
- **任何 recorder 方法调用**都必须经 `ctx.run_backend(fn, 标签)` 走 T1，**不要**在按钮回调里直接 `rec.xxx()`（会卡 UI）。
- 极轻量操作（如切布尔属性 `setattr`）可直接做，但仍建议走 `ctx.run_backend` 保持一致。

---

## 2. 页面契约（每个页面文件的硬性接口）

每个页面是一个独立文件 `ui_pages/<页面名>.py`，必须提供：

```python
# -*- coding: utf-8 -*-
from PyQt6.QtWidgets import QWidget
from ui_common import card, button, tick_minimap   # 只用公共辅助, 别自己造样式

PAGE_NAME = "特征录制"      # 页签名(显示在标签栏)
PAGE_ORDER = 10            # 排序, 越小越靠前; 首页=0, 其余 10/20/30/40/50

def build(rec, ctx):
    """返回该页的 QWidget。rec=MinimapRouteRecorder, ctx=PageCtx(run_backend)。"""
    page = QWidget()
    # ... 用 card()/button() 搭界面 ...
    return page
```

主程序 `dt_ui_pyqt.py` 通过 `ui_pages.load_pages()` **动态加载**所有页面并按 `PAGE_ORDER` 排序，
**不逐个 import**，因此各页面文件互不冲突、可并行开发。

---

## 3. 统一辅助（来自 `ui_common.py`，禁止各写一套）

| 名称 | 用途 |
|---|---|
| `QSS` | 深色卡片主题，已全局应用，**不要再写样式表** |
| `BotWorker` | T1 后台线程（内部用，勿直接 new） |
| `PageCtx` | 上下文，`ctx.run_backend(fn, 标签)` 是唯一下发入口 |
| `card(title)` | 返回 `(QFrame, QVBoxLayout)`，已套 `.card` 深色卡片 |
| `button(text, fn, ctx, style="")` | 标准按钮，点击自动走 `ctx.run_backend`；`style="accent"/"danger"` 可上色 |
| `tick_minimap(label, rec)` | T2 小地图刷新，页面内用 `QTimer` 调它 |

样式类（QSS 里已定义，直接用 objectName）：`card` / `title` / `hint` / `preview` / 按钮默认 / `accent` / `danger`。

---

## 4. 后端调用规则

1. 后端全部在 `dt_main.py` 的 `MinimapRouteRecorder`。**本前端一律不修改 `dt_main.py`**。
2. 查方法：`grep -n "def _方法名" dt_main.py`；查属性：`grep -n "_属性名 ="` dt_main.py`。
3. 调用一律 `ctx.run_backend(lambda: rec._xxx(...), "执行: xxx")`。
4. 若某功能后端方法尚不存在：先搭好 UI 控件，调用处写 `# TODO: 后端方法待补` 并 py_compile 通过；**不要**为凑功能去改 `dt_main.py`。

---

## 5. 文件与并行规则（防冲突）

- ✅ 你**只新建/修改** `ui_pages/<你负责的页面>.py`。
- ❌ 禁止改 `dt_ui_pyqt.py`、`ui_common.py`、`ui_pages/__init__.py`、其他页面文件、`dt_main.py`。
- ❌ 禁止删除任何文件（含"看起来没用"的代码/脚本）。
- 页面间零耦合：只通过 `rec` / `ctx` 与后端交互，页面之间不互相 import。

---

## 6. 同步的项目铁律（与旧 cv2 UI 完全一致，违反即回滚）

1. **改动纪律**：改前先 `git add -A && git commit` 存快照；最小改动；方案定好再动手；**不擅自动代码**；不靠静态扫描判定死代码就批量删（已吃过亏）。
2. **第七纪律（实测）**：① 游戏开着时**绝不**起源码面板（源码形态 `python xxx.py` 在有号的场景永久禁用）；② 别关那个黑色控制台窗（关=进程死）；③ 一次只动一个量，先挂 10 分钟再点运行；④ 被踢（封号）即登记时间+动作，号当场作废、绝不重登。
3. **交付命名铁律**：面板/包名统一 `DeskTools`；**禁止**出现 `MapleBot`/`MapleStory`/`冒险岛`/`QQdesktool` 等品牌词（明文身份=高风险）；启动器唯一 `DeskTools_run.bat`；交付前做明文复核三步（exe 内 PYZ 解包扫常量 / `D:\DeskTools` 顶层文件名与 bat / 桌面扫）。
4. **双路兜底铁律**：同一功能两条实现路径不得共用一个事件队列+去重表（本项目暂不涉及 UI 层，但后端相关勿破此律）。

---

## 7. 各页面范围（供并行开发参考）

> 每个页面请先 `grep` 设计稿与后端，再动手。设计稿：`ui-design/index.html`（搜 `id="page-<tab>"` 看该页结构）；后端：`dt_main.py`。

| 页面文件 | PAGE_ORDER | 大致范围（以设计稿为准） |
|---|---|---|
| `ui_pages/feature.py` | 10 | 特征录制：怪物特征模板录制/管理/清除 |
| `ui_pages/fight.py` | 20 | 打怪：打怪平台/休息平台录制、频道颜色、攻击设置 |
| `ui_pages/potion.py` | 30 | 药品：吃药规则、血/蓝阈值 |
| `ui_pages/chat.py` | 40 | 聊天：喊话/角色附近聊天/对怪物生效 |
| `ui_pages/lie.py` | 50 | 测谎：测谎相关设置 |

---

## 8. 交付自检清单（每个页面完成前）

- [ ] `py_compile` 通过（用 `E:\conda\envs\yolo26\python.exe -m py_compile ui_pages/<x>.py`）
- [ ] 定义了 `PAGE_NAME` / `PAGE_ORDER` / `build(rec, ctx)`
- [ ] 只用 `card/button/tick_minimap`，无自定义大段样式
- [ ] 所有 recorder 调用走 `ctx.run_backend`
- [ ] 未改动任何其他文件、未删文件
- [ ] 名称无品牌词，仅 `DeskTools` 中性标识
