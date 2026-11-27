# -*- coding: utf-8 -*-
"""
DeskTools 控制面板 - Win10 原生 tkinter UI
按 ui-design/DeskTools控制面板设计.html 网页版一模一样，绝对坐标摆
"""
import tkinter as tk
from tkinter import messagebox, simpledialog

WIN_W = 720
WIN_H = 900

# 配色（对齐网页版 CSS 变量）
COLOR_BG = '#f0f0f0'
COLOR_CARD = '#ffffff'
COLOR_BORDER = '#e0e0e0'
COLOR_ACCENT = '#0078d7'
COLOR_TEXT = '#000000'
COLOR_TEXT_2 = '#555555'
COLOR_TEXT_3 = '#999999'
COLOR_SUCCESS = '#107c10'
COLOR_DANGER = '#c50f1f'
COLOR_HIGHLIGHT = '#e5f1fb'


class DeskToolsUI:
    def __init__(self, root):
        self.root = root
        self.root.title('DeskTools - 智能助手')
        self.root.geometry(f'{WIN_W}x{WIN_H}')
        self.root.resizable(False, False)
        self.root.configure(bg=COLOR_BG)

        self.current_tab = 'home'
        self._build_tab_bar()
        self._build_home_page()
        self._build_fight_page()
        self.switch_tab('home')

    # ===== 顶部 Tab 栏（y=0~44） =====
    def _build_tab_bar(self):
        self.tab_bar = tk.Frame(self.root, bg=COLOR_CARD, height=44)
        self.tab_bar.place(x=0, y=0, width=WIN_W, height=44)
        self.tab_bar.pack_propagate(False)

        tabs = [('home', '首页'), ('feature', '特征录制'), ('fight', '打怪'),
                ('potion', '药品'), ('chat', '聊天'), ('lie', '测谎')]
        self.tab_buttons = {}
        for i, (tid, label) in enumerate(tabs):
            btn = tk.Label(self.tab_bar, text=label, bg=COLOR_CARD, fg=COLOR_TEXT,
                           font=('微软雅黑', 9), cursor='hand2', width=8)
            btn.place(x=20 + i*110, y=8, width=100, height=28)
            btn.bind('<Button-1>', lambda e, t=tid: self.switch_tab(t))
            self.tab_buttons[tid] = btn

    def switch_tab(self, tid):
        self.current_tab = tid
        for t, btn in self.tab_buttons.items():
            if t == tid:
                btn.configure(bg=COLOR_HIGHLIGHT, fg=COLOR_ACCENT, font=('微软雅黑', 9, 'bold'))
            else:
                btn.configure(bg=COLOR_CARD, fg=COLOR_TEXT, font=('微软雅黑', 9))
        self.home_page.place_forget()
        self.fight_page.place_forget()
        if tid == 'home':
            self.home_page.place(x=0, y=44, width=WIN_W, height=WIN_H-44)
        elif tid == 'fight':
            self.fight_page.place(x=0, y=44, width=WIN_W, height=WIN_H-44)

    # ===== 首页（绝对坐标照搬网页版） =====
    def _build_home_page(self):
        p = tk.Frame(self.root, bg=COLOR_BG)
        self.home_page = p

        # ── 小地图卡片（x=10, y=10, w=700, h=240） ──
        tk.Label(p, text='📍 小地图  当前方案：方案1', bg=COLOR_CARD, fg=COLOR_TEXT,
                 font=('微软雅黑', 9, 'bold'), anchor='w').place(x=20, y=15)
        tk.Label(p, text='左边实时预览  右边设置  边调边看', bg=COLOR_CARD, fg=COLOR_TEXT_3,
                 font=('微软雅黑', 8), anchor='e').place(x=500, y=15, width=190)
        # 卡片边框
        tk.Frame(p, bg=COLOR_BORDER).place(x=10, y=10, width=700, height=240)
        # 小地图画面（x=20, y=40, w=360, h=190）
        tk.Label(p, text='[小地图画面]', bg='#0a2a0a', fg='#ffff00',
                 font=('Consolas', 10)).place(x=20, y=40, width=360, height=190)
        # 右边按钮列（x=400 起）
        btns1 = ['刷新', '平台选择', '性能档', '梯删除', '打怪区', '手动学习', '框取小地图']
        for i, txt in enumerate(btns1):
            fg = COLOR_DANGER if txt == '梯删除' else COLOR_TEXT
            tk.Button(p, text=txt, bg=COLOR_CARD, fg=fg, relief='flat', bd=0,
                      font=('微软雅黑', 9), activebackground=COLOR_HIGHLIGHT,
                      command=lambda t=txt: self.on_btn(t)).place(x=400, y=40+i*27, width=90, height=24)
        # 第二列
        tk.Label(p, text='手动截取', bg=COLOR_CARD, fg=COLOR_TEXT_3,
                 font=('微软雅黑', 8)).place(x=500, y=170)
        tk.Button(p, text='框取小地图', bg=COLOR_CARD, fg=COLOR_TEXT, relief='flat', bd=0,
                  font=('微软雅黑', 9), activebackground=COLOR_HIGHLIGHT,
                  command=lambda: self.on_btn('框取小地图')).place(x=500, y=190, width=90, height=24)
        tk.Button(p, text='自动识别', bg=COLOR_CARD, fg=COLOR_TEXT, relief='flat', bd=0,
                  font=('微软雅黑', 9), activebackground=COLOR_HIGHLIGHT,
                  command=lambda: self.on_btn('自动识别')).place(x=600, y=130, width=90, height=24)
        tk.Button(p, text='三模板管理', bg=COLOR_CARD, fg=COLOR_TEXT, relief='flat', bd=0,
                  font=('微软雅黑', 9), activebackground=COLOR_HIGHLIGHT,
                  command=lambda: self.on_btn('三模板管理')).place(x=600, y=160, width=90, height=24)

        # ── 窗口识别卡片（x=10, y=260, w=700, h=120） ──
        tk.Label(p, text='🖥 窗口识别', bg=COLOR_CARD, fg=COLOR_TEXT,
                 font=('微软雅黑', 9, 'bold'), anchor='w').place(x=20, y=265)
        tk.Label(p, text='检测游戏窗口在线 / 掉线', bg=COLOR_CARD, fg=COLOR_TEXT_3,
                 font=('微软雅黑', 8), anchor='e').place(x=500, y=265, width=190)
        tk.Frame(p, bg=COLOR_BORDER).place(x=10, y=260, width=700, height=120)
        # 蓝提示条
        tk.Label(p, text='ⓘ 先把游戏窗口设为 1280×720，再采基点和图标。',
                 bg=COLOR_HIGHLIGHT, fg=COLOR_TEXT_2, font=('微软雅黑', 8),
                 anchor='w').place(x=20, y=285, width=680, height=28)
        # 按钮行
        tk.Button(p, text='🔍 基点采集', bg=COLOR_CARD, fg=COLOR_TEXT, relief='flat', bd=0,
                  font=('微软雅黑', 9), activebackground=COLOR_HIGHLIGHT,
                  command=lambda: self.on_btn('基点采集')).place(x=20, y=320, width=200, height=28)
        tk.Button(p, text='▣ 图标采集', bg=COLOR_CARD, fg=COLOR_TEXT, relief='flat', bd=0,
                  font=('微软雅黑', 9), activebackground=COLOR_HIGHLIGHT,
                  command=lambda: self.on_btn('图标采集')).place(x=240, y=320, width=200, height=28)
        tk.Button(p, text='测', bg=COLOR_ACCENT, fg='white', relief='flat', bd=0,
                  font=('微软雅黑', 9), activebackground=COLOR_HIGHLIGHT,
                  command=lambda: self.on_btn('测')).place(x=640, y=320, width=50, height=28)
        tk.Label(p, text='基点分: 0.00    图标分: 未采', bg=COLOR_CARD, fg=COLOR_TEXT_2,
                 font=('微软雅黑', 8)).place(x=20, y=355)

        # ── 路线录制卡片（x=10, y=395, w=700, h=110） ──
        tk.Label(p, text='🎮 路线录制', bg=COLOR_CARD, fg=COLOR_TEXT,
                 font=('微软雅黑', 9, 'bold'), anchor='w').place(x=20, y=400)
        tk.Label(p, text='平台 3 · 梯子 2', bg=COLOR_CARD, fg=COLOR_TEXT_3,
                 font=('微软雅黑', 8), anchor='e').place(x=500, y=400, width=190)
        tk.Frame(p, bg=COLOR_BORDER).place(x=10, y=395, width=700, height=110)
        # 第一行
        row1 = [('⇤ 平台', 20, COLOR_CARD, COLOR_TEXT), ('↕ 梯子', 140, COLOR_CARD, COLOR_TEXT),
                ('⧉ 保存', 260, COLOR_ACCENT, 'white'), ('⧉ 方案', 380, COLOR_CARD, COLOR_TEXT)]
        for txt, x, bg, fg in row1:
            tk.Button(p, text=txt, bg=bg, fg=fg, relief='flat', bd=0,
                      font=('微软雅黑', 9), activebackground=COLOR_HIGHLIGHT,
                      command=lambda t=txt: self.on_btn(t)).place(x=x, y=420, width=100, height=28)
        # 第二行
        row2 = [('清除平台', 20, COLOR_DANGER), ('清除梯子', 140, COLOR_DANGER),
                ('模式', 260, COLOR_TEXT), ('清除方案', 380, COLOR_DANGER)]
        for txt, x, fg in row2:
            if txt == '模式':
                tk.OptionMenu(p, tk.StringVar(value='定点打怪'), '定点打怪', '全图自由打怪').place(x=x, y=455, width=100, height=24)
            else:
                tk.Button(p, text=txt, bg=COLOR_CARD, fg=fg, relief='flat', bd=0,
                          font=('微软雅黑', 9), activebackground=COLOR_HIGHLIGHT,
                          command=lambda t=txt: self.on_btn(t)).place(x=x, y=455, width=100, height=24)

        # ── 底部：运行/停止 + 运行日志 ──
        tk.Button(p, text='▶ 运行', bg=COLOR_SUCCESS, fg='white', relief='flat', bd=0,
                  font=('微软雅黑', 10, 'bold')).place(x=20, y=520, width=180, height=40)
        tk.Button(p, text='■ 停止', bg=COLOR_DANGER, fg='white', relief='flat', bd=0,
                  font=('微软雅黑', 10, 'bold')).place(x=20, y=570, width=180, height=40)
        tk.Label(p, text='●●●  停止运行', bg=COLOR_CARD, fg=COLOR_TEXT_3,
                 font=('微软雅黑', 8)).place(x=20, y=620)

        # 运行日志
        tk.Label(p, text='运行日志', bg=COLOR_CARD, fg=COLOR_TEXT,
                 font=('微软雅黑', 9, 'bold')).place(x=220, y=520)
        tk.Radiobutton(p, text='打怪', bg=COLOR_CARD, font=('微软雅黑', 8),
                       variable=tk.StringVar(value='打怪'), value='打怪').place(x=280, y=520)
        tk.Radiobutton(p, text='行为', bg=COLOR_CARD, font=('微软雅黑', 8),
                       variable=tk.StringVar(value='行为'), value='行为').place(x=330, y=520)
        tk.Radiobutton(p, text='异常', bg=COLOR_CARD, font=('微软雅黑', 8),
                       variable=tk.StringVar(value='异常'), value='异常').place(x=380, y=520)
        tk.Label(p, text='[日志区域]', bg='#fafafa', fg=COLOR_TEXT_3,
                 font=('Consolas', 8), anchor='nw', justify='left').place(x=220, y=550, width=480, height=200)

    # ===== 打怪页 =====
    def _build_fight_page(self):
        p = tk.Frame(self.root, bg=COLOR_BG)
        self.fight_page = p
        # 基础按键
        tk.Label(p, text='基础按键 »', bg=COLOR_CARD, fg=COLOR_TEXT,
                 font=('微软雅黑', 9, 'bold'), anchor='w').place(x=20, y=20)
        tk.Frame(p, bg=COLOR_BORDER).place(x=10, y=10, width=700, height=200)
        rows = [
            ('主攻', 50, '间隔', 200, '距离', 350),
            ('群攻', 50, '间隔', 200, '距离', 350),
            ('跳跃', 50, '技能随机时间', 150, '毫秒', 350),
            ('瞬移', 50, '距离', 200, '', 350),
        ]
        for r, i in zip(rows, range(4)):
            y = 50 + i*30
            for j in range(0, 6, 2):
                label = r[j]
                x = r[j+1]
                if label:
                    tk.Label(p, text=label, bg=COLOR_CARD, font=('微软雅黑', 9)).place(x=x, y=y)
                tk.Entry(p, width=8, font=('微软雅黑', 9), relief='solid', bd=1).place(x=x+60, y=y-2)
        tk.Label(p, text='*间隔单位是毫秒  *距离：近战150 远程350',
                 fg=COLOR_DANGER, bg=COLOR_CARD, font=('微软雅黑', 8)).place(x=20, y=170)

    def on_btn(self, name):
        messagebox.showinfo('提示', f'点击了：{name}\n（待对接）')


def main():
    root = tk.Tk()
    app = DeskToolsUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
