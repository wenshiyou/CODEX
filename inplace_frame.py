# -*- coding: utf-8 -*-
"""原地打怪·整体功能框架（空壳编排层，2026-11-12 用户定稿）。

定位：只管【什么时候走哪一步】，功能是空的。
  - 不写识别 / 判定 / 发键 / 抓屏 / 日志实现，不新建算法，不新建状态槽；
  - 所有功能一律引用主线现成模块与 rec 现成方法，只用它们的输出；
  - 五步的动作位是【引用占位】，本轮一律不执行（return None）。
    将来由接入点决定「替换还是并排」再挂，避免和 _inplace_tick 两个司机抢键。

零影响保证（本轮）：
  - 纯新增独立文件，不被任何主线代码 import，不接线，不在运行路径上；
  - 顶层不 import 任何项目模块（inplace_mode.bind() 会 import dt_main，
    roam_mod 顶层就有 from dt_main import ...），模块对象一律在 resolve()
    里按需 importlib 取，且【绝不调用 bind()】，避免循环导入与导入期副作用；
  - dt_main.py 及所有现成模块内部，一行不改、不删、不搬。

★共享模块纪律（用户 2026-11-12 定）：
  「一个模块，他在用，你也在用，这没有问题的」——主线与框架【共用同一份】
  模块对象 / 同一个 rec 实例。本框架只 getattr 读，绝不：
    改模块内部、改模块级常量、调 bind()、新建第二个实例、加独占锁、
    monkey patch、清空或覆盖状态、注册钩子、写 rec 任何属性、挡住主线使用。
  本轮连方法都不调用（只把引用解析成对象），方法调用留给接入点那一步。

★互斥纪律（用户 2026-11-12 定）：是【启动层面的二选一】，
  不是两个系统同时运行再靠闸门互相让路。
  - 原地开 → 主循环 _inplace_running 分流，YOLO 主线整条不运行；框架此时才装配；
  - 主线开 → 框架根本不装配、不启动（attach 直接拒绝）；
  - 互斥的唯一事实来源 = 主循环那条 _inplace_running 分流 + 4 道入口闸，
    框架只读这一个标志，不自己再判一遍主线状态，也不写任何「让路闸」；
  - 原地停止 → 框架随生命周期停用（收尾，不是让路）。
  因此本文件不引用巡路 / 主线打怪 / 主线捡物（roam_mod / _combat_tick /
  _pickup_tick）：原地五件事用不到它们，不是「不敢共用」。
"""
import importlib

# ---- 就这五步，没有第六步 ----
STATE_OFF = "off"       # 未装配（主线开 / 原地未启动）→ 框架不存在
STEP_FIGHT = "fight"    # 1 有怪就打，没怪就停
STEP_PICK = "pick"      # 2 打一会去捡一下东西，捡完回去接着打
STEP_BACK = "back"      # 3 掉下台，能及时回上去
STEP_MOVE = "move"      # 4 原地打超过 90S 放不出技能 → 隔一阵随机动一下
STEP_STOP = "stop"      # 5 停手

# ---- 共享模块清单：只读引用，与主线共用同一模块对象，不接管不独占 ----
# value = 模块名；resolve() 时才 import，顶层零副作用
MODULES = {
    "target_state": "target_state",           # 有没有怪 / 血伤 / 判死 的唯一模块
    "role_direction": "role_direction",       # 人物方向的唯一模块（外部只取它输出的 value）
    "monster_pipeline": "monster_pipeline",   # 怪物池（识别层输出）
    "combat_logic": "combat_logic",           # 纯判定，不发键
    "logger_hub": "logger_hub",               # 日志（本框架只读，不写）
    "inplace_mode": "inplace_mode",           # 端点拉回（rec 已有实例，不再 new）
    "world_snapshot": "core.world_snapshot",  # 世界快照（识别层输出）
}

# ---- 每一步的引用清单：只登记名字，不执行 ----
# uses  = rec 上的现成方法（getattr 取到对象即可，本轮不调用）
# reads = rec 上的现成输出字段（只读）
# mods  = 该步涉及的共享模块 key
# note  = 口径说明（唯一模块，不许另算第二套）
REFS = {
    STEP_FIGHT: {
        "uses": ["_inject_key", "_release_keys_on_stop"],
        "reads": ["_monsters", "_target_state", "_monster_pool", "_loghub", "_role_dir"],
        "mods": ["target_state", "monster_pipeline", "combat_logic", "role_direction", "logger_hub"],
        "note": "有没有怪只取 target_state 的唯一判定；方向只取 role_direction 输出的 value；不自己遍历怪表、不自己算脸。",
    },
    STEP_PICK: {
        "uses": ["_inplace_pk_tick", "_inplace_pk_finish", "_inplace_pk_release_all"],
        "reads": ["_inplace_pk"],
        "mods": [],
        "note": "原地自己的定点捡物；主线 _pickup_tick 已被互斥闸关掉，不引用、不挡。",
    },
    STEP_BACK: {
        "uses": ["_inplace_retreat_tick", "_platform_retreat_tick", "_inplace_on_pf"],
        "reads": ["_fall_returning", "_platform_retreat_active", "_inplace_edge_cmd",
                  "_player_map_pos", "_inplace_retreat_ctl"],
        "mods": ["inplace_mode", "world_snapshot"],
        "note": "端点拉回 / 掉台归位全用 rec 现成实例（InplaceRetreat），不自算坐标、不新建第二个实例。",
    },
    STEP_MOVE: {
        "uses": ["_inplace_mv_start", "_inplace_mv_step", "_inplace_rearm_after_move"],
        "reads": ["_inplace_mv", "_inplace_next_move_t"],
        "mods": [],
        "note": "90S 打断计时只归主线的 _inplace_next_move_t，框架不另设一套随机间隔。",
    },
    STEP_STOP: {
        "uses": ["_stop_inplace", "_release_keys_on_stop"],
        "reads": ["_inplace_running", "_running"],
        "mods": [],
        "note": "停止走唯一收口 _stop_inplace，不自建停止流程、不自建提示。",
    },
}


class InplaceFrame(object):
    """空壳编排层：生命周期 + 五步流转骨架；动作位全空；只读、不写 rec。"""

    def __init__(self):
        self._rec = None          # 只存引用，不改 rec
        self._step = STATE_OFF
        self._refs = {}           # resolve() 结果，归框架自己
        self._missing = []        # 引用解析失败清单（只报告，不猜、不新建）

    # ---- 生命周期：互斥在这里，不在每帧让路 ----
    def attach(self, rec):
        """只在原地模式装配；主线开着 → 直接拒绝，框架根本不启动。
        唯一读的标志 = 主循环分流用的 _inplace_running，不另判主线状态。"""
        if not bool(getattr(rec, "_inplace_running", False)):
            self._step = STATE_OFF
            return False
        self._rec = rec
        self._step = STEP_FIGHT
        return True

    def is_attached(self):
        return self._rec is not None

    def stop(self):
        """原地停止 → 框架随之停用（生命周期收尾，不是让路、不松键、不清主线状态）。"""
        self._step = STATE_OFF
        self._rec = None
        self._refs = {}
        self._missing = []

    # ---- 引用解析：按需取真实对象，顶层零副作用 ----
    def resolve(self):
        """把 REFS / MODULES 登记的名字解析成真实对象。
        只做 importlib.import_module + getattr，不调用任何方法、不改模块、不写 rec。"""
        rec = self._rec
        if rec is None:
            return {}
        out, miss = {}, []
        for key, modname in MODULES.items():
            try:
                out["mod:" + key] = importlib.import_module(modname)
            except Exception as _e:
                miss.append("mod:%s (%r)" % (key, _e))
        for _step, spec in REFS.items():
            for name in spec["uses"]:
                try:
                    out["use:" + name] = getattr(rec, name)
                except Exception:
                    miss.append("use:" + name)
        self._refs = out
        self._missing = miss
        return out

    # ---- 只读编排：只回答「现在在哪一步」，不产生任何动作 ----
    def tick(self, now):
        rec = self._rec
        if rec is None:
            return STATE_OFF
        # 宿主是否已停 = 生命周期收尾；不是判「主线是否在跑」、不是让路闸
        if not bool(getattr(rec, "_inplace_running", False)):
            self.stop()
            return STATE_OFF
        # 编排口径全部取主线现成输出，不自己算判定、不发键、不写日志
        if bool(getattr(rec, "_fall_returning", False)) or \
           bool(getattr(rec, "_platform_retreat_active", False)):
            self._step = STEP_BACK
        elif getattr(rec, "_inplace_pk", None):
            self._step = STEP_PICK
        elif getattr(rec, "_inplace_mv", None):
            self._step = STEP_MOVE
        elif not bool(getattr(rec, "_running", False)):
            self._step = STEP_STOP
        else:
            self._step = STEP_FIGHT
        # 动作位本轮一律不执行（功能是空的），见下面 _act_*
        return self._step

    # ---- 动作位：引用占位，全部不执行 ----
    # 将来接入时再决定「替换 _inplace_tick」还是「并排」，本轮不挂任何动作，
    # 否则就是两个司机同时发键。
    def _act_fight(self):
        """引用 _inject_key / _release_keys_on_stop；有没有怪取 _target_state。"""
        return None

    def _act_pick(self):
        """引用 _inplace_pk_tick（方向键先压、捡物键后压，回程重新压）。"""
        return None

    def _act_back(self):
        """引用 rec._inplace_retreat_ctl（inplace_mode.InplaceRetreat）。"""
        return None

    def _act_move(self):
        """引用 _inplace_mv_start / _inplace_mv_step，只为打断 90S 计时。"""
        return None

    def _act_stop(self):
        """引用 _stop_inplace（现有横幅 + toast 不动）。"""
        return None

    def state(self):
        return {"step": self._step, "attached": self.is_attached(),
                "refs": len(self._refs), "missing": list(self._missing)}


# ---- 将来接入点用的一行入口；本轮【没有任何调用方】 ----
_FRAMES = {}


def drive(rec, now):
    """供将来接入点一行调用。本轮框架不在运行路径上，无人调用。
    实例按 id 缓存在框架模块内部，不往 rec 写任何属性、不改任何模块。"""
    _key = id(rec)
    _f = _FRAMES.get(_key)
    if _f is None:
        _f = InplaceFrame()
        _FRAMES[_key] = _f
    if not _f.is_attached():
        _f.attach(rec)   # 主线态会被拒绝 → 保持 STATE_OFF；原地开才装配
    return _f.tick(now)
