# -*- coding: utf-8 -*-
"""[2026-10-27] 基点二保存不了·真凶复现:直接模拟 _capture_role_anchor 的保存块。
结论:6488 行尺寸复核裸引用 ANCHOR_SIZE_EXPECT(类属性)→方法体内 NameError
→被 6531 外层 except 吞掉(旧代码只写面板日志)→"探针成功后无声死亡"。
数据全部写临时目录,不碰真实 data/screen_region.json。"""
import json, os, tempfile

RECT = {"left": 11, "top": 84, "width": 1280, "height": 720,        # 19:50:43 探针实测值
        "outer": {"left": 3, "top": 53, "width": 1296, "height": 759},
        "win_class": "GameClass"}
CLICK = (260, 777, 288, 798)   # x0,y0,x1,y1(全屏底图上框的基点模板,画面内)

SR0 = {"anchor": {"template": "anchor_base.png", "kind": "color",
                  "offset": [249, 693], "margins": [249, 693, 1003, 6], "w": 28, "h": 21},
       "rect": {"left": 18, "top": 46, "width": 1280, "height": 720},
       "win_class": "GameClass", "updated": "2026-10-24 00:39:00"}


class Rec(object):
    ANCHOR_SIZE_EXPECT = (1280, 720)          # 类属性(与 dt_main.py:3697 一致)
    class NameErrorDemo(object):
        pass

    def __init__(self, path, buggy):
        self.SCREEN_REGION_FILE = path
        self._buggy = buggy                    # True=照抄现在的裸引用写法
        self.logs = []
        self._screen_region_cache = None

    def _load_screen_region(self):
        try:
            with open(self.SCREEN_REGION_FILE, "r", encoding="utf-8") as fp:
                return json.load(fp)
        except Exception:
            return {}

    def _add_log(self, m):
        self.logs.append("[面板] " + m)

    def _expect(self):
        return ANCHOR_SIZE_EXPECT if self._buggy else self.ANCHOR_SIZE_EXPECT

    def save(self, key, x0, y0, x1, y1, _rect):
        # ↓↓↓ 逐行照抄 dt_main.py 6465~6530 保存块(仅去掉与本验证无关的模板写盘) ↓↓↓
        _sr = self._load_screen_region() or {}
        gx, gy = int(_rect["left"]), int(_rect["top"])
        off_x, off_y = x0 - gx, y0 - gy
        try:
            sr = _sr
            sr.pop("anchors", None)
            _aw, _ah = int(x1 - x0 + 1), int(y1 - y0 + 1)
            _d_left, _d_top = int(off_x), int(off_y)
            _d_right = int(_rect["width"]) - _d_left - _aw
            _d_bottom = int(_rect["height"]) - _d_top - _ah
            _der_w = _d_left + _aw + _d_right
            _der_h = _d_top + _ah + _d_bottom
            _exp = self._expect()          # ★唯一差别:buggy=True 时这里就是方法内裸引用
            if abs(_der_w - _exp[0]) > 2 or abs(_der_h - _exp[1]) > 2:
                self._add_log("【基点采集被拒】尺寸非1280X720(实测%dx%d)" % (_der_w, _der_h))
                return False
            _is2 = (key == "base2")
            _store = "anchor2" if _is2 else "anchor"
            sr[_store] = {"template": "anchor_base2.png" if _is2 else "anchor_base.png",
                          "kind": "color", "offset": [_d_left, _d_top],
                          "margins": [_d_left, _d_top, _d_right, _d_bottom],
                          "w": _aw, "h": _ah}
            if not _is2:
                sr["rect"] = {"left": gx, "top": gy,
                              "width": int(_rect["width"]), "height": int(_rect["height"])}
            sr["win_class"] = _rect.get("win_class") or sr.get("win_class") or ""
            _ot = _rect.get("outer") or {}
            if _ot.get("width"):
                sr["client_offset"] = [gx - int(_ot["left"]), gy - int(_ot["top"]),
                                       gx - int(_ot["left"]) + int(_rect["width"]),
                                       gy - int(_ot["top"]) + int(_rect["height"])]
            sr["updated"] = "2026-10-27 20:30:00(sim)"
            with open(self.SCREEN_REGION_FILE, "w", encoding="utf-8") as _fp:
                json.dump(sr, _fp, ensure_ascii=False, indent=2)
            self._screen_region_cache = sr
        except Exception as _e:
            # 旧代码:d1a395d 之前 = 只 _add_log,不落 debug.log → debug.log 一片空白
            self._add_log("基点配置保存失败: %s" % _e)
            return "EXCEPT:%r" % _e
        return True


tmp = tempfile.mkdtemp()
jp = os.path.join(tmp, "screen_region.json")
with open(jp, "w", encoding="utf-8") as f:
    json.dump(SR0, f, ensure_ascii=False)

for buggy in (True, False):
    r = Rec(os.path.join(tmp, "s_%s.json" % buggy), buggy)
    out = r.save("base2", *CLICK, RECT)
    print("=== %s 版保存 base2 → %s" % ("BUG(裸引用)" if buggy else "FIX(self.)", out))
    for m in r.logs:
        print("   ", m)
    if out is True:
        d = json.load(open(r.SCREEN_REGION_FILE, encoding="utf-8"))
        print("    anchor2 =", json.dumps(d["anchor2"], ensure_ascii=False))
        print("    anchor1 =", json.dumps(d["anchor"], ensure_ascii=False))
        print("    四距离合计 = %dx%d (应=1280x720)"
              % (d["anchor2"]["margins"][0] + d["anchor2"]["w"] + d["anchor2"]["margins"][2],
                 d["anchor2"]["margins"][1] + d["anchor2"]["h"] + d["anchor2"]["margins"][3]))
