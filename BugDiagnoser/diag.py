# -*- coding: utf-8 -*-
"""BUG 诊断器（独立程序，只读源码/日志，不 import 任何产品代码）。

它回答两类问题：
  「这个症状的真实原因在哪」→ log（日志循环/目标来回翻）+ locate（日志→发射点→函数→调用方）
  「这段代码为什么会这样」→ owners（写者/守卫矩阵，判驱动权是否唯一）+ wire（死定义/调用不存在的方法）
  「改完有没有弄坏」        → verify（离线回归 + 基线差分）

用法（在 BugDiagnoser 目录下）：
    E:\\conda\\envs\\yolo26\\python.exe diag.py log 掉台归位接管
    E:\\conda\\envs\\yolo26\\python.exe diag.py locate 掉台归位接管
    E:\\conda\\envs\\yolo26\\python.exe diag.py owners _fall_latched
    E:\\conda\\envs\\yolo26\\python.exe diag.py wire
    E:\\conda\\envs\\yolo26\\python.exe diag.py verify
    E:\\conda\\envs\\yolo26\\python.exe diag.py all 掉台归位接管

路径全部来自同目录 config.json；删掉本目录不影响游戏运行。
"""
import argparse
import ast
import hashlib
import io
import json
import os
import re
import sys
import time
import tokenize
import traceback
import types

def app_dir():
    """EXE 打包后，配置/输出跟着 exe 所在目录走，不落进 PyInstaller 临时目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


HERE = app_dir()
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {
    "project_root": r"C:\DeskTools_src",
    "source_files": ["dt_main.py", "roam_mod.py", "roam.py", "roam_legacy.py"],
    "log_file": "debug.log",
}


def load_cfg():
    cfg = dict(DEFAULTS)
    try:
        if os.path.exists(CFG_PATH):
            with open(CFG_PATH, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


CFG = load_cfg()
ROOT = ""
FILES = []
ROAM_FILES = {"roam.py", "roam_mod.py", "roam_legacy.py"}
SRC = {}
LOG = ""


def apply_cfg(cfg=None):
    """把配置应用成运行时全局；界面/EXE 换项目根目录后调用它即可，不用重启进程。"""
    global CFG, ROOT, FILES, LOG
    CFG = dict(DEFAULTS)
    if cfg:
        CFG.update(cfg)
    ROOT = os.path.abspath(CFG.get("project_root") or "")
    FILES = list(CFG.get("source_files") or [])
    if ROOT and ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    LOG = os.path.join(ROOT, CFG.get("log_file") or "debug.log")
    # 换项目/换根目录后解析缓存必须失效
    try:
        globals().get("_CTX_CACHE", {}).clear()
    except Exception:
        pass
    return CFG


apply_cfg(CFG)
OUT = os.path.join(HERE, "out")
try:
    os.makedirs(OUT, exist_ok=True)
except Exception:
    pass
BASELINE = os.path.join(OUT, "baseline.json")
REPORT = os.path.join(OUT, "report.txt")

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


# ---------------------------------------------------------------- 基础设施
def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def file_meta():
    out = []
    for fn in FILES:
        p = os.path.join(ROOT, fn)
        if os.path.exists(p):
            st = os.stat(p)
            out.append((fn, time.strftime("%m-%d %H:%M:%S", time.localtime(st.st_mtime)), st.st_size))
        else:
            out.append((fn, "<缺失>", 0))
    return out


def split_lines(src):
    return src.splitlines(True)


def seg_of(lines, node):
    """按行缓存取节点源码，避免 ast.get_source_segment 的 O(n^2)。"""
    if node is None:
        return ""
    try:
        sl, sc = node.lineno, node.col_offset
        el, ec = node.end_lineno, node.end_col_offset
    except AttributeError:
        return ""
    if sl == el:
        return lines[sl - 1][sc:ec]
    parts = [lines[sl - 1][sc:]]
    parts.extend(lines[sl:el - 1])
    parts.append(lines[el - 1][:ec])
    return "".join(parts)


def norm(s):
    return re.sub(r"\s+", "", s or "")


def val_key(node):
    """轻量取"赋值右值指纹"（不用 seg，避免 O(n^2)）。"""
    if isinstance(node, ast.Constant):
        return ("const", repr(node.value))
    if isinstance(node, ast.Name):
        return ("name", node.id)
    if isinstance(node, ast.Attribute):
        return ("attr", node.attr)
    if isinstance(node, ast.Call):
        f = node.func
        n = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "?")
        return ("call", n, len(node.args))
    if isinstance(node, ast.UnaryOp):
        return ("unary", type(node.op).__name__, val_key(node.operand))
    if isinstance(node, ast.BinOp):
        return ("binop", type(node.op).__name__, val_key(node.left), val_key(node.right))
    return ("expr", type(node).__name__)


def func_ranges(tree):
    """[(start, end, name, class)]，按行号排序，用于"某行属于哪个函数/类"。"""
    out = []

    def walk(node, cls=None):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, ast.ClassDef):
                walk(ch, ch.name)
            elif isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append((ch.lineno, ch.end_lineno, ch.name, cls))
                walk(ch, cls)
            else:
                walk(ch, cls)

    walk(tree, None)
    out.sort()
    return out


def enclosing(ranges, ln):
    best = None
    for s, e, name, cls in ranges:
        if s <= ln <= e:
            if best is None or (e - s) < (best[1] - best[0]):
                best = (s, e, name, cls)
    return best


# ---------------------------------------------------------------- scan（分级体检）
def cmd_scan(srcs, trees, ranges, emit):
    r1, r2, r3, r4, r5 = [], [], [], [], []

    for fn, tree in trees.items():
        lines = split_lines(srcs[fn])

        # 规则1 重复赋值（同函数内 同一 self.X 同值 >=2 次；跨分支=P1，同分支=P2 噪声）
        parents = {}
        for p in ast.walk(tree):
            for ch in ast.iter_child_nodes(p):
                parents[ch] = p

        def branch_sig(node):
            cur = node
            while cur is not None:
                p = parents.get(cur)
                if p is None:
                    return ("root", 0)
                if isinstance(p, (ast.If, ast.Try, ast.For, ast.While, ast.With)):
                    return (type(p).__name__, p.lineno)
                if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return ("func", p.lineno)
                cur = p
            return ("root", 0)

        buckets = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                        fr = enclosing(ranges[fn], node.lineno)
                        fname = ((fr[3] + ".") if fr and fr[3] else "") + (fr[2] if fr else "<module>")
                        buckets.setdefault((fname, t.attr, val_key(node.value)), []).append(node)
        for (fname, attr, vk), nodes in buckets.items():
            if len(nodes) >= 2:
                sigs = set(branch_sig(n) for n in nodes)
                cross = len(sigs) > 1
                grade = "P2"          # 规则1 在本项目噪声率极高（几百个状态标志都会多处置位），只作参考
                lns = sorted(n.lineno for n in nodes)
                tag = "跨分支" if cross else "同分支(多为分段初始化)"
                r1.append((grade, fn, lns[0], "%s = %r（%s 内同值重复 %d 次·%s，行 %s）"
                           % (attr, vk[1] if len(vk) > 1 else vk[0], fname, len(lns), tag, lns[:6])))

        # 规则2 重复逻辑子条件（BoolOp 里同一子表达式出现 >=2 次）
        for node in ast.walk(tree):
            if isinstance(node, ast.BoolOp) and len(node.values) >= 2:
                segs = [norm(seg_of(lines, v)) for v in node.values]
                for s in segs:
                    if s and segs.count(s) >= 2:
                        r2.append(("P0", fn, node.lineno, s[:100]))
                        break

        # 规则4 永假标志（只见 =False，从无 =True；另有非常量赋值/没人读 → 降为 P2）
        false_attrs, true_attrs, nonconst_attrs, read_count = set(), set(), set(), {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                        if isinstance(node.value, ast.Constant) and node.value.value is False:
                            false_attrs.add(t.attr)
                        elif isinstance(node.value, ast.Constant) and node.value.value is True:
                            true_attrs.add(t.attr)
                        else:
                            nonconst_attrs.add(t.attr)
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
                read_count[node.attr] = read_count.get(node.attr, 0) + 1
        for attr in sorted(false_attrs - true_attrs):
            lns = [n.lineno for n in ast.walk(tree)
                   if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
                   and n.value.value is False
                   and any(isinstance(t, ast.Attribute) and t.attr == attr for t in n.targets)]
            reads = read_count.get(attr, 0)
            flags = []
            if attr in nonconst_attrs:
                flags.append("另有非常量赋值")
            if reads == 0:
                flags.append("无人读取")
            grade = "P1" if (not flags) else "P2"
            suffix = ("（%s，可能不是永假）" % "、".join(flags)) if flags else ""
            r4.append((grade, fn, lns[0], "%s 只见过 =False（%s），从无 =True%s" % (attr, lns[:5], suffix)))

        # 规则5 吞异常（except 体只有 pass）
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                body = [b for b in node.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant))]
                if len(body) == 1 and isinstance(body[0], ast.Pass):
                    grade = "P0" if fn in ROAM_FILES else "P1"
                    r5.append((grade, fn, node.lineno, "except: pass（吞异常，第八节第5条禁区）"))

    # 规则3 死代码（roam 文件里"定义 1 次 + 全项目 NAME 引用 0 次"）
    ids = {}
    for fn in FILES:
        if fn not in srcs:
            continue
        c = {}
        try:
            for tok in tokenize.generate_tokens(io.StringIO(srcs[fn]).readline):
                if tok.type == tokenize.NAME:
                    c[tok.string] = c.get(tok.string, 0) + 1
        except Exception:
            pass
        ids[fn] = c
    total_names = {}
    for fn, c in ids.items():
        for k, v in c.items():
            total_names[k] = total_names.get(k, 0) + v
    for fn in ROAM_FILES:
        if fn not in trees:
            continue
        for node in ast.walk(trees[fn]):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if total_names.get(node.name, 0) <= 1 and not node.name.startswith("__"):
                    r3.append(("P0", fn, node.lineno, "%s（定义即零引用：定义了没人调）" % node.name))

    groups = [
        ("规则3 死接线/死代码（P0）", [x for x in r3]),
        ("规则2 重复逻辑子条件（P0）", r2),
        ("规则5 吞异常（roam 文件 P0 / 其余 P1）", r5),
        ("规则4 永假标志（P1，可能误报）", r4),
        ("规则1 重复赋值（P2 仅参考，本项目噪声高，不当缺陷）", r1),
    ]
    total = sum(len(x) for _, x in groups)
    emit("")
    emit("=" * 70)
    emit("结构体检（分级：P0=强证据 · P1=需确认 · P2=噪声）合计 %d 条" % total)
    emit("=" * 70)
    emit("  P0=%d  P1=%d  P2=%d" % (
        sum(1 for _, xs in groups for g, *_ in xs if g == "P0"),
        sum(1 for _, xs in groups for g, *_ in xs if g == "P1"),
        sum(1 for _, xs in groups for g, *_ in xs if g == "P2"),
    ))
    for title, items in groups:
        items.sort(key=lambda x: (x[0], x[1], x[2]))
        emit("")
        emit("【%s】 %d 条" % (title, len(items)))
        if "规则5" in title:
            grouped = {}
            for g, fn, ln, msg in items:
                fr = enclosing(ranges[fn], ln)
                key = (fn, fr[2] if fr else "<module>")
                grouped.setdefault(key, []).append((g, ln))
            for (fn, fname), gl in sorted(grouped.items(), key=lambda kv: -len(kv[1]))[:10]:
                g0 = gl[0][0]
                emit("  [%s] %s.%s  %d 条（行 %s）" % (g0, fn, fname, len(gl), [x[1] for x in gl[:8]]))
            emit("  （按函数聚合；完整 753 条见报告文件）")
            continue
        for g, fn, ln, msg in items[:12]:
            emit("  [%s] %s:%d  %s" % (g, fn, ln, msg))
        if len(items) > 12:
            emit("  … 其余 %d 条见报告文件" % (len(items) - 12))
    emit("")
    emit("说明：P0 也可能误报（动态调用/反射）。改前必须按 locate 复核，不许直接照单改。")
    return [("%s %s:%d %s" % (g, fn, ln, msg)) for _, xs in groups for g, fn, ln, msg in xs]


# ---------------------------------------------------------------- locate（定位）
def find_name_counts(src):
    c = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.NAME:
                c[tok.string] = c.get(tok.string, 0) + 1
    except Exception:
        pass
    return c


def comment_mentions(src, key):
    out = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT and key in tok.string:
                out.append(tok.start[0])
    except Exception:
        pass
    return out


def cmd_locate(key, srcs, trees, ranges, emit):
    emit("")
    emit("=" * 70)
    emit("定位：%r" % key)
    emit("=" * 70)
    ident = re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key)

    if ident:
        # ---- 符号模式：定义 / 调用 / 注释 / 引用次数 ----
        defs = []
        calls = []
        comments = []
        counts = {}
        for fn in FILES:
            if fn not in srcs:
                continue
            counts[fn] = find_name_counts(srcs[fn]).get(key, 0)
            comments.extend(("%s:%d" % (fn, ln)) for ln in comment_mentions(srcs[fn], key))
            for node in ast.walk(trees[fn]):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == key:
                    fr = enclosing(ranges[fn], node.lineno)
                    defs.append((fn, node.lineno, fr[3] if fr and fr[3] else "", node.end_lineno))
            lines = split_lines(srcs[fn])
            pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(key) + r"\s*\(")
            for i, ln in enumerate(lines, 1):
                if ln.strip().startswith("#"):
                    continue                     # 注释里出现函数名不算调用点
                if pat.search(ln) and not re.match(r"\s*(def|class)\s+" + re.escape(key), ln):
                    fr = enclosing(ranges[fn], i)
                    calls.append((fn, i, fr[2] if fr else "<module>", ln.strip()[:90]))
        emit("")
        emit("【定义】 %d 处" % len(defs))
        for fn, ln, cls, end in defs:
            emit("  %s:%d  %s%s（函数体到 %d 行）" % (fn, ln, (cls + ".") if cls else "", key, end))
        emit("")
        emit("【调用点】 %d 处" % len(calls))
        for fn, ln, outer, txt in calls[:20]:
            emit("  %s:%d  (在 %s 内)  %s" % (fn, ln, outer, txt))
        if len(calls) > 20:
            emit("  … 其余 %d 处省略" % (len(calls) - 20))
        emit("")
        emit("【NAME 引用次数】 %s" % ", ".join("%s=%d" % (k, v) for k, v in counts.items()))
        if comments:
            emit("【注释里出现】 %s（注意：注释不算接线/不算引用）" % ", ".join(comments[:10]))
        emit("")
        # 兼容：给的是"状态属性"而不是函数 → 指到 owners
        attr_sites = {}
        for fn in FILES:
            if fn in srcs:
                attr_sites[fn] = len(re.findall(r"self\." + re.escape(key) + r"\b", srcs[fn]))
        total_attr = sum(attr_sites.values())
        if not defs and not calls and total_attr:
            emit("判定：这是【状态属性】不是函数（共 %d 处 self.%s 读写，%s）。"
                 % (total_attr, key, ", ".join("%s=%d" % (k, v) for k, v in attr_sites.items() if v)))
            emit("      → 改用：diag.py owners %s（查写者/守卫/读取矩阵）" % key)
            return
        if not defs and calls:
            emit("判定：★断线——有 %d 个调用点，但全项目没有定义。" % len(calls))
            emit("      执行到即 AttributeError；若外层是 except: pass，就变成「功能悄悄不干活」。")
            emit("      （调用点里可能混有文档串，按行号人工确认真实调用。）")
        elif not defs and comments:
            emit("判定：★幽灵符号——定义已不存在，只剩注释。别按旧行号找它，它已被删。")
        elif defs and not calls:
            emit("判定：★死接线——有定义、全项目 0 个调用点。要么接回去，要么物理删除。")
        elif defs and calls:
            emit("判定：已接线——%d 个调用点。改动前按行号逐个看调用方契约。" % len(calls))
        else:
            emit("判定：全项目既无定义也无引用，可能是拼错或已彻底删除。")
        return

    # ---- 文本/日志模式：症状 → 日志 → 发射点 → 函数 → 调用方 ----
    if os.path.exists(LOG):
        try:
            size = os.path.getsize(LOG)
            with open(LOG, "rb") as f:
                f.seek(max(0, size - 500000))
                tail = f.read().decode("utf-8", "replace")
        except Exception:
            tail = ""
        hits = [ln for ln in tail.splitlines() if key in ln]
        emit("")
        emit("【debug.log 命中】 %d 行（只读末尾 500KB）" % len(hits))
        for ln in hits[:8]:
            emit("  " + ln.strip()[:140])
        ts = re.findall(r"\b\d{2}:\d{2}:\d{2}\b", tail)
        if hits:
            first = next((t for ln in hits for t in re.findall(r"\b\d{2}:\d{2}:\d{2}\b", ln)), "?")
            last = list(reversed([t for ln in hits for t in re.findall(r"\b\d{2}:\d{2}:\d{2}\b", ln)]))[0] if any(
                re.findall(r"\b\d{2}:\d{2}:\d{2}\b", ln) for ln in hits) else "?"
            emit("  时间：首次=%s 末次=%s" % (first, last))
    else:
        emit("")
        emit("【debug.log】 不存在")

    emit("")
    emit("【代码里的发射点】")
    sites = []
    for fn in FILES:
        if fn not in srcs:
            continue
        for i, ln in enumerate(split_lines(srcs[fn]), 1):
            if key in ln:
                fr = enclosing(ranges[fn], i)
                sites.append((fn, i, fr[2] if fr else "<module>", ln.strip()[:100]))
    for fn, i, outer, txt in sites[:15]:
        emit("  %s:%d  (在 %s 内)  %s" % (fn, i, outer, txt))
    if len(sites) > 15:
        emit("  … 其余 %d 处省略" % (len(sites) - 15))
    if not sites:
        emit("  （代码里没有这句原文——它可能是拼接出来的日志，去搜片段关键词）")

    funcs = []
    for fn, i, outer, txt in sites:
        if outer and outer != "<module>" and outer not in funcs:
            funcs.append(outer)
    if funcs:
        emit("")
        emit("【向上找调用方】")
        for name in funcs[:8]:
            callers = []
            for fn in FILES:
                if fn not in srcs:
                    continue
                pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"\s*\(")
                for i, ln in enumerate(split_lines(srcs[fn]), 1):
                    if pat.search(ln) and not re.match(r"\s*(def|class)\s+" + re.escape(name), ln):
                        callers.append("%s:%d" % (fn, i))
            emit("  %s ← 调用方 %d 处 %s" % (name, len(callers), callers[:8]))


# ---------------------------------------------------------------- verify（回归验证）
def extract_func(src, name):
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            import textwrap
            return textwrap.dedent(ast.get_source_segment(src, node))
    raise RuntimeError("找不到函数 %s" % name)


def bind(ns, name, obj):
    fn = ns[name]
    setattr(obj, name, types.MethodType(fn, obj))


def case_roam():
    """roam.py 纯算法：可 100% 离线。
    注意：同线相邻点间距必须 <= WALK_MAX_PX(3.5px) 才建 walk 边，测试几何要按真实密度造。"""
    import roam as R
    pts = [(float(i * 3), 0.0) for i in range(11)]      # 0..30，间距 3px
    r = R.Roam([(1, pts)], [], 5.0)
    ok = r.plan((0.0, 0.0), (30.0, 0.0))
    assert ok.pts, "同线可达却规划为空"
    assert ok.cost > 0, "可达路径代价应 >0"
    assert abs(ok.pts[-1][0] - 30.0) < 1e-6 and abs(ok.pts[-1][1] - 0.0) < 1e-6, "终点未落到目标"
    bad = r.plan((0.0, 0.0), (0.0, 200.0))
    assert not bad.pts, "离线目标却给出了路径"
    assert bad.reason, "不可达应给出 reason"


def case_fall_latch():
    """★核心：_fall_off_state 的"锁存 → 每帧保持 → 回线解除"契约。
    旧实现（只用每秒采样器）在采样帧之间返回 False，本用例会挂 = 能区分旧/新。"""
    src = SRC["dt_main.py"]
    ns = {"time": time}
    exec(extract_func(src, "_fall_off_confirmed"), ns)
    exec(extract_func(src, "_fall_off_state"), ns)

    class D(object):
        pass

    d = D()
    d._off_sample_t = 0.0
    d._off_first_t = 0.0
    d._fall_latched = False
    d._on = {"v": False}                    # 几何：是否在绿线上
    d._dot_on_any_platform = lambda mmp: d._on["v"]
    bind(ns, "_fall_off_confirmed", d)
    bind(ns, "_fall_off_state", d)

    res = []
    res.append((1000, d._fall_off_state("P", 1000)))   # 首次采样，未满2秒
    res.append((1001, d._fall_off_state("P", 1001)))   # 采样节流帧
    res.append((2000, d._fall_off_state("P", 2000)))   # 满1秒，未满2秒
    res.append((3000, d._fall_off_state("P", 3000)))   # 满2秒 → latch
    res.append((3001, d._fall_off_state("P", 3001)))   # 非采样帧 → 必须仍 True
    d._on["v"] = True
    res.append((3002, d._fall_off_state("P", 3002)))   # 回绿线 → 立刻解除
    assert [r[1] for r in res[:5]] == [False, False, False, True, True], \
        "锁存契约被破坏：%s（期望 F,F,F,T,T）" % ([r[1] for r in res[:5]])
    assert res[5][1] is False and d._fall_latched is False, "回绿线后未立刻解除锁存"

    # 旧实现对照：只有每秒采样、没有 latch —— 必须挂，证明本用例有区分力
    class Old(object):
        pass

    o = Old()
    o._off_sample_t = 0.0
    o._off_first_t = 0.0
    o._on = {"v": False}
    o._dot_on_any_platform = lambda mmp: o._on["v"]
    bind(ns, "_fall_off_confirmed", o)
    o_state = lambda now: o._fall_off_confirmed("P", now)   # 旧代码就是这么直接用的
    old_seq = [o_state(1000), o_state(1001), o_state(2000), o_state(3000), o_state(3001)]
    assert old_seq[4] is False, "旧实现对照应返回 False（否则说明用例没区分力）"


def case_fall_confirmed_debounce():
    """_fall_off_confirmed：2 秒防抖 + 回绿线清零点，但【不许】在这里解除 latch。"""
    src = SRC["dt_main.py"]
    ns = {"time": time}
    exec(extract_func(src, "_fall_off_confirmed"), ns)

    class D(object):
        pass

    d = D()
    d._off_sample_t = 0.0
    d._off_first_t = 0.0
    d._fall_latched = False
    d._on = {"v": False}
    d._dot_on_any_platform = lambda mmp: d._on["v"]
    bind(ns, "_fall_off_confirmed", d)

    seq = [d._fall_off_confirmed("P", t) for t in (1000, 1500, 2000, 3000)]
    assert seq == [False, False, False, True], "2秒防抖契约被破坏：%s（期望 F,F,F,T）" % (seq,)
    assert d._fall_latched is True, "确认后应置 latch"

    d._on["v"] = True
    assert d._fall_off_confirmed("P", 4000) is False
    assert d._off_first_t == 0.0, "回绿线应清零点"
    assert d._fall_latched is True, "★采样器不许解除 latch（解除只在 _fall_off_state 每帧几何）"


def case_fall_return_active():
    """_fall_return_active：掉台归位期仲裁 = 平台拉回 OR (巡坐标 且 目标来源=掉台归位)。"""
    src = SRC["dt_main.py"]
    ns = {}
    exec(extract_func(src, "_fall_return_active"), ns)

    class M(object):
        def __init__(self, b, g):
            self._b, self._g = b, g

        def branch(self):
            return self._b

        def goal(self):
            return self._g

    class D(object):
        pass

    d = D()
    d._platform_retreat_active = False
    bind(ns, "_fall_return_active", d)

    d._roam_mod = lambda: M("巡游", None)
    assert d._fall_return_active() is False, "巡游分支不该算掉台归位期"
    d._roam_mod = lambda: M("巡坐标", ("dest", (1.0, 2.0), "掉台归位"))
    assert d._fall_return_active() is True, "巡坐标+掉台归位 应算归位期"
    d._roam_mod = lambda: M("巡坐标", ("dest", (1.0, 2.0), "锁别台怪→巡路过去"))
    assert d._fall_return_active() is False, "跨台怪目标不该算归位期"
    d._roam_mod = lambda: M("巡坐标", None)
    assert d._fall_return_active() is False, "无目标不该算归位期"
    d._platform_retreat_active = True
    d._roam_mod = lambda: M("巡游", None)
    assert d._fall_return_active() is True, "平台拉回优先于分支判定"


def case_return_point():
    """★核心：_return_platform_point 的"先比层差(Y)、再比水平差(X)"两级排序。
    旧实现（曼哈顿合并距离）会选错台，本用例会挂 = 能区分旧/新。"""
    src = SRC["dt_main.py"]
    ns = {"traceback": traceback, "_debug_log": lambda *a, **k: None}
    exec(extract_func(src, "_return_platform_point"), ns)

    def interp(pts, x):
        xs = [p[0] for p in pts]
        if x < min(xs):
            return pts[xs.index(min(xs))][1]
        if x > max(xs):
            return pts[xs.index(max(xs))][1]
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if min(a[0], b[0]) <= x <= max(a[0], b[0]):
                if b[0] == a[0]:
                    return a[1]
                t = (x - a[0]) / (b[0] - a[0])
                return a[1] + t * (b[1] - a[1])
        return pts[-1][1]

    class D(object):
        pass

    d = D()
    d._player_map_pos = (10.0, 5.0)
    # 台1：同层附近（y=0），但 X 远（100~120）；台2：X 很近（0~20），但 Y 远（100）
    d.platforms = [{"id": 0, "pts": [(100.0, 0.0), (120.0, 0.0)]},
                   {"id": 1, "pts": [(0.0, 100.0), (20.0, 100.0)]}]
    d._active_platforms = lambda: [1, 2]           # 1 基编号
    d._platform_points = lambda pf: pf["pts"]
    d._polyline_y_at = lambda pts, x: interp(pts, x)
    d._platform_point_center = lambda pf: (sum(p[0] for p in pf["pts"]) / len(pf["pts"]),
                                          sum(p[1] for p in pf["pts"]) / len(pf["pts"]))
    d._rlog_throttle = lambda *a, **k: None
    bind(ns, "_return_platform_point", d)

    got = d._return_platform_point()
    assert got == (110.0, 0.0), "应选同层台(110,0)，实际=%r（旧曼哈顿实现会选 (10,100)）" % (got,)

    # 旧实现对照（合并曼哈顿）：必须选到错的台，证明用例有区分力
    def legacy():
        cands = [(110.0, 0.0), (10.0, 100.0)]
        return min(cands, key=lambda p: abs(p[0] - 10.0) + abs(p[1] - 5.0))
    assert legacy() == (10.0, 100.0), "旧实现对照应选错台"


CASES = [
    ("roam.plan 同线可达/离线不可达", case_roam),
    ("掉台锁存 latch 每帧保持→回线解除", case_fall_latch),
    ("掉台防抖 2秒确认→回线清零点/不解latch", case_fall_confirmed_debounce),
    ("掉台归位期仲裁 巡坐标+来源判定", case_fall_return_active),
    ("回台目标 两级排序(Y先X后)", case_return_point),
]


def cmd_verify(srcs, emit, update_baseline=False):
    emit("")
    emit("=" * 70)
    emit("回归验证（L2：import 真实模块并调用真实函数，不启动游戏；键鼠/画面属 L3，这里不覆盖）")
    emit("=" * 70)
    results = {}
    detail = []
    for name, fn in CASES:
        try:
            fn()
            results[name] = True
            emit("  PASS  %s" % name)
        except Exception as e:
            results[name] = False
            detail.append((name, traceback.format_exc()))
            emit("  FAIL  %s  → %s" % (name, e))

    old = {}
    if os.path.exists(BASELINE):
        try:
            with open(BASELINE, "r", encoding="utf-8") as f:
                old = json.load(f)
        except Exception:
            old = {}
    regressions = [n for n, v in results.items() if v is False and old.get(n, True) is True]
    emit("")
    emit("基线对比：")
    if not old:
        emit("  首次运行，无基线 → 本次结果将存为基线。")
    else:
        for n, v in results.items():
            before = old.get(n, None)
            if before is None:
                emit("  %-38s 新增用例，结果=%s" % (n, "PASS" if v else "FAIL"))
            elif before and not v:
                emit("  %-38s ★回归：原 PASS → 现 FAIL" % n)
            elif before and v:
                emit("  %-38s 仍然 PASS" % n)
            elif not before and v:
                emit("  %-38s 已修复：原 FAIL → 现 PASS" % n)
            else:
                emit("  %-38s 仍然 FAIL" % n)
    if regressions:
        emit("")
        emit("★发现 %d 个回归（这些必须当次改动的重点）：" % len(regressions))
        for n in regressions:
            emit("  - %s" % n)
        for n, tb in detail:
            if n in regressions:
                emit("")
                emit(tb)
    if update_baseline or not old:
        try:
            with open(BASELINE, "w", encoding="utf-8") as f:
                json.dump(results, f, ensure_ascii=False, indent=2)
            emit("")
            emit("基线已写入：%s" % BASELINE)
        except Exception as e:
            emit("基线写入失败：%r" % (e,))
    return 1 if regressions else 0


# ---------------------------------------------------------------- log（日志因果/循环检测）
def _read_log_lines(path, max_bytes=50 * 1024 * 1024):
    if not os.path.exists(path):
        return []
    with open(path, "rb") as f:
        size = os.path.getsize(path)
        if size > max_bytes:
            f.seek(size - max_bytes)
        data = f.read()
    return data.decode("utf-8", "replace").splitlines()


def _timeline(lines):
    """[HH:MM:SS] → 秒；跨天自动 +86400。"""
    out, base, prev = [], 0, None
    for ln in lines:
        m = re.search(r"\[(\d{2}):(\d{2}):(\d{2})\]", ln)
        if not m:
            continue
        t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        if prev is not None and t < prev - 12 * 3600:
            base += 86400
        prev = t
        out.append((base + t, ln))
    return out


def _hms(t):
    t = int(t)
    return "%02d:%02d:%02d" % (t // 3600 % 24, t // 60 % 60, t % 60)


def _is_trace(ln):
    return "[巡路TRACE]" in ln


def _phase_of(ln):
    # 只认巡游子系统自己的阶段行；其它模块（如寻怪·丢点）也有“阶段=0”，混进来会污染状态机统计
    if "[巡游]" not in ln:
        return None
    m = re.search(r"阶段=([^\s]+)", ln)
    if not m:
        return None
    p = m.group(1)
    return "" if p.startswith("无") else p


def _phase_events(tl):
    """连续同阶段去重，只留每次“进入”的那一行。"""
    ev = []
    for t, ln in tl:
        p = _phase_of(ln)
        if p is None:
            continue
        if ev and ev[-1][2] == p:
            continue
        ev.append((t, ln, p))
    return ev


def _phase_report(ev, emit):
    """状态机自动诊断：进入次数 / 复位原因与间隔 / 循环对 / 2 秒窗口达成率。"""
    if not ev:
        emit("")
        emit("【状态机诊断】日志里没有「阶段=」记录，跳过")
        return
    from collections import Counter

    emit("")
    emit("【状态机诊断（自动提取，不靠人肉 grep）】")
    ent = Counter(p for _, _, p in ev)
    emit("  各阶段进入次数：" + " / ".join(
        "%s=%d" % (k if k else "无(待出发)", v) for k, v in ent.most_common()))

    def _why(ln):
        m = re.search(r"阶段=[^\s]+\s+(.*)$", ln)
        return (m.group(1) if m else ln).strip()[:60]

    resets = [(t, _why(ln)) for t, ln, p in ev if p == "" and _why(ln)]
    if resets:
        gaps = [resets[i + 1][0] - resets[i][0] for i in range(len(resets) - 1)]
        avg = sum(gaps) / len(gaps) if gaps else 0
        emit("  复位 %d 次，间隔 min=%.1fs avg=%.1fs max=%.1fs"
             % (len(resets), min(gaps) if gaps else 0, avg, max(gaps) if gaps else 0))
        emit("  复位原因排行：")
        for why, c in Counter(w for _, w in resets).most_common(5):
            emit("    %3d 次  %s" % (c, why))

    pairs = Counter()
    for i in range(len(ev) - 1):
        pairs[(ev[i][2], ev[i + 1][2])] += 1
    cyc = [(a, b, c) for (a, b), c in pairs.items() if c >= 3 and a != b]
    if cyc:
        emit("  ★阶段循环对（>=3 次）：")
        for a, b, c in sorted(cyc, key=lambda x: -x[2])[:6]:
            emit("    %s ↔ %s  %d 次" % (a or "无(待出发)", b or "无(待出发)", c))

    # 2 秒放大窗口是否被复位打断
    ok = cut = other = 0
    cut_gaps, ok_gaps = [], []
    cross = []
    for i, (t, ln, p) in enumerate(ev):
        if p == "wait_expand" and i + 1 < len(ev):
            nt, nln, np_ = ev[i + 1]
            dt = nt - t
            if np_ == "cross_down":
                ok += 1
                ok_gaps.append(dt)
            elif np_ == "":
                cut += 1
                cut_gaps.append(dt)
            else:
                other += 1
        if p == "cross_down" and i + 1 < len(ev):
            nt, nln, np_ = ev[i + 1]
            cross.append((t, np_, nt - t))
    tot = ok + cut + other
    if tot:
        emit("  wait_expand 之后：切下层=%d / 复位打断=%d / 其他=%d  成功率=%.0f%%"
             % (ok, cut, other, 100.0 * ok / tot))
        if ok_gaps:
            emit("    成功时停留 min=%.1fs max=%.1fs" % (min(ok_gaps), max(ok_gaps)))
        if cut_gaps:
            emit("    打断时停留 min=%.1fs avg=%.1fs max=%.1fs"
                 % (min(cut_gaps), sum(cut_gaps) / len(cut_gaps), max(cut_gaps)))
        if cut >= 2 and ok <= 1:
            emit("  ★判定：切下层前的放大窗口反复被复位打断 → 永远攒不满窗口，表现为“不跨台”。")
    if cross:
        emit("  cross_down 共 %d 次；之后进入：%s" % (
            len(cross), " / ".join("%s(%.1fs后)" % (p or "复位", dt) for _, p, dt in cross[:6])))
    else:
        emit("  cross_down 0 次：本轮从未真正发出切下层目标。")


def cmd_phases(key, emit):
    emit("")
    emit("=" * 70)
    emit("状态机阶段分析：%r" % (key if key else "（全部日志）"))
    emit("=" * 70)
    tl = _timeline(_read_log_lines(LOG))
    if not tl:
        emit("  debug.log 不存在或没有时间戳行")
        return
    sel = [(t, ln) for t, ln in tl if (key in ln if key else True)]
    ev = _phase_events(sel)
    if not ev:
        emit("  日志里没有「阶段=」记录")
        return
    span = ev[-1][0] - ev[0][0]
    emit("  共 %d 次阶段进入，跨度 %s ~ %s（%.0f 秒）" % (len(ev), _hms(ev[0][0]), _hms(ev[-1][0]), span))
    _phase_report(ev, emit)


DOMAIN_SYN = {
    "不跨台": ["跨台", "跨层", "换层", "切下层", "下层", "cross", "clear_lower", "巡游"],
    "跨台": ["跨层", "换层", "切下层", "下层", "cross", "clear_lower", "巡游"],
    "反方向": ["方向", "翻转", "对面", "far_side", "clear_dest", "opposite"],
    "往回走": ["方向", "翻转", "对面", "far_side", "clear_dest"],
    "归位": ["掉台", "fall", "return", "latch", "复位"],
    "掉台": ["归位", "fall", "latch", "掉下"],
    "清台": ["巡游", "clear", "roam", "无怪"],
    "巡游": ["清台", "clear", "roam", "far_side"],
    "打怪": ["攻击", "锁怪", "combat", "atk", "判死"],
    "上梯": ["爬梯", "climb", "ladder", "梯子"],
    "捡物": ["拾取", "pickup", "掉落"],
    "卡住": ["卡死", "停手", "不动", "stuck"],
    "抖": ["一抖一抖", "走走停停", "顿"],
}


def _terms_of(hint):
    """把描述拆成可打分的词：中文 2~4 字 n-gram + 标识符 + 领域同义词。"""
    terms = set()
    for run in re.findall(r"[\u4e00-\u9fa5]{2,}", hint or ""):
        for n in (2, 3, 4):
            for i in range(len(run) - n + 1):
                terms.add(run[i:i + n])
    terms.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", hint or ""))
    for k, vs in DOMAIN_SYN.items():
        if k in (hint or ""):
            terms.update(vs)
    return sorted(terms, key=len, reverse=True)


def _score_modules(hint, srcs, trees):
    """问题 → 模块（函数）候选。按“函数体里命中的词 + 函数名命中”打分，不要求字面整句命中。"""
    terms = _terms_of(hint)
    if not terms:
        return [], []
    out = []
    for fn, tree in trees.items():
        lines = split_lines(srcs[fn])
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if node.end_lineno - node.lineno < 3:
                continue
            body = "".join(lines[node.lineno - 1:node.end_lineno])
            score, hit = 0, []
            for t in terms:
                c = body.count(t)
                if c:
                    score += min(c, 6)
                    hit.append(t)
            name_hit = any(t in node.name for t in terms)
            if name_hit:
                score += 6
            if score <= 0:
                continue
            # 密度归一：单文件 5 万行，大函数（_combat_tick 1700 行 / __init__ 1500 行）
            # 只靠"出现次数"一定压过真正的小模块（_climb_state_machine 212 行）。
            # 用户要的是"像人一样先找对模块"，所以按长度开方归一，并给函数名命中的额外加成。
            span = max(1, node.end_lineno - node.lineno)
            norm_score = score / (span ** 0.5) + (2.0 if name_hit else 0.0)
            out.append({
                "score": score, "norm": norm_score, "file": fn, "name": node.name,
                "line": node.lineno, "end": node.end_lineno,
                "hits": hit, "name_hit": name_hit,
            })
    out.sort(key=lambda d: -d["norm"])
    # 同名嵌套去重：保留行号最靠前的那个高分项
    seen, rows = set(), []
    for d in out:
        key = (d["file"], d["name"])
        if key in seen:
            continue
        seen.add(key)
        rows.append(d)
        if len(rows) >= 8:
            break
    return rows, terms


def cmd_flow(hint, srcs, trees, ranges, emit):
    """问题 → 模块 → 模块内代码行 → 证据。模拟“人指个现象，先找模块再找代码”。"""
    emit("")
    emit("=" * 70)
    emit("模块定位（问题 → 模块 → 代码行 → 证据）")
    emit("=" * 70)
    if not hint:
        emit("  没写问题；先给全量取证（auto）")
        return cmd_auto(None, srcs, trees, ranges, emit)

    rows, terms = _score_modules(hint, srcs, trees)
    emit("  问题：%s" % hint[:120])
    emit("  拆出的词：%s" % ("、".join(terms[:18]) or "（无）"))
    if not rows:
        emit("")
        emit("  ★没有函数命中任何词 → 退回全量取证（auto），不硬猜模块。")
        return cmd_auto(hint, srcs, trees, ranges, emit)

    emit("")
    emit("【模块候选（按“命中次数/函数体长度”归一打分，函数名命中加权）】")
    for i, d in enumerate(rows[:6], 1):
        emit("  %d) %-28s %s:%d-%d  分=%d 归一=%.2f%s  命中=%s"
             % (i, d["name"], d["file"], d["line"], d["end"], d["score"],
                d.get("norm", 0), " [名中]" if d.get("name_hit") else "",
                "、".join(d["hits"][:8])))
    for i, d in enumerate(rows[:2], 1):
        emit("")
        emit("=" * 70)
        emit("模块 %d：%s  (%s:%d-%d)" % (i, d["name"], d["file"], d["line"], d["end"]))
        emit("=" * 70)
        lines = split_lines(srcs[d["file"]])
        emit("")
        emit("【模块内命中的代码行】")
        shown = 0
        for ln in range(d["line"], d["end"] + 1):
            txt = lines[ln - 1].rstrip()
            if any(t in txt for t in terms):
                emit("  %s:%d  %s" % (d["file"], ln, txt.strip()[:150]))
                shown += 1
                if shown >= 10:
                    break
        if shown == 0:
            emit("  函数体内没有直接命中的行（命中在注释/跨行文本里）")

        # 模块里的状态量：挑写入次数最多的 2 个，给出写者矩阵
        attrs = {}
        for node in ast.walk(node_of(trees, d["file"], d["name"], d["line"])):
            if isinstance(node, ast.Assign):
                for tg in node.targets:
                    if (isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name)
                            and tg.value.id == "self"):
                        attrs[tg.attr] = attrs.get(tg.attr, 0) + 1
        top_attrs = [a for a, _ in sorted(attrs.items(), key=lambda kv: -kv[1])[:4]]
        if top_attrs:
            emit("")
            emit("【模块写到的状态量】%s" % "、".join(top_attrs))
            for a in top_attrs[:2]:
                cmd_owners(a, srcs, trees, ranges, emit)

    # 全量兜底：状态机 + 目的地 + 接线 + 契约（避免只盯着命中的模块漏掉别的病灶）
    tl = _timeline(_read_log_lines(LOG))
    if tl:
        _phase_report(_phase_events(tl), emit)
        sem = [(t, l) for t, l in tl if not _is_trace(l)]
        emit("")
        emit("【目的地抖动】")
        _dest_report(sem, emit)
    cmd_audit(hint, srcs, trees, ranges, emit, target=rows[0])
    cmd_suspect(hint, emit)
    cmd_rules(emit)

    emit("")
    emit("【下一步】AI 只能引用上面结论为『成立』的条目做根因；『证据不足』先补日志，不许猜。")


def _func_index(trees):
    idx = {}
    for fn, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                idx.setdefault(node.name, []).append((fn, node))
    return idx


def _enclosing(tree, line):
    best = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno <= line <= node.end_lineno:
            if best is None or node.lineno > best.lineno:
                best = node
    return best


def _call_name(call):
    f = call.func
    if isinstance(f, ast.Attribute):
        return f.attr
    if isinstance(f, ast.Name):
        return f.id
    return None


def cmd_chain(target, srcs, trees, ranges, emit):
    """目标函数的来龙去脉：上游调用、下游依赖、输入/输出、状态消费者、断点。"""
    idx = _func_index(trees)
    node = node_of(trees, target["file"], target["name"], target["line"])
    if node is None:
        emit("  找不到函数 %s" % target["name"])
        return
    emit("")
    emit("=" * 70)
    emit("调用链：%s  (%s:%d-%d)" % (target["name"], target["file"], node.lineno, node.end_lineno))
    emit("=" * 70)

    params = [a.arg for a in node.args.args] + [a.arg for a in node.args.kwonlyargs]
    if node.args.vararg:
        params.append("*" + node.args.vararg.arg)
    if node.args.kwarg:
        params.append("**" + node.args.kwarg.arg)
    emit("")
    emit("【输入】参数：%s" % (", ".join(params) or "（无）"))
    rets = [n for n in ast.walk(node) if isinstance(n, ast.Return)]
    emit("【输出】return %d 处%s" % (len(rets), "（全部/部分为 None）" if rets else "（无返回值）"))

    # 上游：谁调用它，传了几个参数
    callers = []
    for fn, tree in trees.items():
        lines = split_lines(srcs[fn])
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call) or _call_name(n) != target["name"]:
                continue
            enc = _enclosing(tree, n.lineno)
            if enc is target["name"] and fn == target["file"] and enc is node:
                continue
            callers.append((fn, enc.name if enc else "<module>", n.lineno,
                            len(n.args), len(n.keywords), lines[n.lineno - 1].strip()))
    # 线程/回调：threading.Thread(target=self.xxx) 也是调用方，不算“没人调”
    for fn, tree in trees.items():
        lines = split_lines(srcs[fn])
        for n in ast.walk(tree):
            if isinstance(n, ast.keyword) and n.arg == "target":
                v = n.value
                if (isinstance(v, ast.Attribute) and v.attr == target["name"]
                        and isinstance(v.value, ast.Name) and v.value.id == "self"):
                    enc = _enclosing(tree, v.lineno)
                    callers.append((fn, (enc.name if enc else "<module>") + "(thread)",
                                    v.lineno, 0, 0, lines[v.lineno - 1].strip()))
    uniq = []
    for c in callers:
        k = (c[0], c[1], c[2])
        if k not in [(u[0], u[1], u[2]) for u in uniq]:
            uniq.append(c)
    emit("")
    emit("【上游调用者】%d 处" % len(uniq))
    # 方法签名的第一个参数是 self/cls，不算实参；有默认值的形参也不算必填，否则误报“形参不匹配”
    norm = [p for p in params if not p.startswith("*")]
    if norm and norm[0] in ("self", "cls"):
        norm = norm[1:]
    required = len(norm) - len(node.args.defaults)
    fixed = max(0, required)
    for fn, who, ln, na, nk, txt in uniq[:8]:
        emit("  %s:%d  %s  → 实参 %d 个" % (fn, ln, who, na + nk))
        if fixed and na + nk != fixed and not any(p.startswith("*") for p in params):
            emit("     ★断点候选：必填形参 %d 个，实参 %d 个（%s）" % (fixed, na + nk, txt[:80]))
    if len(uniq) > 8:
        emit("  …另有 %d 处" % (len(uniq) - 8))

    # 下游：它调了谁，这些被调方存不存在（只查“裸名字调用”，并排除内置函数）
    import builtins
    BI = set(dir(builtins))
    callees = {}
    for n in ast.walk(node):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            nm = n.func.id
            if nm and nm != target["name"] and nm not in BI:
                callees.setdefault(nm, []).append(n.lineno)
    emit("")
    emit("【下游依赖】%d 个" % len(callees))
    for nm, lns in sorted(callees.items(), key=lambda kv: -len(kv[1])):
        defined = idx.get(nm, [])
        if defined:
            where = "、".join("%s:%d" % (f, nd.lineno) for f, nd in defined[:2])
            emit("  %-30s 定义 %s  调用 %d 次" % (nm, where, len(lns)))
        else:
            emit("  %-30s ★断点候选：全项目未定义（调用 %d 次，首行 %d）" % (nm, len(lns), lns[0]))
    if not callees:
        emit("  （没有下游调用）")

    # 状态：写进去有没有人读
    writes = {}
    for n in ast.walk(node):
        if isinstance(n, ast.Assign):
            for tg in n.targets:
                if isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name) and tg.value.id == "self":
                    writes.setdefault(tg.attr, []).append(n.lineno)
        elif isinstance(n, ast.AugAssign):
            tg = n.target
            if isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name) and tg.value.id == "self":
                writes.setdefault(tg.attr, []).append(n.lineno)
    emit("")
    emit("【输出状态（写）】%s" % ("、".join("%s×%d" % (a, len(v)) for a, v in writes.items()) or "（无）"))
    src_all = "\n".join(srcs.values())
    for a in list(writes)[:4]:
        total = len(re.findall(r"self\.%s\b" % re.escape(a), src_all))
        # getattr/hasattr/setattr(self, "x") 也是消费，不认会误报“只写不读”
        total += len(re.findall(r"(?:getattr|hasattr|setattr)\(\s*self\s*,\s*['\"]%s['\"]"
                                % re.escape(a), src_all))
        w = len(writes[a])
        r = total - w
        flag = "  ★只写不读（输出没人消费）" if r <= 0 else ""
        emit("  %-28s 写 %d / 引用 %d（读约 %d）%s" % (a, w, total, r, flag))

    emit("")
    emit("【断点汇总】形参不匹配 / 未定义下游 / 只写不读 —— 以上带 ★ 的都是候选断线，"
         "要结合日志确认是哪一条在真实场景触发。")


def node_of(trees, fn, name, line):
    for n in ast.walk(trees[fn]):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name and n.lineno == line:
            return n
    for n in ast.walk(trees[fn]):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name:
            return n
    return ast.Module(body=[], type_ignores=[])



SIGNAL_WORDS = ("Traceback", "Exception", "AttributeError", "TypeError", "KeyError",
                "异常", "失败", "拉黑", "无路", "无目标", "未接", "不成立",
                "算不出", "复位", "判死")


def _norm_msg(s):
    s = re.sub(r"\[[^\]]*\]", "", s)
    s = re.sub(r"\([^)]*\)", "(#)", s)
    s = re.sub(r"\d+", "#", s)
    return s.strip()[:100]


def _burst_of(times, win=2.0, minc=3):
    best, j, n = 0, 0, len(times)
    for i in range(n):
        if j < i:
            j = i
        while j + 1 < n and times[j + 1] - times[i] <= win:
            j += 1
        best = max(best, j - i + 1)
    return best


def _dest_report(sem, emit):
    pairs = []
    for _, ln in sem:
        m = re.search(r"(?:目标=|goal='dest',\s*)\(\s*([\d.]+)\s*,\s*([\d.]+)\s*\)", ln)
        if m:
            pairs.append((int(float(m.group(1))), int(float(m.group(2)))))
    if not pairs:
        emit("  未捕获目的地坐标")
        return
    uniq = []
    for p in pairs:
        if p not in uniq:
            uniq.append(p)
    flips = sum(1 for i in range(1, len(pairs)) if pairs[i] != pairs[i - 1])
    emit("  目的地 %d 次 / 不同值 %d 个：%s，切换 %d 次"
         % (len(pairs), len(uniq), uniq[:8], flips))
    if len(uniq) <= 3 and flips >= 3:
        emit("  ★目的地来回翻 → 两个来源交替写入（正常单源不会这么抖）")


SYMPTOM = ("巡游复位", "异常", "失败", "拉黑", "无路", "未接", "不成立", "Traceback")


def cmd_suspect(hint, emit):
    """SBFL：把日志模板当“程序实体”、时间窗当“测试用例”、症状窗当“失败”。

    Ochiai / DStar 只给“关联强度排序”，不是因果；用它把几万行缩到十几条再核实。
    """
    emit("")
    emit("=" * 70)
    emit("统计可疑度（SBFL：日志模板 × 时间窗 × 症状）")
    emit("=" * 70)
    tl = _timeline(_read_log_lines(LOG))
    sem = [(t, l) for t, l in tl if not _is_trace(l)]
    if not sem:
        emit("  日志为空，跳过")
        return
    W = 10.0
    t0 = sem[0][0]
    win = {}
    for t, l in sem:
        win.setdefault(int((t - t0) // W), []).append(l)
    fail, ok = set(), set()
    for i, ls in win.items():
        if any(any(k in l for k in SYMPTOM) for l in ls):
            fail.add(i)
        else:
            ok.add(i)
    nf, nop = len(fail), len(ok)
    emit("  %.0fs 时间窗：失败窗 %d（含症状）/ 正常窗 %d；有效事件 %d 行"
         % (W, nf, nop, len(sem)))
    if nf < 3:
        emit("  ★失败窗只有 %d 个（<3），统计不可用；要更多真机日志才排得出" % nf)
        return

    from collections import defaultdict
    tw = defaultdict(set)
    cnt = defaultdict(int)
    for i, ls in win.items():
        for l in ls:
            k = _norm_msg(l)
            tw[k].add(i)
            cnt[k] += 1

    rows = []
    for k, ws in tw.items():
        cef = len(ws & fail)
        cep = len(ws & ok)
        if cef < 3:
            continue
        denom = ((cef + (nf - cef)) * (cef + cep)) ** 0.5
        och = cef / denom if denom else 0.0
        base = (nf - cef) + cep
        d2 = (cef * cef) / float(base) if base else 0.0
        rr = 0.0
        if nop:
            rr = ((cef + 0.5) / (nf + 1.0)) / ((cep + 0.5) / (nop + 1.0))
        rows.append((och, d2, rr, cef, cep, cnt[k], k))
    rows.sort(reverse=True)

    emit("")
    emit("  排行（Ochiai / DStar2 / 风险比 / 失败窗 / 正常窗 / 总次数）：")
    for och, d2, rr, cef, cep, c, k in rows[:12]:
        emit("  O=%.2f D*=%.2f RR=%.2f  %d/%d失败窗  %d/%d正常窗  共%d次  %s"
             % (och, d2, rr, cef, nf, cep, nop, c, k))
    if not rows:
        emit("  没有模板在失败窗出现 ≥3 次，统计给不出排序")
    emit("")
    emit("  读法：O 高 = 该文案集中在失败窗；这是关联强度，不是因果。")
    emit("  用法：对前 3 条跑 locate 找发射点，再进 audit 逐条定罪。")


def cmd_rules(emit):
    """时间不变量挖掘：学“A 之后应当 B”的规则，报出置信度与违反次数。"""
    emit("")
    emit("=" * 70)
    emit("时间不变量（从日志学规则：A 之后是否总跟 B）")
    emit("=" * 70)
    tl = _timeline(_read_log_lines(LOG))
    if not tl:
        emit("  日志为空，跳过")
        return
    ev = _phase_events(tl)
    if not ev:
        emit("  没有阶段事件，跳过")
        return

    from collections import Counter, defaultdict
    trans = defaultdict(Counter)
    seq = [p for _, _, p in ev]
    for i in range(len(ev) - 1):
        trans[seq[i]][seq[i + 1]] += 1

    emit("")
    emit("  阶段迁移规则（支持 = A 出现次数；置信 = P(B|A)）：")
    for a, ctr in sorted(trans.items(), key=lambda kv: -sum(kv[1].values()))[:8]:
        tot = sum(ctr.values())
        if tot < 3:
            continue
        for b, c in ctr.most_common(3):
            conf = 100.0 * c / tot
            flag = "  ★违反：不变量不成立" if conf < 60 and a != "" else ""
            emit("    %-14s → %-14s  支持 %d/%d  置信 %.0f%%%s"
                 % (a if a else "无(待出发)", b if b else "无(待出发)", c, tot, conf, flag))

    distinct = set(seq)
    if len(distinct) <= 2 and len(seq) >= 6:
        emit("")
        emit("  ★断点判定：阶段只在 %s 之间循环 %d 次，从未出现新阶段 → 进度链在这一环断掉"
             % (" / ".join(x if x else "无(待出发)" for x in distinct), len(seq)))

    cross = [t for t, ln in tl if "cross_down" in ln]
    reset = [t for t, ln in tl if "巡游复位" in ln]
    if cross:
        okc = sum(1 for t in cross if any(t < rt <= t + 10 for rt in reset))
        emit("")
        emit("  因果链规则：cross_down → 10 秒内巡游复位")
        emit("    支持 %d 次 / 发生 %d 次 → 置信 %.0f%%%s"
             % (okc, len(cross), 100.0 * okc / len(cross),
                "  ★说明切下层后必被打断" if okc and okc == len(cross) else ""))
    emit("")
    emit("  读法：置信低 = 这条“应该发生的因果链”在真实运行里经常没发生，就是断点候选。")


def cmd_slice(attr, srcs, trees, ranges, emit):
    """数据流切片：某状态量是谁在写、谁在读、写入函数又被谁调用。"""
    emit("")
    emit("=" * 70)
    emit("数据流切片：self.%s" % attr)
    emit("=" * 70)
    if not attr:
        emit("  用法：diag.py slice <属性名>")
        return
    writes, reads = [], []
    for f, tree in trees.items():
        lines = split_lines(srcs[f])
        parents = {}

        def _walk(x, p):
            parents[x] = p
            for ch in ast.iter_child_nodes(x):
                _walk(ch, x)

        _walk(tree, None)
        target_ids = set()
        for n in ast.walk(tree):
            if isinstance(n, (ast.Assign, ast.AugAssign)):
                for t in ast.walk(n):
                    if isinstance(t, ast.Attribute) and t.attr == attr:
                        target_ids.add(id(t))
        for n in ast.walk(tree):
            if (isinstance(n, ast.Attribute) and n.attr == attr
                    and isinstance(n.value, ast.Name) and n.value.id == "self"):
                enc = _enclosing(tree, n.lineno)
                fn = enc.name if enc else "<module>"
                if id(n) in target_ids:
                    g = ""
                    cur = n
                    while cur is not None:
                        p = parents.get(cur)
                        if isinstance(p, ast.If):
                            g = re.sub(r"\s+", " ", seg_of(lines, p.test)).strip()[:70]
                            break
                        if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            break
                        cur = p
                    writes.append((f, n.lineno, fn, g))
                else:
                    reads.append((f, n.lineno, fn))
            # getattr/hasattr/setattr(self, "attr", ...) 也是读写，不认就会误报“只写不读”
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
                cn = n.func.id
                if cn in ("getattr", "hasattr", "setattr") and len(n.args) >= 2:
                    a1 = n.args[1]
                    if isinstance(a1, ast.Constant) and a1.value == attr:
                        enc = _enclosing(tree, n.lineno)
                        fn = enc.name if enc else "<module>"
                        if cn == "setattr":
                            writes.append((f, n.lineno, fn, "setattr"))
                        else:
                            reads.append((f, n.lineno, fn))

    emit("")
    emit("  写入 %d 处 / 读取 %d 处" % (len(writes), len(reads)))
    for f, ln, fn, g in writes[:10]:
        emit("    写 %s:%d  %s  守卫=%s" % (f, ln, fn, g or "<无>"))
    for f, ln, fn in reads[:6]:
        emit("    读 %s:%d  %s" % (f, ln, fn))

    wfuncs = []
    for _, _, fn, _ in writes:
        if fn not in wfuncs:
            wfuncs.append(fn)
    if len(wfuncs) > 1:
        emit("")
        emit("  ★多写者：%s → 驱动权不唯一，可能是互抢来源" % "、".join(wfuncs))
    if not reads:
        emit("")
        emit("  ★只写不读：没有任何读取点，输出没人消费")

    emit("")
    emit("  上游（谁调用这些写函数）：")
    idx = _func_index(trees)
    for wf in wfuncs[:3]:
        callers = []
        for f, tree in trees.items():
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and _call_name(n) == wf:
                    enc = _enclosing(tree, n.lineno)
                    callers.append("%s:%d %s" % (f, n.lineno, enc.name if enc else "<module>"))
        emit("    %s ← %s" % (wf, "、".join(callers[:5]) if callers else "无（可能是顶层/回调）"))
    emit("")
    emit("  读法：写入点守卫 + 上游调用链 = 这个状态到底由谁决定；只写不读/多写者就是断点候选。")


def _find_target(name, srcs, trees):
    if not name:
        return None
    idx = _func_index(trees)
    if name in idx:
        fn, node = idx[name][0]
        return {"file": fn, "name": name, "line": node.lineno}
    rows, _ = _score_modules(name, srcs, trees)
    return rows[0] if rows else None


def _reset_clusters(tree, lines, fname, bits):
    """找“见怪…→巡游复位”这类复位块：从日志调用点向上取最近的 if，避免外层 if 重复。"""
    parents = {}

    def _walk(x, p):
        parents[x] = p
        for ch in ast.iter_child_nodes(x):
            _walk(ch, x)

    _walk(tree, None)
    blocks, seen = [], set()
    for n in ast.walk(tree):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr == "_roam_phase_log" and len(n.args) >= 2):
            continue
        a0, a1 = n.args[0], n.args[1]
        if not ((isinstance(a0, ast.Constant) and a0.value == "")
                and isinstance(a1, ast.Constant) and isinstance(a1.value, str)):
            continue
        why = a1.value
        if not any(b in why for b in bits):
            continue
        cur = n
        blk = None
        while cur is not None:
            p = parents.get(cur)
            if isinstance(p, ast.If):
                blk = p
                break
            cur = p
        if blk is None or id(blk) in seen:
            continue
        seen.add(id(blk))
        guard = re.sub(r"\s+", " ", seg_of(lines, blk.test)).strip()
        assigns = []
        for st in blk.body:
            for x in ast.walk(st):
                if isinstance(x, ast.Assign):
                    for tg in x.targets:
                        if (isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name)
                                and tg.value.id == "self"
                                and tg.attr in ("_clear_phase", "_clear_cut_done", "_clear_expand_t")):
                            assigns.append((tg.attr, x.lineno, norm(seg_of(lines, x.value))))
        blocks.append({"line": blk.lineno, "why": why[:40], "guard": guard[:80], "assigns": assigns})
    return blocks


def _guarded(code, attr, val):
    if attr == "_clear_phase":
        return val in ("''", '""')
    if attr == "_clear_cut_done":
        return val == "False"
    if attr == "_clear_expand_t":
        return val in ("0", "0.0")
    return False


def cmd_audit(hint, srcs, trees, ranges, emit, target=None):
    """逐条核实清单：每个可疑点 → 代码证据 + 日志证据 + 结论（成立/不成立/证据不足）。

    原则：先有证据再下结论；没有日志支撑的只能写“证据不足”，不许写成“大概就是”。
    """
    emit("")
    emit("=" * 70)
    emit("核实清单（逐条：代码 + 日志双证；没证据不下结论）")
    emit("=" * 70)
    fn = "dt_main.py"
    tree = trees.get(fn)
    if not tree:
        emit("  dt_main.py 未读到，跳过")
        return
    lines = split_lines(srcs[fn])
    tl = _timeline(_read_log_lines(LOG))
    sem = [(t, l) for t, l in tl if not _is_trace(l)]

    def hit(s):
        return sum(1 for _, l in sem if s in l)

    items = []

    # ---- 1/2 战斗打断清零（跨层进度）
    seen_dirty = set()
    for bits, tag in ((("巡游复位", "见怪"), "见怪/池内有怪 → 复位"),
                      (("巡游复位",), "其他巡游复位")):
        for c in _reset_clusters(tree, lines, fn, bits):
            if tag == "其他巡游复位" and "见怪" in c["why"]:
                continue
            dirty = [(a, ln, v) for a, ln, v in c["assigns"] if _guarded(None, a, v)]
            if not dirty:
                continue
            key = tuple(sorted(ln for _, ln, _ in dirty))
            if key in seen_dirty:
                continue
            seen_dirty.add(key)
            protected = ("_clear_phase" in c["guard"]
                         and ("wait_expand" in c["guard"] or "cross_down" in c["guard"]))
            items.append({
                "t": "战斗打断时清零跨层阶段（%s）" % tag,
                "code": "dt_main.py:%d 守卫=%s；清零=%s" % (
                    c["line"], c["guard"] or "<无>",
                    "、".join("%s@%d=%s" % (a, ln, v) for a, ln, v in dirty)),
                "log": "见怪 %d 行 / 巡游复位 %d 行 / 切下层 %d / cross_down %d"
                       % (hit("见怪"), hit("巡游复位"), hit("切下层"), hit("cross_down")),
                "verdict": "成立（代码确定 + 日志复现）" if (not protected and hit("巡游复位") >= 1)
                           else ("不成立（已按阶段保护）" if protected else "证据不足（日志未复现）"),
                "act": "真机看：一次『见怪』后阶段是否从 wait_expand 变回『无(待出发)』",
            })

    kill = None
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "_far_note_kill":
            kill = n
            break
    if kill is not None:
        kp = {}

        def _kw(x, p):
            kp[x] = p
            for ch in ast.iter_child_nodes(x):
                _kw(ch, x)
        _kw(kill, None)
        bad = []
        for n in ast.walk(kill):
            if isinstance(n, ast.Assign):
                for tg in n.targets:
                    if (isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name)
                            and tg.value.id == "self"
                            and tg.attr in ("_clear_phase", "_clear_cut_done")):
                        v = norm(seg_of(lines, n.value))
                        if _guarded(None, tg.attr, v):
                            cur, ok = n, False
                            while True:
                                p = kp.get(cur)
                                if p is None or isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                    break
                                if isinstance(p, ast.If):
                                    t = re.sub(r"\s+", " ", seg_of(lines, p.test))
                                    if "_clear_phase" in t and ("wait_expand" in t or "cross_down" in t):
                                        ok = True
                                        break
                                cur = p
                            if not ok:
                                bad.append((tg.attr, n.lineno, v))
        if bad:
            items.append({
                "t": "击杀回调清零回合进度（打完就重来）",
                "code": "dt_main.py:%d %s" % (bad[0][1], "、".join("%s=%s@%d" % (a, v, l) for a, l, v in bad)),
                "log": "击杀相关日志 %d 行 / cross_down %d" % (hit("击杀") + hit("打死"), hit("cross_down")),
                "verdict": "成立（代码确定）",
                "act": "真机看：cross_down 之后 4~5 秒内是否出现『巡游复位』",
            })

    # ---- 3 断线：调用了全项目没有定义的方法
    idx = _func_index(trees)
    undef = {}
    for f, tr in trees.items():
        ls = split_lines(srcs[f])
        for n in ast.walk(tr):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                if isinstance(n.func.value, ast.Name) and n.func.value.id == "self":
                    nm = n.func.attr
                    if nm not in idx:
                        undef.setdefault(nm, []).append((f, n.lineno, ls[n.lineno - 1].strip()[:70]))
    for nm, sites in list(undef.items())[:3]:
        f, ln, txt = sites[0]
        items.append({
            "t": "调用了扫描范围内没有定义的方法 self.%s()" % nm,
            "code": "%s:%d  %s（共 %d 处调用，示例 1 处）" % (f, ln, txt, len(sites)),
            "log": "日志提到 %s 的行数=%d" % (nm, hit(nm)),
            "verdict": ("成立（日志有触发）" if hit(nm)
                        else "证据不足（本工具只扫 %d 个文件，可能定义在其他模块）" % len(srcs)),
            "act": "grep 全仓 `def %s`；若确实没有，真机走到这行必抛 AttributeError" % nm,
        })

    # ---- 4 形参/实参是否对不上（只看目标模块）
    tgt = target or _find_target(hint, srcs, trees)
    if tgt:
        node = node_of(trees, tgt["file"], tgt["name"], tgt["line"])
        if node is not None:
            all_args = list(node.args.args)
            if all_args and all_args[0].arg == "self":
                all_args = all_args[1:]
            total_max = len(all_args) + len(node.args.kwonlyargs)
            required = total_max - (len(node.args.defaults) + len(node.args.kw_defaults))
            var = bool(node.args.vararg or node.args.kwarg)
            bad_calls = []
            for f, tr in trees.items():
                for n in ast.walk(tr):
                    if isinstance(n, ast.Call) and _call_name(n) == tgt["name"]:
                        na, nk = len(n.args), len(n.keywords)
                        if not var and (na + nk < required or na + nk > total_max):
                            enc = _enclosing(tr, n.lineno)
                            bad_calls.append((f, n.lineno, enc.name if enc else "<module>", na + nk))
            if bad_calls:
                items.append({
                    "t": "输入不同步：%s 形参 %d 个（必填 %d），调用实参对不上"
                           % (tgt["name"], total_max, required),
                    "code": "；".join("%s:%d %s→%d" % (f, ln, who, c) for f, ln, who, c in bad_calls[:3]),
                    "log": "该函数名在日志出现 %d 行（日志通常只记现象，不一定带函数名）" % hit(tgt["name"]),
                    "verdict": "成立（代码确定）",
                    "act": "逐个调用点核对传参语义（毫秒/秒、坐标/索引最容易错）",
                })

            # ---- 5 状态只写不读
            writes = {}
            for n in ast.walk(node):
                if isinstance(n, ast.Assign):
                    for tg in n.targets:
                        if (isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name)
                                and tg.value.id == "self"):
                            writes.setdefault(tg.attr, 0)
                            writes[tg.attr] += 1
            src_all = "\n".join(srcs.values())
            for a, w in list(writes.items())[:3]:
                total = len(re.findall(r"self\.%s\b" % re.escape(a), src_all))
                total += len(re.findall(r"(?:getattr|hasattr|setattr)\(\s*self\s*,\s*['\"]%s['\"]"
                                        % re.escape(a), src_all))
                if total - w <= 0:
                    items.append({
                        "t": "输出没人消费：self.%s 只写不读" % a,
                        "code": "%s:%s 内写 %d 次，全项目引用 %d 次" % (tgt["name"], tgt["file"], w, total),
                        "log": "该状态量日志 %d 行" % hit(a),
                        "verdict": "成立（代码确定）",
                        "act": "确认是否有别的读取方用别名/转发读取，否则这段写就是空转",
                    })

    # ---- 6 目的地来回翻
    pairs = []
    for _, ln in sem:
        m = re.search(r"(?:目标=|goal='dest',\s*)\(\s*([\d.]+)\s*,\s*([\d.]+)\s*\)", ln)
        if m:
            pairs.append((int(float(m.group(1))), int(float(m.group(2)))))
    if pairs:
        uniq = []
        for p in pairs:
            if p not in uniq:
                uniq.append(p)
        flips = sum(1 for i in range(1, len(pairs)) if pairs[i] != pairs[i - 1])
        if flips >= 5 and len(uniq) <= 4:
            items.append({
                "t": "目的地来回翻（两个来源交替写入）",
                "code": "目标写入点见 cmd_flow 的模块候选（_roam_feed_goal 等）",
                "log": "目的地 %d 次 / %d 个值 %s / 切换 %d 次" % (len(pairs), len(uniq), uniq[:4], flips),
                "verdict": "成立（日志确定）",
                "act": "对每个写入点跑 owners，确认哪个分支在非采样帧抢写",
            })

    # ---- 7 2 秒窗口达成率
    ev = _phase_events(tl)
    if ev:
        we = [i for i, (_, _, p) in enumerate(ev) if p == "wait_expand"]
        succ = inter = 0
        for i in we:
            nxt = [p for _, _, p in ev[i + 1:i + 4]]
            if "cross_down" in nxt:
                succ += 1
            elif "" in nxt:
                inter += 1
        if len(we) >= 3 and succ + inter > 0 and succ / float(succ + inter) < 0.5:
            items.append({
                "t": "跨层窗口攒不满：wait_expand 成功率低",
                "code": "窗口计时见 dt_main.py 的 _clear_expand_t / wait_expand 分支",
                "log": "wait_expand 进入 %d 次；切下层 %d 次；被复位打断 %d 次；成功率 %.0f%%"
                       % (len(we), succ, inter, 100.0 * succ / (succ + inter)),
                "verdict": "成立（日志确定）",
                "act": "看每次打断时阶段被改成什么（复位原因排行已给）",
            })

    # ---- 8 高频循环
    from collections import Counter, defaultdict
    bucket = defaultdict(list)
    for t, l in sem:
        bucket[_norm_msg(l)].append(t)
    bursts = []
    for msg, ts in bucket.items():
        if len(ts) >= 4:
            b = _burst_of(ts)
            if b >= 4:
                bursts.append((b, len(ts), msg))
    bursts.sort(reverse=True)
    if bursts:
        b, c, msg = bursts[0]
        bad = any(w in msg for w in ("复位", "拉黑", "无路", "失败", "异常", "未接", "不成立", "停止"))
        items.append({
            "t": "同一文案在 2 秒内反复出现",
            "code": "该文案的发射点用 locate 定位（日志原文 → 函数:行）",
            "log": "2 秒内 %d 次 / 共 %d 次：%s" % (b, c, msg),
            "verdict": ("成立（日志确定）" if (b >= 8 and bad)
                        else "观察（正常高频，如攻击/移动，不据此定罪）"),
            "act": "locate 这条文案，看发射点是否在每帧 tick 里无条件下发",
        })

    def _rk(it):
        v = it["verdict"]
        if v.startswith("成立"):
            return 0
        if v.startswith("证据不足"):
            return 1
        if v.startswith("观察"):
            return 2
        return 3

    items.sort(key=_rk)
    items = items[:15]

    if not items:
        emit("  没有可核实的可疑点（或日志/代码都未见异常）")
        return

    for i, it in enumerate(items, 1):
        emit("")
        emit("[%d] %s" % (i, it["t"]))
        emit("    代码证据：%s" % it["code"])
        emit("    日志证据：%s" % it["log"])
        emit("    结论：%s" % it["verdict"])
        emit("    核实动作：%s" % it["act"])

    ok = sum(1 for it in items if it["verdict"].startswith("成立"))
    no = sum(1 for it in items if it["verdict"].startswith("不成立"))
    unk = len(items) - ok - no
    emit("")
    emit("  合计：%d 项；成立 %d，不成立 %d，证据不足 %d。" % (len(items), ok, no, unk))
    emit("  规则：只有『成立』能进根因；『证据不足』必须补日志，不许写成推测。")


def cmd_auto(hint, srcs, trees, ranges, emit):
    """广义取证：问题描述只当提示，不把它当唯一搜索词。

    先全量扫日志信号/状态机/目的地/接线/契约，让 AI 在这些证据里自己定位；
    描述只有在日志或符号里**真的命中**时才追加一段定向证据（加分项，不是主路径）。
    """
    emit("")
    emit("=" * 70)
    emit("自动取证（问题描述只作提示；下列扫描不依赖它命中）")
    emit("=" * 70)
    if hint:
        emit("  问题描述：%s" % hint[:120])
    tl = _timeline(_read_log_lines(LOG))
    sem = []
    if not tl:
        emit("  debug.log 缺失 → 只做代码结构检查")
    else:
        span = tl[-1][0] - tl[0][0]
        trace_n = sum(1 for _, l in tl if _is_trace(l))
        sem = [(t, l) for t, l in tl if not _is_trace(l)]
        emit("")
        emit("【日志总览】%d 行（TRACE %d），%s ~ %s（%.0f 分钟），有效事件 %d 行"
             % (len(tl), trace_n, _hms(tl[0][0]), _hms(tl[-1][0]), span / 60.0, len(sem)))

        from collections import Counter, defaultdict
        sig = [(t, l) for t, l in sem if any(w in l for w in SIGNAL_WORDS)]
        emit("")
        emit("【异常/失败信号】%d 行；按文案排行：" % len(sig))
        cnt = Counter(_norm_msg(l) for _, l in sig)
        first, last = {}, {}
        for t, l in sig:
            k = _norm_msg(l)
            first.setdefault(k, t)
            last[k] = t
        for msg, c in cnt.most_common(8):
            emit("  %4d 次  %s ~ %s  %s" % (c, _hms(first[msg]), _hms(last[msg]), msg))

        bucket = defaultdict(list)
        for t, l in sem:
            bucket[_norm_msg(l)].append(t)
        bursts = []
        for msg, ts in bucket.items():
            if len(ts) >= 4:
                b = _burst_of(ts)
                if b >= 4:
                    bursts.append((b, len(ts), msg))
        bursts.sort(reverse=True)
        emit("")
        emit("【高频循环候选】（2 秒窗口内同文案 >=4 次）")
        if bursts:
            for b, c, msg in bursts[:6]:
                emit("  2秒内 %d 次 / 共 %d 次  %s" % (b, c, msg))
        else:
            emit("  无明显高频循环")

        _phase_report(_phase_events(tl), emit)

        emit("")
        emit("【目的地抖动】")
        _dest_report(sem, emit)

        emit("")
        emit("【最近 12 条有效事件（现场）】")
        for t, l in sem[-12:]:
            emit("  %s %s" % (_hms(t), l.strip()[:140]))

    cmd_wire(srcs, trees, ranges, emit)
    cmd_policy(srcs, trees, emit)

    if hint:
        h = hint.strip()
        hit = [(t, l) for t, l in sem if h in l]
        emit("")
        emit("【问题描述的直接命中】%d 行（仅作补充，不是唯一路径）" % len(hit))
        if hit:
            for t, l in hit[:5]:
                emit("  %s %s" % (_hms(t), l.strip()[:140]))
            cmd_log(h, emit)
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", h) and any(h in s for s in srcs.values()):
            cmd_owners(h, srcs, trees, ranges, emit)
        elif not hit:
            emit("  描述未命中日志/符号 → 不做定向查询，交给 AI 依据全量证据判断。")

    emit("")
    emit("【交给 AI 的判据】以上是机器能自动采集的全部证据；"
         "描述不要求命中，AI 应据此自行提出要补查的符号/日志，再二次取证。")


def cmd_log(key, emit):
    """把“症状日志”变成可判定的证据：循环 / 目标来回翻 / 状态机循环。"""
    emit("")
    emit("=" * 70)
    emit("日志因果分析：%r" % (key if key else "（全部日志，取末尾 20000 行）"))
    emit("=" * 70)
    tl = _timeline(_read_log_lines(LOG))
    if not tl:
        emit("  debug.log 不存在或没有时间戳行")
        return
    TAIL = int(CFG.get("log_tail_lines", 20000))
    WIN = float(CFG.get("burst_window_sec", 2.0))
    MINC = int(CFG.get("burst_min_count", 3))
    sel = [(t, ln) for t, ln in tl if (key in ln if key else True)]
    if not key:
        sel = sel[-TAIL:]
    if not sel:
        emit("  未命中：日志里没有这段文字")
        return

    n = len(sel)
    dur = sel[-1][0] - sel[0][0]
    trace_n = sum(1 for _, ln in sel if _is_trace(ln))
    emit("  命中 %d 行（其中逐帧 TRACE %d 行），时间跨度 %s ~ %s（%.0f 秒）"
         % (n, trace_n, _hms(sel[0][0]), _hms(sel[-1][0]), dur))
    if trace_n:
        emit("  ★TRACE 是每帧多行日志，只说明“每帧都在跑”，不能当循环证据；下列密度统计已剔除 TRACE。")
    sem = [(t, ln) for t, ln in sel if not _is_trace(ln)]
    use = sem if len(sem) >= 3 else sel
    if sem:
        emit("  有效事件（非 TRACE）%d 行" % len(sem))

    m = len(use)
    j, best = 0, (0, 0, 0)
    for i in range(m):
        if j < i:
            j = i
        while j + 1 < m and use[j + 1][0] - use[i][0] <= WIN:
            j += 1
        if j - i + 1 > best[0]:
            best = (j - i + 1, i, j)
    if best[0] >= MINC:
        cnt, i, jj = best
        span = use[jj][0] - use[i][0]
        period = span / (cnt - 1) if cnt > 1 else 0
        emit("  ★疑似循环：%s ~ %s 的 %.1f 秒内出现 %d 次，平均间隔 %.2f 秒"
             % (_hms(use[i][0]), _hms(use[jj][0]), span, cnt, period))
        emit("     判据：同一文案在 %.1f 秒窗口内 >=%d 次；已排除 TRACE。" % (WIN, MINC))
    else:
        emit("  未见高频循环（单次/稀疏，属于正常事件或一次性故障）")

    # 目标目的地来回翻（只认 目标=/goal='dest' 这类真实目的地，不把怪物坐标算进来）
    goal_pairs = []
    for _, ln in use:
        m2 = re.search(r"(?:目标=|goal='dest',\s*)\(\s*([\d.]+)\s*,\s*([\d.]+)\s*\)", ln)
        if m2:
            goal_pairs.append((int(float(m2.group(1))), int(float(m2.group(2)))))
    if goal_pairs:
        uniq = []
        for p in goal_pairs:
            if p not in uniq:
                uniq.append(p)
        flips = sum(1 for k in range(1, len(goal_pairs)) if goal_pairs[k] != goal_pairs[k - 1])
        emit("  目的地出现 %d 次，不同值 %d 个：%s" % (len(goal_pairs), len(uniq), uniq[:6]))
        if len(uniq) <= 3 and flips >= 3:
            emit("  ★目标来回翻：切换 %d 次（值 %s）→ 目的地被两个来源交替写入"
                 % (flips, " / ".join("(%d,%d)" % p for p in uniq)))

    if not key:
        from collections import Counter
        def norm_msg(s):
            s = re.sub(r"\[[^\]]*\]", "", s)
            return re.sub(r"\d+", "#", s).strip()[:90]
        top = Counter(norm_msg(ln) for _, ln in use).most_common(6)
        emit("")
        emit("  出现最多的文案（已排除 TRACE）：")
        for msg, c in top:
            emit("    %5d 次  %s" % (c, msg))

    # 若这段日志里有状态机阶段，自动做阶段诊断
    _phase_report(_phase_events(sel), emit)


# ---------------------------------------------------------------- owners（状态写者矩阵）
def _guard_text(node, parents, lines):
    cur = node
    while True:
        p = parents.get(cur)
        if p is None:
            return ""
        if isinstance(p, (ast.If, ast.While)):
            return norm(seg_of(lines, p.test))[:100]
        if isinstance(p, ast.Try):
            return "try"
        if isinstance(p, (ast.For, ast.AsyncFor)):
            return "loop"
        if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return ""
        cur = p


def cmd_owners(attr, srcs, trees, ranges, emit):
    """列出某状态量的全部写入点/守卫条件/读取点 → 判"驱动权是否唯一"。"""
    emit("")
    emit("=" * 70)
    emit("状态写者矩阵：self.%s" % attr)
    emit("=" * 70)
    writers, readers = [], []
    for fn, tree in trees.items():
        lines = split_lines(srcs[fn])
        parents = {}
        for p in ast.walk(tree):
            for ch in ast.iter_child_nodes(p):
                parents[ch] = p
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                tgts = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in tgts:
                    if (isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name)
                            and t.value.id == "self" and t.attr == attr):
                        fr = enclosing(ranges[fn], node.lineno)
                        _g = _guard_text(node, parents, lines)
                        vk = val_key(node.value)
                        writers.append((fn, node.lineno, fr[2] if fr else "<module>", _g,
                                        "loop" if _g == "loop" else "",
                                        type(node).__name__,
                                        vk[1] if len(vk) > 1 else vk[0]))
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "setattr":
                if (len(node.args) >= 2 and isinstance(node.args[0], ast.Name)
                        and node.args[0].id == "self" and isinstance(node.args[1], ast.Constant)
                        and node.args[1].value == attr):
                    fr = enclosing(ranges[fn], node.lineno)
                    writers.append((fn, node.lineno, fr[2] if fr else "<module>", "setattr(...)", "",
                                    "setattr",
                                    (val_key(node.args[2])[1] if len(node.args) > 2 else "?")))
            elif isinstance(node, ast.Attribute) and node.attr == attr and isinstance(node.ctx, ast.Load):
                fr = enclosing(ranges[fn], node.lineno)
                readers.append((fn, node.lineno, fr[2] if fr else "<module>"))
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                  and node.func.id == "getattr" and len(node.args) >= 2
                  and isinstance(node.args[0], ast.Name) and node.args[0].id == "self"
                  and isinstance(node.args[1], ast.Constant) and node.args[1].value == attr):
                fr = enclosing(ranges[fn], node.lineno)
                readers.append((fn, node.lineno, fr[2] if fr else "<module>"))

    emit("")
    emit("【写入点】 %d 处" % len(writers))
    for fn, ln, fname, guard, loopflag, kind, val in sorted(writers, key=lambda x: (x[0], x[1])):
        emit("  %s:%d  %s  [%s 写 %s]%s  守卫=%s"
             % (fn, ln, fname, kind, val, " 循环内" if loopflag else "", guard or "（无条件）"))
    emit("")
    emit("【读取点】 %d 处" % len(readers))
    for fn, ln, fname in readers[:15]:
        emit("  %s:%d  %s" % (fn, ln, fname))
    if len(readers) > 15:
        emit("  … 其余 %d 处省略" % (len(readers) - 15))

    emit("")
    funcs = sorted(set(w[2] for w in writers))
    vals = set(w[6] for w in writers)
    if len(funcs) >= 2 and vals <= {"True", "False"} and len(vals) == 2:
        t_w = [w[2] for w in writers if w[6] == "True"]
        f_w = [w[2] for w in writers if w[6] == "False"]
        emit("判定：置位/复位对（%s 置 True、%s 复位）——正常状态锁存，不算互抢。"
             % ("、".join(t_w), "、".join(f_w)))
        emit("        只需确认复位点唯一、且复位条件与置位条件真的互补（不是两处各判一次）。")
    elif len(funcs) >= 2:
        emit("★判定：多写者（%d 个函数都在写它，写入值 %s）= 驱动权可能不唯一，第八节第3条高危形态："
             % (len(funcs), sorted(vals)))
        emit("        %s" % "、".join(funcs[:8]))
        emit("        排查法：看这些函数的守卫条件是否互补；若 A 写的条件成立时 B 仍会执行，就会每帧互抢。")
    elif len(funcs) == 1:
        emit("判定：单一写者（%s），驱动权集中，符合第八节第3条。" % funcs[0])
    else:
        emit("判定：没有写入点。要么这个量根本没被维护，要么属性名拼错（去 wire 查）。")


# ---------------------------------------------------------------- wire（接线完整性）
def cmd_wire(srcs, trees, ranges, emit):
    """死定义 + 调用不存在的方法（可抓"回滚引入拼错 def"这类事故）。"""
    emit("")
    emit("=" * 70)
    emit("接线完整性：死定义 / self.xxx() 调用了不存在的方法")
    emit("=" * 70)

    ids = {}
    for fn in FILES:
        if fn not in srcs:
            continue
        c = {}
        try:
            for tok in tokenize.generate_tokens(io.StringIO(srcs[fn]).readline):
                if tok.type == tokenize.NAME:
                    c[tok.string] = c.get(tok.string, 0) + 1
        except Exception:
            pass
        ids[fn] = c
    total_names = {}
    for fn, c in ids.items():
        for k, v in c.items():
            total_names[k] = total_names.get(k, 0) + v

    dead = []
    for fn in ROAM_FILES:
        if fn not in trees:
            continue
        for node in ast.walk(trees[fn]):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if total_names.get(node.name, 0) <= 1 and not node.name.startswith("__"):
                    dead.append((fn, node.lineno, node.name))

    emit("")
    emit("【死定义（定义了没人调）】 %d 处" % len(dead))
    for fn, ln, name in sorted(dead):
        emit("  %s:%d  %s" % (fn, ln, name))

    # 每类方法表 + 已赋值属性名 + 模块级函数 + 导入名
    class_methods, assigned, module_funcs, imported = {}, set(), set(), set()
    for fn, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                class_methods[(fn, node.name)] = {
                    n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                        assigned.add(t.attr)
            if isinstance(node, ast.ClassDef) and node.name:
                for n in node.body:
                    if isinstance(n, ast.Assign):
                        for t in n.targets:
                            if isinstance(t, ast.Name):
                                assigned.add(t.id)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.col_offset == 0:
                module_funcs.add(node.name)
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for a in node.names:
                    imported.add((a.asname or a.name).split(".")[0])

    # 全项目方法并集（跨文件，兼容 mixin：FallLegacy 的方法定义在主类里）
    global_methods = set(module_funcs) | set(imported) | set(assigned)
    for _k, ms in class_methods.items():
        global_methods |= ms

    missing = []
    for fn, tree in trees.items():
        for cls in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
            for node in ast.walk(cls):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name) and node.func.value.id == "self"):
                    a = node.func.attr
                    if a.startswith("__") or a in global_methods or a in assigned:
                        continue
                    missing.append((fn, node.lineno, cls.name, a))

    emit("")
    emit("【self.xxx() 调用了本类没有的方法】 %d 处（P1，可能是继承/动态挂载，需人工确认）" % len(missing))
    for fn, ln, cls, a in sorted(missing)[:20]:
        emit("  %s:%d  在 %s 里  self.%s(...)" % (fn, ln, cls, a))
    if len(missing) > 20:
        emit("  … 其余 %d 处省略" % (len(missing) - 20))
    if not missing:
        emit("  未发现（本类方法表 / 已赋值属性 / 模块函数 / 导入名都能对上）")


# ---------------------------------------------------------------- 修复前后差分（真实效果验证）
def _max_density(sem, win, keyfn):
    """同一文案在 win 秒内的最大出现次数（滑动窗口，代替逐条 O(n²) 扫描）。"""
    from collections import defaultdict, deque
    dq = defaultdict(deque)
    best, bestk = 0, ""
    for t, l in sem:
        k = keyfn(l)
        d = dq[k]
        d.append(t)
        while d and t - d[0] > win:
            d.popleft()
        if len(d) > best:
            best = len(d)
            bestk = k
    return best, bestk


def _split_two_logs(key):
    """key 支持 "修复前.log|修复后.log"；只给一个就当前日志当“修复后”。"""
    if key and "|" in key:
        a, b = key.split("|", 1)
        return a.strip(), b.strip()
    if key:
        return key.strip(), LOG
    return LOG, LOG


def _log_metrics(path):
    """把一份日志压成可比对的指标（修复前/后各跑一次）。"""
    lines = _read_log_lines(path)
    tl = _timeline(lines)
    sem = [(t, l) for t, l in tl if not _is_trace(l)]
    ev = _phase_events(tl)
    m = {"path": path, "lines": len(lines), "events": len(sem), "phases": len(ev),
         "span": 0.0, "resets": 0, "cycle_pairs": 0, "wait": 0, "wait_ok": 0,
         "cross": 0, "dest_flips": 0, "burst": 0, "burst_key": "", "symptom": 0}
    if not tl:
        return m
    m["span"] = max(1.0, tl[-1][0] - tl[0][0])
    seq = [p for _, _, p in ev]
    m["resets"] = sum(1 for p in seq if p == "")
    if len(seq) > 1:
        from collections import Counter
        tr = Counter()
        for i in range(len(seq) - 1):
            tr[(seq[i], seq[i + 1])] += 1
        for (a, b), c in tr.items():
            if a != b and tr.get((b, a), 0) > 0:
                m["cycle_pairs"] += c
    for i, p in enumerate(seq):
        if p == "wait_expand":
            m["wait"] += 1
            nxt = seq[i + 1] if i + 1 < len(seq) else ""
            if nxt == "cross_down":
                m["wait_ok"] += 1
    m["cross"] = sum(1 for p in seq if p == "cross_down")
    goals, last = [], None
    for _, l in sem:
        g = re.search(r"目标=\((\d+),\s*(\d+)\)", l)
        if g:
            cur = (g.group(1), g.group(2))
            if cur != last:
                goals.append(cur)
                last = cur
    m["dest_flips"] = max(0, len(goals) - 1)
    m["burst"], m["burst_key"] = _max_density(
        sem, float(CFG.get("burst_window_sec", 2.0)), _norm_msg)
    m["symptom"] = sum(1 for _, l in sem if any(k in l for k in SYMPTOM))
    return m


def cmd_compare(before, after, emit):
    """修复前/后两份日志的硬指标差分：只看“该消失的消失了吗、该出现的出现了吗”。"""
    emit("")
    emit("=" * 70)
    emit("修复前后差分（用真实运行日志验证，不是看代码猜）")
    emit("=" * 70)
    for p in (before, after):
        if not os.path.exists(p):
            emit("  ★找不到日志：%s" % p)
            emit("  用法：diag.py compare 修复前.log|修复后.log")
            return False
    mb, ma = _log_metrics(before), _log_metrics(after)
    emit("  前：%s" % before)
    emit("  后：%s" % after)
    emit("")
    emit("  指标                     修复前        修复后        变化")
    rows = [
        ("观察时长(秒)", mb["span"], ma["span"], "flat"),
        ("有效事件行", mb["events"], ma["events"], "flat"),
        ("巡游复位次数", mb["resets"], ma["resets"], "down"),
        ("阶段循环对数", mb["cycle_pairs"], ma["cycle_pairs"], "down"),
        ("cross_down 次数", mb["cross"], ma["cross"], "up"),
        ("wait_expand 进入/成功", mb["wait"], ma["wait"], "flat"),
        ("wait_expand 成功率(%)", 100.0 * mb["wait_ok"] / mb["wait"] if mb["wait"] else 0.0,
         100.0 * ma["wait_ok"] / ma["wait"] if ma["wait"] else 0.0, "up"),
        ("目的地翻转次数", mb["dest_flips"], ma["dest_flips"], "down"),
        ("同文案最大 2 秒密度", mb["burst"], ma["burst"], "down"),
        ("症状行数", mb["symptom"], ma["symptom"], "down"),
    ]
    for name, a, b, d in rows:
        if name == "wait_expand 进入/成功":
            emit("  %-22s %5d/%d          %5d/%d          成功 %d→%d"
                 % (name, mb["wait"], mb["wait_ok"], ma["wait"], ma["wait_ok"],
                    mb["wait_ok"], ma["wait_ok"]))
            continue
        if isinstance(a, float) or isinstance(b, float):
            emit("  %-22s %10.1f      %10.1f      %+.1f" % (name, a, b, b - a))
        else:
            emit("  %-22s %10d      %10d      %+d" % (name, a, b, b - a))

    emit("")
    if mb["span"] < 60 or ma["span"] < 60:
        emit("  ★证据不足：有一侧观察时长 < 60 秒，噪声大于信号；先各跑 3~5 分钟再比。")
        return False
    if ma["events"] < 50:
        emit("  ★证据不足：修复后有效事件 < 50 行，日志没跑起来，不能算验证。")
        return False

    rb = mb["resets"] / mb["span"] * 60.0
    ra = ma["resets"] / ma["span"] * 60.0
    cb = mb["cross"] / mb["span"] * 60.0
    ca = ma["cross"] / ma["span"] * 60.0
    improved = (ra <= rb * 0.7) and (ca >= cb or ma["cycle_pairs"] <= mb["cycle_pairs"] * 0.5)
    worse = ra >= rb * 1.3 or ma["cycle_pairs"] >= mb["cycle_pairs"] * 1.5
    emit("  复位频率(次/分)：%.1f → %.1f" % (rb, ra))
    emit("  cross_down 频率(次/分)：%.1f → %.1f" % (cb, ca))
    emit("")
    if improved and not worse:
        emit("  【结论】改善：复位下降 ≥30%%，且前进动作(cross_down)没减少或循环对减半。")
        emit("  提醒：这只能证明“这个症状少了”，要按 audit 的成立条目逐条确认没有换新症状。")
        return True
    if worse:
        emit("  【结论】变差：复位或循环对上升 → 改的东西有新副作用，回滚后再查（git checkout）。")
        return False
    emit("  【结论】证据不足：指标没朝预期方向变，或幅度太小。别宣布“已修复”。")
    emit("  下一步：把两侧日志里 wait_expand→cross_down 的实际序列贴出来，对照 audit 条目。")
    return False


# ---------------------------------------------------------------- policy（跨层进度保活契约）
def cmd_policy(srcs, trees, emit):
    """离线契约：战斗打断跨层流程时，进度必须“暂停”，不许“清零重来”。

    这是“不跨台”的可验证判据：清零 → 每次刷怪都从头再来，永远攒不满 2 秒窗口；
    暂停 → 打完继续原阶段，进度还在。改完代码重跑，PASS/FAIL 立刻见分晓。
    """
    emit("")
    emit("=" * 70)
    emit("跨层进度保活契约（离线静态检查，不启动游戏）")
    emit("=" * 70)
    fn = "dt_main.py"
    tree = trees.get(fn)
    src = srcs.get(fn)
    if not tree or not src:
        emit("  dt_main.py 未读到，跳过")
        return
    lines = split_lines(src)
    target = None
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "_roam_feed_goal":
            target = n
            break
    if target is None:
        emit("  ★找不到 _roam_feed_goal（函数被改名），契约检查跳过")
        return

    def _block_reason(if_node):
        for c in ast.walk(if_node):
            if (isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                    and c.func.attr == "_roam_phase_log" and len(c.args) >= 2):
                a0, a1 = c.args[0], c.args[1]
                if (isinstance(a0, ast.Constant) and a0.value == ""
                        and isinstance(a1, ast.Constant) and isinstance(a1.value, str)):
                    return a1.value
        return ""

    blocks = []
    for n in ast.walk(target):
        if isinstance(n, ast.If):
            why = _block_reason(n)
            if "巡游复位" in why and "见怪" in why:
                blocks.append((n, why))

    if not blocks:
        emit("  N/A  没有找到“见怪…→巡游复位”的复位块（结构已变，契约点要人工复核）")
        return

    rows = []
    seen = set()
    for blk, why in blocks:
        guard = re.sub(r"\s+", " ", seg_of(lines, blk.test)).strip()[:90]
        vals = {}
        for st in blk.body:
            for n in ast.walk(st):
                if isinstance(n, ast.Assign):
                    for tg in n.targets:
                        if (isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name)
                                and tg.value.id == "self"
                                and tg.attr in ("_clear_phase", "_clear_cut_done", "_clear_expand_t")):
                            vals[tg.attr] = (n.lineno, norm(seg_of(lines, n.value)))
        has_guard = ("_clear_phase" in guard
                     and ("wait_expand" in guard or "cross_down" in guard
                          or "_keep" in guard or "_resume" in guard or "not in" in guard))
        if not has_guard:
            for st in blk.body:
                for n in ast.walk(st):
                    if isinstance(n, ast.If):
                        t = norm(seg_of(lines, n.test))
                        if "_clear_phase" in t and ("wait_expand" in t or "cross_down" in t):
                            has_guard = True
                            guard = guard + "  +块内if: " + t[:60]
        dirty = []
        for k, (ln, v) in vals.items():
            if ((k == "_clear_phase" and v in ("''", '""'))
                    or (k == "_clear_cut_done" and v == "False")
                    or (k == "_clear_expand_t" and v in ("0", "0.0"))):
                dirty.append((k, ln, v))
        sig = tuple(sorted((k, ln) for k, ln, _ in dirty))
        if sig and sig in seen:
            continue
        seen.add(sig)
        st = "PASS" if (has_guard or not dirty) else "FAIL"
        rows.append((blk.lineno, why[:30], st, guard, dirty, has_guard))

    for ln, why, st, guard, dirty, has_guard in rows:
        emit("  复位块 dt_main.py:%d  %-26s → %s" % (ln, why, st))
        emit("      守卫=%s" % (guard or "<无>"))
        if st == "FAIL":
            for k, kln, v in dirty:
                emit("      %-16s dt_main.py:%d = %s" % (k, kln, v))
        elif has_guard:
            emit("      阶段保护在守卫里（暂停语义）")

    kill_bad = []
    kill = None
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "_far_note_kill":
            kill = n
            break
    if kill is not None:
        kparents = {}

        def _kw(node, parent):
            kparents[node] = parent
            for ch in ast.iter_child_nodes(node):
                _kw(ch, node)

        _kw(kill, None)

        def _kguard(node):
            cur = node
            while True:
                p = kparents.get(cur)
                if p is None or isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return ""
                if isinstance(p, ast.If):
                    t = re.sub(r"\s+", " ", seg_of(lines, p.test))
                    if ("_clear_phase" in t
                            and ("wait_expand" in t or "cross_down" in t)):
                        return t
                cur = p

        for n in ast.walk(kill):
            if isinstance(n, ast.Assign):
                for tg in n.targets:
                    if (isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name)
                            and tg.value.id == "self"
                            and tg.attr in ("_clear_phase", "_clear_cut_done")):
                        v = norm(seg_of(lines, n.value))
                        if ((tg.attr == "_clear_phase" and v in ("''", '""'))
                                or (tg.attr == "_clear_cut_done" and v == "False")):
                            if not _kguard(n):
                                kill_bad.append((n.lineno, tg.attr, v))
    if kill is None:
        emit("  击杀回调 _far_note_kill            N/A   函数不存在（改名？）")
    else:
        emit("  击杀回调 _far_note_kill            %-4s  %s"
             % ("FAIL" if kill_bad else "PASS",
                "击杀后把回合进度清零（=重来）" if kill_bad else "按阶段保护：跨层进度保留，其余照旧"))
        for ln, k, v in kill_bad[:4]:
            emit("      %-16s dt_main.py:%d = %s" % (k, ln, v))

    # 复位若已抽成统一出口（如 _combat_reset_roam），必须跟进去看它是否保住进度；
    # 否则静态检查只看复位块，会被“把清零搬进 helper”这种重构绕过（假 PASS）。
    helper = None
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "_combat_reset_roam":
            helper = n
            break
    helper_bad = False
    if helper is not None:
        guard_ok = False
        clear_sites = []
        for n in ast.walk(helper):
            if isinstance(n, ast.If):
                t = norm(seg_of(lines, n.test))
                if (("_clear_phase" in t or "_ph" in t) and "in" in t
                        and ("wait_expand" in t or "cross_down" in t)
                        and any(isinstance(x, ast.Return) for x in ast.walk(n))):
                    guard_ok = True
            if isinstance(n, ast.Assign):
                for tg in n.targets:
                    if (isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name)
                            and tg.value.id == "self"
                            and tg.attr in ("_clear_phase", "_clear_cut_done", "_clear_expand_t")):
                        v = norm(seg_of(lines, n.value))
                        if ((tg.attr == "_clear_phase" and v in ("''", '""'))
                                or (tg.attr == "_clear_cut_done" and v == "False")
                                or (tg.attr == "_clear_expand_t" and v in ("0", "0.0"))):
                            clear_sites.append((n.lineno, tg.attr, v))
        helper_bad = not guard_ok
        emit("")
        emit("  统一复位出口 _combat_reset_roam  → %s" % ("FAIL" if helper_bad else "PASS"))
        emit("      清零点 %d 处；阶段保护(if … in wait_expand/cross_down + return)=%s"
             % (len(clear_sites), "有" if guard_ok else "没有"))
        for ln, k, v in clear_sites[:4]:
            emit("      %-16s dt_main.py:%d = %s" % (k, ln, v))

    fail = ([r for r in rows if r[2] == "FAIL"]
            + ([("kill", "", "FAIL")] if kill_bad else [])
            + ([("helper", "", "FAIL")] if helper_bad else []))
    emit("")
    if fail:
        emit("  结论：FAIL —— 战斗打断把跨层进度清零，导致“到对面/算下层/攒 2 秒”每次从头再来；")
        emit("        这就是“不跨台”的机制。修复方向：只在阶段不在 wait_expand/cross_down 时才清。")
    else:
        emit("  结论：PASS —— 战斗打断被当作暂停，阶段/切层标记/放大计时都保留，打完能接着切。")


# ---------------------------------------------------------------- 引擎入口（CLI 与 EXE 共用）
# 解析缓存：同一次运行里 owners/locate/flow 会反复建上下文，3.5MB 单文件每次重解析要十几秒，
# 界面看起来就像卡死。按 (路径, mtime_ns, 大小) 缓存，源码一改自动失效。
_CTX_CACHE = {}


def build_context(emit):
    srcs, trees, ranges = {}, {}, {}
    for fn in FILES:
        p = os.path.join(ROOT, fn)
        if not os.path.exists(p):
            continue
        try:
            st = os.stat(p)
            key = (p, st.st_mtime_ns, st.st_size)
            hit = _CTX_CACHE.get(key)
            if hit is None:
                s = read_text(p)
                t = ast.parse(s, filename=p)
                r = func_ranges(t)
                hit = (s, t, r)
                _CTX_CACHE[key] = hit
            srcs[fn], trees[fn], ranges[fn] = hit
        except Exception as e:
            emit("  [警告] %s 解析失败：%r" % (fn, e))
    SRC.clear()
    SRC.update(srcs)
    return srcs, trees, ranges


def run_cmd(cmd, key=None, update_baseline=False, write_report=True):
    """界面/EXE 调用的唯一入口：返回 (完整报告文本, 退出码)。"""
    buf = []

    def emit(s=""):
        buf.append(str(s))

    emit("巡路诊断器 · 只读/离线 · %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    emit("  项目根目录：%s" % ROOT)
    emit("")
    if not os.path.isdir(ROOT):
        emit("★项目根目录不存在：%s" % ROOT)
        emit("  请先选择/填写正确的项目根目录并保存配置，再点诊断。")
        return "\n".join(buf), 2
    emit("【当前文件状态（并行会话可能正在改，行号随时漂）】")
    meta0 = file_meta()
    for fn, mt, size in meta0:
        emit("  %-16s mtime=%s  %d bytes" % (fn, mt, size))

    srcs, trees, ranges = build_context(emit)
    emit("")
    emit("【本次读取版本指纹（结论只对这几个 sha1 负责）】")
    for fn in FILES:
        if fn in srcs:
            emit("  %-16s sha1=%s" % (fn, hashlib.sha1(srcs[fn].encode("utf-8")).hexdigest()[:8]))

    rc = 0
    if cmd == "scan":
        cmd_scan(srcs, trees, ranges, emit)
    elif cmd == "locate":
        if key:
            cmd_locate(key, srcs, trees, ranges, emit)
        else:
            emit("")
            emit("locate 用法：locate <符号名 或 日志原文片段>")
    elif cmd == "verify":
        rc = cmd_verify(srcs, emit, update_baseline)
    elif cmd == "log":
        cmd_log(key, emit)
    elif cmd == "phases":
        cmd_phases(key, emit)
    elif cmd == "auto":
        cmd_auto(key, srcs, trees, ranges, emit)
    elif cmd == "flow":
        cmd_flow(key, srcs, trees, ranges, emit)
    elif cmd == "chain":
        tgt = _find_target(key or "", srcs, trees)
        if tgt:
            cmd_chain(tgt, srcs, trees, ranges, emit)
        else:
            emit("  找不到目标：请给函数名或问题描述")
    elif cmd == "audit":
        cmd_audit(key, srcs, trees, ranges, emit)
    elif cmd == "suspect":
        cmd_suspect(key, emit)
    elif cmd == "rules":
        cmd_rules(emit)
    elif cmd == "slice":
        cmd_slice(key, srcs, trees, ranges, emit)
    elif cmd == "compare":
        before, after = _split_two_logs(key)
        cmd_compare(before, after, emit)
    elif cmd == "gate":
        before, after = _split_two_logs(key)
        n0 = len(buf)
        cmd_policy(srcs, trees, emit)
        pol_fail = sum(1 for x in buf[n0:] if "FAIL" in x)
        n1 = len(buf)
        rcv = cmd_verify(srcs, emit, update_baseline)
        ver_fail = sum(1 for x in buf[n1:] if "FAIL" in x)
        okcmp = cmd_compare(before, after, emit)
        emit("")
        emit("=" * 70)
        emit("修复验收总表（三项全过才算“真修了”）")
        emit("=" * 70)
        emit("  %-24s %s" % ("契约(不跨台进度保住)", "PASS" if pol_fail == 0 else "FAIL"))
        emit("  %-24s %s" % ("回归(原有 5 条契约)", "PASS" if (rcv == 0 and ver_fail == 0) else "FAIL"))
        emit("  %-24s %s" % ("真实日志差分(前/后)", "PASS" if okcmp else "FAIL"))
        rc = 0 if (pol_fail == 0 and rcv == 0 and ver_fail == 0 and okcmp) else 1
        if rc == 0:
            emit("  【结论】三项全过：契约没破、老功能没坏、真实运行症状下降。")
        else:
            emit("  【结论】未通过：别写“已修复”。按上面 FAIL 的那一项回去补证据/改代码。")
    elif cmd == "owners":
        if key:
            cmd_owners(key, srcs, trees, ranges, emit)
        else:
            emit("")
            emit("owners 用法：owners <状态属性名>（不带 self.，如 owners _fall_latched）")
    elif cmd == "wire":
        cmd_wire(srcs, trees, ranges, emit)
    elif cmd == "policy":
        cmd_policy(srcs, trees, emit)
    else:  # all
        cmd_scan(srcs, trees, ranges, emit)
        if key:
            cmd_locate(key, srcs, trees, ranges, emit)
            cmd_log(key, emit)
            if "巡游" in key or "阶段" in key:
                cmd_phases(key, emit)
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key):
                cmd_owners(key, srcs, trees, ranges, emit)
        cmd_wire(srcs, trees, ranges, emit)
        cmd_policy(srcs, trees, emit)
        rc = cmd_verify(srcs, emit, update_baseline)

    meta1 = file_meta()
    changed = [(a[0], a[1], b[1]) for a, b in zip(meta0, meta1) if (a[1], a[2]) != (b[1], b[2])]
    if changed:
        emit("")
        emit("★警告：以下文件在本次运行期间被改动，上面的行号/结论可能不一致：")
        for fn, old, new in changed:
            emit("  %s  %s → %s" % (fn, old, new))

    try:
        if write_report:
            text_all = "\n".join(buf)
            with open(REPORT, "w", encoding="utf-8") as f:
                f.write(text_all)
            # 每次取证另存一份到 out\history\，report.txt 只保留最新——
            # 用户要"哪一次取证"可回查时，按时间戳找，不再被下一次覆盖。
            hist = os.path.join(OUT, "history")
            try:
                os.makedirs(hist, exist_ok=True)
                stamp = time.strftime("%Y%m%d_%H%M%S")
                cmd_tag = cmd if cmd.isascii() else "cmd"
                hp = os.path.join(hist, "%s_%s.txt" % (stamp, cmd_tag))
                with open(hp, "w", encoding="utf-8") as f:
                    f.write(text_all)
                emit("")
                emit("本次取证存档：%s" % hp)
            except Exception as e:
                emit("")
                emit("取证存档失败：%r" % (e,))
    except Exception as e:
        emit("")
        emit("报告写入失败：%r" % (e,))
    return "\n".join(buf), rc


def main():
    ap = argparse.ArgumentParser(description="巡路诊断器：定位 + 验证")
    ap.add_argument("cmd", nargs="?", default="all",
                    choices=["scan", "locate", "verify", "log", "owners", "wire", "phases", "policy", "auto", "flow", "chain", "audit", "suspect", "rules", "slice", "compare", "gate", "all"])
    ap.add_argument("key", nargs="?", default=None, help="locate 的关键词/符号名；owners 的属性名；log 的日志片段")
    ap.add_argument("--update-baseline", action="store_true")
    args = ap.parse_args()
    text, rc = run_cmd(args.cmd, args.key, args.update_baseline)
    print(text)
    print("")
    print("报告已写入：%s" % REPORT)
    sys.exit(rc)


if __name__ == "__main__":
    main()
