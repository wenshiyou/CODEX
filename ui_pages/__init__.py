# -*- coding: utf-8 -*-
"""
页面注册表: 显式静态导入所有页面模块, 返回 [(PAGE_NAME, build), ...]
每个页面模块需定义:
    PAGE_NAME  : str   页签名
    PAGE_ORDER : int   排序(默认99, 越小越靠前)
    build(rec, ctx) -> QWidget

★ 为什么用静态 import 而不是 glob/os.listdir + importlib:
  打包后 ui_pages/*.py 源码不在磁盘上(进了 PyInstaller 的 PYZ 压缩包),
  os.listdir 扫不到任何 .py; 且 importlib.import_module("ui_pages."+name) 这种动态导入
  PyInstaller 无法静态收集。用真实 `from ui_pages import xxx` 才能确保各页面被收进 exe。
  新增页面: 在下方 import 列表登记一行即可。
"""
from ui_pages import home, feature, fight, potion, chat, lie

# 页面模块注册表(顺序 = 加载顺序, 实际排序由各模块 PAGE_ORDER 决定)
_PAGE_MODULES = [home, feature, fight, potion, chat, lie]


def load_pages():
    out = []
    for m in _PAGE_MODULES:
        if hasattr(m, "PAGE_NAME") and hasattr(m, "build"):
            order = getattr(m, "PAGE_ORDER", 99)
            out.append((order, m.PAGE_NAME, m.build))
        else:
            print("[ui_pages] %s 缺少 PAGE_NAME/build, 跳过" % getattr(m, "__name__", m))
    out.sort(key=lambda x: (x[0], x[1]))
    return [(n, b) for _, n, b in out]
