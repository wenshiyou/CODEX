# 改动方案 · 第 1 步：幽灵怪（怪没了还一直打 / 不巡游 / 不放大 / 不换层）

> 状态：**未执行 · 等用户「可以」**。本文只是可执行的精确改法，不改产品代码。
> 依据：`_dev/_verify_ghost_entry.py` 用真 `monster_pipeline.MonsterPool` 复现 —— 无真检出、仅血条续命时，怪表 **7/7 帧**仍输出这只怪；不给血条则 2 帧内清空。

## 根因链（每节一行证据）

1. `monster_pipeline.py:190-192`：血条续命把 `miss` 归零 → 条目长生。
2. `monster_pipeline.py:199`：怪表按 `miss == 0` 判「本帧真检出」→ 续命条目的幽灵怪进怪表。
3. `dt_main.py:42047`：`_home_has_any()` 用 `bool(self._monster_pool)`（整池）→ 池永非空 → 恒 True。
4. 于是：放大门 `33626` 返回 False、决策包 `40258-40260` 不清、主线 `13526-13533` 只走巡怪 → 巡游 / 放大 / 换层三支线全被挡住。

## 改动 1 · `monster_pipeline.py`：续命条目不进怪表

### 1a 关联成功 / 新建条目打「本帧真检出」标记

关联段（172-174）改为：

```python
                self._pool[_ei].update({'rect': _p['rect'], 'cx': _p['cx'], 'cy': _p['cy'],
                                        'score': _p['score'], 'miss': 0, 'lt': now_ms,
                                        'tids': _p['tids'], 'ntpl': len(_p['tids']), 'n': 1,
                                        'real': 1})
```

新建段（180-182）追加 `'real': 1`：

```python
                self._pool.append({'id': self._next_id, 'rect': _p['rect'], 'cx': _p['cx'],
                                   'cy': _p['cy'], 'score': _p['score'], 'miss': 0, 'lt': now_ms,
                                   'tids': _p['tids'], 'n': 1, 'ntpl': len(_p['tids']), 'real': 1})
```

### 1b 每帧先清标记，续命只保寿命不保「检出」

失帧段（186-195）改为：

```python
            _keep = []
            for _ei, _e in enumerate(self._pool):
                _e['real'] = 0
                if _ei < _base and _ei not in _used_e:
                    _e['miss'] = int(_e.get('miss', 0)) + 1
                if self._vital_hit(_e, vital_pts, vital_band):
                    # ★续命只延寿(留在池里当锁定锚), 不冒充本帧检出
                    _e['lt'] = now_ms
                    if int(_e.get('miss', 0)) < _N:
                        _e['miss'] = 0
                if int(_e.get('miss', 0)) < _N:
                    _keep.append(_e)
            self._pool[:] = _keep
```

> 注意：`real=0` 必须先于关联段之外执行——关联/新建在 157-183，失帧段在后，所以这里清零不会抹掉本帧刚关联的 `real=1`？**会抹掉。** 正确顺序：把 `_e['real'] = 0` 放在函数最前面（`_pts` 解析之后），关联段再置 1。

### 1c 怪表只出真检出

```python
            _out = []
            for _e in self._pool:
                if int(_e.get('miss', 0)) == 0 and int(_e.get('real', 0)) == 1:
                    _out.append((_e['rect'][0], _e['rect'][1], _e['rect'][2],
                                 _e['rect'][3], _e['score']))
            return _out
```

## 改动 2 · `dt_main.py:42047`：`_home_has_any` 改看「本帧真检出」

```python
        try:
            if bool(getattr(self, '_pool_view', None)):
                # ★[本改] 只认本帧真检出(池里血条续命的残留条目不顶门); 平台模式未放大时同口径
                return True
        except Exception:
            return True
        try:
            return bool(self._target_state.round_dmg)
        except Exception:
            return True
```

即删掉 `if bool(self._monster_pool):` 这层，平台模式的 `_pool_view` 特判随之统一。

## 验收（改完必须跑）

1. `E:\conda\envs\yolo26\python.exe -m py_compile dt_main.py monster_pipeline.py` → 0
2. `E:\conda\envs\yolo26\python.exe _dev\_verify_ghost_entry.py` → 断言必须翻转：**无真检出时怪表 0 帧有怪**（现在 7/7）。
3. `E:\conda\envs\yolo26\python.exe _dev\_evidence_sweep.py` → 29 条 0 失败。
4. 新增 L2：`_home_has_any` 在「池非空但 `_pool_view` 空」时必须 False。

## 预期日志现象（真机看这四条）

- 怪消失 2 帧内：决策包清空 → 主线不再巡怪；
- 0.5s 后：`[巡路] 阶段=to_opposite`（巡游出发）；
- 到点无怪：`[寻怪范围] 放大(第二套)`（变大生效）；
- 放大 2s 无怪：`[巡路] 阶段=cross_down`（换层）。

## 风险

- 血条续命的语义保留：条目仍留在池里（`miss` 续命、`lt` 刷新），锁点续命/诊断不受影响；只是不再冒充「本帧检出」。
- 若某处依赖「怪表包含续命条目」（当前仅 `_pool_view`、群攻候选、血伤扫描读它），需在改后 grep 复核 `_pool_view` 消费点。
