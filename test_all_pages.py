# -*- coding: utf-8 -*-
"""测试所有页面能不能正常加载"""
import sys
import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication
from unittest.mock import MagicMock

app = QApplication(sys.argv)

# 创建mock rec和ctx
rec = MagicMock()
ctx = MagicMock()

# 逐个加载页面
pages = ['home', 'feature', 'fight', 'potion', 'chat', 'lie']
for p in pages:
    print(f"=== 加载 {p} 页 ===")
    try:
        mod = __import__(f'ui_pages.{p}', fromlist=['build'])
        page = mod.build(rec, ctx)
        print(f"  ✓ {p} 页加载成功")
        # 数一下有多少个按钮和combo_menu
        from PyQt6.QtWidgets import QPushButton, QToolButton
        buttons = page.findChildren(QPushButton)
        combos = page.findChildren(QToolButton)
        print(f"    按钮数: {len(buttons)}")
        print(f"    下拉菜单数: {len(combos)}")
        # 检查每个combo_menu有没有menu
        no_menu = 0
        for c in combos:
            if c.menu() is None:
                no_menu += 1
        print(f"    没有menu的下拉菜单: {no_menu}")
    except Exception as e:
        print(f"  ✗ {p} 页加载失败: {e}")
        import traceback
        traceback.print_exc()
    print()

print("=== 测试完成 ===")
