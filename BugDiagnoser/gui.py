# -*- coding: utf-8 -*-
"""BUG 诊断器 · 极简界面：输入问题 → 只给结论（原因/位置/修复/证据）。

设计原则（按用户 2026-11-15 要求）：
  1) 只显示最终定论，不显示取证过程、不显示“先…再…最后…”；
  2) 后台照旧全量取证（模块定位 → 调用链 → 逐条核实 → 日志取证），但只把结论抛到界面；
  3) 大模型只调用一次，强约束四行输出；没配大模型时用本地规则直接给结论；
  4) 过程全部落盘 out\\report.txt / out\\ai_raw.txt，需要时再看。
"""
import json
import os
import queue
import re
import sys
import threading
import time
import traceback

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import diag
import llm

APP_TITLE = "BUG 诊断器"
FONT = ("Microsoft YaHei UI", 10)
FONT_MONO = ("Consolas", 10)

SYS_PROMPT = (
    "你是这个项目的根因分析员。只输出下面四行，不要任何过程、不要清单、不要寒暄、不要建议补查：\n"
    "原因：<一句话说清机制，为什么会这样>\n"
    "位置：<文件:行号 或 函数名；必须来自给定证据，不许猜>\n"
    "修复：<最小改动，具体到把什么改成什么>\n"
    "证据：<一条代码事实或日志原句>\n"
    "规则：\n"
    "1) 位置必须能在证据里找到，找不到就写“位置：证据不足（缺 XX）”；\n"
    "2) 不许写“可能/也许”，不确定就承认证据不足；\n"
    "3) 不许给多套方案，只给一套。\n"
)


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _mark(name, text):
    try:
        os.makedirs(diag.OUT, exist_ok=True)
        with open(os.path.join(diag.OUT, name), "w", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass


class App(object):
    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("980x620")
        self.cfg = diag.load_cfg()
        raw = _read_json(diag.CFG_PATH)
        if raw:
            self.cfg.update(raw)
        self.q = queue.Queue()
        self.busy = False
        self._t0 = time.time()
        self._busy_text = ""
        self.last_evidence = ""

        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)
        root.rowconfigure(4, weight=2)

        # 1) 项目根
        top = ttk.Frame(root)
        top.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 2))
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="项目根目录").pack(side="left")
        self.var_root = tk.StringVar(value=self.cfg.get("project_root") or "")
        ttk.Entry(top, textvariable=self.var_root, font=FONT).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(top, text="浏览", command=self.on_browse).pack(side="left")
        ttk.Button(top, text="设置", command=self.on_settings).pack(side="left", padx=(6, 0))

        # 2) 问题
        ttk.Label(root, text="问题（写现象就行，不用写模块名）").grid(
            row=1, column=0, sticky="w", padx=10, pady=(8, 0))
        self.txt_q = tk.Text(root, font=FONT, height=4, wrap="word")
        self.txt_q.grid(row=2, column=0, sticky="nsew", padx=10, pady=4)

        # 3) 按钮行
        bar = ttk.Frame(root)
        bar.grid(row=3, column=0, sticky="ew", padx=10, pady=(2, 2))
        self.btn = ttk.Button(bar, text="出结论", command=self.on_analyze)
        self.btn.pack(side="left")
        ttk.Button(bar, text="清空", command=self.on_clear).pack(side="left", padx=8)
        ttk.Button(bar, text="看原始取证", command=self.on_open_report).pack(side="left")

        # 4) 结果（只显示结论）
        self.txt_out = tk.Text(root, font=FONT_MONO, wrap="word", state="disabled",
                               background="#fbfbfb")
        self.txt_out.grid(row=4, column=0, sticky="nsew", padx=10, pady=4)

        self.var_status = tk.StringVar(value="就绪：填问题 → 点「出结论」")
        ttk.Label(root, textvariable=self.var_status, anchor="w", relief="sunken").grid(
            row=5, column=0, sticky="ew", padx=10, pady=(0, 8))

        root.after(100, self._pump)

    # ------------------------------------------------------------ 交互
    def on_browse(self):
        d = filedialog.askdirectory(title="选择项目根目录（diagnoser 要查哪个项目）",
                                    initialdir=self.var_root.get() or "C:\\")
        if d:
            self.var_root.set(d)
            self._save_cfg()

    def _save_cfg(self):
        cfg = dict(self.cfg)
        cfg["project_root"] = self.var_root.get().strip()
        if not cfg.get("source_files"):
            cfg["source_files"] = ["dt_main.py", "roam_mod.py", "roam.py", "roam_legacy.py"]
        cfg.setdefault("log_file", "debug.log")
        cfg.setdefault("log_tail_lines", 20000)
        cfg.setdefault("burst_window_sec", 2.0)
        cfg.setdefault("burst_min_count", 3)
        try:
            with open(diag.CFG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            self.cfg = cfg
            diag.apply_cfg(cfg)
            return True
        except Exception as e:
            messagebox.showerror(APP_TITLE, "保存配置失败：%r" % (e,))
            return False

    def on_settings(self):
        w = tk.Toplevel(self.root)
        w.title("设置（大模型，可留空）")
        w.geometry("640x300")
        w.columnconfigure(1, weight=1)
        l = dict(self.cfg.get("llm") or {})
        v_base = tk.StringVar(value=l.get("base_url") or "")
        v_key = tk.StringVar(value=l.get("api_key") or "")
        v_model = tk.StringVar(value=l.get("model") or "")
        v_to = tk.StringVar(value=str(l.get("timeout") or 300))

        for i, (lab, var, hint) in enumerate([
            ("base_url", v_base, "例如 https://api.deepseek.com/v1"),
            ("API Key", v_key, ""),
            ("模型名", v_model, "例如 deepseek-chat / deepseek-v4-pro"),
            ("超时秒", v_to, ""),
        ]):
            ttk.Label(w, text=lab).grid(row=i, column=0, sticky="w", padx=10, pady=6)
            e = ttk.Entry(w, textvariable=var, font=FONT, show="*" if lab == "API Key" else "")
            e.grid(row=i, column=1, sticky="ew", padx=6, pady=6)
            if hint:
                ttk.Label(w, text=hint, foreground="#666").grid(row=i, column=2, sticky="w")

        def save():
            cfg = dict(self.cfg)
            cfg["llm"] = {"base_url": v_base.get().strip(), "api_key": v_key.get().strip(),
                          "model": v_model.get().strip(),
                          "timeout": int(v_to.get() or 300)}
            try:
                with open(diag.CFG_PATH, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, ensure_ascii=False, indent=2)
                self.cfg = cfg
                diag.apply_cfg(cfg)
                w.destroy()
                self._status("设置已保存")
            except Exception as e:
                messagebox.showerror(APP_TITLE, "保存失败：%r" % (e,))

        def test():
            tmp = {"base_url": v_base.get().strip(), "api_key": v_key.get().strip(),
                   "model": v_model.get().strip(), "timeout": int(v_to.get() or 60)}
            try:
                ans = llm.chat([{"role": "user", "content": "只回复两个字：连通"}], tmp, 60)
                messagebox.showinfo(APP_TITLE, "连接成功：%s" % (ans or "").strip()[:60])
            except Exception as e:
                messagebox.showerror(APP_TITLE, "连接失败：%s" % (e,))

        b = ttk.Frame(w)
        b.grid(row=4, column=0, columnspan=3, sticky="w", padx=10, pady=10)
        ttk.Button(b, text="保存", command=save).pack(side="left")
        ttk.Button(b, text="测试连接", command=test).pack(side="left", padx=8)

    def on_analyze(self):
        if self.busy:
            return
        if not self._save_cfg():
            return
        q = self.txt_q.get("1.0", "end").strip()
        self._set(self.txt_out, "")
        self._busy(True, "定位中")
        threading.Thread(target=self._worker, args=(q,), daemon=True).start()

    def on_clear(self):
        self.txt_q.delete("1.0", "end")
        self._set(self.txt_out, "")
        self.last_evidence = ""
        self._status("已清空")

    def on_open_report(self):
        p = os.path.join(diag.OUT, "report.txt")
        if not os.path.exists(p):
            messagebox.showinfo(APP_TITLE, "还没有取证记录")
            return
        try:
            os.startfile(p)
        except Exception as e:
            messagebox.showerror(APP_TITLE, "打开失败：%r" % (e,))

    # ------------------------------------------------------------ 后台：取证 → 结论
    def _worker(self, question):
        try:
            t0 = time.time()
            # 1) 全量取证（过程不给界面看）
            text, _ = diag.run_cmd("flow", question, False, write_report=True)
            self.last_evidence = text
            digest, top = self._digest(text)
            if top:
                self.q.put(("status", "追调用链：%s" % top))
                try:
                    ch, _ = diag.run_cmd("chain", top, False, write_report=False)
                    digest += "\n\n【调用链 %s】\n%s" % (top, self._chain_brief(ch))
                except Exception as e:
                    digest += "\n【调用链 %s 失败：%r】" % (top, e)
            self.q.put(("status", "证据齐了（%.0fs），出结论中" % (time.time() - t0)))
            # 2) 大模型：一次调用，只收四行
            l = self.cfg.get("llm") or {}
            if l.get("base_url") and l.get("model"):
                msgs = [{"role": "system", "content": SYS_PROMPT},
                        {"role": "user", "content": "问题：%s\n\n证据：\n%s" % (question, digest)}]
                try:
                    ans = llm.chat(msgs, l, timeout=int(l.get("timeout") or 300))
                    try:
                        with open(os.path.join(diag.OUT, "ai_raw.txt"), "w", encoding="utf-8") as f:
                            f.write(ans or "")
                    except Exception:
                        pass
                    out = self._four_lines(ans)
                except Exception as e:
                    out = self._local_conclusion(digest) + "\n（大模型调用失败：%s）" % (e,)
            else:
                out = self._local_conclusion(digest) + "\n（未配置大模型，以上为本地规则结论）"
            self.q.put(("done", out))
        except Exception:
            self.q.put(("err", traceback.format_exc()[-1200:]))

    def _digest(self, text):
        """只留能判定的部分：模块候选（含行号）→ 核实清单成立条目 → 关键日志数字。

        返回 (digest, 排名第一的函数名)。排名第一的决定后面追哪条调用链。
        """
        lines = text.splitlines()
        out = []

        # a) 模块候选：问题到底落在哪个函数，必须带给模型
        idx = next((i for i, l in enumerate(lines) if "模块候选" in l), None)
        top = ""
        if idx is not None:
            out.append("【模块候选（谁最像问题的位置）】")
            for l in lines[idx + 1: idx + 9]:
                s = l.strip()
                if not s:
                    break
                out.append("  " + s)
                if not top:
                    m = re.search(r"\)\s+([A-Za-z_][A-Za-z0-9_]*)", s)
                    if m:
                        top = m.group(1)

        # b) 核实清单：只有『成立』能当根因
        idx = next((i for i, l in enumerate(lines) if "核实清单" in l), None)
        if idx is not None:
            out.append("")
            out.append("【核实清单（能当根因的只有『成立』）】")
            for l in lines[idx + 1:]:
                s = l.strip()
                if s.startswith("【下一步】") or "合计：" in s:
                    break
                if ("成立" in s or "代码证据" in s or "日志证据" in s
                        or "结论：证据不足" in s or "核实动作" in s):
                    out.append("  " + s)

        # c) 关键数字：跨层有没有真的切下去
        nums = [l.strip() for l in lines
                if ("cross_down" in l or "wait_expand" in l) and "：" in l]
        if nums:
            out.append("")
            out.append("【关键数字】")
            out.extend("  " + s for s in nums[-6:])

        digest = "\n".join(out)[:14000]
        if not digest.strip():
            digest = text[-4000:]
        return digest, top

    def _chain_brief(self, ch):
        """从 chain 输出里只留上下游/断点相关的行，别把整份都喂给模型。"""
        keep = []
        for ln in ch.splitlines():
            s = ln.strip()
            if any(k in s for k in ("上游", "下游", "调用者", "未定义", "形参", "实参",
                                    "输出状态", "写入", "读取", "断点", "return")):
                keep.append(ln.rstrip())
        return "\n".join(keep)[:3000] or ch[-1500:]

    def _four_lines(self, ans):
        """把模型输出裁成四行；它话多也不往界面塞。"""
        want = ("原因", "位置", "修复", "证据")
        got = {}
        for ln in (ans or "").splitlines():
            s = ln.strip().lstrip("#*- ").replace("**", "")
            for k in want:
                for sep in ("：", ":"):
                    if s.startswith(k + sep):
                        got.setdefault(k, s[len(k) + 1:].strip())
                        break
        lines = []
        for k in want:
            v = got.get(k) or "证据不足（模型未给出）"
            lines.append("%s：%s" % (k, v))
        return "\n".join(lines)

    def _local_conclusion(self, digest):
        """无大模型时的兜底：从『成立』条目里挑最重的一条，直接给位置与修法方向。"""
        cand, best = None, None
        for ln in digest.splitlines():
            s = ln.strip()
            m = re.search(r"(dt_main\.py|roam(?:_mod|_legacy)?\.py):(\d+)", s)
            if m and ("代码证据" in s or "命中" in s):
                cand = ("%s:%s" % (m.group(1), m.group(2)), s)
            if "结论：成立" in s and cand:
                best = cand
                break
        if best:
            return ("原因：%s\n位置：%s\n修复：按这一条改，只改这一处，别顺带重构\n证据：%s"
                    % (best[1][:120], best[0], best[1][:200]))
        return ("原因：证据不足（没找到可成立的代码点）\n位置：—\n"
                "修复：先真机复现一次，换新 debug.log 再分析\n证据：本次取证没有『成立』条目")

    # ------------------------------------------------------------ 队列/状态
    def _busy(self, busy, text):
        self.busy = busy
        self._busy_text = text
        self._t0 = time.time()
        self._status(text)
        self.btn.configure(state="disabled" if busy else "normal")
        self.root.configure(cursor="watch" if busy else "")
        if busy:
            self.root.after(1000, self._tick)

    def _tick(self):
        if not self.busy:
            return
        self._status("%s… 已 %.0f 秒" % (self._busy_text, time.time() - self._t0))
        self.root.after(1000, self._tick)

    def _status(self, text):
        self.var_status.set(text)

    def _set(self, widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def _pump(self):
        try:
            while True:
                kind, text = self.q.get_nowait()
                if kind == "status":
                    self._busy_text = text
                    self._t0 = time.time()
                    self._status(text)
                elif kind == "done":
                    self._set(self.txt_out, text)
                    self._busy(False, "结论已出（%.0f 秒）" % (time.time() - self._t0))
                elif kind == "err":
                    self._busy(False, "出错")
                    try:
                        p = os.path.join(diag.OUT, "gui_error.log")
                        with open(p, "a", encoding="utf-8") as f:
                            f.write("\n[%s]\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
                    except Exception:
                        pass
                    messagebox.showerror(APP_TITLE, text[:800])
        except queue.Empty:
            pass
        self.root.after(100, self._pump)


def main():
    if "--llmtest" in sys.argv:
        try:
            l = dict((_read_json(diag.CFG_PATH).get("llm") or {}))
            ans = llm.chat([{"role": "user", "content": "只回复两个字：连通"}],
                           l, int(l.get("timeout") or 60))
            _mark("llm_test.txt", "OK: %s" % (ans or "").strip())
        except Exception as e:
            _mark("llm_test.txt", "ERR: %s\n%s" % (e, traceback.format_exc()))
        return

    def _hook(et, ev, tb):
        _mark("gui_error.log", "".join(traceback.format_exception(et, ev, tb)))
        try:
            messagebox.showerror(APP_TITLE, "%s: %s" % (et.__name__, ev))
        except Exception:
            pass
    sys.excepthook = _hook

    try:
        root = tk.Tk()
    except Exception:
        _mark("selftest_fail.txt", traceback.format_exc())
        return
    try:
        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except Exception:
        pass
    App(root)

    if "--selftest" in sys.argv:
        root.update_idletasks()
        root.update()
        root.after(300, root.destroy)
        root.mainloop()
        _mark("selftest_ok.txt", "SELFTEST OK")
        return

    root.mainloop()


if __name__ == "__main__":
    main()
