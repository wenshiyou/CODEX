# -*- coding: utf-8 -*-
"""测试rec对象有哪些方法，哪些不存在"""
import sys
import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication
from unittest.mock import MagicMock

app = QApplication(sys.argv)

# 先看看dt_main.py里的MinimapRouteRecorder类有哪些方法
print("=== 检查dt_main.py里的方法 ===")
import dt_main
rec_cls = dt_main.MinimapRouteRecorder
methods = [m for m in dir(rec_cls) if not m.startswith('__')]
print(f"MinimapRouteRecorder有{len(methods)}个方法/属性")

# 收集所有页面里调用的rec方法
print("\n=== 收集所有页面里调用的rec方法 ===")
import ui_pages
import inspect
import re

called_methods = set()
for page_name in ['home', 'feature', 'fight', 'potion', 'chat', 'lie']:
    mod = __import__(f'ui_pages.{page_name}', fromlist=['build'])
    source = inspect.getsource(mod.build)
    # 找 rec._xxx 或 rec.xxx
    matches = re.findall(r'rec\.(_[a-zA-Z_][a-zA-Z0-9_]*)', source)
    for m in matches:
        called_methods.add(m)

print(f"页面里调用了{len(called_methods)}个rec方法:")
for m in sorted(called_methods):
    exists = hasattr(rec_cls, m)
    status = "✓ 存在" if exists else "✗ 不存在"
    print(f"  {status}: rec.{m}")

print("\n=== 测试完成 ===")
