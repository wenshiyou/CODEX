# -*- coding: utf-8 -*-
"""
DeskTools 新UI主程序
pywebview: HTML做UI, 旧版dt_main.py功能后台跑, cv2窗口移到屏幕外
"""
import os
import sys
import threading
import webview
import cv2
import tkinter as tk

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 猴子补丁：cv2.namedWindow后自动移到屏幕外面
_orig_namedWindow = cv2.namedWindow
def _patched_namedWindow(win_name, *args, **kwargs):
    ret = _orig_namedWindow(win_name, *args, **kwargs)
    try:
        cv2.moveWindow(win_name, -2000, -2000)
    except: pass
    return ret
cv2.namedWindow = _patched_namedWindow

# 猴子补丁：tkinter窗口自动移到屏幕外面
_orig_Toplevel = tk.Toplevel
class _PatchedToplevel(_orig_Toplevel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        try:
            self.geometry('+2000+2000')
        except: pass
tk.Toplevel = _PatchedToplevel

_recorder = None

class Api:
    def __init__(self):
        self._recorder = None

    def init_recorder(self):
        global _recorder
        try:
            from dt_main import MinimapRouteRecorder
            self._recorder = MinimapRouteRecorder()
            _recorder = self._recorder
            return 'OK'
        except Exception as e:
            import traceback
            traceback.print_exc()
            return f'ERR: {e}'

    def btn_refresh(self):
        if self._recorder:
            self._recorder._relocate_now()
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_run(self):
        if self._recorder:
            self._recorder._start_random()
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_stop(self):
        if self._recorder:
            self._recorder._stop_random()
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_platform(self):
        if self._recorder:
            self._recorder._show_platform_selector = not getattr(self._recorder, '_show_platform_selector', False)
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_perf(self):
        if self._recorder:
            self._recorder._open_perf_dialog()
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_ladder_del(self):
        if self._recorder:
            self._recorder._ladder_delete_mode = not getattr(self._recorder, '_ladder_delete_mode', False)
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_bound_edit(self):
        if self._recorder:
            self._recorder._bound_toggle_edit()
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_learn(self):
        if self._recorder:
            from ui_common import learn_dialog
            learn_dialog(self._recorder)   # ★[2026-11-12]旧tk学习窗已删
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_tri_manage(self):
        if self._recorder:
            self._recorder._show_tri_dialog = True
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_base_capture(self):
        if self._recorder:
            self._recorder._capture_window()
            return 'OK'
        return 'ERR: recorder未初始化'

    def btn_icon_capture(self):
        if self._recorder:
            self._recorder._capture_icon()
            return 'OK'
        return 'ERR: recorder未初始化'


def main():
    api = Api()
    threading.Thread(target=api.init_recorder, daemon=True).start()

    window = webview.create_window(
        'DeskTools 控制面板',
        'ui-design/index.html',
        width=720,
        height=900,
        resizable=False,
        js_api=api
    )
    webview.start(debug=False)


if __name__ == '__main__':
    main()
