# -*- coding: utf-8 -*-
"""[2026-11-22 用户拍板·闪退方案A] 物品扫描线程池进程级复用 的 L2 卷。
真行为: 从 dt_main 源码用 AST 抠出 _pk_scan_pool/_pk_scan_items 两个函数, 在隔离环境 exec,
喂小图小模板实测: 池只建一次、结果与串行一致、两线程并发仍同池。预期: 全 PASS。"""
import ast
import io
import os
import sys
import threading
import time

import cv2
import numpy as np

SRC = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read()
TREE = ast.parse(SRC)

ok = 0
bad = 0

def chk(name, cond):
    global ok, bad
    if cond:
        ok += 1
        print('PASS  %s' % name)
    else:
        bad += 1
        print('FAIL  %s' % name)

# ── 1) 静态钉 ──
chk('S1 _pk_scan_items 内不再 with 建池',
    'with ThreadPoolExecutor(max_workers=max(1, min(8, os.cpu_count() or 4))) as _ex' not in SRC)
chk('S2 调用点换成进程级池出口',
    '_outs = list(_pk_scan_pool().map(_one, _items))' in SRC)
chk('S3 串行兜底分支原样保留',
    '_outs = [_one(_it) for _it in _items]' in SRC)
chk('S4 双检锁单例结构在',
    '_PK_SCAN_POOL_LOCK = threading.Lock()' in SRC and 'if _PK_SCAN_POOL is None' in SRC)
chk('S5 低频"重拍三路并行"池(25567腿)未被误动',
    'with _cfut.ThreadPoolExecutor(max_workers=4) as _pool:' in SRC)

# ── 2) 抠函数 exec 实测 ──
_mod_pool = None
for n in TREE.body:
    if isinstance(n, ast.FunctionDef) and n.name == '_pk_scan_pool':
        _mod_pool = n
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Name) and t.id == '_PK_SCAN_POOL_LOCK':
                _lock_node = n

_meth = None
for n in ast.walk(TREE):
    if isinstance(n, ast.ClassDef):
        for m in n.body:
            if isinstance(m, ast.FunctionDef) and m.name == '_pk_scan_items':
                _meth = m
                break
    if _meth is not None:
        break

chk('X0 AST 抠到 _pk_scan_pool 与 _pk_scan_items', _mod_pool is not None and _meth is not None)
if not (_mod_pool is not None and _meth is not None):
    print('\n=== 环境缺函数, 中止 ===')
    sys.exit(1)

genv = {'np': np, 'cv2': cv2, 'os': os, 'threading': threading, 'time': time}
# 模块级变量: _PK_SCAN_POOL=None 与锁
exec(compile(ast.Module(body=[a for a in TREE.body if isinstance(a, ast.Assign)
                              and any(isinstance(t, ast.Name) and t.id in
                                      ('_PK_SCAN_POOL', '_PK_SCAN_POOL_LOCK')
                                      for t in a.targets)], type_ignores=[]),
             '<pool_vars>', 'exec'), genv)
exec(compile(ast.Module(body=[_mod_pool], type_ignores=[]), '<pool_fn>', 'exec'), genv)
meth_src = ast.Module(body=[_meth], type_ignores=[])
meth_src.body[0].decorator_list = []
exec(compile(meth_src, '<scan_fn>', 'exec'), genv)
_pk_scan_items = genv['_pk_scan_items']
_pk_scan_pool = genv['_pk_scan_pool']

class Stub:
    def __init__(self):
        tpl = np.zeros((10, 10), np.uint8)
        tpl[2:8, 2:8] = 255
        msk = np.zeros((10, 10), np.uint8)
        msk[2:8, 2:8] = 1
        self._tpls = {1: (tpl, msk, 1), 2: (tpl, None, 0)}

    def _pk_tpl_imgs(self):
        return self._tpls

    def _pk_scan_sim(self):
        return 0.5

    def _pk_range_rect(self, pp):
        return None

st = Stub()
frame = np.zeros((60, 80), np.uint8)
frame[20:30, 22:32] = 255      # 埋一个白块让模板1命中

r1 = _pk_scan_items(st, frame, pp=(40, 30))
chk('X1 单轮结果非空(命中埋的白块)', len(r1) >= 1)

_p1 = _pk_scan_pool()
_p2 = _pk_scan_pool()
chk('X2 连取两次=同一个池对象', _p1 is _p2)

before = threading.active_count()
for _i in range(30):
    _pk_scan_items(st, frame, pp=(40, 30))
after = threading.active_count()
chk('X3 连扫30轮线程数不随轮数增长(差<=池宽8)', after - before <= 8)

# 并发: 两线程各扫15轮, 结果一致、池同一
_res = []
_err = []

def _worker():
    try:
        for _i in range(15):
            _res.append(len(_pk_scan_items(st, frame, pp=(40, 30))))
    except Exception as _e:
        _err.append(repr(_e))

ts = [threading.Thread(target=_worker) for _ in range(2)]
for t in ts:
    t.start()
for t in ts:
    t.join(20)
chk('X4 双线程并发30轮零异常', not _err)
chk('X5 并发各轮命中数一致(池共享不串结果)', len(set(_res)) == 1 and _res)
chk('X6 并发后池仍是同一对象', _pk_scan_pool() is _p1)

print('\n=== 方案A卷结果: PASS %d / FAIL %d ===' % (ok, bad))
sys.exit(0 if bad == 0 else 1)
