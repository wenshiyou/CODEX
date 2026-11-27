# -*- coding: utf-8 -*-
"""dt_indep_switch.py —— 【两个开关】：启动 / 捡物（完全独立，不共用任何现有配置）

★★用户 2026-11-11 定稿纪律（照做，别自作聪明加第三个）
  1) 只有两个开关：
        启动 = 打怪 + 回位（一起开、一起停，一个开关管）
        捡物 = 单独一个开关，自己带【多久捡一次】的时间
  2) 完全独立：不 import dt_main / core / inplace_mode / ui_pages / 任何现有业务模块。
  3) 不共用现有开关：不复用 _inplace_enabled、不复用 inplace_settings.json、
     不复用 _random_running / _pickup_running。自己的盘 = data/dt_indep_switch.json。
  4) 写盘照仓库铁律：先 json.dumps() 成功，再 write()。绝不 dump 中途炸把文件截断。

对外 API（纯函数，无副作用、不起线程、不装钩子）：
    cfg  = load()                 读盘（坏/不存在 → 返回默认）
    ok   = save(cfg)              落盘（先 dumps 后 write）
    on   = is_on('run')           启动开关是否开着（'run' = 打怪+回位）
    on   = is_on('pickup')        捡物开关是否开着
    got  = set_on('run', True)    写开关并落盘 → 返回落盘后回读的真实值
    gap  = pickup_gap_s()         捡物「多久捡一次」区间 (min,max) 秒
    gap  = set_pickup_gap(lo,hi)  设捡物间隔 → 返回回读值

命令行：
    python dt_indep_switch.py                 看状态
    python dt_indep_switch.py run on          打开【打怪】（打怪+回位）
    python dt_indep_switch.py pickup on       打开【捡物】
    python dt_indep_switch.py pickup gap 3 6  捡物改成 3~6 秒一次
"""
import os
import json
import copy

HERE = os.path.dirname(os.path.abspath(__file__))
_DATA_DIR = os.path.join(HERE, "data")

# ★自己的盘，与 inplace_settings.json / input_config.json 全部无关
SWITCH_FILE = os.path.join(_DATA_DIR, "dt_indep_switch.json")

# ★★只有两个开关（用户定稿：打怪就是启动）
SWITCHES = ("run", "pickup")
_CN = {"run": "打怪", "pickup": "捡物"}

# 内部实现仍分打怪/回位两段动作，但对外只由 'run' 一个开关控制
RUN_PARTS = ("fight", "back")

# ── 默认结构 ────────────────────────────────────────────────
_DEFAULT = {
    "_v": 3,                       # 3 = 两开关结构（启动 / 捡物）
    "_note": "两个开关：启动(打怪+回位) / 捡物。改一个不影响另一个。",
    "run": {
        "enabled": False,
        # 打怪参数
        "range_x": 350,            # X 射程(px)
        "range_y_up": 70,          # 上行带(px)
        "range_y_down": 70,        # 下行带(px)
        "atk_key": "x",
        "cast_gap_min_s": 0.5,     # 两次出手最短间隔(秒，实际用带随机)
        "cast_gap_max_s": 1.2,
        # 回位参数
        "back_tol_px": 14,         # 判定"已回位"的容差(屏上px)
        "back_gap_min_s": 1.0,     # 多久检查一次回位
        "back_gap_max_s": 2.0,
    },
    "pickup": {
        "enabled": False,
        "key": "z",                # 捡物键
        "every_min_s": 3.0,        # ★多久捡一次（最短秒）
        "every_max_s": 6.0,        # ★多久捡一次（最长秒）
        "max_per_round": 6,        # 一轮最多按几次（防死按）
    },
}


# ──────────────────────────────────────────────────────────────
# 内部
# ──────────────────────────────────────────────────────────────
def _deep_merge(base, over):
    """白名单深合并：只认 base 已有的键，over 里多出来的丢（防旧盘塞垃圾）。"""
    out = copy.deepcopy(base)
    if not isinstance(over, dict):
        return out
    for k, v in over.items():
        if k not in out:
            continue
        if isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        elif isinstance(out[k], dict) and not isinstance(v, dict):
            continue
        else:
            out[k] = v
    return out


def _ensure_dir():
    try:
        if not os.path.isdir(_DATA_DIR):
            os.makedirs(_DATA_DIR)
        return True
    except Exception:
        return False


def _num(v, dft, lo=None, hi=None):
    try:
        n = float(v)
    except Exception:
        return dft
    if lo is not None and n < lo:
        return dft
    if hi is not None and n > hi:
        return dft
    return n


# ──────────────────────────────────────────────────────────────
# 对外 API
# ──────────────────────────────────────────────────────────────
def load():
    """读盘 → 完整结构。文件不存在/坏掉 → 默认（不抛）。"""
    try:
        with open(SWITCH_FILE, "r", encoding="utf-8") as f:
            doc = json.load(f)
    except Exception:
        return copy.deepcopy(_DEFAULT)
    if not isinstance(doc, dict):
        return copy.deepcopy(_DEFAULT)
    return _deep_merge(_DEFAULT, doc)


def save(cfg):
    """落盘。★先 dumps 成功再 write —— 绝不 dump 中途炸把文件截断。"""
    if not isinstance(cfg, dict):
        return False
    if not _ensure_dir():
        return False
    try:
        _txt = json.dumps(cfg, ensure_ascii=False, indent=2)
    except Exception:
        return False
    try:
        with open(SWITCH_FILE, "w", encoding="utf-8") as f:
            f.write(_txt)
        return True
    except Exception:
        return False


def _ck(name):
    n = str(name or "").strip().lower()
    # 兼容老名字：fight/back/patrol 都归到 'run'（打怪+回位是一个开关）
    if n in ("fight", "back", "patrol", "run", "start"):
        return "run"
    if n in ("pickup", "pick"):
        return "pickup"
    return None


def is_on(name):
    """该开关是否开着。名字不认识 → False。"""
    n = _ck(name)
    if not n:
        return False
    return bool((load().get(n) or {}).get("enabled", False))


def set_on(name, want):
    """写开关并落盘 → 返回【落盘后回读到的真实值】。

    ★回读而不是直接返回 want：盘写失败时不能骗调用方说"已经开了"。
    """
    n = _ck(name)
    if not n:
        return False
    cfg = load()
    cfg.setdefault(n, {})["enabled"] = bool(want)
    if not save(cfg):
        return False
    return bool((load().get(n) or {}).get("enabled", False))


def params(name):
    """取该开关自己的参数【副本】（不含 enabled）。改返回值不影响盘。"""
    n = _ck(name)
    if not n:
        return {}
    p = copy.deepcopy((load().get(n) or {}))
    p.pop("enabled", None)
    return p


def set_params(name, patch):
    """更新该开关参数（只认已有键）并落盘 → 返回落盘后的参数副本。"""
    n = _ck(name)
    if not n:
        return {}
    cfg = load()
    cur = copy.deepcopy(cfg.get(n) or {})
    en = cur.get("enabled", False)
    if isinstance(patch, dict):
        for k, v in patch.items():
            if k == "enabled" or k not in cur:
                continue
            cur[k] = v
    cur["enabled"] = en          # 参数改动绝不顺带改开关
    cfg[n] = cur
    if not save(cfg):
        return params(n)
    return params(n)


# ── 捡物专用：多久捡一次 ────────────────────────────────────
def pickup_gap_s():
    """捡物「多久捡一次」区间 → (min_s, max_s)，已消毒且保证 min<=max。

    调用方拿到后自己 random.uniform(min, max) 取实际间隔（反测谎：绝不固定）。
    盘里值坏掉 → 回默认 (3.0, 6.0)。
    """
    p = params("pickup")
    lo = _num(p.get("every_min_s"), 3.0, lo=0.2, hi=3600.0)
    hi = _num(p.get("every_max_s"), 6.0, lo=0.2, hi=3600.0)
    if lo > hi:
        lo, hi = hi, lo
    return (float(lo), float(hi))


def set_pickup_gap(lo_s, hi_s):
    """设捡物间隔并落盘 → 返回回读的 (min,max)。倒置自动纠正。"""
    lo = _num(lo_s, 3.0, lo=0.2, hi=3600.0)
    hi = _num(hi_s, 6.0, lo=0.2, hi=3600.0)
    if lo > hi:
        lo, hi = hi, lo
    set_params("pickup", {"every_min_s": lo, "every_max_s": hi})
    return pickup_gap_s()


def snapshot():
    """两个开关的当前状态（只读快照），给面板/诊断展示用。"""
    cfg = load()
    out = {}
    for n in SWITCHES:
        seg = cfg.get(n) or {}
        out[n] = {"cn": _CN[n],
                  "enabled": bool(seg.get("enabled", False)),
                  "params": params(n)}
    return out


def show():
    """打印两个开关状态。纯 stdout，不写盘。"""
    print("=" * 68)
    print("打怪 / 捡物 —— 两个完全独立开关")
    print("  自己的盘: %s" % SWITCH_FILE)
    print("  不共用: inplace_settings.json / input_config.json / _inplace_enabled")
    print("=" * 68)
    snap = snapshot()
    for n in SWITCHES:
        s = snap[n]
        print("\n[%s] %s = %s" % (n, s["cn"], "开 ●" if s["enabled"] else "关 ○"))
        if n == "pickup":
            _g = pickup_gap_s()
            print("    %-18s = %.1f ~ %.1f 秒（多久捡一次）" % ("every_gap_s", _g[0], _g[1]))
        for k, v in s["params"].items():
            if n == "pickup" and k in ("every_min_s", "every_max_s"):
                continue
            print("    %-18s = %r" % (k, v))
    print("\n" + "-" * 68)
    print("开关：打怪=%s   捡物=%s" % (
        "开" if snap["run"]["enabled"] else "关",
        "开" if snap["pickup"]["enabled"] else "关"))
    print("-" * 68)


# ──────────────────────────────────────────────────────────────
# 命令行
# ──────────────────────────────────────────────────────────────
def _main(argv):
    if not argv:
        show()
        return 0
    tgt = str(argv[0]).strip().lower()
    if _ck(tgt) == "pickup" and len(argv) >= 2 and str(argv[1]).strip().lower() == "gap":
        if len(argv) < 4:
            print("用法: python dt_indep_switch.py pickup gap <最短秒> <最长秒>")
            return 2
        g = set_pickup_gap(argv[2], argv[3])
        print("捡物间隔 → %.1f ~ %.1f 秒" % (g[0], g[1]))
        show()
        return 0
    if len(argv) < 2:
        print("用法: python dt_indep_switch.py [run|pickup] [on|off]")
        print("      python dt_indep_switch.py pickup gap <最短> <最长>")
        print("      python dt_indep_switch.py            # 看状态")
        return 2
    act = str(argv[1]).strip().lower()
    if act not in ("on", "off", "1", "0", "true", "false"):
        print("动作只能是 on / off")
        return 2
    want = act in ("on", "1", "true")
    if tgt == "all":
        for n in SWITCHES:
            got = set_on(n, want)
            print("[%s] %s → %s" % (n, _CN[n], "开" if got else "关"))
    elif _ck(tgt):
        got = set_on(tgt, want)
        print("[%s] %s → %s" % (_ck(tgt), _CN[_ck(tgt)], "开" if got else "关"))
    else:
        print("目标只能是 run / pickup / all")
        return 2
    show()
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(_main(sys.argv[1:]))
