# -*- coding: utf-8 -*-
"""L2 真身验证: 2026-11-25「原地打怪」两笔改动。

钉四件事(全用真实代码/真实 json, 不喂假数据):
  T1 _start_inplace 里确实整体引用了现成的 self._role_dir.start() (AST 真身)
  T2 只引用不改内部: role_direction.py 一字未动 + 主线那两个现成 start() 调用点仍在原函数里
  T3 引用的是能出值的活口: 真身单例 start() 幂等(两次仍一根线程)且 value 可读、stop() 收得干净
  T4 改点2 的触发条件在现网真实成立: _inplace_pf_by_num 用真 data 文件返回 None,
     且新增日志分支确实挂在 `_pf is None` 这个条件上(不会在有台时乱刷)

跑法: G:\\conda\\envs\\yolo26\\python.exe _dev\\_t_inplace_fix_l2.py
"""
import ast
import io
import json
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

P = F = 0


def chk(name, ok, info=""):
    global P, F
    P += int(bool(ok))
    F += int(not bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + ("  | " + str(info) if info else ""))


def read(p):
    return io.open(os.path.join(_ROOT, p), encoding="utf-8").read()


dt = read("dt_main.py")
tree = ast.parse(dt)


def fn(name):
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    return None


def self_calls(f):
    out = []
    for n in ast.walk(f):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            recv = n.func.value
            if isinstance(recv, ast.Attribute) and isinstance(recv.value, ast.Name) \
                    and recv.value.id == "self":
                out.append("%s.%s" % (recv.attr, n.func.attr))
            elif isinstance(recv, ast.Name):
                out.append("%s()" % n.func.attr)
    return out


# ---------- T1 ----------
si = fn("_start_inplace")
chk("T1a _start_inplace 存在", si is not None, si.lineno if si else None)
chk("T1b 引用现成 self._role_dir.start()", "_role_dir.start" in self_calls(si),
    sorted(set(self_calls(si) if si else []))[:0] or "见下行")
# 位置必须在三根闸落定之后(不与 _running/_inplace_running 置位抢顺序)
_lines = dt.splitlines()
_i_run = [i for i in range(si.lineno, si.end_lineno + 1)
          if "_inplace_running = True" in _lines[i - 1]][0]
_i_start = [i for i in range(si.lineno, si.end_lineno + 1)
            if "self._role_dir.start()" in _lines[i - 1]][0]
chk("T1c 起线程在 self._inplace_running=True 之后(闸全开再放线程)", _i_start > _i_run,
    "闸@%d start@%d" % (_i_run, _i_start))
chk("T1d 有 try 包裹(不让方向线程异常打断启动)",
    any(isinstance(n, ast.Try) and any(
        isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
        and c.func.attr == "start" and isinstance(c.func.value, ast.Attribute)
        and c.func.value.attr == "_role_dir"
        for st in n.body for c in ast.walk(st)) for n in ast.walk(si)))

# ---------- T2 ----------
rd = read("role_direction.py")
chk("T2a role_direction.py 内部未被本轮改动(封条 11-21)",
    "self.value = 0" in rd and "def _decide" in rd and "def start" in rd,
    "行数=%d" % len(rd.splitlines()))
sr = fn("_start_random")
ct = fn("_combat_tick")
chk("T2b 主线现成 start() 两处仍在(没被搬走/没被删)",
    "_role_dir.start" in self_calls(sr) and "_role_dir.start" in self_calls(ct))
# 本轮 diff 只落在原地函数体内
imp = [n for n in ast.walk(tree)
       if isinstance(n, ast.FunctionDef) and "inplace" in n.name]
span = set()
for f in imp:
    span.update(range(f.lineno, f.end_lineno + 1))
hunks = []
import subprocess
for ln in subprocess.run(["git", "-C", _ROOT, "diff", "-U0", "dt_main.py"],
                         capture_output=True, text=True).stdout.splitlines():
    if ln.startswith("@@"):
        seg = ln.split()[1]           # -a,b
        a = int(seg.lstrip("-").split(",")[0])
        hunks.append(a)
chk("T2c 每个 hunk 起点都落在原地系函数体内(主线正文零改动)",
    all(h in span for h in hunks), hunks)

# ---------- T3: 真身单例可用 ----------
import role_direction as rd_mod

sh = rd_mod.get_shared()
sh2 = rd_mod.get_shared()
chk("T3a get_shared 进程级单例(原地拿的是同一个对象)", sh is sh2)
sh.start()
alive1 = bool(getattr(sh, "_thread", None) and sh._thread.is_alive())
sh.start()                                     # 幂等: 原地启动口每帧/重复点都不该造第二根
alive2 = bool(getattr(sh, "_thread", None) and sh._thread.is_alive())
chk("T3b start() 起线程且二次幂等(不造第二根)", alive1 and alive2
    and sh._thread is not None, "首次活=%s 再调活=%s" % (alive1, alive2))
_v = getattr(sh, "value", "NO_ATTR")
chk("T3c value 可读(出手口就是读它)", isinstance(_v, int), "value=%r 线程活=%s" % (_v, sh._thread.is_alive()))
sh.stop()
chk("T3d stop() 收得干净(不留僵尸线程)", not sh._thread.is_alive() if sh._thread else True)
# 值域闭合: _inplace_cast 是拿 value 和怪侧(±1)比, 若模块哪天出 ±2/8方向, 比不中=反复转身不出手
_dec = None
for n in ast.walk(ast.parse(rd)):
    if isinstance(n, ast.FunctionDef) and n.name == "_decide":
        _dec = n
        break
_args = set()
for n in ast.walk(_dec):
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "_out":
        a = n.args[0] if n.args else None
        _args.add(a.id if isinstance(a, ast.Name)
                  else a.attr if isinstance(a, ast.Attribute)
                  else str(getattr(a, "value", a)))
chk("T3e _decide 出值只可能来自 fdir/kdir/memory/0(值域闭合, 不会冒出第三种朝向)",
    _args <= {"fdir", "kdir", "memory", "0"}, sorted(_args))

# ---------- T4: 改点2 触发条件现网真实成立 + 分支挂在对的条件上 ----------
import dt_main as dm

rec_cls = dm.MinimapRouteRecorder


class Stub(object):
    _inplace_pf_by_num = rec_cls._inplace_pf_by_num


s = Stub()
cur = json.loads(read(os.path.join("data", "plans.json").replace("\\", os.sep)))["current_id"]
pf_file = os.path.join("data", "%s_platforms.json" % cur)
if not os.path.exists(os.path.join(_ROOT, pf_file)):
    pf_file = os.path.join("data", "%s.json" % cur)
plats = json.loads(read(pf_file))
s.platforms = plats if isinstance(plats, list) else plats.get("platforms", [])
cfg = json.loads(read(os.path.join("data", "inplace_settings.json").replace("\\", os.sep)))
num = cfg["groups"][0]["char_pf"]
got = s._inplace_pf_by_num(num)
# ★[2026-11-25 用户改判]台子是活的(录了删/删了录),旧台号查不到=正常不生效,不是bug,不许为它加告警。
#   所以这里只验「换算口径 UI 与后端一致」+「改点2的告警已拆干净、回到实装原状」。
one = s._inplace_pf_by_num(1)
chk("T4a 换算口径正常:面板列出的 1 号台后端查得到(UI 也是 id+1,同口径)", isinstance(one, dict),
    "1号台=%r" % (one,))
chk("T4b 旧台号失效属正常:查不到就不介入,程序不崩", got is None or isinstance(got, dict),
    "方案=%s 台数=%d char_pf=%s 结果=%r" % (cur, len(s.platforms), num, got))
ht = fn("_inplace_hold_tick")
src_h = ast.get_source_segment(dt, ht) or ""
chk("T4c 改点2已拆:『掉台归位不介入』告警文案不存在", "掉台归位不介入" not in src_h)
chk("T4d 改点2已拆:无限频字段 _inplace_nopf_log_t 残留", "_inplace_nopf_log_t" not in src_h)
chk("T4e 11-05 实装原判定闸完好(_pf is not None 仍在=台号无效整段安静跳过)",
    "if _mmp is not None and _mmp[1] is not None and _pf is not None:" in src_h)
i_fj = src_h.find("_inplace_falljump_tick")
i_gate = src_h.find("if _mmp is not None and _mmp[1] is not None and _pf is not None:")
i_start = src_h.find("_inplace_falljump_start")
chk("T4f 掉台三步顺序未动:归位跳独占→原判定闸→触发归位", -1 < i_fj < i_gate < i_start,
    "tick@%d gate@%d start@%d" % (i_fj, i_gate, i_start))

# ===== T5 吞口补限频留痕(2026-11-25 用户「只补22」; 逐处读上下文后实证拆成真动作12处, 日志口10处不动) =====
import re as _re
K5 = ['falljump_center_x', 'falljump_start_hold', 'falljump_release_pre', 'falljump_release_a',
      'falljump_run_hold', 'falljump_release_b', 'falljump_center_hold', 'mvstart_release_narrow',
      'mvstart_narrow_block', 'mvstart_release_norm', 'mvstep_release_back', 'mvstep_release_end',
      'inplace_cast_reface']
_dl = dt.splitlines()


def sw_all(txt, lo, hi):
    T = txt.splitlines()
    return sum(1 for i in range(lo, min(hi, len(T)))
               if _re.match(r"^\s*except Exception:\s*$", T[i - 1]) and _re.match(r"^\s*pass\s*$", T[i]))


# ★全部改绝对口径: 上一版两条"相对 HEAD 差值"断言在主线会话提交后立刻失真(本日实测被带红一次),
#   防线若依赖工作树干净度就等于没有, 故只断言当前代码自身状态。
_c5 = [dt.count("吞口|" + k) for k in K5]
chk("T5a 13 个吞口 key 各恰好 1 个(无漏无重)", all(c == 1 for c in _c5), _c5)
chk("T5b 吞口 key 总数 = 13", dt.count("吞口|") == 13, dt.count("吞口|"))

_sw_c = sw_all(dt, 10225, 12760)
chk("T5c 原地段(10225-12760)裸 except:pass = 51(基线 64 - 13)", _sw_c == 51, _sw_c)

_nk = [i for i in range(10200, min(12800, len(_dl)))
       if _re.match(r"^\s*except Exception as _e:\s*$", _dl[i - 1])
       and "self._ulog('异常'" not in _dl[i]]
_mine_shape = [i for i in range(10200, min(12800, len(_dl)))
               if _re.match(r"^\s*except Exception as _e:\s*$", _dl[i - 1])
               and "self._ulog('异常'" in _dl[i]]
chk("T5d 13 处形状正确(as _e 紧跟 _ulog('异常') 出口)", len(_mine_shape) == 13, len(_mine_shape))

_ld = [i for i in range(10200, min(12800, len(_dl))) if "吞口|" in _dl[i - 1]]
chk("T5e 13 处留痕全落在原地系函数体内(没越界主线)",
    len(_ld) == 13 and all(p in span for p in _ld), _ld)

_ac = dict((a, dt.count(a)) for a in
           ("_hold_combat_key(", "_release_combat_move()", "_press_game_key(", "_inplace_release_atk_keys()"))
chk("T5f 发键/松键动作调用数不低于既有下限(补留痕没吃掉动作)",
    _ac["_hold_combat_key("] >= 17 and _ac["_release_combat_move()"] >= 61
    and _ac["_press_game_key("] >= 34 and _ac["_inplace_release_atk_keys()"] >= 7, sorted(_ac.items()))

_blk = [i for i in _ld if any("_log_t" in x for x in _dl[max(0, i - 4):i])]
chk("T5g 13 处均未自带限频时间戳字段(限频交给 logger_hub, 口径唯一)", not _blk, _blk)

# 挂账留证(整块判据已核: 27 处 as _e 全部引用 _e, 真静默 0 处; 差异只剩出口不同)
chk("T5h 挂账: 既有 14 处走 _debug_log(落文件/不限频/不进面板异常栏), 本轮 13 处走 _ulog('异常')(限频+异常栏) —— 两套出口待用户定夺",
    len(_nk) == 14 and len(_mine_shape) == 13, (len(_nk), len(_mine_shape)))

print("\n==== %s (pass=%d fail=%d) ====" % ("ALL PASS" if F == 0 else "%d FAIL" % F, P, F))
sys.exit(0 if F == 0 else 1)
