# -*- coding: utf-8 -*-
"""dt_indep_monster.py —— 【完全独立】怪物源：OpenCV 以图识别 / YOLO 二选一

★用户 2026-11-11 16:55 定稿纪律（最关键的一条）:
  "前面弄过一次，弄完后就把别的功能搞坏了 —— 所以这次，能单独就单独出来。"
  → 本文件【绝对不 import dt_main / core / ui_pages / 任何业务模块】，
    也【绝对不修改】面板上的任何数据（monster_templates / meta.json / fight_potion_config.json
    / yolo_config.json 一个字节都不写）。
  → 它只做【只读对接】: 面板上有什么，就读什么，读到就用。
    面板那边怎么录、怎么存、怎么调参全都不归本文件管；面板改了什么，本文件下次读到的自然是新的。

★对接的两套源（都是面板现成的，不改它们）:
  1) OpenCV 以图识别
     - 模板图 : data/monster_templates/monster_*.png   （面板「特征录制」页录出来的原图）
     - 偏移/阈值: data/monster_templates/meta.json 的 items[] （offset_x/offset_y/sim/enabled/kind）
     - 全局偏移: data/monster_offset.json 的 {x, y}  （与面板 _mon_off_x/_mon_off_y 同口径）
     - 整体阈值: data/fight_potion_config.json 的 match_sim.monster （=面板怪物相似度）
     - 匹配算法: cv2.matchTemplate(TM_CCOEFF_NORMED)  —— 与面板 _qadd_scan_monster 完全同一算法
  2) YOLO
     - 模型路径: data/yolo_config.json 的 model_path （=面板「怪物数据」选的那个模型）
     - 阈值    : data/fight_potion_config.json 的 match_sim.monster （=面板怪物相似度，同口径）
     - 解码    : output0 [1,N,6] 端到端 / [1,84,N] v8，两种都支持，自动识别

  切换只写本文件自己的盘 data/dt_indep_monster.json（只记"用哪个源"），
  面板那三个 json 一个字节都不动。

对外接口(纯函数, 无副作用, 不起线程, 不抓屏, 不发键):
    src  = get_source()                'yolo' / 'opencv'
    set_source('opencv')               切源(只落本模块自己的盘) → 回读真实值
    dets = detect(frame, crop=None)    → [(x1,y1,x2,y2,score), ...]  整帧坐标
    info()                             当前状态(诊断/面板显示用)
    show()                             打印

命令行:
    python dt_indep_monster.py                  看状态
    python dt_indep_monster.py source yolo      怪物源 → YOLO
    python dt_indep_monster.py source opencv    怪物源 → OpenCV 以图识别
    python dt_indep_monster.py test <图片>       对一张图跑一遍,打印检出框
"""
import os
import json
import copy

HERE = os.path.dirname(os.path.abspath(__file__))
_DATA_DIR = os.path.join(HERE, "data")

# ── 自己的盘(唯一的写入目标) ────────────────────────────────
SELF_FILE = os.path.join(_DATA_DIR, "dt_indep_monster.json")

# ── 面板现成的只读数据源(绝不写入) ──────────────────────────
TPL_DIR = os.path.join(_DATA_DIR, "monster_templates")      # 面板特征录制页的落盘目录
TPL_META = os.path.join(TPL_DIR, "meta.json")               # 面板模板元数据
OFFSET_FILE = os.path.join(_DATA_DIR, "monster_offset.json")  # 面板一键偏移
FIGHT_CFG = os.path.join(_DATA_DIR, "fight_potion_config.json")  # 面板打怪/加药配置(含 match_sim)
YOLO_CFG = os.path.join(_DATA_DIR, "yolo_config.json")      # 面板选的 YOLO 模型

SOURCES = ("yolo", "opencv")
_CN = {"yolo": "YOLO", "opencv": "OpenCV 以图识别"}

# 本模块自己的盘: 只记"用哪个源"，再记几个覆盖项(留空=跟面板走)
_DEFAULT = {
    "_v": 1,
    "_note": "独立怪物源: yolo / opencv 二选一。只读对接面板数据, 不写面板任何文件。",
    "source": "yolo",
    # 下面两项留 0 / 空 = 完全跟面板走；填了 = 只在本模块内覆盖(不写面板)
    "conf_override": 0.0,      # >0 时覆盖面板 match_sim.monster
    "model_override": "",      # 非空时覆盖面板 yolo_config 的模型路径
}


def _ensure_dir(p):
    try:
        if not os.path.isdir(p):
            os.makedirs(p, exist_ok=True)
        return True
    except Exception:
        return False


def _read_json(path, dft=None):
    """只读一个 json。失败 → dft。★绝不写回。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if d is not None else dft
    except Exception:
        return dft


def _fnum(v, dft=0.0):
    try:
        return float(v)
    except Exception:
        return dft


def _inum(v, dft=0):
    try:
        return int(float(v))
    except Exception:
        return dft


# ──────────────────────────────────────────────────────────────
# 本模块自己的盘
# ──────────────────────────────────────────────────────────────
def load():
    doc = _read_json(SELF_FILE, None)
    out = copy.deepcopy(_DEFAULT)
    if isinstance(doc, dict):
        for k in out:
            if k in doc:
                out[k] = doc[k]
    if out.get("source") not in SOURCES:
        out["source"] = "yolo"
    return out


def save(cfg):
    """★先 dumps 成功再 write。只写本模块自己的盘。"""
    if not isinstance(cfg, dict):
        return False
    if not _ensure_dir(_DATA_DIR):
        return False
    try:
        txt = json.dumps(cfg, ensure_ascii=False, indent=2)
    except Exception:
        return False
    try:
        with open(SELF_FILE, "w", encoding="utf-8") as f:
            f.write(txt)
        return True
    except Exception:
        return False


def get_source():
    s = str(load().get("source") or "yolo").strip().lower()
    return s if s in SOURCES else "yolo"


def set_source(src):
    """切怪物源 → 只落本模块自己的盘 → 返回回读的真实值。"""
    s = str(src or "").strip().lower()
    if s not in SOURCES:
        return get_source()
    cfg = load()
    cfg["source"] = s
    save(cfg)
    return get_source()


def set_override(conf=None, model_path=None):
    """覆盖项(只在本模块内生效，绝不写面板)。传 None 的项不动。"""
    cfg = load()
    if conf is not None:
        try:
            cfg["conf_override"] = max(0.0, float(conf))
        except Exception:
            pass
    if model_path is not None:
        cfg["model_override"] = str(model_path or "")
    save(cfg)
    return load()


# ──────────────────────────────────────────────────────────────
# 只读对接: 面板数据
# ──────────────────────────────────────────────────────────────
def panel_conf():
    """面板的怪物相似度(match_sim.monster) → float。读不到用 0.63。

    本模块 conf_override>0 时用它覆盖(只在本模块内，不写面板)。
    """
    own = load()
    ov = _fnum(own.get("conf_override"), 0.0)
    if ov > 0:
        return ov
    d = _read_json(FIGHT_CFG, {}) or {}
    ms = d.get("match_sim")
    if isinstance(ms, dict):
        v = _fnum(ms.get("monster"), 0.0)
        if 0.01 <= v <= 0.99:
            return v
    return 0.63


def panel_yolo_model():
    """面板选的 YOLO 模型路径(原样返回，不解析)。"""
    own = load()
    ov = str(own.get("model_override") or "").strip()
    if ov:
        return ov
    d = _read_json(YOLO_CFG, {}) or {}
    return str(d.get("model_path") or "")


def panel_offset():
    """面板一键偏移 (x, y)。"""
    d = _read_json(OFFSET_FILE, {}) or {}
    return (_inum(d.get("x"), 0), _inum(d.get("y"), 0))


def panel_templates():
    """读面板录的怪物模板 → [{id,img,width,height,offset_x,offset_y,sim,enabled}]

    ★只读: monster_*.png + meta.json items。背景 bg_* 不参与找怪(面板同样只把 bg 当压制用)。
    img 为 None(=没装 cv2 读不了图)时仍返回条目，方便面板显示数量。
    """
    cv2 = _lazy("cv2")
    np = _lazy("np")
    items_meta = []
    doc = _read_json(TPL_META, None)
    if isinstance(doc, dict):
        items_meta = doc.get("items") or []
        # 全局一键偏移也在 meta 里(面板 _mon_off_x/_mon_off_y)；有就用，没有再读 monster_offset.json
        _gx = _inum(doc.get("mon_offset_x"), 0)
        _gy = _inum(doc.get("mon_offset_y"), 0)
    else:
        items_meta = doc if isinstance(doc, list) else []
        _gx = _gy = 0
    fx, fy = panel_offset()
    gx, gy = (fx if fx else _gx), (fy if fy else _gy)

    meta_by_id = {}
    for m in items_meta:
        if isinstance(m, dict):
            meta_by_id[str(m.get("id"))] = m

    out = []
    try:
        if not os.path.isdir(TPL_DIR):
            return out
        names = sorted(os.listdir(TPL_DIR))
    except Exception:
        return out

    for fn in names:
        if not (fn.startswith("monster_") and fn.lower().endswith(".png")):
            continue
        stem = fn[8:-4]
        try:
            tid = int(stem)
        except ValueError:
            tid = stem
        m = meta_by_id.get(str(tid), {})
        if not bool(m.get("enabled", True)):
            continue                      # 面板上禁用的模板 = 不用(与面板一致)
        ox = _inum(m.get("offset_x"), 0); oy = _inum(m.get("offset_y"), 0)
        if ox == 0:
            ox = gx                       # 单项没设 → 用一键偏移(与面板 _qadd_scan_monster 同口径)
        if oy == 0:
            oy = gy
        img = None
        if cv2 is not None and np is not None:
            try:
                img = cv2.imdecode(np.fromfile(os.path.join(TPL_DIR, fn), dtype=np.uint8),
                                   cv2.IMREAD_COLOR)
            except Exception:
                img = None
        if img is None:
            continue                      # 读不到图的模板跳过(没 cv2 时一个都不会用)
        h, w = img.shape[:2]
        out.append({"id": tid, "img": img, "width": w, "height": h,
                    "offset_x": ox, "offset_y": oy,
                    "sim": _fnum(m.get("sim"), 0.0)})
    return out


# ──────────────────────────────────────────────────────────────
# 依赖(延迟导入)
# ──────────────────────────────────────────────────────────────
_DEP = {"cv2": None, "np": None, "ort": None}
_DEP_ERR = {}


def _lazy(name):
    if _DEP.get(name) is not None:
        return _DEP[name]
    try:
        if name == "cv2":
            import cv2 as _m
        elif name == "np":
            import numpy as _m
        else:
            import onnxruntime as _m
        _DEP[name] = _m
        return _m
    except Exception as e:
        _DEP_ERR[name] = repr(e)
        return None


def _nms(boxes, scores, thr):
    """纯 Python NMS，不依赖 cv2。"""
    if not boxes:
        return []
    idx = sorted(range(len(boxes)), key=lambda i: -float(scores[i]))
    keep = []
    while idx:
        i = idx.pop(0)
        keep.append(i)
        ax1, ay1, ax2, ay2 = boxes[i]
        aa = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
        rest = []
        for j in idx:
            bx1, by1, bx2, by2 = boxes[j]
            iw = max(0.0, min(ax2, bx2) - max(ax1, bx1))
            ih = max(0.0, min(ay2, by2) - max(ay1, by1))
            inter = iw * ih
            ba = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
            u = aa + ba - inter
            if (inter / u if u > 0 else 0.0) <= thr:
                rest.append(j)
        idx = rest
    return keep


# ──────────────────────────────────────────────────────────────
# 源一: OpenCV 以图识别(算法与面板 _qadd_scan_monster 完全一致)
# ──────────────────────────────────────────────────────────────
def _detect_opencv(frame, crop, conf):
    cv2, np = _lazy("cv2"), _lazy("np")
    if cv2 is None or np is None or frame is None or getattr(frame, "size", 0) == 0:
        return []
    tpls = panel_templates()
    if not tpls:
        return []

    ox, oy = 0, 0
    img = frame
    if crop:
        try:
            cx, cy, cw, ch = [int(v) for v in crop]
            cx = max(0, min(cx, frame.shape[1] - 1))
            cy = max(0, min(cy, frame.shape[0] - 1))
            cw = max(1, min(cw, frame.shape[1] - cx))
            ch = max(1, min(ch, frame.shape[0] - cy))
            img = frame[cy:cy + ch, cx:cx + cw]
            ox, oy = cx, cy
        except Exception:
            ox, oy = 0, 0
            img = frame
    ih, iw = img.shape[:2]

    boxes, scores = [], []
    for tpl in tpls:
        timg = tpl["img"]
        th, tw = timg.shape[:2]
        if th < 2 or tw < 2 or th > ih or tw > iw:
            continue
        try:
            res = cv2.matchTemplate(img, timg, cv2.TM_CCOEFF_NORMED)
        except Exception:
            continue
        # 本套生效阈值: 单项 sim>0 用单项，否则用面板整体相似度(与面板同口径)
        thr = tpl["sim"] if tpl["sim"] > 0 else conf
        if thr <= 0:
            thr = conf
        # 逐点取全部 ≥阈值命中(面板 01:01 定稿: 高于阈值的全要，不合并)
        try:
            ys, xs = np.where(res >= thr)
        except Exception:
            continue
        if not ys.size:
            continue
        sc = res[ys, xs]
        # 面板口径: 命中点 + 模板半宽高 + 单项/一键偏移 = 怪中心
        _tx, _ty = tw // 2, th // 2
        _offx, _offy = tpl["offset_x"], tpl["offset_y"]
        for i in range(ys.size):
            _cx = int(xs[i]) + _tx + _offx + ox
            _cy = int(ys[i]) + _ty + _offy + oy
            # 以中心回推一个框(供调用方按 x1y1x2y2 口径使用)
            boxes.append((float(_cx - _tx), float(_cy - _ty),
                          float(_cx - _tx + tw), float(_cy - _ty + th)))
            scores.append(float(sc[i]))

    if not boxes:
        return []
    # ★面板 01:01 定稿"不合并"；但调用方要框，同一个怪相邻像素命中会重复 → 只按框做去重。
    #   去重半径用模板一半(严格小于半宽不算重复)，不影响"每只怪都留下"。
    keep = _nms(boxes, scores, 0.55)
    return [(boxes[i][0], boxes[i][1], boxes[i][2], boxes[i][3], float(scores[i])) for i in keep]


# ──────────────────────────────────────────────────────────────
# 源二: YOLO(自己实现一份，模型路径只读面板)
# ──────────────────────────────────────────────────────────────
_SESS = {"key": None, "backend": None, "sess": None, "net": None,
         "iname": "images", "input": 640, "err": ""}


def _resolve_model(p):
    """模型路径: 只有文件名→翻 data/；有目录→存在即用；也接受相对本目录。"""
    if not p:
        return None
    p = str(p)
    if os.path.exists(p):
        return p
    if not os.path.dirname(p):
        for base in (_DATA_DIR, HERE):
            q = os.path.join(base, p)
            if os.path.exists(q):
                return q
        return None
    q = os.path.join(HERE, p)
    return q if os.path.exists(q) else None


def _read_input_size(path, dft=640):
    ort = _lazy("ort")
    if ort is None:
        return dft
    try:
        so = ort.SessionOptions()
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
        ses = ort.InferenceSession(path, sess_options=so, providers=["CPUExecutionProvider"])
        sh = ses.get_inputs()[0].shape
        if len(sh) >= 4 and isinstance(sh[2], int) and isinstance(sh[3], int) and sh[2] == sh[3]:
            return int(sh[2])
    except Exception:
        pass
    return dft


def _ensure_yolo(path):
    if _SESS["key"] == path and _SESS["backend"]:
        return True
    _SESS.update({"key": path, "backend": None, "sess": None, "net": None, "err": ""})
    ort = _lazy("ort")
    if ort is not None:
        try:
            so = ort.SessionOptions()
            so.intra_op_num_threads = max(1, min(4, os.cpu_count() or 2))
            so.inter_op_num_threads = 1
            try:
                so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            except Exception:
                pass
            ses = ort.InferenceSession(path, sess_options=so, providers=["CPUExecutionProvider"])
            _SESS["sess"] = ses
            _SESS["iname"] = ses.get_inputs()[0].name
            sh = ses.get_inputs()[0].shape
            _SESS["input"] = (int(sh[2]) if len(sh) >= 4 and isinstance(sh[2], int)
                              and isinstance(sh[3], int) and sh[2] == sh[3]
                              else _read_input_size(path, 640))
            _SESS["backend"] = "ort"
            return True
        except Exception as e:
            _SESS["err"] = "onnxruntime 建会话失败: %r" % (e,)
    cv2 = _lazy("cv2")
    if cv2 is not None:
        try:
            net = cv2.dnn.readNetFromONNX(path)
            net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            _SESS["net"] = net
            _SESS["input"] = _read_input_size(path, 640)
            _SESS["backend"] = "cv2"
            return True
        except Exception as e:
            _SESS["err"] = ((_SESS["err"] + "; ") if _SESS["err"] else "") + \
                           "cv2.dnn 载模型失败: %r" % (e,)
            return False
    if not _SESS["err"]:
        _SESS["err"] = "缺推理依赖(onnxruntime / cv2 都没有)"
    return False


def _decode(out, conf):
    """解模型输出 → (boxes_cxcywh_or_x1y1x2y2, scores)。

    end2end: (N,6)/(1,N,6) → x1,y1,x2,y2,score,cls
    v8     : (1,84,N)/(1,5,N) → cx,cy,w,h, 后接各类分数
    """
    np = _lazy("np")
    if np is None:
        return [], []
    a = np.asarray(out, dtype="float32")
    if a.ndim == 3:
        a = a[0]
    if a.ndim != 2:
        return [], []
    r, c = a.shape
    boxes, scores = [], []

    if c in (6, 7) and r >= 1:
        for i in range(r):
            x1, y1, x2, y2, sc = (float(a[i][0]), float(a[i][1]),
                                  float(a[i][2]), float(a[i][3]), float(a[i][4]))
            if sc < conf:
                continue
            if x2 <= x1 or y2 <= y1:          # 少数导出给 cx,cy,w,h
                cx, cy, w, h = x1, y1, x2, y2
                x1, y1, x2, y2 = cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0
            boxes.append((x1, y1, x2, y2))
            scores.append(sc)
        return boxes, scores

    t = a.T
    for i in range(t.shape[0]):
        row = t[i]
        sc = float(np.max(row[4:])) if row.shape[0] >= 6 else float(row[4])
        if sc < conf:
            continue
        cx, cy, w, h = float(row[0]), float(row[1]), float(row[2]), float(row[3])
        boxes.append((cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0))
        scores.append(sc)
    return boxes, scores


def _detect_yolo(frame, crop, conf):
    cv2, np = _lazy("cv2"), _lazy("np")
    if cv2 is None or np is None or frame is None or getattr(frame, "size", 0) == 0:
        return []
    path = _resolve_model(panel_yolo_model())
    if not path:
        return []
    if not _ensure_yolo(path):
        return []

    ox, oy = 0, 0
    img = frame
    if crop:
        try:
            cx, cy, cw, ch = [int(v) for v in crop]
            cx = max(0, min(cx, frame.shape[1] - 1))
            cy = max(0, min(cy, frame.shape[0] - 1))
            cw = max(1, min(cw, frame.shape[1] - cx))
            ch = max(1, min(ch, frame.shape[0] - cy))
            img = frame[cy:cy + ch, cx:cx + cw]
            ox, oy = cx, cy
        except Exception:
            ox, oy = 0, 0
            img = frame

    in_size = int(_SESS.get("input") or 640)
    h, w = img.shape[:2]
    s = min(float(in_size) / float(w), float(in_size) / float(h))
    nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
    try:
        rs = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    except Exception:
        return []
    canvas = np.full((in_size, in_size, 3), 114, dtype=np.uint8)
    canvas[:nh, :nw] = rs[:, :, :3]
    try:
        blob = cv2.dnn.blobFromImage(canvas, 1.0 / 255.0, (in_size, in_size),
                                     swapRB=True, crop=False)
        if _SESS["backend"] == "ort":
            out = _SESS["sess"].run(None, {_SESS["iname"]:
                                           np.ascontiguousarray(blob, dtype=np.float32)})[0]
        else:
            _SESS["net"].setInput(blob)
            out = _SESS["net"].forward()
    except Exception as e:
        _SESS["err"] = "推理失败: %r" % (e,)
        return []

    boxes, scores = _decode(out, conf)
    if not boxes:
        return []
    inv = 1.0 / s if s > 0 else 1.0
    out_boxes = []
    cnt_w, cnt_h = float(w), float(h)
    for (x1, y1, x2, y2) in boxes:
        out_boxes.append((max(0.0, min(cnt_w, x1 * inv)) + ox,
                          max(0.0, min(cnt_h, y1 * inv)) + oy,
                          max(0.0, min(cnt_w, x2 * inv)) + ox,
                          max(0.0, min(cnt_h, y2 * inv)) + oy))
    keep = _nms(out_boxes, scores, 0.45)
    return [(out_boxes[i][0], out_boxes[i][1], out_boxes[i][2], out_boxes[i][3],
             float(scores[i])) for i in keep]


# ──────────────────────────────────────────────────────────────
# 对外
# ──────────────────────────────────────────────────────────────
def detect(frame, crop=None):
    """对一帧跑当前源 → [(x1,y1,x2,y2,score)]，整帧坐标。

    ★不抓屏、不起线程、不发键 —— 帧由调用方给(绝不碰 sct)。
    """
    src = get_source()
    conf = panel_conf()
    if src == "opencv":
        return _detect_opencv(frame, crop, conf)
    return _detect_yolo(frame, crop, conf)


def info():
    src = get_source()
    d = {"source": src, "source_cn": _CN[src],
         "conf": panel_conf(),
         "deps": {"cv2": _lazy("cv2") is not None,
                  "numpy": _lazy("np") is not None,
                  "onnxruntime": _lazy("ort") is not None},
         "deps_err": dict(_DEP_ERR),
         "files": {"self": SELF_FILE, "tpl_dir": TPL_DIR, "tpl_meta": TPL_META,
                   "fight_cfg": FIGHT_CFG, "yolo_cfg": YOLO_CFG, "offset": OFFSET_FILE}}
    if src == "yolo":
        p = panel_yolo_model()
        rp = _resolve_model(p)
        d["model_path"] = p
        d["model_ok"] = bool(rp)
        try:
            d["model_mb"] = round(os.path.getsize(rp) / 1048576.0, 1) if rp else 0
        except Exception:
            d["model_mb"] = 0
        d["loaded"] = _SESS.get("backend")
        d["load_err"] = _SESS.get("err", "")
        d["input"] = _SESS.get("input")
    else:
        t = panel_templates()
        d["tpl_count"] = len(t)
        d["tpl_ids"] = [x["id"] for x in t]
        d["tpl_files"] = sorted([f for f in (os.listdir(TPL_DIR) if os.path.isdir(TPL_DIR) else [])
                                 if f.startswith("monster_")])[:20]
        d["offset"] = panel_offset()
    return d


def show():
    d = info()
    print("=" * 70)
    print("独立怪物源: OpenCV 以图识别 / YOLO  二选一")
    print("  ★只读对接面板数据，面板文件一个字节都不写")
    print("  自己的盘: %s" % d["files"]["self"])
    print("  当前源  : %s (%s)" % (d["source_cn"], d["source"]))
    print("  相似度  : %.2f   (来自面板 match_sim.monster)" % d["conf"])
    print("  依赖    : cv2=%s numpy=%s onnxruntime=%s"
          % ("有" if d["deps"]["cv2"] else "无",
             "有" if d["deps"]["numpy"] else "无",
             "有" if d["deps"]["onnxruntime"] else "无"))
    for k, v in (d.get("deps_err") or {}).items():
        print("    ! %s: %s" % (k, v))
    print("-" * 70)
    if d["source"] == "yolo":
        print("  模型(面板选): %s" % (d.get("model_path") or "(未配)"))
        print("  文件存在    : %s%s" % ("是" if d.get("model_ok") else "否",
                                       ("  %.1f MB" % d["model_mb"]) if d.get("model_mb") else ""))
        print("  已载入      : %s   输入 %spx" % (d.get("loaded") or "否", d.get("input") or "?"))
        if d.get("load_err"):
            print("  ! %s" % d["load_err"])
    else:
        print("  模板目录(面板录): %s" % d["files"]["tpl_dir"])
        print("  可用模板数      : %d" % d.get("tpl_count", 0))
        print("  模板编号        : %s" % (d.get("tpl_ids") or "-"))
        print("  一键偏移        : %r" % (d.get("offset"),))
        if d.get("tpl_count", 0) == 0:
            print("  ! 面板还没有录怪物特征(monster_*.png)，OpenCV 源暂时找不到怪")
    print("=" * 70)


def _main(argv):
    if not argv:
        show()
        return 0
    a = argv[0].strip().lower()
    if a == "source":
        if len(argv) < 2:
            print("用法: python dt_indep_monster.py source [yolo|opencv]")
            return 2
        got = set_source(argv[1])
        print("怪物源 → %s (%s)" % (_CN[got], got))
        show()
        return 0
    if a == "conf":
        if len(argv) < 2:
            print("用法: python dt_indep_monster.py conf <0~1>   (只在本模块内覆盖,不写面板)")
            return 2
        set_override(conf=argv[1])
        print("覆盖相似度 → %.2f（只在本模块内）" % panel_conf())
        return 0
    if a == "model":
        if len(argv) < 2:
            print("用法: python dt_indep_monster.py model <路径|空>   (空=跟面板走)")
            return 2
        set_override(model_path="" if argv[1] in ("-", "auto") else argv[1])
        show()
        return 0
    if a == "test":
        if len(argv) < 2:
            print("用法: python dt_indep_monster.py test <图片路径>")
            return 2
        cv2 = _lazy("cv2")
        if cv2 is None:
            print("缺 cv2: %s" % _DEP_ERR.get("cv2"))
            return 1
        img = cv2.imread(argv[1], cv2.IMREAD_COLOR)
        if img is None:
            print("读图失败: %s" % argv[1])
            return 1
        dets = detect(img)
        print("源=%s 相似度=%.2f 检出 %d 个" % (get_source(), panel_conf(), len(dets)))
        for b in dets[:40]:
            print("   (%.1f,%.1f)-(%.1f,%.1f) 分%.3f" % b)
        return 0
    if a == "status":
        show()
        return 0
    print("用法: python dt_indep_monster.py [source|conf|model|test|status] ...")
    return 2


if __name__ == "__main__":
    import sys
    raise SystemExit(_main(sys.argv[1:]))
