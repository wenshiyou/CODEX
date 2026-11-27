# -*- coding: utf-8 -*-
"""dt_indep_launcher.py —— 打怪 / 回位 / 捡物 的【完全独立启动开关】

★设计纪律（2026-11-11 用户定稿）:
  1) 完全独立: 不 import dt_main / core / ui_pages / 任何现有业务模块。
  2) 相互不影响: 打怪/回位/捡物 各有一个启动开关, 各管各的, 可以任意组合;
     开回位不影响打怪, 关捡物不影响另外两个。
  3) 开关也自己做: 自己的盘 = data/dt_indep_launcher.json, 自己的状态机,
     不复用 运行/停止、_running、_inplace_enabled、_random_running、_pickup_running。
  4) 只管"要不要跑"这一件事, 不实现跑的动作:
     本模块提供 start/stop/is_running/which_running 纯状态接口,
     实际动作(发键、走位、识别)由原来的实现去做, 要来读本模块状态即可。
     反过来本模块【不调】任何人 —— 这样任何一方坏掉都牵连不到另一方。
  5) 写盘照铁律: 先 json.dumps 成功再 write。
  6) 不起线程、不装钩子、不碰 cv2/tk/Qt。纯 Python 状态对象。

对外接口(全部无副作用、可重复调用、幂等):
    L = Launcher()              实例(内存态; 读盘恢复上次的"开/关"意向)
    L.start('fight') / ('back') / ('pickup') / ('all')
    L.stop('fight')  / ('back') / ('pickup') / ('all')
    L.is_running('fight')       True/False
    L.which_running()           ['fight','back'] 这样
    L.toggle('pickup')          翻转并返回新状态
    L.status()                  三块完整状态(含从 dt_indep_switch 读来的参数快照)
    L.show()                    打印

命令行:
    python dt_indep_launcher.py                 看状态
    python dt_indep_launcher.py start fight
    python dt_indep_launcher.py start all
    python dt_indep_launcher.py stop back
    python dt_indep_launcher.py toggle pickup
"""
import os
import json
import time
import copy

HERE = os.path.dirname(os.path.abspath(__file__))

# ★自己的盘, 与 dt_indep_switch.json / inplace_settings.json 全无关
LAUNCH_FILE = os.path.join(HERE, "data", "dt_indep_launcher.json")

BLOCKS = ("fight", "back", "pickup")
_CN = {"fight": "打怪", "back": "回位", "pickup": "捡物"}

_DEFAULT = {
    "_v": 1,
    "_note": "打怪/回位/捡物 启动开关。只记意向(想不想跑), 不记运行中状态。",
    "fight": {"want": False},
    "back": {"want": False},
    "pickup": {"want": False},
}


def _ensure_dir():
    try:
        d = os.path.dirname(LAUNCH_FILE)
        if not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        return True
    except Exception:
        return False


class Launcher(object):
    """三个完全独立的启动开关。

    内存里维护 running 集合; 盘上只记 want(意向), 重启后可以按意向恢复,
    但【默认不自动开跑】—— 要不要真的跑由调用方显式 start, 免得又出现
    "盘里留着 True 把运行按钮劫持" 那类问题。
    """

    def __init__(self, autoload=True):
        self._running = set()          # 本次进程内真正开着的块
        self._want = {b: False for b in BLOCKS}
        self._t_start = {}             # 每块开始时间戳(诊断用)
        if autoload:
            self._load()

    # ── 盘 ──────────────────────────────────────────────
    def _load(self):
        try:
            with open(LAUNCH_FILE, "r", encoding="utf-8") as f:
                doc = json.load(f)
        except Exception:
            return
        if not isinstance(doc, dict):
            return
        for b in BLOCKS:
            seg = doc.get(b)
            if isinstance(seg, dict):
                self._want[b] = bool(seg.get("want", False))
        # ★只恢复"意向", 不恢复"运行中": running 一律从空开始。
        #   理由同 _inplace_enabled 不继承磁盘(用户 2026-11-05 定稿的同类问题)。

    def _save(self):
        doc = {"_v": 1,
               "_note": "打怪/回位/捡物 启动开关。只记意向(想不想跑)。"}
        for b in BLOCKS:
            doc[b] = {"want": bool(self._want.get(b, False))}
        if not _ensure_dir():
            return False
        try:
            _txt = json.dumps(doc, ensure_ascii=False, indent=2)
        except Exception:
            return False           # 序列化失败: 不动盘
        try:
            with open(LAUNCH_FILE, "w", encoding="utf-8") as f:
                f.write(_txt)
            return True
        except Exception:
            return False

    # ── 开关 ────────────────────────────────────────────
    def _targets(self, block):
        b = str(block or "").strip().lower()
        if b == "all":
            return list(BLOCKS)
        if b in BLOCKS:
            return [b]
        return []

    def start(self, block="all"):
        """打开该块启动开关 → 返回真正开起来的块列表。"""
        ts = self._targets(block)
        if not ts:
            return []
        now = time.time()
        for b in ts:
            self._running.add(b)
            self._want[b] = True
            self._t_start.setdefault(b, now)
        self._save()
        return [b for b in ts if b in self._running]

    def stop(self, block="all"):
        """关闭该块启动开关 → 返回真正关掉的块列表。"""
        ts = self._targets(block)
        if not ts:
            return []
        for b in ts:
            self._running.discard(b)
            self._want[b] = False
            self._t_start.pop(b, None)
        self._save()
        return ts

    def toggle(self, block):
        """翻转一块 → 返回翻后的 bool。不认 all(翻转 all 语义不清)。"""
        b = str(block or "").strip().lower()
        if b not in BLOCKS:
            return False
        if b in self._running:
            self.stop(b)
            return False
        self.start(b)
        return True

    # ── 查询 ────────────────────────────────────────────
    def is_running(self, block):
        return str(block or "").strip().lower() in self._running

    def want(self, block):
        return bool(self._want.get(str(block or "").strip().lower(), False))

    def which_running(self):
        return [b for b in BLOCKS if b in self._running]

    def any_running(self):
        return bool(self._running)

    def uptime(self, block):
        t = self._t_start.get(str(block or "").strip().lower())
        return (time.time() - t) if t else 0.0

    def status(self):
        """三块完整状态。参数若 dt_indep_switch 在场就带上(只读), 不在场也不报错。"""
        _params = {}
        try:
            import dt_indep_switch as _sw
            for b in BLOCKS:
                _params[b] = _sw.params(b)
        except Exception:
            _params = {b: {} for b in BLOCKS}
        out = {}
        for b in BLOCKS:
            out[b] = {"cn": _CN[b],
                      "running": b in self._running,
                      "want": bool(self._want.get(b, False)),
                      "uptime_s": round(self.uptime(b), 2),
                      "params": _params.get(b, {})}
        return out

    def show(self):
        print("=" * 68)
        print("打怪 / 回位 / 捡物 —— 完全独立启动开关")
        print("  自己的盘: %s" % LAUNCH_FILE)
        print("  不共用: 运行/停止、_running、_inplace_enabled、_random_running、_pickup_running")
        print("=" * 68)
        st = self.status()
        for b in BLOCKS:
            s = st[b]
            mark = "已启动 ●" if s["running"] else "未启动 ○"
            up = ("  已跑 %.1fs" % s["uptime_s"]) if s["running"] else ""
            print("\n[%s] %s  %s%s" % (b, s["cn"], mark, up))
            print("    上次意向(want) = %r" % (s["want"],))
            if s["params"]:
                for k, v in s["params"].items():
                    print("    %-16s = %r" % (k, v))
        n = len([b for b in BLOCKS if st[b]["running"]])
        print("\n" + "-" * 68)
        print("合计启动 %d / %d 块（三块互不影响，可任意组合）" % (n, len(BLOCKS)))
        print("-" * 68)


# ──────────────────────────────────────────────────────────────
# 命令行
# ──────────────────────────────────────────────────────────────
def _main(argv):
    L = Launcher()
    if not argv:
        L.show()
        return 0
    act = argv[0].strip().lower()
    tgt = argv[1].strip().lower() if len(argv) > 1 else "all"
    if act == "start":
        got = L.start(tgt)
        print("启动 → %s" % ("、".join(_CN[b] for b in got) if got else "（无有效目标）"))
    elif act == "stop":
        got = L.stop(tgt)
        print("停止 → %s" % ("、".join(_CN[b] for b in got) if got else "（无有效目标）"))
    elif act == "toggle":
        v = L.toggle(tgt)
        print("翻转 %s → %s" % (_CN.get(tgt, tgt), "开" if v else "关"))
    elif act == "status":
        L.show()
        return 0
    else:
        print("用法: python dt_indep_launcher.py [start|stop|toggle|status] [fight|back|pickup|all]")
        return 2
    L.show()
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(_main(sys.argv[1:]))
