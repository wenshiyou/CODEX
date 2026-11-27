# -*- coding: utf-8 -*-
"""原地打怪·端点拉回模块(2026-11-06 用户「每项功能单独一个,只有运行/停止共用」第一步)。

定位:通用功能模块,不隶属任何打怪模式——直打/随机/手动/原地 都能调用;
本模块只负责原地打怪自己的【端点拉回令 + 执行状态机】,用自己的槽:
  _inplace_edge_cmd / _inplace_retreat / _inplace_retreat_active
普通打怪的 _platform_edge_cmd/_platform_retreat 永不读写本模块状态。

与 dt_main 的关系:dt_main 只留两个一行转调(_finish_inplace_retreat/_inplace_retreat_tick),
实现全在本文件。常量在 bind() 时从 dt_main 取真值(避免顶层循环导入)。
"""
import time

# 运行期由 bind() 从 dt_main 绑真值;下面是兜底默认(与 dt_main 保持一致)
PLATFORM_RETREAT_RELEASE_MS = 30
PLATFORM_RETREAT_TIMEOUT_MS = 1500
VK_LEFT = 0x25
VK_RIGHT = 0x27
_debug_log = None


def bind():
    """dt_main 常量定义完后调用一次:把真值/日志函数绑进来,避免顶层循环导入。"""
    global PLATFORM_RETREAT_RELEASE_MS, PLATFORM_RETREAT_TIMEOUT_MS, VK_LEFT, VK_RIGHT, _debug_log
    import dt_main as _d
    PLATFORM_RETREAT_RELEASE_MS = _d.PLATFORM_RETREAT_RELEASE_MS
    PLATFORM_RETREAT_TIMEOUT_MS = _d.PLATFORM_RETREAT_TIMEOUT_MS
    VK_LEFT = _d.VK_LEFT
    VK_RIGHT = _d.VK_RIGHT
    _debug_log = _d._debug_log


class _RecProxy(object):
    """模块实例的属性读写全部转给真后端 rec:方法体里的 self.xxx 就是 rec.xxx(零改动搬运)。"""
    __slots__ = ("_rec",)

    def __init__(self, rec):
        object.__setattr__(self, "_rec", rec)

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_rec"), name)

    def __setattr__(self, name, value):
        if name == "_rec":
            object.__setattr__(self, name, value)
            return
        setattr(object.__getattribute__(self, "_rec"), name, value)


class InplaceRetreat(_RecProxy):
    """原地打怪端点拉回:守护线程只置令,主线帧首调 tick() 独占执行。
    tick(now) -> True=拉回中(本帧独占,暂停打怪/巡路);False=无拉回。
    finish(msg) -> 收口(清槽/松键/恢复B锁)。"""

    def _finish_inplace_retreat(self, msg=None):
        """原地端点拉回收口:只清【原地自己的】槽 + 松键(不碰普通打怪的槽, 也不碰主线锁怪开关)。

        ★[2026-11-13 原地干涉主线审计A·这一行已整段删除] 原来这里无条件调
          `self._set_b_lock_enabled(True, '原地端点拉回结束·重锁')` —— 那是【主线的锁怪总开关】
          (dt_main._set_b_lock_enabled: on=True 会把 _b_lock_enabled 打开并上屏一条"恢复锁怪")。
          可事实是:①_start_inplace 早就定稿「现在完全不碰 B 锁」, 并把 _inplace_lock_closed 恒置
          False, 所以 _stop_inplace 也永远不会去恢复; ②原地的 _inplace_cands 根本不读 _b_lock
          (选怪靠四源合一, 与主线锁怪无关) ⇒ 这行对原地毫无用处, 唯一效果是【用户在主线上关了
          锁怪, 只要跑过一轮原地打怪, 锁怪就被他没想到的方式重新打开】= 典型「这里好了那边又不行」。
        """
        try:
            self._release_combat_move()
        except Exception:
            pass
        self._inplace_edge_cmd = None
        self._inplace_retreat = None
        self._inplace_retreat_active = False
        self._platform_retreat_active = False   # 借用的一路让路兼容标志(原地拉回期间被置True), 必须跟着清
        if msg:
            _debug_log(msg)

    def _inplace_retreat_tick(self, now):
        """★[2026-11-06]原地打怪专用端点拉回执行器(独立槽/独立状态机,普通打怪永不消费)。
        返回True=拉回中(本帧独占,暂停打怪/巡路)。逻辑与旧共用版一致:松键清场→按hold_ms→回脸延迟→收口重锁。"""
        if self._in_vertical_motion() or getattr(self, '_climb_state', 'none') != 'none':
            if self._inplace_retreat is not None or self._inplace_edge_cmd is not None:
                self._finish_inplace_retreat("[原地打怪·边界] 垂直动作打断拉回,松键交主线")
            return False
        st = self._inplace_retreat
        cmd = self._inplace_edge_cmd
        if st is None:
            if cmd is None:
                self._inplace_retreat_active = False
                self._platform_retreat_active = False
                return False
            st = {'dir': cmd['dir'], 'target': cmd['target'],
                  'release_until': now + PLATFORM_RETREAT_RELEASE_MS,
                  'until': now + PLATFORM_RETREAT_TIMEOUT_MS,
                  'hold_ms': cmd.get('hold_ms'), 'face_side': cmd.get('face_side'),
                  'press_from': None}
            self._inplace_retreat = st
            self._inplace_retreat_active = True
            self._platform_retreat_active = True
            # ★[2026-11-13 原地干涉主线审计A·补] 这里原来还有一句
            #   `self._set_b_lock_enabled(False, '原地端点拉回·关锁清锁')` —— 与收口那句"重锁"是一对:
            #   拉回开始【关】主线锁怪、收口【开】主线锁怪。只删收口那半句更糟(会越跑越锁死),
            #   所以两边一起拆。理由见 _finish_inplace_retreat 的 docstring: 原地根本不读 _b_lock,
            #   主线在原地期间又被 _inplace_running 闸掉不执行, 这一对除了动用户的设置之外毫无作用。
            try:
                self._inplace_release_atk_keys()
            except Exception:
                pass
            try:
                self._release_combat_move()
                self._key_up(VK_LEFT)
                self._key_up(VK_RIGHT)
            except Exception:
                pass
            _dx = self._player_map_pos[0] if self._player_map_pos else -1
            try:
                self._rlog("原地端点拉回·朝%s(光点x=%s)"
                           % ('左' if st['dir'] == 'left' else '右', _dx), log='behavior')
            except Exception:
                pass
            return True
        self._inplace_retreat_active = True
        self._platform_retreat_active = True
        if now >= st['until']:
            self._finish_inplace_retreat("[原地打怪·边界] 异常 拉回超时,松键交主线")
            return False
        if now < st['release_until']:
            return True
        dirn = st['dir']
        if st.get('press_from') is None:
            st['press_from'] = now
            try:
                self._inplace_release_atk_keys()
            except Exception:
                pass
            self._hold_combat_key(VK_LEFT if dirn == 'left' else VK_RIGHT)
            self._combat_move_dir = dirn
            return True
        if now - st['press_from'] < int(st.get('hold_ms') or 80):
            return True
        try:
            self._release_combat_move()
        except Exception:
            pass
        self._inplace_edge_face_restore(st.get('face_side'))
        self._finish_inplace_retreat(
            "[原地打怪·边界] 拉回完成 按%dms→回脸%s,松键交主线"
            % (int(st.get('hold_ms') or 80),
               '左' if st.get('face_side') == 'left' else '右'))
        return False

    # 对外别名(调用方只用 tick/finish)
    tick = _inplace_retreat_tick
    finish = _finish_inplace_retreat
