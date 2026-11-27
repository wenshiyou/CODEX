# -*- coding: utf-8 -*-
"""测试combo_menu能不能弹出来"""
import sys
import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication
from ui_common import combo_menu

app = QApplication(sys.argv)

# 测试1：有items的combo_menu
print("=== 测试1：有items的combo_menu ===")
cm1 = combo_menu("测试", ["选项1", "选项2", "选项3"])
print(f"按钮文字: {cm1.text()}")
print(f"有没有menu: {cm1.menu() is not None}")
if cm1.menu():
    print(f"menu里有几个action: {len(cm1.menu().actions())}")
print(f"popupMode: {cm1.popupMode()}")
print()

# 测试2：空items的combo_menu
print("=== 测试2：空items的combo_menu ===")
cm2 = combo_menu("测试")
print(f"按钮文字: {cm2.text()}")
print(f"有没有menu: {cm2.menu() is not None}")
if cm2.menu():
    print(f"menu里有几个action: {len(cm2.menu().actions())}")
    for a in cm2.menu().actions():
        print(f"  - {a.text()}, enabled={a.isEnabled()}")
print(f"popupMode: {cm2.popupMode()}")
print()

# 测试3：None items的combo_menu
print("=== 测试3：None items的combo_menu ===")
cm3 = combo_menu("测试", items=None)
print(f"按钮文字: {cm3.text()}")
print(f"有没有menu: {cm3.menu() is not None}")
if cm3.menu():
    print(f"menu里有几个action: {len(cm3.menu().actions())}")
print()

print("=== 测试完成 ===")
