# -*- coding: utf-8 -*-
"""L2(停止唯一出口+不变量自检·2026-11-16 用户「想一个能完全解决的法子」拍板):
把"任何口停止都必须完整"变成结构保证, 两端绑真实代码——
  ① dt_main._stop_all(真身): 关闸/全量松键/方向线程/战斗态/运行层/下跳计划/reset climb 全项断言;
     原地支=转 _stop_inplace; 来源留痕 reason 进 _log_stop。
  ② _stop_random/_stop_by_hotkey 两壳: 行为与完整口逐项等价(分叉根除的可执行证明)。
  ③ 原地全链: 真身 _stop_inplace 保持 0 越界写主线共享字段(与 _verify_inplace_no_mainline_touch R4
     棘轮同语义), 方向线程/战斗态/下跳计划三项退出清账由主线 _stop_all 原地分支补做, 不双收尾。
  ④ _stop_invariant_check(真身): 运行中零动作; 非运行+运行层旗残留→补停点名; 非运行+键册残留→补松;
     登录/捡物忙只跳过键检查不跳过旗检查; 1秒节流不连环。
跑法: E:\\conda\\envs\\yolo26\\python.exe _dev\\_verify_stop_single.py"""
import os
import sys
import types

# [2026-11-25 修] 原来写死 r"C:\DeskTools_src"(工程后来搬到 G 盘) → 整条 ModuleNotFoundError,
# 这道"停止唯一出口"防线从搬家起就没跑过。改成从脚本位置推仓库根(同 _verify_inplace_no_mainline_touch.py 口径)。
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dt_main as dm

P = F = 0


def chk(name, ok, info=""):
    global P, F
    print(("PASS  " if ok else "FAIL  ") + name + ("  " + str(info) if info else ""))
    P += int(bool(ok))
    F += int(not ok)


class FakeSelf(object):
    """假 self: 只喂 _stop_all/_stop_inplace/_stop_invariant_check 真正会碰的字段与出口,
    方法本体是 dt_main 真代码(未绑定直调), 断言=真实行为。"""

    _stop_all = dm.MinimapRouteRecorder._stop_all
    _stop_random = dm.MinimapRouteRecorder._stop_random
    _stop_by_hotkey = dm.MinimapRouteRecorder._stop_by_hotkey
    _stop_inplace = dm.MinimapRouteRecorder._stop_inplace
    _stop_invariant_check = dm.MinimapRouteRecorder._stop_invariant_check

    def __init__(self, **kw):
        self.calls = []
        self._running = True
        self._random_running = True
        self._random_state = 'walking'
        self._inplace_running = False
        self._combat_active = True
        self._combat_locked_target = ('x', 1)
        self._downjump_relock_at = 12345.0
        self._monster_running = True
        self._pickup_running = True
        self._wd_running = True
        self._bound_running = True
        self._platform_guard_running = True
        self._random_move_keys = {37}
        self._combat_held_keys = {39}
        self._roam_exec_vk = 37
        self._atk_hold_vk = None
        self._al_running = False
        self._pk_busy = False
        self._inplace_pk = None
        self._inplace_state = 'fight'
        self._rest_goto_request = None
        self._inplace_falljump = None
        self._inplace_edge_off = False
        self._inplace_fall_was = True
        self._aux_enable_fall = False
        self._stop_inv_flag_t = 0.0
        self._stop_inv_key_t = 0.0
        self._role_dir = types.SimpleNamespace(stop=lambda: self.calls.append(('role_dir.stop',)))
        for k, v in kw.items():
            setattr(self, k, v)

    # ---- 真身会调到的出口(记录调用即可, 语义各自有主) ----
    def _release_keys_on_stop(self, why=None):
        self.calls.append(('release_keys', why))
        self._random_move_keys = set()
        self._combat_held_keys = set()
        self._roam_exec_vk = 0

    def _release_all_keys(self):
        self.calls.append(('release_all',))

    def _stop_runtime_detection(self):
        self.calls.append(('stop_runtime',))
        self._monster_running = False
        self._pickup_running = False
        self._wd_running = False
        self._bound_running = False
        self._platform_guard_running = False

    def _stop_inplace(self):
        # 壳级联用桩承接(真身另测于 D 组), 断言"原地支先转这里"
        self.calls.append(('stop_inplace',))
        self._inplace_running = False

    def _reset_climb(self):
        self.calls.append(('reset_climb',))

    def _mode_display_name(self):
        return 'TEST模式'

    def _add_log(self, *a, **k):
        pass

    def _ulog(self, *a, **k):
        self.calls.append(('ulog',) + tuple(a)[:2])

    def _flash_hint(self, *a, **k):
        pass

    def _rlog(self, *a, **k):
        self.calls.append(('rlog',) + tuple(a)[:1])

    def _release_atk_hold(self, force=False):
        self.calls.append(('release_atk',))
        self._atk_hold_vk = None

    def _stop_platform_guard(self):
        self.calls.append(('stop_platform_guard',))

    def _inplace_pk_release_all(self, *a, **k):
        self.calls.append(('inplace_pk_release',))


# ============ A 唯一完整口本体 ============
f = FakeSelf()
f._stop_all('测试口A')
chk("A1 三闸全落", not f._running and not f._random_running and f._random_state == 'idle')
chk("A2 全量松键带来源", ('release_keys', '测试口A') in f.calls, f.calls)
chk("A3 方向线程被停", ('role_dir.stop',) in f.calls)
chk("A4 战斗态清光", not f._combat_active and f._combat_locked_target is None)
chk("A5 运行层五旗全灭", not (f._monster_running or f._pickup_running or f._wd_running
                              or f._bound_running or f._platform_guard_running))
chk("A6 下跳残留计划清零", f._downjump_relock_at == 0)
chk("A7 爬梯状态复位", ('reset_climb',) in f.calls)
chk("A8 动作栏+行为栏留痕",
    any(c[0] == 'ulog' and c[1] == '动作' for c in f.calls)
    and any(c[0] == 'rlog' for c in f.calls), f.calls)

# ============ B 两个旧名字=壳, 行为与完整口逐项等价 ============
for shell in ('_stop_random', '_stop_by_hotkey'):
    f = FakeSelf()
    getattr(f, shell)()
    ok = (not f._running and not f._combat_active and f._combat_locked_target is None
          and f._downjump_relock_at == 0 and ('role_dir.stop',) in f.calls
          and not f._monster_running and not f._pickup_running
          and ('reset_climb',) in f.calls)
    chk("B %s 壳=完整停止(分叉根除)" % shell, ok, f.calls)

# ============ C 原地支: _stop_all 先转原地退场, 再由主线补做三项 ============
f = FakeSelf(_inplace_running=True)
f._stop_all('测试口C')
chk("C1 原地支=原地退场口+主线补齐三项(方向线程/战斗态/下跳)",
    ('stop_inplace',) in f.calls and ('role_dir.stop',) in f.calls
    and not f._combat_active and f._combat_locked_target is None
    and f._downjump_relock_at == 0)
chk("C2 原地支不重复走公共收尾(不双松键/不双停运行层)",
    not any(c[0] == 'release_keys' for c in f.calls)
    and not any(c[0] == 'stop_runtime' for c in f.calls))
# ============ D 原地全链: 真身 _stop_inplace(0越界) + _stop_all 补三项 ============
class InplaceReal(FakeSelf):
    """本组 FakeSelf._stop_inplace 桩换成 dt_main 真身: 验"原地模块零越界写主线共享字段,
    三项退出清账只由主线停止口写"——与 _verify_inplace_no_mainline_touch 的 R4 棘轮同一语义。"""
    _stop_inplace = dm.MinimapRouteRecorder._stop_inplace

f = InplaceReal(_inplace_running=True, _inplace_pk={'x': 1})
f._stop_all('测试口D')
chk("D1 原地真身清理完整(定点捡物松键/状态/平台守护/运行层/三闸)",
    ('inplace_pk_release',) in f.calls and f._inplace_state == 'idle'
    and ('stop_platform_guard',) in f.calls and ('stop_runtime',) in f.calls
    and not f._running and not f._random_running)
chk("D2 三项由主线停止口补做(原地真身自己不越界)",
    ('role_dir.stop',) in f.calls and not f._combat_active and f._downjump_relock_at == 0)
_rel = [c for c in f.calls if c[0] == 'release_keys']
_rtd = [c for c in f.calls if c[0] == 'stop_runtime']
chk("D3 全链只各一次, 不双收尾", len(_rel) == 1 and len(_rtd) == 1
    and _rel[0][1] == '退出原地打怪', f.calls)

# ============ F P3竞态根治: 启停互斥 + 拿锁后复检运行闸 (2026-11-16) ============
import threading as _thr


class RtBot(object):
    _start_runtime_detection = dm.MinimapRouteRecorder._start_runtime_detection
    _stop_runtime_detection = dm.MinimapRouteRecorder._stop_runtime_detection

    def __init__(self, running):
        self._rt_lock = _thr.Lock()
        self._running = running
        self._inplace_running = False
        self.started = 0
        self.stopped = 0

    def _start_runtime_detection_locked(self):
        self.started += 1

    def _stop_runtime_detection_locked(self):
        self.stopped += 1


f = RtBot(running=False)
f._start_runtime_detection()
chk("F1 已停止态(竞态后到): 复检闸拦下, 不复活线程", f.started == 0)
f = RtBot(running=True)
f._start_runtime_detection()
chk("F2 运行中幂等起: 照常进 locked", f.started == 1)
f._stop_runtime_detection()
chk("F3 停止走 locked 且锁即放(不死锁: 二次调用可继续)", f.stopped == 1 and f._stop_runtime_detection() is None)
f = RtBot(running=False)
f._inplace_running = True
f._start_runtime_detection()
chk("F4 原地运行也算运行闸(不误拦)", f.started == 1)

# ============ E 停止不变量自检 ============
f = FakeSelf(_running=True)
f._stop_invariant_check(1000.0)
chk("E1 运行中零动作", f.calls == [])

f = FakeSelf(_running=False, _random_running=False, _pickup_running=True)
f._stop_invariant_check(1000.0)
chk("E2 非运行+运行层旗残留 → 补停点名", ('stop_runtime',) in f.calls
    and not f._pickup_running, f.calls)

f = FakeSelf(_running=False, _random_running=False, _monster_running=False,
             _pickup_running=False, _wd_running=False, _bound_running=False,
             _platform_guard_running=False, _random_move_keys={37}, _roam_exec_vk=0)
f._stop_invariant_check(1000.0)
chk("E3 非运行+键册残留 → 补松", ('release_keys', '停止不变量补松') in f.calls
    and not f._random_move_keys, f.calls)

f = FakeSelf(_running=False, _random_running=False, _atk_hold_vk=65)
f._stop_invariant_check(1000.0)
chk("E4 攻击保持残留 → 一并抬平(不连环暴露)", ('release_atk',) in f.calls
    and f._atk_hold_vk is None)

f = FakeSelf(_running=False, _random_running=False, _al_running=True, _random_move_keys={37})
f._stop_invariant_check(1000.0)
chk("E5 登录流程持键合法: 不补松(旗检查仍先行)",
    not any(c[0] == 'release_keys' for c in f.calls))

f = FakeSelf(_running=False, _random_running=False, _inplace_running=True,
             _pickup_running=True)
f._stop_invariant_check(1000.0)
chk("E6 原地独占中不算停止态: 零动作", f.calls == [])

f = FakeSelf(_running=False, _random_running=False, _pickup_running=True)
f._stop_invariant_check(1100.0)      # 先触发一次(内部把节流时刻置1100)
n1 = len([c for c in f.calls if c[0] == 'stop_runtime'])
f = FakeSelf(_running=False, _random_running=False, _pickup_running=True,
             _stop_inv_flag_t=1000.0)
f._stop_invariant_check(1500.0)      # 距上次补停仅500ms → 节流挡下
chk("E7 补停1秒节流, 不连环刷", not any(c[0] == 'stop_runtime' for c in f.calls)
    and n1 == 1, (f.calls, n1))

print("\n==== %s ====" % ("ALL PASS" if F == 0 else "%d FAIL" % F))
sys.exit(0 if F == 0 else 1)
