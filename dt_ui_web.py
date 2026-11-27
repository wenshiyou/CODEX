# -*- coding: utf-8 -*-
"""
DeskTools 控制面板 —— PyQt6 + QWebEngineView 直接承载设计稿 HTML。

为什么这么做（用户已确认）：
- 设计稿 ui-design/DeskTools控制面板设计.html 是一份零依赖的自包含静态网页
  （内联 CSS/JS/SVG，无外部资源）。用 PyQt6 的 QWebEngineView 直接加载它，
  面板外观与设计图 100% 一致（同一份代码），彻底解决"手写 PyQt 控件还原差太远"的问题。
- 框架本身是 PyQt6（窗口、事件循环、桥接都是 PyQt6），满足"PyQt6 格式"。
- 桥接：HTML 里按钮原本只调 showToast/openModal（假交互）。页面加载后注入一小段 JS，
  把 showToast/openModal 的调用，以及底部"运行/停止"按钮的点击，转发到 Python
  （通过 console.log 命名通道拦截，无需外部 qwebchannel.js）。Python 侧把关键动作映射到
  dt_main.MinimapRouteRecorder 的真实方法（运行 / 停止 / 刷新 / 采集 …）。
- 不改 dt_main.py，也不改设计稿 HTML（只在运行时注入 JS）。

启动：python dt_ui_web.py
打包：build.bat 的 DeskTools.spec 入口应指向本文件（见文末说明）。
"""
import os
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from PyQt6.QtWidgets import QApplication, QMainWindow
from PyQt6.QtCore import QUrl
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage

HTML_PATH = os.path.join(HERE, "ui-design", "DeskTools控制面板设计.html")

# showToast 文案 -> recorder 方法（只接真实存在的，其余忽略）
ACTION_MAP = {
    "运行": "_start_random",
    "停止": "_stop_random",
    "刷新小地图…": "_relocate_now",
    "框取小地图…": "_capture_window",
    "开始基点采集…": "_capture_window",
    "开始图标采集…": "_capture_window",
}


def _make_recorder():
    """同进程直连 dt_main.MinimapRouteRecorder（不修改 dt_main.py）。失败则 None=预览态。"""
    try:
        from dt_main import MinimapRouteRecorder
        return MinimapRouteRecorder()
    except Exception as e:  # 缺依赖/无 GUI 等 -> 仅展示 UI
        print("[rec] 后端未加载（预览态）：", repr(e))
        return None


class BridgePage(QWebEnginePage):
    """拦截前端通过 console.log('__DT__<kind>\\x01<payload>') 发来的动作。"""

    def __init__(self, rec, parent=None):
        super().__init__(parent)
        self.rec = rec

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
        if message.startswith("__DT__"):
            try:
                rest = message.split("__DT__", 1)[1]
                kind, payload = rest.split("\x01", 1)
                if kind == "act":
                    self._act(payload)
                elif kind == "modal":
                    self._modal(payload)
            except Exception:
                pass
            return
        # 其余日志照常打印，便于排查
        print("[js] %s" % message)

    def _act(self, msg):
        fn = ACTION_MAP.get(msg)
        if self.rec is not None and fn and hasattr(self.rec, fn):
            try:
                getattr(self.rec, fn)()
                print("[act] %r -> rec.%s()" % (msg, fn))
            except Exception as e:
                print("[act] %r 执行失败: %r" % (msg, e))
        else:
            print("[act] %r (无后端映射，跳过)" % msg)

    def _modal(self, name):
        print("[modal] %r" % name)


INJECT_JS = r"""
(function(){
  function post(kind, payload){
    try { console.log('__DT__' + kind + '\x01' + payload); } catch(e){}
  }
  var _st = window.showToast;
  window.showToast = function(){
    var a = arguments[0] || '';
    post('act', String(a));
    if (_st) return _st.apply(this, arguments);
  };
  var _om = window.openModal;
  window.openModal = function(){
    var a = arguments[0] || '';
    post('modal', String(a));
    if (_om) return _om.apply(this, arguments);
  };
  // 底部"运行 / 停止"按钮（设计稿里没有 onclick，纯装饰，这里补上桥接）
  function bind(sel, act){
    var b = document.querySelector(sel);
    if (b) b.addEventListener('click', function(){ post('act', act); });
  }
  bind('.btn.block.run', '运行');
  bind('.btn.block.stop', '停止');
})();
"""


class MainWindow(QMainWindow):
    def __init__(self, rec):
        super().__init__()
        self.rec = rec
        self.setFixedSize(720, 900)
        self.view = QWebEngineView(self)
        self.setCentralWidget(self.view)
        # 窗口标题跟随 HTML 的 <title>（DeskTools·智能助手），与设计图一致
        self.view.titleChanged.connect(self.setWindowTitle)
        self.page = BridgePage(rec, self.view)
        self.view.setPage(self.page)
        self.view.loadFinished.connect(self._on_loaded)
        self.view.load(QUrl.fromLocalFile(HTML_PATH))

    def _on_loaded(self, ok):
        if ok:
            self.view.page().runJavaScript(INJECT_JS)
            print("[ui] HTML 加载完成，已注入桥接 JS")
        else:
            print("[ui] HTML 加载失败：", HTML_PATH)


def main():
    app = QApplication(sys.argv)
    rec = _make_recorder()
    win = MainWindow(rec)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
