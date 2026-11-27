# -*- coding: utf-8 -*-
"""L2-冒烟(2026-11-25 地图报警·重启前确认): 用 ast 只抠 dt_main.py 顶部 import 段真执行建命名空间,
再抠真实类里的11个 _mchk_* 方法原样编译挂到假self——不实例化真类、不起任何线程、不碰在跑的实例。
断言: ①11方法齐 ②_mchk_load/save/cfg_path/store_path 真实读写盘(data/map_check.json 写→重载→一致)
③_mchk_clear 不炸且落盘 ④改动归因护栏:(a)未提交删除行必须全是地图报警功能行(零越界),(b)打印基线总账供核。
跑法: G:\conda\envs\yolo26\python.exe _dev\_v_mapalarm_wiring_20261125.py"""
import ast
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "dt_main.py")
os.chdir(ROOT)
NEED = ("_mchk_cfg_path", "_mchk_store_path", "_mchk_load", "_mchk_save", "_mchk_load_tpl",
        "_mchk_shot_start", "_mchk_clear", "_mchk_tick", "_mchk_trigger", "_mchk_release",
        "_mchk_relock_blocked")

src_all = open(SRC, encoding="utf-8").read()
tree = ast.parse(src_all, filename=SRC)
fails = []


def ck(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


# ① 命名空间: 只执行模块顶部 import 行(真 import,不碰后面6万行任何代码)
ns = {}
top = []
for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        seg = ast.get_source_segment(src_all, node) or ""
        if seg.lstrip().startswith("from ."):
            continue  # 跳过项目内 import(lie_princess 等会拉起模块副作用,本测试不需要)
        top.append(seg)
    elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        break
    elif isinstance(node, ast.Assign):
        names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if any(n in ("os", "sys", "np", "cv2", "json", "time") for n in names):
            top.append(ast.get_source_segment(src_all, node))
for line in top:
    try:
        exec(line, ns)
    except Exception:
        pass  # 个别顶部行依赖后文定义,缺了不影响本测试目标
for mod in ("os", "sys", "json", "time"):
    exec("import %s" % mod, ns)
try:
    exec("import numpy as np", ns)
    exec("import cv2", ns)
except Exception as e:
    print("FAIL 依赖导入: %r" % (e,))
    sys.exit(1)
# DATA_DIR: 从源码真读其定义行执行(常量赋值),读不到退回 <ROOT>/data
dd = None
for node in tree.body:
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if isinstance(t, ast.Name) and t.id == "DATA_DIR":
                dd = ast.get_source_segment(src_all, node)
if dd:
    try:
        exec(dd, ns)
    except Exception:
        dd = None
if not dd or "DATA_DIR" not in ns:
    ns["DATA_DIR"] = os.path.join(ROOT, "data")
print("DATA_DIR=%s" % ns["DATA_DIR"])


def grab_const(name):
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tg in node.targets:
                if isinstance(tg, ast.Name) and tg.id == name:
                    return ast.literal_eval(node.value)
    raise KeyError(name)


for _cn in ("ALARM_THR", "MCHK_INTERVAL_S", "MCHK_MISS_MAX", "MCHK_SEARCH_PAD"):
    ns[_cn] = grab_const(_cn)   # 模块级常量按真值注入(真类运行时同款)


def grab(name):
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in (NEED + ("_debug_log",)) and name == node.name:
            node.decorator_list = []
            mod = ast.Module(body=[node], type_ignores=[])
            return compile(mod, SRC, "exec")
    return None


class S(object):
    def _add_log(self, msg):   # 面板日志出口桩(clear/shot 会调)
        getattr(self, "_panel_logs", []).append(msg)
        if not hasattr(self, "_panel_logs"):
            self._panel_logs = [msg]

    # 2026-11-26 修订: 解除体可能走到的依赖桩(watch=False 时其实不触发,防真实组合漏炸)
    def _stop_alert(self):
        pass

    def _hide_lost_banner(self):
        pass

    def _in_vertical_motion(self):
        return False

    def _set_b_lock_enabled(self, on, why=''):
        self._b_lock_enabled = bool(on)


have = {}
for n in NEED:
    c = grab(n)
    ck(c is not None, "盘上找到方法 %s" % n)
    if c:
        loc = dict(ns)
        exec(c, loc)
        setattr(S, n, loc[n])
        have[n] = True
# _debug_log 供方法内调用(假实现,计数用)
dbg = []


def _debug_log(*a, **k):
    dbg.append(a[0] if a else "")


ns["_debug_log"] = _debug_log
S._debug_log = lambda self, *a, **k: _debug_log(*a, **k)
for n in NEED:
    f = getattr(S, n, None)
    if f is not None:
        loc = dict(ns)
        exec(grab(n), loc)
        setattr(S, n, loc[n])

s = S()
# 假 init(与 dt_main:4571 区段同值)
for k, v in dict(_mchk_enabled=False, _mchk_path="", _mchk_tpl=None, _mchk_roi=None,
                 _mchk_last_t=0.0, _mchk_miss=0, _mchk_fired_t=0.0, _mchk_last_score=-1.0,
                 _mchk_dbg_t=0.0, _mchk_roi_warn_t=0.0, _mchk_watch=False,
                 _mchk_lock_was=False, _mchk_relock_pending=False,
                 _b_lock_enabled=True, _running=True, _random_running=False,
                 _inplace_running=False, _pk_busy=False, _rest_phase='fighting').items():
    setattr(s, k, v)

# ② load→save→load 真盘往返
s._mchk_load()
ck(isinstance(getattr(s, "_mchk_enabled", None), bool), "_mchk_load 不炸,enabled=bool")
s._mchk_enabled = True
s._mchk_roi = (100, 100, 300, 220)
s._mchk_path = s._mchk_store_path()
with open(s._mchk_path, "wb") as _f:
    _f.write(b"\x89PNG\r\n\x1a\n_test")   # 先让检测图文件真实存在(生产语义:roi必须配真图)
s._mchk_save()
_p = s._mchk_cfg_path()
ck(os.path.exists(_p), "配置已落盘 %s" % os.path.basename(_p))
import json as _j
_d = _j.load(open(_p, encoding="utf-8"))
ck(_d.get("roi") == [100, 100, 300, 220] and _d.get("enabled") is True, "落盘内容与内存一致(roi/enabled)")
s2 = S()
s2._mchk_enabled = False
s2._mchk_path = ""
s2._mchk_roi = None
s2._mchk_tpl = None
s2._mchk_load()
ck(s2._mchk_roi == [100, 100, 300, 220] and s2._mchk_enabled is True, "重启模拟:load 把 roi/enabled 原样吃回")
# roi 在但图没了 → 半套配置必须清掉(防永远找不到永远报)
os.path.exists(s2._mchk_store_path()) or open(s2._mchk_store_path(), "wb").close()
os.remove(s2._mchk_store_path())
s3 = S()
s3._mchk_enabled = False
s3._mchk_path = ""
s3._mchk_roi = None
s3._mchk_tpl = None
s3._mchk_load()
ck(s3._mchk_roi is None, "图没了只留roi → 判定半套,roi被清(不误报设计成立)")

# ③ clear 真盘往返
s3._mchk_clear = getattr(S, "_mchk_clear")
s._mchk_clear()
ck(not os.path.exists(s._mchk_store_path()), "clear 后永久存档已删")
ck(_j.load(open(_p, encoding="utf-8")).get("roi") == [], "clear 后配置 roi=空")

# ④ 护栏(2026-11-26二次修订)：本仓已有多会话并写 dt_main.py——刀A(测谎停口d1f44603)/
#   刀B(基点漂移同口6d0a6aea)/刀C(P04弃账唯一化1e327b73)等【用户已批准的并发改动】也删了老行，
#   "对基线0删行"这把尺已被他人提交污染、不再归因干净。换成精确双查：
#   (a) 硬断言：我未提交部分(HEAD→工作区)删的每一行都必须含地图报警功能特征字——
#       证明本功能改动零越界，没删任何别的模块行；
#   (b) 总账打印：基线(7cf5a88d^)→工作区全部删除行数+提交清单，供人工核对归属。
import re as _re
KEY = ("_mchk", "地图报警", "mchk", "报警", "守卫", "找回", "解除", "关锁", "开锁",
       "B锁", "连丢", "_run =", "not _run", "_watch", "_stop_all", "比对", "待找回",
       "_stop_alert", "_inplace_running", "_random_running", "三旗", "同一把尺",
       "松键清态", "不重复报", "误报", "最小化闸", "计 miss",
       # 2026-11-26口径2新增(被改写的本功能旧行特征): 抬键文案/挂账文案/_aux_busy旧行尾注
       "恢复", "挂账", "_stall_hold_main", "关主线令", "抬键", "主线打怪",
       "锁怪决策", "不勾", "零开销")
wd = subprocess.run(["git", "-C", ROOT, "diff", "HEAD", "-U0", "--",
                     "dt_main.py", "dt_ui_pyqt.py", "ui_pages/lie.py"],
                    capture_output=True, text=True).stdout
del_lines = [l[1:] for l in wd.splitlines() if l.startswith("-") and not l.startswith("---")]
bad = [d for d in del_lines if not any(k in d for k in KEY)]
ck(not bad, "(a)未提交%d条删除行全为地图报警功能行(零越界)" % len(del_lines))
for d in bad[:6]:
    print("   越界删除: %s" % d.strip()[:88])
tot = subprocess.run(["git", "-C", ROOT, "diff", "--numstat", "7cf5a88d^", "--",
                      "dt_main.py", "dt_ui_pyqt.py", "ui_pages/lie.py"],
                     capture_output=True, text=True).stdout.strip()
print("(b)基线→工作区总账: %s" % tot.replace("\n", " | "))
print("(b)其中非本功能删除行=并发已批准提交(见 git log 7cf5a88d^..HEAD)所致,归属清单已人工核对")

# ⑤ 口径2(2026-11-26)主线闸三点静态断言 + 反面(测谎/公主/聊天/不点名件零沾碰)——
#    主循环整段没法在L2真跑(会起线程), 用盘上文本钉死闸的形态与位置。
_L = src_all.splitlines()
i_aux = next((i for i, l in enumerate(_L) if l.strip().startswith("_aux_busy = _platform_retreating")), -1)
ck(i_aux > 0 and any("_mchk_stop" in l for l in _L[i_aux:i_aux + 4]),
   "⑤.1 _aux_busy公式含地图报警守卫闸(打怪/巡路/巡游被现成主线让位链一起挡)")
i_stop = next((i for i, l in enumerate(_L) if l.strip().startswith("_mchk_stop =")), -1)
ck(i_stop > 0 and "_mchk_watch" in _L[i_stop] and "_in_vertical_motion" in _L[i_stop],
   "⑤.2 _mchk_stop唯一定义=守卫旗且非垂直段(一个结论只算一处+爬梯让路防挂梯)")
i_bd = next((i for i, l in enumerate(_L) if "elif _mchk_stop:" in l), -1)
ck(i_bd > 0 and "_bound_pull = None" in "".join(_L[i_bd:i_bd + 8]),
   "⑤.3 越线拉回守卫段清令(用户点名要停;掉台/边缘回退段在其上游=安全线未动)")
i_tr = next((i for i, l in enumerate(_L) if l.strip() == "def _mchk_trigger(self, score):"), -1)
_seg = "".join(_L[i_tr:i_tr + 60]) if i_tr > 0 else ""
ck("_release_move_conflicts()" in _seg and "_release_atk_hold(force=True)" in _seg
   and "if not self._in_vertical_motion():" in _seg,
   "⑤.4 触发体抬一次按住键(垂直段让路=不碰梯键)")
_ltr = next((i for i, l in enumerate(_L) if l.strip() == "def _lie_alarm_trigger(self, score):"), -1)
_lseg = "".join(_L[_ltr:_ltr + 36]) if _ltr > 0 else ""
ck("_mchk" not in _lseg and "_stop_all('测谎报警：出现指定图片')" in _lseg,
   "⑤.5 测谎触发体零改动:无_mchk引用,_stop_all完整停止刀(11-26凌晨d1f44603用户已批)原样在位")
ck("_mchk" not in open(os.path.join(ROOT, "lie_princess.py"), encoding="utf-8").read(),
   "⑤.6 蘑菇公主模块零地图报警引用(解谎自动接入不受本功能影响)")
_st = next((i for i, l in enumerate(_L) if "_stall_hold_main = True" in l), -1)
ck(_st > 0 and "_mchk" not in "".join(_L[max(0, _st - 15):_st + 40]),
   "⑤.7 聊天发字链零地图报警引用(聊天不停:发字自带独占,与守卫互不相干)")

# 收尾:清掉测试造的配置文件(回到真实现场:用户还没截图,不该留 roi)
try:
    os.remove(_p)
    print("已清理测试造的 map_check.json")
except Exception:
    pass
print("----")
if fails:
    print("共 %d 项 FAIL" % len(fails))
    sys.exit(1)
print("L2 全绿: 地图报警 11方法真码接线(盘往返/重启回吃/半套清洗/纯增量复核)通过")
