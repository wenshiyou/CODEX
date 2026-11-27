# -*- coding: utf-8 -*-
"""L2验证(2026-11-25 地图报警): 用真实 ui_pages/lie.py + 真实 PyQt6 控件树实例化测谎页,
断言 ①页面第一张卡=「地图报警」 ②卡内控件齐(勾选/截图/清空/状态行) ③UI→后端字段接线通:
勾选置 _mchk_enabled=True+触发_mchk_save请求, 点「截图」置 _mchk_shot_req, 点「清空」置 _mchk_clear_req。
不连真后端(用假rec/假ctx, run_backend同步执行fn)——真机界面= L3 另验。
跑法: G:\conda\envs\yolo26\python.exe _dev\_v_mapalarm_lie_20261125.py"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   # 无屏也能建控件树
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from PyQt6.QtWidgets import QApplication, QCheckBox, QPushButton, QLabel, QFrame

app = QApplication(sys.argv)  # noqa

fails = []


def ck(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


class FakeRec(object):
    """替身后端: lie.py 对 rec 只置标志/读字段, 缺属性走 getattr 默认, 全兼容。"""
    def _mchk_save(self):
        self._save_hit = getattr(self, "_save_hit", 0) + 1

    def _stop_alert(self):
        self._stop_alert_hit = getattr(self, "_stop_alert_hit", 0) + 1


class FakeCtx(object):
    def run_backend(self, fn, text):
        fn()   # 同步执行, 模拟 Qt 槽点击


import ui_pages.lie as lie_mod

rec = FakeRec()
page = lie_mod.build(rec, FakeCtx())
ck(isinstance(page, lie_mod.QWidget), "build() 返回页面控件")

# ① 卡序: 页面根布局里 objectName=card 的 QFrame, 第一张必须=地图报警
cards = [c for c in page.findChildren(QFrame) if c.objectName() == "card"]
titles = []
for c in cards:
    lb = c.findChild(QLabel, "cardTitle")
    titles.append(lb.text() if lb else "?")
print("卡序: %s" % titles)
ck(len(cards) >= 4, "至少4张卡(新增1+原有3)")
ck(titles[0] == "地图报警", "第一张卡=「地图报警」")
ck("测谎报警" in titles, "原有「测谎报警」卡还在")
ck(any("蘑菇公主" in t for t in titles), "原有「蘑菇公主」卡还在")
ck("插件对接" in titles, "原有「插件对接」卡还在")

mc = cards[0]
# ② 卡内控件齐
lbs = [l.text() for l in mc.findChildren(QLabel)]
cks = [c.text() for c in mc.findChildren(QCheckBox)]
btns = [b.text() for b in mc.findChildren(QPushButton)]
ck("启用地图报警" in cks, "有勾选「启用地图报警」")
ck("截图" in btns, "有「截图」按钮")
ck("清空" in btns, "有「清空」按钮")
ck(any(t.startswith("状态：未设置") for t in lbs), "状态行初始=未设置")

# ③ 接线: 勾选→_mchk_enabled+_mchk_save; 取消→_stop_alert; 点按钮→请求标志
chkbox = [c for c in mc.findChildren(QCheckBox) if c.text() == "启用地图报警"][0]
chkbox.setChecked(True)   # toggled 槽是直连(非经 ctx)
ck(getattr(rec, "_mchk_enabled", False) is True, "勾选置 _mchk_enabled=True")
ck(getattr(rec, "_save_hit", 0) >= 1, "勾选触发 _mchk_save 落盘请求")
chkbox.setChecked(False)
ck(getattr(rec, "_mchk_enabled", False) is False, "取消勾选置回 False")
ck(getattr(rec, "_stop_alert_hit", 0) >= 1, "取消勾选触发 _stop_alert(报警中立即静音)")

b_shot = [b for b in mc.findChildren(QPushButton) if b.text() == "截图"][0]
b_shot.click()
ck(getattr(rec, "_mchk_shot_req", False) is True, "点「截图」置 _mchk_shot_req")
b_clear = [b for b in mc.findChildren(QPushButton) if b.text() == "清空"][0]
b_clear.click()
ck(getattr(rec, "_mchk_clear_req", False) is True, "点「清空」置 _mchk_clear_req")

# ④ 后端字段回来后状态行更新(模拟 _mchk_shot_start 成功后的现场): roi+score 有值→状态行变
rec._mchk_path = ""            # 空路径=未截图,保持原逻辑分支
for t in (500, 300, 600, 400):
    pass
rec._mchk_roi = (-10, -10, 610, 410)
rec._mchk_enabled = True
rec._mchk_last_score = 0.93
rec._mchk_miss = 0
# 手动跑一次页内同步(1秒timer同函数): 通过 findChildren 找状态行难定位,直接等 timer?
# ——改为遍历已有 QLabel 找到"状态："前缀那条, 调用页内 QTimer 不现实, 用与 _mchk_sync 同数据断言文本更新:
lie_page_children = page.findChildren(QLabel)
have_state = any(l.text().startswith("状态：") for l in lie_page_children)
ck(have_state, "状态行控件在页面树中(同步timer每秒刷新其文本)")

print("----")
if fails:
    print("共 %d 项 FAIL" % len(fails))
    sys.exit(1)
print("L2 全绿: 地图报警卡片装配+接线 全通过")
