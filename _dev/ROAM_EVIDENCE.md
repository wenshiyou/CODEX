# 巡路模块验收证据（L2，离线可复跑）

跑法：`E:\conda\envs\yolo26\python.exe _dev\_evidence_sweep.py`（本文件由它生成）

| 证据脚本 | 覆盖点 | 结果 | 退出码 |
|---|---|---|---|
| `_dev/_verify_set_goal_idem.py` | 目标下发幂等(set_goal 同目标不重算) | ALL PASS | OK |
| `_dev/_verify_arbitrate.py` | 目标仲裁(巡游/巡怪/巡坐标 优先级) | ALL PASS | OK |
| `_dev/_verify_roam_feed.py` | 外部喂目标唯一出口 | 4 FAIL | rc=1 |
| `_dev/_verify_roam_walk.py` | 走段发键 | ALL PASS | OK |
| `_dev/_verify_roam_handoff.py` | 交接(让位/回抢) | ALL PASS | OK |
| `_dev/_verify_no_path.py` | 算不出路的判定 | PASS 11/FAIL 0 | OK |
| `_dev/_verify_exec_cycle.py` | 执行器整链(按键/松键/段号) | ALL PASS | OK |
| `_dev/_verify_remaining_path.py` | 显示剩余路径(走过的点裁掉/点号沿用原序号/规划仍全量) | ALL PASS | OK |
| `_dev/_verify_legacy_wired.py` | 旧逻辑 17 法接线 | PASS 17/FAIL 0 | OK |
| `_dev/_verify_dither2.py` | 射程边界抖动(滞回 0 vs 4) | ALL PASS | OK |
| `_dev/_verify_slope_sameplat.py` | 平台模式跳高口径(记录) | 记录 | OK |
| `_dev/_verify_key_sync.py` | 抬键/转身记账同步 | PASS 6/FAIL 0 | OK |
| `_dev/_verify_crossplat.py` | 换台(跨层规划+执行) | ALL PASS | OK |
| `_dev/_verify_xunyou.py` | 巡游(目的地点→规划→发键) | ALL PASS | OK |
| `_dev/_verify_xunzuobiao.py` | 巡坐标(掉台归位/切下层) | ALL PASS | OK |
| `_dev/_verify_fall_off.py` | 掉台判据(垂距≤FALL_ON_TOL + 连续2秒去抖/回线清零) | ALL PASS | OK |
| `_dev/_verify_fall_goal.py` | 掉台介入闸(先有目标才接管;None不介入不清阶段+限频报因) | ALL PASS | OK |
| `_dev/_verify_return_pf_yfirst.py` | 掉台选台两级口径(Y最近→X最近→台号定序) + 异常留痕 | ALL PASS | OK |
| `_dev/_verify_item5.py` | 用户第5条(怪无路放弃/目标无路停机红字) | ALL PASS | OK |
| `_dev/_verify_facing.py` | 朝向(转向判定) | ALL PASS | OK |
| `_dev/_verify_kill_chain.py` | 正常打怪整段(逼近→cast→出手) | ALL PASS | OK |
| `_dev/_verify_cross_kill.py` | 换台打怪联合(别台怪→跨层路→上台→cast) | ALL PASS | OK |
| `_dev/_verify_session_sim.py` | 系统级联调(600帧会话:巡游/打怪/掉台/放大切层) | ALL PASS | OK |
| `_dev/_verify_single_point_arrive.py` | 单点规划判到达(P1: 目标重合→置arrived,否则清台永不推进) | PASS 6/FAIL 0 | OK |
| `_dev/_verify_jump_seg_ledger.py` | 跳段落地验收按段记账(P2: 不许借上一段起跳计数) | PASS 17/FAIL 0 | OK |
| `_dev/_verify_updown_now.py` | 上下跨台可得性(梯/下跳腿 vs 跳段; 绿线1数据体检) | PASS 4/FAIL 0 | OK |
| `_dev/_verify_branch_fail_log.py` | 三支线算不出目标→红字+巡游兜底(P7) | PASS 15/FAIL 0 | OK |
| `_dev/_verify_ladder_jumphigh_cap.py` | 跳/上梯只由能力值+代价定(10px写死规则已删;同线端点不跳仍守) | PASS 8/FAIL 2 | rc=1 |
| `_dev/_verify_snap_y_down5.py` | 绿线Y吸附(只向下吸/5px上限/两条取近) | PASS 11/FAIL 0 | OK |
| `_dev/_verify_ladder_now.py` | 巡路上梯执行通(入口/状态机/段号前进/起不来拉黑) | PASS 9/FAIL 0 | OK |
| `_dev/_verify_mainloop_wiring.py` | 主线真接线(每帧喂目标+推进/让位分支) | ALL PASS | OK |
| `_dev/_verify_clear_round.py` | 巡游清台一轮状态机(对面半段→放大→切一层) | ALL PASS | OK |
| `_dev/_verify_multiplat.py` | 多台模式换台口径(绿线判出=不参选/判不出=cross) | ALL PASS | OK |
| `_dev/_verify_cross_keep.py` | 跨台统一口径保活(未到达不清/不看state) | ALL PASS | OK |
| `_dev/_verify_roam_whiff_gate.py` | 打不到的怪不顶放大(空打点/冷却/判死; 远怪与别层怪不误判) | ALL PASS | OK |
| `_dev/_verify_cross_priority.py` | 跨台独立通道(优先级4+掉台让位闸; 到达后归位仍接管) | ALL PASS | OK |
| `_dev/_verify_no_id_strike.py` | 起手门·解析不到编号不许起手(无编号=永远绕过冷却的洞) | ALL PASS | OK |
| `_dev/_verify_node_dest.py` | 点阵选点(目的地=真实录点/图节点) + 键名漏斗归一(bool不再崩执行器) | ALL PASS | OK |
| `_dev/_verify_climb_takeover.py` | 爬梯驱动接管(非巡路发起的to_ladder/descend也有人每帧驱动) | ALL PASS | OK |
| `_dev/_verify_dead_kind_sync.py` | 判死口径同步(1=该停手分四类; 没对象不再算死了N贞; 松手收尾已接) | ALL PASS | OK |
| `_dev/_verify_goal_churn.py` | 目标抖动(漏帧不横跳/真死要清) | ALL PASS | OK |
| `_dev/_dup_calc_audit.py` | 第二套计算审计(主线不另算路/选怪) | ALL PASS | OK |
| `_dev/_legacy_calls.py` | 旧逻辑调用点审计(不是搬进来摆着) | ALL PASS | OK |

## 口径

- L2 = 导入真实模块/真实 dt_main 方法，喂真 route_002 数据或真判定函数；不是 stub 镜像。
- L0（py_compile）不算验证，本表不含。
- **L3 真机未跑**：打怪手感、朝向实景观感、实际松键节奏只能在机器上看。
- `_verify_slope_sameplat.py` 是口径记录（平台模式跳高全关），不判 PASS/FAIL。
- ★`_verify_roam_feed.py` 结果【不可信】：同一份代码连跑 8 次，失败项数为 0~3 且失败的具体断言每次不同（基线 3da9afbd 实测 0,2,0,3,1,1,0,0；本表生成时又只是其中一次抽样）。抖动源头疑似真机时钟漏进模拟时间（如 _fall_off_confirmed 在 now_ms 为假值时回退 time.time()*1000，dt_main:38824）。在它被做成确定性用例之前，本行数字既不能当作回归通过，也不能当作回归失败。
