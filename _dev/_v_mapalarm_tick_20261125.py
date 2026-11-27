# -*- coding: utf-8 -*-
"""L2验证(2026-11-26 地图报警·后端正文·修订口径版): 从盘上 dt_main.py 真实源码 AST 抠出
_mchk_tick/_mchk_trigger/_mchk_release/_mchk_relock_blocked 四个方法体直接执行(不导入整个
dt_main,不拉游戏不起线程), 假 self 喂真逻辑, 断言状态机(2026-11-26用户修订:丢失只停主线打怪,不停运行):
  A 命中→不报不碰锁; B 连丢2次→报警四件套+关B锁暂停打怪, _stop_all 一根不碰;
  C 守卫中仍丢→不重响+每轮幂等重述关锁; D 找回→解除(静音+销横幅+开回锁),再丢2次报第2轮;
  D9 未跑主线→不比不计清残账; D9b 守卫中手动停止→当刻解除作废;
  E 比不了五种(未勾/无roi/最小化/无帧/越窗)不计不报; E0 守卫中关勾→兜底解除;
  E6 原地运行=非主线→不比不报(原地封存);
  F 触发前用户本就没开锁→解除不越权开回(捡物_pk_lock_was先例同款);
  G 解除瞬间被爬梯占用→挂账,下轮tick无占用时补开锁。
跑法: G:\conda\envs\yolo26\python.exe _dev\_v_mapalarm_tick_20261125.py"""
import ast
import os
import sys
import types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "dt_main.py")
NEED = ("_mchk_tick", "_mchk_trigger", "_mchk_release", "_mchk_relock_blocked")

tree = ast.parse(open(SRC, encoding="utf-8").read(), filename=SRC)
found = {}
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name in NEED:
        found.setdefault(node.name, node)
for n in NEED:
    assert n in found, "盘上没找到方法 %s" % n
# 断言抠到的是真身(特征行必须在内,防止抓到同名注释/字符串)
for n, feat in [("_mchk_tick", "MCHK_MISS_MAX"), ("_mchk_trigger", "_set_b_lock_enabled"),
                ("_mchk_release", "_stop_alert"), ("_mchk_relock_blocked", "_pk_busy")]:
    body_src = ast.get_source_segment(open(SRC, encoding="utf-8").read(), found[n])
    assert feat in body_src, "%s 体内缺特征 %s" % (n, feat)
print("特征断言PASS: 抠到真身 %s" % (NEED,))

fails = []


def ck(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


class FakeSelf(object):
    def __init__(self):
        self._mchk_enabled = True
        self._mchk_roi = (0, 0, 100, 80)
        self._mchk_tpl = types.SimpleNamespace(shape=(60, 80, 3))  # h=60,w=80
        self._mchk_path = "x.png"
        self._mchk_last_t = 0.0
        self._mchk_miss = 0
        self._mchk_fired_t = 0.0
        self._mchk_watch = False
        self._mchk_lock_was = False
        self._mchk_relock_pending = False
        self._mchk_last_score = -1.0
        self._mchk_dbg_t = 0.0
        self._mchk_roi_warn_t = 0.0
        self._latest_frame = None
        self._running = True
        self._random_running = False
        self._inplace_running = False
        self._b_lock_enabled = True        # 主线打怪总开关(真码字段)
        self._pk_busy = False
        self._rest_phase = 'fighting'
        self.log_panel = []
        self.log_ulog = []
        self.log_alert = []
        self.log_banner = []
        self.log_stop_alert = []
        self.log_hide_banner = []
        self.lock_calls = []               # [(on,why)] _set_b_lock_enabled 记账
        self.stop_calls = []               # _stop_all 若被碰=口径违规,必须一直空
        self.hold_released = []            # _release_atk_hold 记账(口径2触发抬键)
        self.move_released = []            # _release_move_conflicts 记账
        self._banner_pending = None
        self._banner_shown_text = None

    def _game_parked(self):
        return getattr(self, "_parked", False)

    def _in_vertical_motion(self):
        return getattr(self, "_vertical", False)

    def _set_b_lock_enabled(self, on, why=''):
        self.lock_calls.append((bool(on), why))
        self._b_lock_enabled = bool(on)

    def _stop_all(self, reason=''):
        self.stop_calls.append(reason)
        self._running = False

    def _mchk_load_tpl(self):
        return self._mchk_tpl

    def _add_log(self, msg):
        self.log_panel.append(msg)

    def _ulog(self, kind, msg, key=None, color=None, ttl_ms=5000):
        self.log_ulog.append((kind, msg, key))

    def _play_alert(self, count=5):
        self.log_alert.append(count)

    def _show_lost_banner(self, text):
        self.log_banner.append(text)
        self._banner_pending = text
        self._banner_shown_text = text   # 模拟投递后主线程已上屏

    def _hide_lost_banner(self):
        self.log_hide_banner.append(True)
        self._banner_pending = None
        self._banner_shown_text = None

    def _stop_alert(self):
        self.log_stop_alert.append(True)

    def _release_atk_hold(self, force=False):
        self.hold_released.append(force)

    def _release_move_conflicts(self):
        self.move_released.append(True)


class FakeTime(object):
    def __init__(self):
        self.t = 1000.0

    def time(self):
        return self.t


# 命名空间: 被测方法用到的全局全部给真的(常量从盘上源码抠值, cv2 用假打分器)
ns = {}
src_all = open(SRC, encoding="utf-8").read()


def grab_const(name):
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tg in node.targets:
                if isinstance(tg, ast.Name) and tg.id == name:
                    return ast.literal_eval(node.value)
    raise KeyError(name)


class FakeCv2(object):
    """matchTemplate 假打分: 分数由 cv2f.score 控制, minMaxLoc 原样返回。"""
    TM_CCOEFF_NORMED = 1

    def __init__(self):
        self.score = 0.9

    def matchTemplate(self, sub, tpl, meth):
        class R(object):
            pass
        r = R()
        r._s = self.score
        return r

    def minMaxLoc(self, r):
        return (0.0, r._s)   # (min, max) → tick 取 [1]


cv2f = FakeCv2()
import numpy as np

ns.update({
    "time": FakeTime(), "cv2": cv2f, "np": np, "getattr": getattr, "int": int,
    "float": float, "str": str, "bool": bool, "os": os, "_debug_log": lambda *a, **k: None,
    "ALARM_THR": grab_const("ALARM_THR"), "MCHK_INTERVAL_S": grab_const("MCHK_INTERVAL_S"),
    "MCHK_MISS_MAX": grab_const("MCHK_MISS_MAX"), "MCHK_SEARCH_PAD": grab_const("MCHK_SEARCH_PAD"),
})
print("常量实读: ALARM_THR=%s 周期=%ss 连丢=%s 外扩=%spx" % (
    ns["ALARM_THR"], ns["MCHK_INTERVAL_S"], ns["MCHK_MISS_MAX"], ns["MCHK_SEARCH_PAD"]))
ck((ns["MCHK_INTERVAL_S"], ns["MCHK_MISS_MAX"], ns["MCHK_SEARCH_PAD"]) == (0.5, 2, 10),
   "口径=500ms/连丢2/外扩10 与用户拍板一致")

for n in NEED:
    fn = found[n]
    fn.decorator_list = []
    mod = ast.Module(body=[fn], type_ignores=[])
    exec(compile(mod, SRC, "exec"), ns)
tick = ns["_mchk_tick"]
trig = ns["_mchk_trigger"]
rel = ns["_mchk_release"]
blk = ns["_mchk_relock_blocked"]
# 真类里互相是 self.xxx 调——假 self 按真类方式把四方法全挂上(同绑定语义)
FakeSelf._mchk_tick = tick
FakeSelf._mchk_trigger = trig
FakeSelf._mchk_release = rel
FakeSelf._mchk_relock_blocked = blk

# 真帧: roi(0,0,100,80) tpl 60x80 → 需 frame≥80x100
fr = np.zeros((80, 100, 3), dtype=np.uint8)


def step(s, score, dt=0.6):
    ns["time"].t += dt
    cv2f.score = score
    tick(s)


# A 命中不报不碰锁
s = FakeSelf(); s._latest_frame = fr
step(s, 0.90)
ck(s._mchk_miss == 0 and not s.stop_calls and not s.lock_calls, "A 命中(0.90)→连丢0 不报 不碰锁")

# B 连丢2次→报警四件套+关锁,不停运行
step(s, 0.30)
ck(s._mchk_miss == 1 and not s.lock_calls, "B1 第1次找不到→不报(连丢=1)")
step(s, 0.20)
ck(len(s.lock_calls) == 1 and s.lock_calls[0][0] is False and s._b_lock_enabled is False,
   "B2 第2次连续找不到→关B锁(打怪/锁怪决策侧;移动侧闸在主循环,见接线卷⑤静态断言)")
ck(not s.stop_calls and s._running is True, "B2b ★全程没碰 _stop_all,运行旗原样=不停运行(2026-11-26修订核心)")
ck(s.log_alert and s.log_alert[0] == 8, "B3 报警音8遍")
ck(s.log_ulog and s.log_ulog[0][0] == '异常' and s.log_ulog[0][2] == 'mchk|lost',
   "B4 异常日志一条(key=mchk|lost)")
ck(len(s.log_panel) >= 1 and "停打怪/锁怪/巡路/巡游/拉回" in s.log_panel[0],
   "B5 面板日志已打且口径=停主线动作链(2026-11-26口径2)")
ck(len(s.log_banner) == 1 and "地图报警" in s.log_banner[0], "B6 屏上横幅一条")
ck(s._mchk_watch is True and s._mchk_lock_was is True, "B7 进守卫+记开关原值(原本开着→归我们恢复)")

# C 守卫中仍丢: 不重响 + 每轮幂等重述关锁(防收口误开)
step(s, 0.10)
ck(len(s.log_alert) == 1 and len(s.lock_calls) == 2 and s.lock_calls[1][0] is False,
   "C 守卫中仍丢→不重响,当轮重述关锁")
# 模拟休息回fighting把锁误开回 → 守卫重述必须拍回去
s._b_lock_enabled = True
step(s, 0.10)
ck(s._b_lock_enabled is False, "C2 收口误开回→守卫500ms内重述拍回关(打怪不会在图丢失时偷跑)")

# D 找回→解除(静音+销横幅+开回锁)→再丢2次报第2轮
step(s, 0.88)
ck(s._mchk_watch is False and len(s.log_stop_alert) == 1 and len(s.log_hide_banner) == 1,
   "D1 找回→解除: 静音+销横幅")
ck(s.lock_calls[-1][0] is True and s._b_lock_enabled is True, "D2 解除当刻开回B锁=恢复主线打怪")
ck(any("解除" in m for m in s.log_panel), "D3 解除有面板留痕")
ns["time"].t += 31.0
step(s, 0.2)
ck(len(s.log_alert) == 1, "D4 找回后再丢第1次→不报")
step(s, 0.2)
ck(len(s.log_alert) == 2 and not s.stop_calls, "D5 再连丢2次→报第2轮(全程仍不停运行)")

# D9 未跑主线(定稿1): 残账清零+整段不比对
g = FakeSelf(); g._latest_frame = fr
g._running = False
g._mchk_miss = 1
g._mchk_fired_t = ns["time"].t
step(g, 0.2)
ck(g._mchk_last_score == -1.0, "D9.1 未跑主线→根本没比对(分未被刷新)")
ck(g._mchk_miss == 0 and g._mchk_fired_t == 0.0 and not g.lock_calls,
   "D9.2 未跑主线→残账清零,不碰锁,重开=全新一轮")

# D9b 守卫中手动停止→当刻解除作废(铃/横幅不留挂)
g._mchk_watch = True
g._mchk_lock_was = True
g._b_lock_enabled = False
step(g, 0.2)
ck(g._mchk_watch is False and len(g.log_stop_alert) >= 1 and g.lock_calls and g.lock_calls[-1][0] is True,
   "D9b 守卫中停止运行→解除: 静音+开回锁(下轮重新点开始=全新一轮)")

# E 各种"比不了"不计不报
e = FakeSelf(); e._latest_frame = fr; e._mchk_enabled = False
step(e, 0.1); ck(e._mchk_miss == 0 and not e.lock_calls, "E1 未勾选→不比不计")
e2 = FakeSelf(); e2._latest_frame = fr; e2._mchk_roi = None
step(e2, 0.1); ck(e2._mchk_miss == 0 and not e2.lock_calls, "E2 未截图(无roi)→不比不计")
e3 = FakeSelf(); e3._latest_frame = fr; e3._parked = True
step(e3, 0.1); ck(e3._mchk_miss == 0 and not e3.lock_calls, "E3 游戏最小化→不比不计(不误报关键)")
e4 = FakeSelf(); e4._latest_frame = None
step(e4, 0.1); ck(e4._mchk_miss == 0 and not e4.lock_calls, "E4 抓不到帧→不比不计")
e5 = FakeSelf(); e5._latest_frame = np.zeros((50, 60, 3), dtype=np.uint8)
step(e5, 0.1); ck(e5._mchk_miss == 0 and not e5.lock_calls, "E5 识别范围越窗→不比不计")

# E6 原地运行=非主线(用户"我说的是主线这边",原地封存不干涉)
e6 = FakeSelf(); e6._latest_frame = fr
e6._running = True; e6._inplace_running = True
step(e6, 0.1)
ck(e6._mchk_last_score == -1.0 and not e6.lock_calls, "E6 原地模式→不比不计不碰B锁(原地打怪不读该闸,也不该被停)")

# E0 守卫中被关勾→兜底解除,守卫不悬挂
h = FakeSelf(); h._latest_frame = fr
step(h, 0.2); step(h, 0.2)
ck(h._mchk_watch is True and len(h.lock_calls) == 1, "E0.1 先正常报一轮进守卫")
h._mchk_enabled = False
step(h, 0.2)
ck(h._mchk_watch is False and len(h.log_stop_alert) == 1 and h.lock_calls[-1][0] is True,
   "E0.2 关勾兜底→解除+开回锁,守卫不悬挂")

# F 触发前用户本来就没开锁→解除不越权开回(防覆盖用户设置)
k = FakeSelf(); k._latest_frame = fr
k._b_lock_enabled = False
step(k, 0.2); step(k, 0.2)                    # 报一轮(关锁,was=原本False)
ck(k._mchk_lock_was is False, "F1 was记的是原值False(不冒领恢复责任)")
step(k, 0.9)                                   # 找回→解除
ck(not k.lock_calls or k.lock_calls[-1][0] is False, "F2 解除时不越权开B锁(用户设置原样)")

# G 解除瞬间被爬梯占用→挂账,下轮无占用补开
m = FakeSelf(); m._latest_frame = fr
step(m, 0.2); step(m, 0.2)                    # 报一轮进守卫
m._vertical = True                             # 模拟正好在爬梯段
step(m, 0.9)                                   # 找回→解除
ck(m._mchk_relock_pending is True and m._b_lock_enabled is False,
   "G1 爬梯占用→解除不硬开(守独占纪律),挂账待补")
m._vertical = False
step(m, 0.9)                                   # 下轮tick首行先补账
ck(m._mchk_relock_pending is False and m._b_lock_enabled is True,
   "G2 占用解除→tick幂等补开锁,绝不留'报警解了锁还关着'静默停摆")

# H 口径2: 触发瞬间抬一次按住键(先停按住账再战斗套+巡路套一起抬, 基点挽回介入体44834~44836同款),
#    垂直段让路不碰梯键(爬梯键权归梯状态机); 守卫重述只关锁不重复抬键
t1 = FakeSelf(); t1._latest_frame = fr
step(t1, 0.2); step(t1, 0.2)
ck(t1.hold_released == [True] and len(t1.move_released) == 1 and t1._mv_reason == '地图报警',
   "H1 平地触发→停按住账+两套方向键一起抬(人先站住, 此后不发新键由主线闸保证)")
t2 = FakeSelf(); t2._latest_frame = fr; t2._vertical = True
step(t2, 0.2); step(t2, 0.2)
ck(not t2.hold_released and not t2.move_released and t2._mchk_watch is True and not t2.stop_calls,
   "H2 垂直段(爬梯中)触发→绝不抬梯/巡路键(防挂梯), 报警/守卫/关锁照常且不停运行")
t3 = FakeSelf(); t3._latest_frame = fr
step(t3, 0.2); step(t3, 0.2)
_n = len(t3.hold_released)
step(t3, 0.1)
ck(len(t3.hold_released) == _n and len(t3.lock_calls) == 2,
   "H3 守卫中仍丢→幂等重述关锁(2次),不重复抬键(抬键=触发一次性动作)")

print("----")
if fails:
    print("共 %d 项 FAIL" % len(fails))
    sys.exit(1)
print("L2 全绿: 地图报警后端状态机(真码·20261126修订口径) 全通过")
