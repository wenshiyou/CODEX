# 交接方案 2026-11-18 晚（新工作区 G:\DeskTools_src 从这里继续）

> 本文件由 C 盘会话在搬家前写入 G 盘项目并随 git 提交。
> 新对话第一句建议：`按 _dev/PLAN_handoff_20261118.md 继续`。

## 0. 环境事实（搬家后）
- 工作区：`G:\DeskTools_src`（与 C 盘原目录逐字节一致；C:\DeskTools_src 由用户自行删除/回收站）
- Python 解释器：`H:\conda\envs\yolo26\python.exe`
  （原 E 盘卷被重指派为 H:；现在的"E:"是另一块系统盘，别再用 E:\ 旧路径）
- `DeskTools_run.bat` 硬编码 `APP=E:\DeskTools\DeskTools\DeskTools.exe` —— 待办：改成 H 实际路径，或磁盘管理把 H 改回 E 一劳永逸
- 自动登录游戏快捷方式配置：`E:/DeskTools_src/data/dt_profile.lnk` —— 待改成 `G:/DeskTools_src/data/dt_profile.lnk`
- Git 备份分支：`backup_today_1525` = 11-18 全部提交都在这（八版/Y冻结/逐字核对/子串兜底/巡游三笔/基点唯一化/下跳跨帧…），需要哪笔单捞哪笔（cherry-pick），不打包

## 1. 当前代码状态（HEAD）
| 模块 | 状态 |
|---|---|
| 打怪/追怪 | = 昨天纯净版 c565df0e（6函数+target_state.py 整体还原，提交 54b35903） |
| 巡游/跨层 | = 11:50 (169c2188) 基线；当日巡游三笔已 revert（3eba531a/05379b56/de07d612） |
| 名字逐字核对/子串兜底 | 已随回滚不在（90% 门槛问题一并消失） |
| 人怪分离 Y 冻结 | 已随回滚不在（复发时从 backup 单捞 55df2eb3） |
| 闪退取证 | 心跳（GDI/USER/窗口数/内存MB/线程数/5路抓屏频次，30s 一条双写 debug+crash）+ 卡死自诊断看门狗（主循环静默 30s 自动 dump 全线程栈）全部在 |
| 停机永动机守卫 | 35e70ae1 在——光点丢失停机触发口加"已停止不再重复触发"（元凶实锤：每5秒全量停止链、USER 47→184/30s、桌面堆挤爆→Qt 主线程 AV） |

## 2. 待办顺序（用户拍板）
1. **重启电脑**（清桌面残留句柄；此前新进程出生 USER=89>健康 36）→ 跑一局验证：不再每 5 秒 `[停止]`、心跳 USER 平线 → 卡死/闪退结案
2. **拆怪池**（方案见 §3，用户已批"最干净：有怪就打没怪就不打"）
3. **换层**：冻结不动，等用户发新规范（"打怪改好再重新弄换层"）
4. BAT / 配置两处旧盘符路径修正（§0）

## 3. 拆怪池手术方案（定稿待执行）
**行为口径**
- 当帧怪框=唯一真相：本平台有框 → 当帧人↔框距离 → 进射程当帧出手
- 框连续丢 3 帧 → 停手（常量 3，真机后需要再面板化）
- 血伤扫描只保留"框每轮重建/同帧消失"显示与证据，不参与出手门
- 巡路：打怪在打（本平台有框）完全让位；无框当帧接回
- 删除：旧怪冷却 / 跨帧 tid 身份 / 失帧计帧 / 身份历史表

**刀法（只重写一个文件，dt_main 零改动）**
- `monster_pipeline.py`（328 行）：`MonsterPool.update` 内部去状态化——保留①同帧聚类（SAME_BOX_LINK_PX=40 口径）②簇代表点=离人物最近；删除③跨帧关联/④miss/⑤id_hist；直接输出当帧表
- `entries()/__len__/__bool__` → 返回当帧表；`clear()/remove_by_tid()/remove_near()` → 空操作；`tid_at()` → 当帧表几何最近（仅供日志）；`set_pool_win` 保留当合并半径，`set_miss_max` 变空操作
- `monster_hub.py` 不动（feed 只是转调 pool.update，接口不变）；dt_main 10 个消费点自动变成当帧口径
- 验证：新增 `_dev/_verify_no_pool_fastlane.py`：T0 当帧有框→表立即有条；T1 框丢3帧→表无条；T2 同帧两只相距60px→出2条不被吞（沿用 _verify_two_in_frame 判据）
- 回滚：单提交 revert

**风险标注**
- `_pickup_tick`（dt_main ~43728）读池条目→变单帧表：拾取需当帧有框，正常无感，真机留意
- 显示层 tid 每帧变化：日志编号会跳，无功能影响
- `_vital_hit` 跨帧续命路径不再被触发（无历史条目可续）

## 4. 已知未结案
- 四次 AV（01:24/10:54/13:09/17:05）签名一致=Qt 主线程；守卫落地后若再卡死，crash.log 会自带 `[卡死自诊断]` 全线程栈 + 紧邻心跳曲线，按时间点直接定凶手
- 红测试名单：`_verify_pred_step`/`_verify_char_verdict`（基点线自带红）、`_verify_dead_three`（钉八版语义，按指令被替换属预期）
- 面板参数现状：atk1_distance=350 / attack_y_down=100 / vital_miss_max=5 / mon_pool_win=100（拆池后这两个 pool 参数即摆设）
