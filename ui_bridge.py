# -*- coding: utf-8 -*-
"""
DeskTools 新UI桥接层
直接对接旧版dt_main.py的MinimapRouteRecorder类
"""
import http.server
import socketserver
import urllib.parse
import json
import threading
import os
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PORT = 18923

# 实例化旧版主类（放后台线程，不阻塞HTTP服务器）
_recorder = None
def _init_recorder():
    global _recorder
    try:
        from dt_main import MinimapRouteRecorder
        _recorder = MinimapRouteRecorder()
        print('[桥接] MinimapRouteRecorder 实例化成功')
    except Exception as e:
        print(f'[桥接] MinimapRouteRecorder 实例化失败: {e}')
        import traceback
        traceback.print_exc()

threading.Thread(target=_init_recorder, daemon=True).start()

_handlers = {}

def on_btn(name):
    def decorator(fn):
        _handlers[name] = fn
        return fn
    return decorator


class Handler(http.server.BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        name = qs.get('name', [''])[0]
        self.send_response(200)
        self._cors()
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.end_headers()
        if name in _handlers:
            try:
                result = _handlers[name]()
                self.wfile.write(json.dumps({'ok': True, 'result': str(result)}).encode('utf-8'))
            except Exception as e:
                self.wfile.write(json.dumps({'ok': False, 'error': str(e)}).encode('utf-8'))
        else:
            self.wfile.write(json.dumps({'ok': False, 'error': f'未注册按钮: {name}'}).encode('utf-8'))

    def log_message(self, *args):
        pass


# ===== 按钮回调，直接调旧版实例的方法 =====
@on_btn('刷新')
def _():
    if _recorder:
        _recorder._relocate_now()
        return '已刷新'
    return 'recorder未初始化'

@on_btn('平台选择')
def _():
    if _recorder:
        _recorder._show_platform_selector = not getattr(_recorder, '_show_platform_selector', False)
        return '平台选择: 开' if _recorder._show_platform_selector else '平台选择: 关'
    return 'recorder未初始化'

@on_btn('性能档')
def _():
    if _recorder:
        _recorder._open_perf_dialog()
        return '已打开性能档'
    return 'recorder未初始化'

@on_btn('梯删除')
def _():
    if _recorder:
        _recorder._ladder_delete_mode = not getattr(_recorder, '_ladder_delete_mode', False)
        return '梯删除: 开' if _recorder._ladder_delete_mode else '梯删除: 关'
    return 'recorder未初始化'

@on_btn('打怪区')
def _():
    if _recorder:
        _recorder._bound_toggle_edit()
        return '打怪区编辑: 开' if getattr(_recorder, '_bound_edit', False) else '打怪区编辑: 关'
    return 'recorder未初始化'

@on_btn('手动学习')
def _():
    if _recorder:
        from ui_common import learn_dialog
        learn_dialog(_recorder)   # ★[2026-11-12]旧tk学习窗已删
        return '已打开手动学习'
    return 'recorder未初始化'

@on_btn('框取小地图')
def _():
    print('[UI按钮] 框取小地图')
    return '框取小地图'

@on_btn('三模板管理')
def _():
    if _recorder:
        _recorder._tri_open_dialog()
        return '已打开三模板管理'
    return 'recorder未初始化'

@on_btn('基点采集')
def _():
    if _recorder:
        _recorder._capture_window()
        return '已开始基点采集'
    return 'recorder未初始化'

@on_btn('图标采集')
def _():
    if _recorder:
        # 图标采集和基点采集共用_capture_window，旧版是同一个按钮
        _recorder._capture_window()
        return '已开始图标采集'
    return 'recorder未初始化'

@on_btn('运行')
def _():
    if _recorder:
        _recorder._start_random()
        return '已启动'
    return 'recorder未初始化'

@on_btn('停止')
def _():
    if _recorder:
        _recorder._stop_random()
        return '已停止'
    return 'recorder未初始化'


def start_server():
    with socketserver.TCPServer(('127.0.0.1', PORT), Handler) as httpd:
        print(f'[桥接] HTTP服务器启动: http://127.0.0.1:{PORT}')
        httpd.serve_forever()


if __name__ == '__main__':
    start_server()
