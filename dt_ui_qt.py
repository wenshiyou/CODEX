# -*- coding: utf-8 -*-
"""
DeskTools 控制面板 - PyQt5 原生 Win10 UI
QSS 样式照搬 ui-design/DeskTools控制面板设计.html 的 CSS 变量和排版数据
"""
import sys
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QGridLayout, QPushButton, QLabel,
                             QLineEdit, QCheckBox, QRadioButton, QButtonGroup,
                             QFrame, QTabWidget, QScrollArea, QSizePolicy)
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QFont, QPalette

# 配色（照搬 :root CSS 变量）
COLOR_BG = '#f0f0f0'
COLOR_CARD = '#ffffff'
COLOR_SUBTLE = '#fafafa'
COLOR_BTN = '#ffffff'
COLOR_BTN_HOVER = '#e5f1fb'
COLOR_STROKE = '#d0d0d0'
COLOR_STROKE_CTL = '#adadad'
COLOR_ACCENT = '#0078d4'
COLOR_ACCENT_SOFT = '#e5f1fb'
COLOR_SUCCESS = '#107c10'
COLOR_DANGER = '#e81123'
COLOR_TEXT_1 = '#1f1f1f'
COLOR_TEXT_2 = '#555555'
COLOR_TEXT_3 = '#999999'

QSS = f"""
QMainWindow, QWidget {{
    background: {COLOR_BG};
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI";
    font-size: 12.5px;
    color: {COLOR_TEXT_1};
}}
#titlebar {{
    background: {COLOR_BG};
    border-bottom: 1px solid {COLOR_STROKE};
}}
#tabbar QPushButton {{
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 16px 9px;
    font-size: 12.5px;
    color: {COLOR_TEXT_2};
}}
#tabbar QPushButton:hover {{
    background: rgba(0,0,0,0.05);
}}
#tabbar QPushButton:checked {{
    background: {COLOR_CARD};
    color: {COLOR_TEXT_1};
    font-weight: 600;
    border-bottom: 2px solid {COLOR_ACCENT};
}}
#card {{
    background: {COLOR_CARD};
    border: 1px solid {COLOR_STROKE};
    border-radius: 5px;
}}
#cardTitle {{
    font-size: 14.5px;
    font-weight: 600;
    color: {COLOR_TEXT_1};
    padding-left: 10px;
    border-left: 3px solid {COLOR_ACCENT};
}}
#cardHint {{
    font-size: 10.5px;
    color: {COLOR_TEXT_3};
}}
QPushButton {{
    background: {COLOR_BTN};
    color: {COLOR_TEXT_1};
    border: 1px solid {COLOR_STROKE_CTL};
    border-radius: 3px;
    padding: 6px 14px;
    font-size: 12px;
}}
QPushButton:hover {{
    background: {COLOR_BTN_HOVER};
    border-color: #7a7a7a;
}}
QPushButton:pressed {{
    background: #cce4f7;
}}
QPushButton:disabled {{
    color: {COLOR_TEXT_3};
    background: {COLOR_SUBTLE};
}}
QPushButton[primary="true"] {{
    background: {COLOR_ACCENT};
    color: white;
    border: 1px solid {COLOR_ACCENT};
}}
QPushButton[primary="true"]:hover {{
    background: #1988e0;
}}
QPushButton[danger="true"] {{
    color: {COLOR_DANGER};
}}
QPushButton[success="true"] {{
    background: {COLOR_SUCCESS};
    color: white;
    border: 1px solid {COLOR_SUCCESS};
    font-size: 14px;
    font-weight: 600;
    padding: 10px;
}}
QPushButton[stop="true"] {{
    background: {COLOR_DANGER};
    color: white;
    border: 1px solid {COLOR_DANGER};
    font-size: 14px;
    font-weight: 600;
    padding: 10px;
}}
QLineEdit {{
    background: white;
    border: 1px solid #b0b0b0;
    border-radius: 2px;
    padding: 4px 6px;
    font-size: 12px;
}}
QLineEdit:focus {{
    border: 1px solid {COLOR_ACCENT};
}}
QCheckBox, QRadioButton {{
    spacing: 6px;
    font-size: 12px;
}}
"""


class Card(QFrame):
    """卡片容器，带标题+左边蓝条"""
    def __init__(self, title, hint='', parent=None):
        super().__init__(parent)
        self.setObjectName('card')
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 10)
        lay.setSpacing(8)
        # 标题行
        title_row = QHBoxLayout()
        t = QLabel(title)
        t.setObjectName('cardTitle')
        title_row.addWidget(t)
        title_row.addStretch()
        if hint:
            h = QLabel(hint)
            h.setObjectName('cardHint')
            title_row.addWidget(h)
        lay.addLayout(title_row)
        self.body = QVBoxLayout()
        self.body.setSpacing(6)
        lay.addLayout(self.body)

    def addRow(self, w):
        self.body.addWidget(w)


class HomePage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 10, 20, 10)
        root.setSpacing(5)

        # ── 小地图卡片 ──
        mm = Card('📍 小地图  当前方案：方案1', '左边实时预览  右边设置  边调边看')
        mm_inner = QHBoxLayout()
        mm_inner.setSpacing(10)
        # 左：小地图画面
        mm_view = QLabel('[小地图画面]')
        mm_view.setStyleSheet('background:#0a2a0a;color:#ffff00;font-family:Consolas;font-size:12px;')
        mm_view.setMinimumSize(360, 190)
        mm_view.setAlignment(Qt.AlignCenter)
        mm_inner.addWidget(mm_view, 2)
        # 右：按钮两列
        right = QVBoxLayout()
        right.setSpacing(3)
        row1 = QHBoxLayout()
        row1.setSpacing(4)
        col1 = QVBoxLayout()
        col1.setSpacing(3)
        for txt in ['刷新', '平台选择', '性能档', '梯删除', '打怪区', '手动学习', '框取小地图']:
            b = QPushButton(txt)
            if txt == '梯删除':
                b.setProperty('danger', True)
            col1.addWidget(b)
        row1.addLayout(col1)
        col2 = QVBoxLayout()
        col2.setSpacing(3)
        col2.addSpacing(80)
        for txt in ['自动识别', '三模板管理']:
            b = QPushButton(txt)
            col2.addWidget(b)
        row1.addLayout(col2)
        right.addLayout(row1)
        mm_inner.addLayout(right, 1)
        mm.body.addLayout(mm_inner)
        root.addWidget(mm)

        # ── 窗口识别卡片 ──
        win = Card('🖥 窗口识别', '检测游戏窗口在线 / 掉线')
        tip = QLabel('ⓘ 先把游戏窗口设为 1280×720，再采基点和图标。')
        tip.setStyleSheet(f'background:{COLOR_ACCENT_SOFT};color:{COLOR_TEXT_2};padding:6px 10px;border-radius:3px;font-size:11px;')
        win.body.addWidget(tip)
        btns = QHBoxLayout()
        btns.setSpacing(8)
        btns.addWidget(QPushButton('🔍 基点采集'))
        btns.addWidget(QPushButton('▣ 图标采集'))
        btns.addStretch()
        btns.addWidget(QPushButton('测', primary=True))
        win.body.addLayout(btns)
        score = QLabel('基点分: 0.00    图标分: 未采')
        score.setStyleSheet(f'color:{COLOR_TEXT_2};font-size:11px;')
        win.body.addWidget(score)
        root.addWidget(win)

        # ── 路线录制卡片 ──
        route = Card('🎮 路线录制', '平台 3 · 梯子 2')
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        for txt, prim in [('⇤ 平台', False), ('↕ 梯子', False), ('⧉ 保存', True), ('⧉ 方案', False)]:
            b = QPushButton(txt)
            if prim:
                b.setProperty('primary', True)
            row1.addWidget(b)
        route.body.addLayout(row1)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        for txt in ['清除平台', '清除梯子']:
            b = QPushButton(txt)
            b.setProperty('danger', True)
            row2.addWidget(b)
        row2.addWidget(QPushButton('模式'))
        b = QPushButton('清除方案')
        b.setProperty('danger', True)
        row2.addWidget(b)
        route.body.addLayout(row2)
        root.addWidget(route)

        # ── 底部：运行/停止 + 日志 ──
        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        run_stop = QVBoxLayout()
        run_stop.setSpacing(6)
        run_btn = QPushButton('▶ 运行')
        run_btn.setProperty('success', True)
        stop_btn = QPushButton('■ 停止')
        stop_btn.setProperty('stop', True)
        run_stop.addWidget(run_btn)
        run_stop.addWidget(stop_btn)
        status = QLabel('●●●  停止运行')
        status.setStyleSheet(f'color:{COLOR_TEXT_3};font-size:10px;')
        run_stop.addWidget(status)
        bottom.addLayout(run_stop)

        log_card = QFrame()
        log_card.setObjectName('card')
        log_lay = QVBoxLayout(log_card)
        log_lay.setContentsMargins(10, 6, 10, 6)
        log_title = QHBoxLayout()
        log_title.addWidget(QLabel('运行日志'))
        for t in ['打怪', '行为', '异常']:
            log_title.addWidget(QRadioButton(t))
        log_title.addStretch()
        log_lay.addLayout(log_title)
        log_area = QLabel('[日志区域]')
        log_area.setStyleSheet(f'background:{COLOR_SUBTLE};color:{COLOR_TEXT_3};font-size:11px;')
        log_area.setMinimumHeight(150)
        log_lay.addWidget(log_area)
        bottom.addWidget(log_card, 1)
        root.addLayout(bottom)


class FightPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 10, 20, 10)
        root.setSpacing(5)

        # 基础按键
        base = Card('基础按键 »')
        rows = [
            ['主攻', '', '间隔', '', '距离', ''],
            ['群攻', '', '间隔', '', '距离', ''],
            ['跳跃', '', '技能随机时间', '', '毫秒', ''],
            ['瞬移', '', '距离', '', '', ''],
        ]
        for r in rows:
            row = QHBoxLayout()
            row.setSpacing(6)
            for i in range(0, 6, 2):
                if r[i]:
                    row.addWidget(QLabel(r[i]))
                row.addWidget(QLineEdit())
            base.body.addLayout(row)
        tip = QLabel('*间隔单位是毫秒  *距离：近战150 远程350')
        tip.setStyleSheet(f'color:{COLOR_DANGER};font-size:10px;')
        base.body.addWidget(tip)
        root.addWidget(base)

        # BUFF按键
        buff = Card('BUFF按键 »')
        for _ in range(6):
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(QLabel('技能'))
            row.addWidget(QLineEdit())
            row.addWidget(QLabel('冷却'))
            row.addWidget(QLineEdit())
            row.addWidget(QLabel('后摇'))
            row.addWidget(QLineEdit())
            buff.body.addLayout(row)
        root.addWidget(buff)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('DeskTools - 智能助手')
        self.resize(720, 900)
        self.setStyleSheet(QSS)

        central = QWidget()
        self.setCentralWidget(central)
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # tab栏
        tabbar = QHBoxLayout()
        tabbar.setContentsMargins(10, 0, 10, 0)
        tabbar.setSpacing(2)
        self.tab_group = QButtonGroup(self)
        self.tabs = {}
        for tid, label in [('home', '首页'), ('feature', '特征录制'), ('fight', '打怪'),
                           ('potion', '药品'), ('chat', '聊天'), ('lie', '测谎')]:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setObjectName('tabbtn')
            b.clicked.connect(lambda checked, t=tid: self.switch_tab(t))
            tabbar.addWidget(b)
            self.tab_group.addButton(b)
            self.tabs[tid] = b
        tabbar.addStretch()
        tabbar_wrap = QWidget()
        tabbar_wrap.setLayout(tabbar)
        tabbar_wrap.setObjectName('tabbar')
        v.addWidget(tabbar_wrap)

        # 页面容器
        self.pages = {}
        self.home = HomePage()
        self.fight = FightPage()
        for p in [self.home, self.fight]:
            p.hide()
        v.addWidget(self.home, 1)
        v.addWidget(self.fight, 1)
        self.switch_tab('home')

    def switch_tab(self, tid):
        for t, b in self.tabs.items():
            b.setChecked(t == tid)
        self.home.hide()
        self.fight.hide()
        if tid == 'home':
            self.home.show()
        elif tid == 'fight':
            self.fight.show()


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
