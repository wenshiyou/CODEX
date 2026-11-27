# -*- coding: utf-8 -*-
"""dt_inplace_check.py —— 原地打怪·怪物识别源 独立自检工具（完全独立，不改 dt_main 一行）

★设计纪律（2026-11-11 用户定稿）:
  1) 完全独立一个文件: 不 import dt_main / core / inplace_mode, 不碰任何现有模块。
  2) 不往程序里加任何功能: 本文件只是"读 + 算 + 打印", 不装钩子、不起线程、不写盘、不发键。
  3) 需要用到别人的逻辑就【复制一份】进来(下面 _onnx_shape 就是复制版, 不是 import)。
  4) 只做只读诊断: 全部输入是磁盘上的配置 json + 模型文件, 全部输出是 stdout。

跑法(在装有 onnxruntime/cv2 的环境里更好):
    python dt_inplace_check.py                # 只读静态自检, 零依赖
    python dt_inplace_check.py --infer 图.png  # 追加一次真推理(需 onnxruntime 或 cv2)

检查项(对应"原地打怪打不到怪"的每一环):
    [1] 原地打怪开关        data/inplace_settings.json  (enabled 不继承磁盘 = 用户定稿, 只报告不改)
    [2] 分组               groups: char_pf / left_pf / right_pf 是否齐全
    [3] YOLO 模型文件        data/yolo_config.json → model_path 是否真实存在、多大
    [4] 模型结构            输入/输出形状(纯 protobuf 解析, 不需要 onnx 包)
    [5] 面板参数             input_config.json 的 atk1_distance / attack_y_up / attack_y_down
    [6] 口径自检             用面板参数模拟 _inplace_cands 的筛选, 看一个典型怪框能不能过
"""
import os
import sys
import json
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")


# ──────────────────────────────────────────────────────────────
# 纯 Python protobuf 读取（复制版，不依赖 onnx 包）
# ──────────────────────────────────────────────────────────────
def _varint(b, i):
    """读一个 varint，返回 (值, 新下标)。"""
    r = 0
    s = 0
    while i < len(b):
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        if not (c & 0x80):
            return r, i
        s += 7
    return r, i


def _fields(b):
    """遍历 message 顶层字段，产出 (字段号, wire类型, payload)。"""
    i = 0
    n = len(b)
    while i < n:
        key, i = _varint(b, i)
        num = key >> 3
        wire = key & 7
        if wire == 0:
            val, i = _varint(b, i)
            yield num, wire, val
        elif wire == 1:
            yield num, wire, b[i:i + 8]
            i += 8
        elif wire == 2:
            ln, i = _varint(b, i)
            yield num, wire, b[i:i + ln]
            i += ln
        elif wire == 5:
            yield num, wire, b[i:i + 4]
            i += 4
        else:
            return


def _tensor_shape(payload):
    """TensorShapeProto → [dim...]"""
    dims = []
    for num, wire, pl in _fields(payload):
        if num == 1 and wire == 2:          # GraphProto: dim
            for n2, w2, p2 in _fields(pl):
                if n2 == 1 and w2 == 0:     # dim_value
                    dims.append(p2)
                elif n2 == 2 and w2 == 2:   # dim_param
                    dims.append(str(p2, "utf-8", "replace"))
    return dims


def _value_info(payload):
    """ValueInfoProto → {'name':..., 'shape':[...]}"""
    name = "?"
    shape = []
    for num, wire, pl in _fields(payload):
        if num == 1 and wire == 2:          # name
            name = str(pl, "utf-8", "replace")
        elif num == 2 and wire == 2:        # type
            for n2, w2, p2 in _fields(pl):
                if n2 == 1 and w2 == 2:     # tensor_type
                    for n3, w3, p3 in _fields(p2):
                        if n3 == 2 and w3 == 2:   # shape
                            shape = _tensor_shape(p3)
    return {"name": name, "shape": shape}


def _onnx_shape(path):
    """复制版 ONNX 形状读取（对应原 _read_onnx_input_size 的意图，但不 import）。

    只读 GraphProto 的 input(11) / output(12)，外加 metadata 里的关键字符串。
    """
    with open(path, "rb") as f:
        data = f.read()
    graph = None
    meta = {}
    for num, wire, pl in _fields(data):
        if num == 7 and wire == 2:          # ModelProto.graph
            graph = pl
        elif num == 8 and wire == 2:        # ModelProto.metadata_props
            k = v = ""
            for n2, w2, p2 in _fields(pl):
                if n2 == 1 and w2 == 2:
                    k = str(p2, "utf-8", "replace")
                elif n2 == 2 and w2 == 2:
                    v = str(p2, "utf-8", "replace")
            if k:
                meta[k] = v
    ins, outs, nodes, inits = [], [], 0, 0
    if graph is not None:
        for num, wire, pl in _fields(graph):
            if num == 1 and wire == 2:
                nodes += 1
            elif num == 5 and wire == 2:
                inits += 1
            elif num == 11 and wire == 2:
                ins.append(_value_info(pl))
            elif num == 12 and wire == 2:
                outs.append(_value_info(pl))
    return {"inputs": ins, "outputs": outs, "nodes": nodes,
            "initializers": inits, "meta": meta}


# ──────────────────────────────────────────────────────────────
# 只读配置读取
# ──────────────────────────────────────────────────────────────
def _load_json(name):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return None, p
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f), p
    except Exception as e:
        print("  !! %s 读取失败: %r" % (name, e))
        return None, p


def _resolve_model_path(p):
    """复制版 _resolve_yolo_path（只含文件名→按 data/ 解析；绝对路径→存在即用）。"""
    if not p:
        return None
    if not os.path.dirname(p):
        q = os.path.join(DATA, p)
        return q if os.path.exists(q) else None
    return p if os.path.exists(p) else None


def _to_int(v, dft=0):
    try:
        return int(float(str(v).strip() or dft))
    except Exception:
        return dft


# ──────────────────────────────────────────────────────────────
# 检查项
# ──────────────────────────────────────────────────────────────
def check_switch():
    print("\n[1] 原地打怪开关 (data/inplace_settings.json)")
    doc, p = _load_json("inplace_settings.json")
    if doc is None:
        print("  未找到: %s" % p)
        return None
    en = doc.get("enabled")
    print("  磁盘 enabled = %r" % (en,))
    print("  ★注意: 后端 _load_inplace_settings 启动时【一律置 False】, 不继承这个值")
    print("         (2026-11-05 用户定稿: 防盘里 True 永久劫持「运行」按钮)")
    print("    ⇒ 每次都要在设置窗重新勾选, 点「运行」才会走原地打怪分支")
    print("    判断口径: debug.log 里若有「[原地打怪] 启动 组=...」= 真启动了;")
    print("              只有「[原地打怪] 设置已加载 ... 独占开关=False」= 从未启动过")
    return doc


def check_groups(doc):
    print("\n[2] 分组 (groups)")
    if not doc:
        print("  跳过(没有设置文件)")
        return
    gs = doc.get("groups") or []
    print("  组数 = %d" % len(gs))
    bad = 0
    for i, g in enumerate(gs):
        cp = g.get("char_pf")
        lp = g.get("left_pf")
        rp = g.get("right_pf")
        ok = cp is not None and (lp is not None or rp is not None)
        print("    组%d: char_pf=%r left_pf=%r right_pf=%r  %s"
              % (i + 1, cp, lp, rp, "OK" if ok else "!! 缺人物台或左右都没配"))
        if not ok:
            bad += 1
    if not gs:
        print("  !! 没有分组 → _start_inplace 会直接 return, 弹「请先配置分组」")
    elif bad:
        print("  !! 有 %d 组不完整" % bad)
    print("  fall_return=%r pickup=%s~%ss move=%s~%ss"
          % (doc.get("fall_return"), doc.get("pickup_min_s"), doc.get("pickup_max_s"),
             doc.get("move_min_s"), doc.get("move_max_s")))


def check_model():
    print("\n[3] YOLO 模型文件 (data/yolo_config.json)")
    doc, p = _load_json("yolo_config.json")
    if doc is None:
        print("  未找到: %s" % p)
        return None
    raw = doc.get("model_path")
    print("  配置 model_path = %r" % (raw,))
    real = _resolve_model_path(raw)
    if real and os.path.exists(real):
        sz = os.path.getsize(real)
        print("  → 解析结果 = %s" % real)
        print("  → 文件存在, 大小 = %d 字节 (%.1f MB)" % (sz, sz / 1048576.0))
    else:
        print("  !! 解析不到真实文件 → _init_yolo 会回退找 best.onnx → 找不到就返回 False")
        print("     回退候选: %s" % os.path.join(HERE, "best.onnx"))
        alt = os.path.join(DATA, "best.onnx")
        print("     另: %s %s" % (alt, "存在" if os.path.exists(alt) else "不存在"))
        return None
    d = doc.get("model_dir")
    if d:
        print("  model_dir = %s  %s" % (d, "(存在)" if os.path.isdir(d) else "(!! 不存在)"))
    return real


def check_onnx(path):
    print("\n[4] 模型结构 (纯 protobuf 解析, 不需要 onnx 包)")
    if not path:
        print("  跳过(没有可用模型)")
        return None
    try:
        info = _onnx_shape(path)
    except Exception as e:
        print("  !! 解析失败: %r" % (e,))
        return None
    for i in info["inputs"]:
        print("  输入: %-12s shape=%s" % (i["name"], i["shape"]))
    for o in info["outputs"]:
        print("  输出: %-12s shape=%s" % (o["name"], o["shape"]))
    print("  节点数=%d 初始化张量=%d" % (info["nodes"], info["initializers"]))
    m = info["meta"]
    for k in ("version", "task", "imgsz", "stride", "end2end", "names", "description"):
        if k in m:
            v = m[k]
            if len(v) > 90:
                v = v[:90] + "..."
            print("  meta %-12s = %s" % (k, v))
    for a in ("args",):
        if a in m and "nms" in m[a]:
            print("  meta args 含 nms=False → 端到端模型, 输出即最终框(无需内置 NMS)")

    # 形状 → 代码解码口径对不对
    print("  ── 解码口径核对 ──")
    outs = info["outputs"]
    if outs and len(outs[0]["shape"]) == 3:
        sh = outs[0]["shape"]
        print("    _detect_monsters 里 out = sess.run(...)[0][0]")
        print("    → %s[0][0] 得到 shape %s" % (outs[0]["name"], sh[1:]))
        if sh[2] == 6:
            print("    → 6 列 = [x1,y1,x2,y2,score,cls]  ★与代码 `x1,y1,x2,y2,score,cls = row` 完全一致")
        else:
            print("    !! 末维=%d 不是 6 → 代码六列解包会 ValueError" % sh[2])
    else:
        print("    !! 输出形状不是 3 维, 需人工核对解码")
    ins = info["inputs"]
    if ins and len(ins[0]["shape"]) == 4 and ins[0]["shape"][2] == ins[0]["shape"][3]:
        print("    输入正方形 %dx%d → _yolo_input 取 %d 正确"
              % (ins[0]["shape"][2], ins[0]["shape"][3], ins[0]["shape"][2]))
    return info


def check_panel(rng_doc=None):
    print("\n[5] 面板参数 (input_config.json) — 原地打怪射程就套这几个")
    doc, p = _load_json("input_config.json")
    if doc is None:
        doc, p = _load_json("fight_potion_config.json")
    if doc is None:
        print("  未找到 input_config.json / fight_potion_config.json")
        return None
    x = _to_int(doc.get("atk1_distance"))
    if x <= 0:
        x = _to_int(doc.get("aoe_distance"))
    yu = abs(_to_int(doc.get("attack_y_up")))
    yd = abs(_to_int(doc.get("attack_y_down")))
    print("  atk1_distance = %r → 生效 X 射程 = %d" % (doc.get("atk1_distance"), x))
    print("  attack_y_up   = %r → 上行带 = %d" % (doc.get("attack_y_up"), yu))
    print("  attack_y_down = %r → 下行带 = %d" % (doc.get("attack_y_down"), yd))
    print("  aoe_distance=%r  至少两只才群体? (看 combat 侧)"
          % (doc.get("aoe_distance"),))
    print("  atk1_key=%r jump_key=%r" % (doc.get("atk1_key"), doc.get("jump_key")))
    ms = doc.get("match_sim")
    if isinstance(ms, dict):
        print("  match_sim = %r  (monster 这一项是全项目怪物阈值的唯一口径)" % (ms,))
    return {"x": x or 150, "yu": yu or 60, "yd": yd or 60}


def check_cand_math(rng):
    print("\n[6] 口径自检 — 模拟 _inplace_cands 的筛选(用假想怪框验算)")
    if not rng:
        print("  跳过(没有面板参数)")
        return
    xr, yu, yd = rng["x"], rng["yu"], rng["yd"]
    px, py = 0.0, 0.0     # 人物基点
    print("  假设人物基点 (0,0), 下列怪框能否进候选:")
    cases = [
        ("正右 60px 同高", 30, -30, 90, 0),
        ("正右 200px 同高", 170, -30, 230, 0),
        ("右上 40px/上 40px", 10, -70, 70, -40),
        ("正左 80px 同高", -110, -30, -50, 0),
        ("脚下 20px(怪脚底 -20)", -10, -50, 50, -20),
    ]
    for title, x1, y1, x2, y2 in cases:
        cx = (x1 + x2) / 2.0
        dx = cx - px
        dy = y2 - py          # 脚底Y - 人物基点Y
        if abs(dx) < 10:
            why = "贴合(<10px死区)"
            ok = False
        elif abs(dx) > xr:
            why = "超出X射程(%d>%d)" % (abs(dx), xr)
            ok = False
        elif not (-yu <= dy <= yd):
            why = "超出Y带(%d 不在 -%d~%d)" % (dy, yu, yd)
            ok = False
        else:
            why = "✔ 通过"
            ok = True
        print("    %-22s dx=%+7.1f dy=%+7.1f  %s" % (title, dx, dy, why))
    print("  ★这一项若全是✘, 说明面板射程/X死区/Y带把怪全筛掉了 = 看着有怪但一个候选都没有")


def try_infer(model_path, img_path):
    print("\n[7] 真推理(可选)")
    if not model_path or not img_path:
        print("  跳过(需 --infer <图片>)")
        return
    if not os.path.exists(img_path):
        print("  !! 图片不存在: %s" % img_path)
        return
    try:
        import cv2
    except Exception as e:
        print("  !! 没有 cv2(%r), 无法读图" % (e,))
        return
    frame = cv2.imread(img_path)
    if frame is None:
        print("  !! 图片读不出来")
        return
    h, w = frame.shape[:2]
    print("  图片 %dx%d" % (w, h))
    conf = 0.25
    try:
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = 4
        so.inter_op_num_threads = 1
        sess = ort.InferenceSession(model_path, sess_options=so,
                                    providers=["CPUExecutionProvider"])
        iname = sess.get_inputs()[0].name
        sz = 640
        sh = sess.get_inputs()[0].shape
        if len(sh) >= 4 and isinstance(sh[2], int):
            sz = int(sh[2])
        import numpy as np
        scale = min(sz / w, sz / h)
        nw, nh = int(w * scale), int(h * scale)
        canvas = np.full((sz, sz, 3), 114, np.uint8)
        canvas[:nh, :nw] = cv2.resize(frame, (nw, nh))
        blob = cv2.dnn.blobFromImage(canvas, 1 / 255.0, (sz, sz),
                                     swapRB=True, crop=False)
        out = sess.run(None, {iname: np.ascontiguousarray(blob, np.float32)})[0][0]
        backend = "onnxruntime"
    except Exception as e:
        print("  onnxruntime 不可用(%r), 回退 cv2.dnn" % (e,))
        try:
            net = cv2.dnn.readNetFromONNX(model_path)
            net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            sz = 640
            scale = min(sz / w, sz / h)
            nw, nh = int(w * scale), int(h * scale)
            import numpy as np
            canvas = np.full((sz, sz, 3), 114, np.uint8)
            canvas[:nh, :nw] = cv2.resize(frame, (nw, nh))
            blob = cv2.dnn.blobFromImage(canvas, 1 / 255.0, (sz, sz),
                                         swapRB=True, crop=False)
            net.setInput(blob)
            out = net.forward()[0]
            backend = "cv2.dnn"
        except Exception as e2:
            print("  !! 两个后端都失败: %r" % (e2,))
            return
    print("  后端=%s  输出 shape=%r" % (backend, getattr(out, "shape", None)))
    hits = []
    for row in out:
        if len(row) < 6:
            continue
        x1, y1, x2, y2, score, cls = row[:6]
        if float(score) < conf:
            continue
        hits.append((x1, y1, x2, y2, float(score), float(cls)))
    print("  score>=%.2f 的框 = %d 个" % (conf, len(hits)))
    for i, (x1, y1, x2, y2, s, c) in enumerate(hits[:12]):
        print("    #%d cls=%.0f score=%.3f 框=(%.0f,%.0f,%.0f,%.0f) 宽高=%.0f x %.0f"
              % (i + 1, c, s, x1, y1, x2, y2, x2 - x1, y2 - y1))
    if not hits:
        print("  !! 一个框都没有 → 模型/阈值/图像三者之一不对")
    else:
        print("  ★能出框, 说明推理链是通的; 若程序里打不到怪, 问题在筛选/朝向/按键, 不在识别")


def main():
    argv = sys.argv[1:]
    img = None
    if "--infer" in argv:
        i = argv.index("--infer")
        if i + 1 < len(argv):
            img = argv[i + 1]

    print("=" * 72)
    print("原地打怪 · 怪物识别源 独立自检")
    print("   工程目录: %s" % HERE)
    print("   数据目录: %s" % DATA)
    print("   本工具只读: 不装钩子/不起线程/不写盘/不发键/不改任何现有模块")
    print("=" * 72)

    doc = check_switch()
    check_groups(doc)
    mp = check_model()
    check_onnx(mp)
    rng = check_panel()
    check_cand_math(rng)
    try_infer(mp, img)

    print("\n" + "=" * 72)
    print("结论口径:")
    print("  [3][4] 通过 = YOLO 模型这一端没断(文件在、形状对、6列解码对得上)")
    print("  [1]    enabled 恒 False = 必须当场勾选, 否则「运行」永远走普通打怪")
    print("  [6]    全✘ = 筛掉了, 有怪也打不到(射程/死区/Y带)")
    print("  真机上还要配合 debug.log 看: [寻怪范围] 怪数=?  ← 这是 YOLO 出怪的最终铁证")
    print("=" * 72)


if __name__ == "__main__":
    main()
