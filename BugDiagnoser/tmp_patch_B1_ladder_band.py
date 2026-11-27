# -*- coding: utf-8 -*-
# B-1 (roam.py): 加【只读】方法 ladder_band(base_x, base_y) —— 进梯子区交棒的 ±半宽判定。
# 纯新增, 不改 _build / 建边 / 寻路代价。命中唯一锚点才插, 否则中止; 幂等(已含则跳过)。
import io

F = 'roam.py'
src = io.open(F, encoding='utf-8').read()
L = src.split('\n')

if any('def ladder_band' in l for l in L):
    print('SKIP: ladder_band 已存在, 未改动')
    raise SystemExit(0)

anchor = [i for i, l in enumerate(L) if l.strip() == 'return best if bd <= LADDER_SNAP_PX else None']
assert len(anchor) == 1, '唯一锚点 _nearest_node 返回行命中=%d(应1)' % len(anchor)
at = anchor[0]
assert 'def _nearest_node' in '\n'.join(L[max(0, at-6):at]), '锚点应在 _nearest_node 内'

NEW = '''    def ladder_band(self, base_x, base_y):
        """[2026-11-15 B·进梯子区交棒] 给定梯边底端点(map px), 返回 (真梯X, 自动夹取的±半宽)。
        纯只读: 只用 self.ladders / self.nodes, 不改任何建边或寻路代价。
        半宽 = min(8, 同台该层绿线X跨度*0.45, 同台相邻梯间距*0.5), 下限 3.0 ——
          · 宽台尽量留满 8, 让 goto_tick 从 ad≈8 接管、自己走完 8→5→4→跑跳[4,5];
          · 窄台(实测 台4/5/6 X跨度仅 8/10/6px)自动缩, 不吃穿整条线, 两侧仍留走路余量。
        找不到梯返回 (None, 8.0) 由调用方按旧逻辑兜底。"""
        best, bd = None, 1e18
        for ld in self.ladders:
            d = math.dist((float(ld["x"]), float(ld["y_bottom"])), (float(base_x), float(base_y)))
            if d < bd:
                bd, best = d, ld
        if best is None:
            return None, 8.0
        lx = float(best["x"])
        _y0 = float(best["y_bottom"])
        band = 8.0
        # 同台相邻梯(底端同高、顶端同高) → 半间距夹取, 避免两把梯的区重叠互相吞标签
        _gaps = [abs(lx - float(o["x"])) for o in self.ladders
                 if o is not best
                 and abs(float(o["y_bottom"]) - _y0) <= 3.0
                 and abs(float(o["y_top"]) - float(best["y_top"])) <= 3.0]
        if _gaps:
            band = min(band, max(3.0, min(_gaps) * 0.5))
        # 该层绿线(X/Y 落在底端 Y±3 的节点)宽度 → 半宽不吃穿整条线
        _xs = [float(p[0]) for p in self.nodes if abs(float(p[1]) - _y0) <= 3.0]
        if _xs:
            band = min(band, max(3.0, (max(_xs) - min(_xs)) * 0.45))
        return lx, max(3.0, band)
'''

L2 = L[:at + 1] + NEW.rstrip('\n').split('\n') + L[at + 1:]
io.open(F, 'w', encoding='utf-8', newline='\n').write('\n'.join(L2))
print('OK: roam.py 于第 %d 行后插入只读 ladder_band' % (at + 1))
