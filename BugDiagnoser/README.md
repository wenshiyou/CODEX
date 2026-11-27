# BUG 诊断器（独立程序）

> 位置：`C:\DeskTools_src\BugDiagnoser\`
> 入口：`diag.py`　配置：`config.json`　输出：`out\`
> **独立性**：不 import 任何产品代码（`dt_main` / `roam_*` 都不导入），只读源码和日志；删掉本目录不影响游戏运行。
> 解释器：`E:\conda\envs\yolo26\python.exe`

## 它回答五个问题

| 命令 | 回答的问题 | 输出的是什么 |
|---|---|---|
| `log` | 这个症状到底在反复发生吗？周期多少？ | 2 秒窗口密度（已剔除逐帧 TRACE）、平均间隔、目的地来回翻 |
| `phases` | 状态机在哪些阶段之间循环？为什么复位？窗口攒满了吗？ | 阶段迁移、复位原因/间隔、循环对、2 秒窗口达成率、`cross_down` 之后去哪 |
| `locate` | 这句日志是哪个函数、哪一行打出来的？谁调用它？ | 日志→发射点→函数→调用方 |
| `owners` | 这个状态量有几个写者？守卫条件是什么？ | 写者/守卫/读取矩阵 + 驱动权判定 |
| `wire` | 有没有定义了没人调？有没有调用不存在的方法？ | 死定义、`self.xxx()` 断线 |
| `policy` | 战斗打断时，跨层进度是被清零还是被保住？ | 见怪/击杀复位点的 AST 契约检查，FAIL/PASS |
| `verify` | 改完有没有把原来的功能弄坏？ | 用例 PASS/FAIL + 基线差分 |
| `flow` | 这句问题描述，落到哪个模块、哪几行代码？ | 描述拆成语义词 → 函数体内打分 → 模块 + 命中行 + 核实清单 |
| `chain` | 这个函数的来龙去脉断在哪？ | 上游调用/实参、下游依赖是否存在、状态只写不读 |
| `audit` | 每个可疑点到底成立吗？ | 逐条核实清单：代码证据 + 日志证据 + 成立/不成立/证据不足 |
| `suspect` | 几万行日志里，哪几句最像"失败前兆"？ | SBFL 可疑度排行（Ochiai / DStar2 / 风险比），把搜索面缩到十几条 |
| `rules` | 状态机"应该走的下一步"实际走了吗？ | 阶段迁移规则 + 支持/置信；置信低或闭环 = 断点 |
| `slice` | 这个状态量由谁决定？上下游同步吗？ | 写入点+守卫、读取点、写入函数的上游调用者；只写不读/多写者标★ |
| `compare` | 改完到底好了没有？ | 修复前/后两份日志的硬指标差分（复位频率、循环对、cross_down、密度），给改善/变差/证据不足 |
| `gate` | 能不能宣布“已修复”？ | 契约 + 回归 + 日志差分三项一张总表，退出码 0 才算过 |

系统方法论见 **`排查SOP.md`**（九阶段：立案→固化现场→全量取证→模块定位→上下游→逐条核实→机制假设→最小补丁→三层验收→收口）。

## 为什么这些能指向"真实原因"，而不只是给线索

1. **`log` 用时间说话**：同一文案在 2 秒内 ≥3 次 = 状态机在同帧/相邻帧被反复顶回；若坐标只有 2 个值且来回切换 = 目的地被两个来源交替写入。这是"每秒互抢"的**可量化证据**，不是猜测。
2. **`locate` 把日志接回代码**：每一句都能落到 `文件:行号` + 所在函数 + 调用方列表，避免"相关性不大的理由"。
3. **`owners` 查驱动权**：第八节第 3 条说"一个状态机只能有一个每帧驱动者"。工具列出所有写者与守卫；**置位/复位一对**是正常的，**两个同值写者/每帧写**才是互抢高危。
4. **`wire` 查断线**：定义了没人调（死接线）、调用了全项目不存在的方法（改名/回滚遗留）——后者就是"功能悄悄不干活"的直接原因。
5. **`verify` 做差分**：改前存基线，改后只报"原 PASS → 现 FAIL"；每条用例都带旧实现对照，能证明它真的能区分新旧。

## 用法

```powershell
cd C:\DeskTools_src\BugDiagnoser

# 症状 → 循环/目标抖动 + 代码位置 + 调用链
E:\conda\envs\yolo26\python.exe diag.py log 掉台归位接管
E:\conda\envs\yolo26\python.exe diag.py locate 掉台归位接管

# 状态量 → 写者/守卫/读取矩阵
E:\conda\envs\yolo26\python.exe diag.py owners _fall_latched

# 接线审计（死定义 + 调用不存在的方法）
E:\conda\envs\yolo26\python.exe diag.py wire

# 回归验证（改代码后必跑）
E:\conda\envs\yolo26\python.exe diag.py verify
E:\conda\envs\yolo26\python.exe diag.py verify --update-baseline

# 状态机循环（不给人肉 grep）
E:\conda\envs\yolo26\python.exe diag.py phases
E:\conda\envs\yolo26\python.exe diag.py phases 巡游

# 跨层进度保活契约（改完代码验证“是不是真修了”）
E:\conda\envs\yolo26\python.exe diag.py policy

# 问题 → 模块 → 模块内代码行（描述不当关键词，只当现象）
E:\conda\envs\yolo26\python.exe diag.py flow "巡游走不到对面，打着打着就重置"

# 某函数的来龙去脉：上下游、输入输出、断点
E:\conda\envs\yolo26\python.exe diag.py chain _roam_feed_goal

# 逐条核实清单（每点一条，代码+日志双证）
E:\conda\envs\yolo26\python.exe diag.py audit "巡游走不到对面"

# 统计可疑度（SBFL，日志海选 → 十几条）
E:\conda\envs\yolo26\python.exe diag.py suspect

# 时间不变量：阶段"应该走哪一步"没走 = 断点
E:\conda\envs\yolo26\python.exe diag.py rules

# 数据流切片：某状态量的写者/守卫/读点/上游
E:\conda\envs\yolo26\python.exe diag.py slice _clear_phase

# 修复前/后差分（改完必跑；before.log 要在改之前存下来）
E:\conda\envs\yolo26\python.exe diag.py compare "cases\1115_before.log|C:\DeskTools_src\debug.log"

# 三层验收总表（契约 + 回归 + 差分）；退出码 0 才算“真修了”
E:\conda\envs\yolo26\python.exe diag.py gate "cases\1115_before.log|C:\DeskTools_src\debug.log"

# 全套（带关键词时会跑 locate/log/phases/owners/policy）
E:\conda\envs\yolo26\python.exe diag.py all 掉台归位接管
```

## 图形界面 / EXE

```powershell
# 直接跑界面（源码方式）
E:\conda\envs\yolo26\python.exe gui.py

# 打包单文件 EXE（按 spec 打，含 tk86t/tcl86t；产物在 dist\BugDiagnoser.exe）
E:\conda\envs\yolo26\python.exe -m PyInstaller --noconfirm BugDiagnoser.spec
```

界面里**必须手动选项目根目录**（浏览…→ 保存配置）。配置写在 **EXE 同目录的 config.json**，
所以换项目不用重新打包：选目录 → 保存 → 诊断即可。

界面流程：填问题 → 「诊断」（出证据）→「AI 分析」（把问题+证据交给 OpenAI 兼容接口）→
设置页填 `base_url / api_key / model / 超时`。Key 只存本机 config.json，AI 只收到报告文本。

## 2026-11-15 实测（本机真实数据）

- `log`（无关键词，末 20000 行）：**00:05:51~00:05:53 的 2 秒内 121 次，平均间隔 0.02 秒** → 存在高频循环；并列出 TOP 文案（`攻击 来源=打怪` 282 次等）。
- `wire`：`roam_legacy.py:543/644/892` 调用 `self._move_horizontal(...)`，**全项目没有这个方法定义**（主类只有 `_walk_move_state` / `_move_offset_px`）→ 真断线，执行到即 `AttributeError`（若外层 `except: pass` 就变成静默不干活）。
- `wire`：死定义 3 处（`roam.py:531 take`、`roam_legacy.py:1103 _stop_fall_detect`、`1107 _fall_return_tick`）。
- `owners _fall_latched`：2 个写者 = `_fall_off_confirmed` 置 True / `_fall_off_state` 复位 False，判定为**正常置位/复位对**；读取经 `getattr(self, "_fall_latched", ...)` 也算到（1 处）。
- `verify`：5/5 PASS（规划可达性、锁存每帧保持、2 秒防抖、归位仲裁、回台两级排序）。

### "不跨台"根因（2026-11-15，`phases` + `policy` 自动得出）

- `phases`：22 次巡游复位中 21 次是「见怪进攻击范围」；`wait_expand` 后切下层 2 次 / 被打断 6 次，**成功率 25%**；
  `cross_down` 2 次，之后 4~5 秒就被复位；阶段在 `to_opposite ↔ 无(待出发)` 之间循环 20+ 次。
- `policy`：现状 **FAIL** —— `dt_main.py:13971/13976/13977`、`13993/13995`、`34419/34420`
  在见怪/击杀时无条件清 `_clear_phase` / `_clear_cut_done` / `_clear_expand_t`。
- 补丁副本（未动产品代码）**PASS** —— 证明这条契约检查能区分"修了/没修"。
- 结论：战斗是回合内中断，不是回合结束；清零导致"到对面/算下层/攒 2 秒"每次从头再来。
  方案见 `C:\DeskTools_src\不跨台_根因与修复方案_2026-11-15.md`。

## 判断逻辑的理论依据（2026-11-15 补齐）

先缩搜索面 → 再用统计/契约证据排序 → 最后才下结论。这是主流工具链的共同做法，本器按此分层：

| 理论 | 用在哪 | 落地状态 |
|---|---|---|
| **SBFL 可疑度公式**（Ochiai / DStar / Tarantula） | `suspect`：把"日志模板"当程序实体、"10 秒时间窗"当测试用例、"含症状的窗"当失败运行，算 `c_ef/c_ep/n_f/n_p` 四元组打分 | 已落地（Ochiai + DStar2 + 风险比） |
| **统计调试 Liblit/HOLMES**（`Failure=F/(S+F)`、`Increase=Failure−Context`、重要性=敏感性与增益的调和平均） | `suspect` 的风险比与"只在失败窗出现"筛选，等价于 `Increase>0` 的离散版 | 部分落地（日志侧没有"站点被观测"与"谓词为真"的区分，故用时间窗近似） |
| **Perracotta / 时间不变量挖掘**（`(PS)*` 交替模板、满足率≥0.90、dominant 行为） | `rules`：学 `A→B` 迁移规则，算支持/置信；置信低 = 不变量被破坏；两阶段闭环 = dominant 死循环 | 已落地（两事件模板 + 置信 + 闭环判定） |
| **程序切片 / 数据流分析** | `slice`：写入点+守卫、读取点、写者上游调用者；只写不读、多写者即断点候选 | 已落地（单属性、2 跳上游；不跨文件全局切片） |
| **Delta Debugging / ddmin**（失败输入 1-minimal 化简） | 可以做"最小复现日志片段"，但日志行删掉不影响历史，真做会退化成"只留两行症状"，没有信息量 | **未落地**（要真做必须能重放输入/状态，本器是离线只读，不假装有） |
| **Daikon 动态不变量**（常量/范围/线性关系） | 可对状态量做"取值域不变式"，但需要带变量值的埋点日志；当前日志只有文案，没有数值序列 | **未落地**（缺数据源，硬做就是编） |
| **KGCompass / Agentless / SWE-Adept**（先文件→函数→行缩搜索面，再做补丁与验证；LLM 只负责候选内决策） | `flow` 落模块+行、`chain` 上下游、`audit` 逐条核实、`verify` 差分，正是这套分层；LLM 只在"成立"条目内写方案 | 已落地（无向量检索，用中文 n-gram + 同义词表打分替代 embedding） |

参考来源：
- SBFL 综述：<https://arxiv.org/html/1607.04347v1>
- Liblit 2005：<https://www.cs.purdue.edu/homes/xyzhang/spring07/Papers/pldi-2005.pdf>
- HOLMES：<https://pages.cs.wisc.edu/~liblit/icse-2009/icse-2009.pdf>
- Perracotta：<http://www.cs.umd.edu/class/fall2006/cmsc838p/VandV/perracotta.pdf>
- Delta Debugging：<https://www.cs.umd.edu/~atif/zeller.pdf>
- Daikon：<https://plse.cs.washington.edu/daikon/download/doc/daikon.html>
- KGCompass：<https://arxiv.org/html/2503.21710v1>
- Agentless：<https://dl.acm.org/doi/pdf/10.1145/3715754>



| 级别 | 含义 | 处理 |
|---|---|---|
| P0 | 强证据（死接线 / roam 文件 `except: pass`） | 用 `locate` 复核后可直接排期 |
| P1 | 需人工确认（永假标志、调用不存在的方法、dt_main 吞异常） | 抽样复核，不照单全改 |
| P2 | 参考（重复赋值等，本项目噪声高） | 只在查相关函数时才看 |

## 三个硬限制

1. **L2 不是 L3**：`verify` 证明的是逻辑契约，不证明真机键鼠/画面识别；原场景没跑过，不许说"已修复"。
2. **静态有误报**：动态调用、反射、继承都可能骗过 `wire`；P1 必须人工确认。
3. **多会话并写**：每次运行打印 4 个文件 mtime 和 sha1；若中途变化会给出警告。结论只对那组 sha1 负责，改前先 commit/stash。
