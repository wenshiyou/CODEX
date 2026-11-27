# BUG 系统排查法（可慢，但必须找到真实点、且能验证修没修好）

> 适用于 `C:\DeskTools_src`（`dt_main.py` 5.7 万行、多进程/多会话并写、靠日志与画面驱动）。
> 原则：**证据先于结论；一次只改一处；没通过验收不许说“已修复”**。
> 总耗时允许长，但不允许“跳步”：每一阶段都有明确的“进下一阶段的门票”。

---

## 一、九个阶段（缺一不可）

### 阶段 0　立案（10 分钟）
把用户的一句话，翻译成**可观测的判据**，写进 `case.md`：

- 症状一句话（用户原话，别改写）
- 可观测信号：日志里哪句会变多/变少？画面哪个量不对？
- 复现条件：哪张图、什么站位、有没有怪、大概多久出现
- 期望行为（“本来应该怎样”）——这条最重要，没有它就无法判“是不是 BUG”
- 明确不做：这次不碰哪些支线（如巡怪 `GOAL_MON` 保留不动）

**门票**：能回答“改好了的话，哪个数字会从多少变成多少”。

### 阶段 1　固化现场（5 分钟，必做）
```powershell
Copy-Item C:\DeskTools_src\debug.log C:\DeskTools_src\BugDiagnoser\cases\<日期>_before.log
```
同时记下四个文件的 `mtime + sha1`（诊断器每次运行都会打印）。**没有 before 日志，阶段 8 无法验收**。

**门票**：`before.log` 存在，且覆盖症状发生的完整时段（≥3 分钟）。

### 阶段 2　全量取证（不收窄，先摊开）
```powershell
python diag.py auto          # 异常信号排行、高频循环、状态机、目的地抖动、接线
python diag.py suspect       # SBFL：哪几句在“失败窗”里集中出现
python diag.py rules         # 时间不变量：该发生的下一步发生了吗
```
看三样东西：**谁在反复**（2 秒密度）、**谁在闭环**（阶段只来回两三个值）、**谁只写不读**。

**门票**：能说出“异常集中在哪 2~3 个子系统”，而不是“感觉到处都有问题”。

### 阶段 3　模块定位（描述只当现象，不当关键词）
```powershell
python diag.py flow "巡游走不到对面，打着打着就重置回到原来那边"
```
输出：模块候选 top6 → top2 模块内命中行 → 模块写到的状态量 → owners。
**禁止**拿问题描述里的词去 `grep` 当主路径；描述只用来挑模块，行号必须由函数体打分得出。

**门票**：落到 1~2 个函数，且能贴出该函数里 3~5 行原文。

### 阶段 4　来龙去脉（上下关联断在哪）
```powershell
python diag.py chain _roam_feed_goal      # 上游调用/实参、下游依赖是否存在、只写不读
python diag.py slice _clear_phase         # 写入点+守卫、读取点、写者上游
python diag.py owners _clear_phase        # 多写者/守卫矩阵
python diag.py wire                       # 死定义、调用不存在的方法
```
判“断”的三种硬形态：
1. 调用了全项目不存在的方法（改名/回滚遗留）→ 执行到就 `AttributeError`
2. 只写不读（或只读不写）→ 输入输出不同步
3. 同一状态两个写者、守卫不同 → 驱动权不唯一，互相顶掉

**门票**：能用一句话画出链路：`谁(函数:行) → 写什么状态 → 被谁(函数:行)覆盖 → 下游谁读`。

### 阶段 5　逐条核实（不猜，一条一条判）
```powershell
python diag.py audit "巡游走不到对面"
```
每条只给三种结论：
- **成立**：有 `文件:行号` + 该行原文 + 日志原句/次数
- **不成立**：被守卫/调用关系排除（要写出排除理由）
- **证据不足**：日志没覆盖、缺埋点 → 只登记，不许进根因

**门票**：所有“成立”条目能排成一条因果链；出现两个互斥的“成立”必须消解掉一个。

### 阶段 6　机制假设（一句话，可被证伪）
格式固定：**“在【条件】下，【谁】把【哪个状态】从【A】改成【B】，导致【下游】拿不到【预期输入】。”**
并且必须写下“如果这个假设成立，改完后哪个指标会变、变成多少”。
写不出可证伪的预测 = 还没找到根因，回阶段 5。

### 阶段 7　最小补丁（一次一处）
- 改前 `git commit` 或 `git stash`；一次只改点名的那一处，hunk ≤3
- 禁止“加阈值/加特判/加兜底”绕症状（项目第八节：补丁式修复必定复发）
- 改完 `python -m py_compile dt_main.py`（这只是 L0，不算验证）

### 阶段 8　三层验收（缺一层都不算修好）
```powershell
python diag.py policy                  # L1 契约：跨层进度是“暂停”还是“清零”
python diag.py verify                  # L2 回归：原有 5 条契约有没有被弄坏
python diag.py compare "cases\<日期>_before.log|C:\DeskTools_src\debug.log"   # L3 真机差分
python diag.py gate   "cases\<日期>_before.log|C:\DeskTools_src\debug.log"   # 三项一张总表
```
判据（`compare` 自动算）：
- 复位频率下降 ≥30%，且 `cross_down` 频率没下降（或循环对减半）→ **改善**
- 复位或循环对上升 → **变差**，立刻 `git checkout` 回滚
- 任一侧观察 <60 秒、或修复后有效事件 <50 行 → **证据不足**，补跑再来

### 阶段 9　收口（三项全过 + 原场景真机跑过）
只有同时满足才允许写“已修复”：
1. `policy` PASS　2. `verify` 5/5 PASS　3. `compare` 改善
4. 用户原场景在真机上完整跑过一遍（不是看代码推的）
5. 没有换出新症状（再跑一次 `suspect`，排行里没有新的高频异常顶上来）

---

## 二、常见“查不出来”的真实原因（对照自检）

| 现象 | 真实原因 | 本器的对策 |
|---|---|---|
| 一天查不出来 | 没有“期望行为”定义，无法判对错 | 阶段 0 强制写期望 + 可观测判据 |
| 给的答案“相关性不大” | 拿描述关键词直接搜，命中注释/字符串/同名文案 | `flow` 只在函数体打分；描述不当主路径 |
| 看不到真实问题点 | 只看代码不跑日志，凭静态想象 | `auto/suspect/rules` 强制先从日志取证 |
| 改了没用/更糟 | 没有 before 基线，也没有差分 | 阶段 1 存 before，阶段 8 `compare/gate` 卡口 |
| 反复修反复犯 | 用阈值/特判盖症状 | 阶段 7 只做原因级最小改动；`policy` 验契约 |
| 说不清断在哪 | 没有上下游/输入输出视图 | `chain/slice/owners/wire` 四种硬断点 |

---

## 三、一页速查

```powershell
cd C:\DeskTools_src\BugDiagnoser
$py = "E:\conda\envs\yolo26\python.exe"

& $py diag.py auto                     # 全量取证
& $py diag.py flow "一句话症状"         # 描述→模块→行
& $py diag.py chain <函数名>            # 上下游/输入输出
& $py diag.py slice <状态属性>          # 谁写谁读、守卫
& $py diag.py audit "一句话症状"        # 逐条核实
& $py diag.py suspect                  # SBFL 可疑度排行
& $py diag.py rules                    # 时间不变量/闭环判定
& $py diag.py policy                   # L1 契约
& $py diag.py verify                   # L2 回归
& $py diag.py compare "before.log|after.log"   # L3 真机差分
& $py diag.py gate "before.log|after.log"      # 三项总表（退出码 0 才算过）
```

GUI：双击 `dist\BugDiagnoser.exe` → 选项目根目录 → 保存 → 填问题 → 诊断 →（改完后）点「验证修复」，选修复前日志，自动跑三项并出总表。
