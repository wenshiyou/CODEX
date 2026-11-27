# -*- coding: utf-8 -*-
"""复现实验:嵌套 tk.Tk()+mainloop() 后,外层管理窗的事件循环是否还活着。
死=列表内容改了也不重画=用户看到的"删除了还一直显示"。"""
import tkinter as tk
import sys

r1 = tk.Tk()
r1.title("ManageSim")
lb = tk.Listbox(r1)
lb.pack()
lb.insert("end", "条目A", "条目B")
result = {"after_fired": False, "listbox_content": None}


def nested():
    # 照抄 _af_ask_yes 的模式:第二个 Tk + mainloop,100ms 后自动"点确定"(destroy)
    r2 = tk.Tk()
    r2.title("ConfirmSim")
    tk.Label(r2, text="确定?").pack()

    def ok():
        r2.destroy()

    r2.after(100, ok)
    r2.mainloop()          # 嵌套 mainloop,照 _af_ask_yes
    # --- 回到 _do_delete 的位置:改列表内容(照 _refresh) ---
    lb.delete(0, "end")    # 已删空
    info = tk.Label(r1, text="共 0 个动作")
    info.pack()
    # --- 照主循环范式:如果 r1 事件循环还活着,这个 after 必然触发 ---
    def check():
        result["after_fired"] = True
        result["listbox_content"] = list(lb.get(0, "end"))
        r1.quit()

    fired = r1.after(300, check)
    print("after scheduled id=%s,等待r1事件循环唤醒..." % fired, flush=True)


r1.after(100, nested)
# 5秒兜底:事件循环死了就到不了 quit
r1.after(5000, lambda: (print("5秒兜底退出(说明r1的after没触发=事件循环已死)", flush=True), r1.quit()))
r1.mainloop()
print("after_fired =", result["after_fired"], "| listbox 内容 =", result["listbox_content"], flush=True)
try:
    r1.destroy()
except Exception:
    pass
