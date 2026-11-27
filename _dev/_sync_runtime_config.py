# -*- coding: utf-8 -*-
"""打包前【运行时配置回灌】(2026-10-26)

问题(用户实锤):"小地图没有永久保存,昨天设完,今天就恢复到原样了"
根因:
  程序运行在【交付包】里,配置写在 C:\\DeskTools\\DeskTools\\_internal\\data\\*.json
  (app_dir() 在 PyInstaller onedir 下指向 _internal/)。
  而【打包】时 PyInstaller COLLECT 会用【源码】C:\\DeskTools_src\\data\\ 整份覆盖
  交付包的 _internal\\data\\ → 你在运行包里设的值(小地图/校准/血条几何...)被旧值冲掉。

修法(本脚本):
  打包前把【交付包 _internal\\data\\】里"用户会改的配置类文件"回灌到【源码 data\\】,
  源码变成"最新真相",再打包就不会冲掉设置。
  只回灌配置类(小 json/txt/csv/yml/ini),不碰大资源(模型/图片/onnx)——
  那些是程序自带的,永远以源码为准。

用法(build.bat 在 [3/5] 打包之前调用):
  python _dev/_sync_runtime_config.py
  可选: 第一个参数=源码 data 目录, 第二个=交付包 _internal/data 目录
"""
import os
import sys
import shutil
import json

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_ROOT = os.path.dirname(HERE)                      # C:\DeskTools_src
DEFAULT_SRC = os.path.join(SRC_ROOT, "data")
DEFAULT_DST = r"C:\DeskTools\DeskTools\_internal\data"

# 只有这些后缀算"运行时配置"——用户在程序里改过、必须保住的
CFG_EXT = (".json", ".txt", ".csv", ".yml", ".yaml", ".ini")

# 这些是程序自带的/构建标记,永远以源码为准,回灌会覆盖错
SKIP_NAMES = {"_which_build.txt"}


def is_cfg(path):
    low = os.path.basename(path).lower()
    if low in SKIP_NAMES:
        return False
    return low.endswith(CFG_EXT)


def _pick_delivery_data():
    """挑一个"用户实际在用"的交付包 data 目录:
    优先当前交付包 C:\DeskTools\DeskTools//_internal//data;
    没有就找同盘最新的 DeskTools_prev_*\_internal\data(打包时旧目录常被挪走存档)。
    ★[2026-10-26 修] 之前只认固定路径,打包时旧目录已被挪走 → 永远"跳过",
    等于这个回灌机制一直没生效(用户设置照样被覆盖)。"""
    cands = []
    if os.path.isdir(DEFAULT_DST):
        cands.append(DEFAULT_DST)
    try:
        base = os.path.dirname(os.path.abspath(DEFAULT_DST.rstrip("\\").rstrip("/")))
        for name in os.listdir(base):
            if name.startswith("DeskTools_prev") or name.startswith("DeskTools_bak"):
                d = os.path.join(base, name, "_internal", "data")
                if os.path.isdir(d):
                    cands.append(d)
    except Exception:
        pass
    if not cands:
        return None
    # 按"目录里配置文件的最新修改时间"挑最新的那份
    best = None
    best_t = 0
    for d in cands:
        t = 0
        try:
            for f in os.listdir(d):
                if f.lower().endswith(CFG_EXT):
                    t = max(t, os.path.getmtime(os.path.join(d, f)))
        except Exception:
            pass
        if t > best_t:
            best_t = t
            best = d
    return best


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SRC
    dst = sys.argv[2] if len(sys.argv) > 2 else _pick_delivery_data()
    if not os.path.isdir(src):
        print("[回灌] 跳过: 源码 data 不存在 %s" % src)
        return 0
    if not dst or not os.path.isdir(dst):
        print("[回灌] 跳过: 找不到任何交付包 data 目录 (首次打包正常)")
        return 0
    print("[回灌] 来源 = %s" % dst)
    n = 0
    changed = []

    def _skip_by_lock(rel, sp, tp):
        """[2026-10-26] 精准规则:源码那份是【用户手动定死】(manual_locked=true)、
        而交付包那份不是(manual_locked=false) → 交付包那份是【自动识别跑偏】写的,
        绝不能回灌(否则把用户定死的值又覆盖回去,形成死循环)。"""
        if os.path.basename(rel) != "minimap_region.json":
            return False
        try:
            with open(tp, "r", encoding="utf-8") as f:
                _sd = json.load(f)
            with open(sp, "r", encoding="utf-8") as f:
                _dd = json.load(f)
        except Exception:
            return False
        if _sd.get("manual_locked") and not _dd.get("manual_locked"):
            print("        ! %s 源码已手动定死,交付包那份是自动识别跑偏的 → 跳过回灌" % rel)
            return True
        return False
    for root, dirs, files in os.walk(dst):
        rel_dir = os.path.relpath(root, dst)
        for f in files:
            if not is_cfg(f):
                continue
            sp = os.path.join(root, f)
            rel = f if rel_dir == "." else os.path.join(rel_dir, f)
            tp = os.path.join(src, rel)
            # 内容相同就不动(免得无意义地改 mtime,触发"源码比交付新"的误判)
            try:
                with open(sp, "rb") as fh:
                    a = fh.read()
                if os.path.exists(tp):
                    with open(tp, "rb") as fh:
                        b = fh.read()
                    if a == b:
                        continue
                if _skip_by_lock(rel, sp, tp):
                    continue
                os.makedirs(os.path.dirname(tp), exist_ok=True)
                shutil.copy2(sp, tp)
                n += 1
                changed.append(rel)
            except Exception as e:
                print("[回灌] 失败 %s: %r" % (rel, e))
    print("[回灌] 从交付包回灌 %d 个运行时配置到源码 data/" % n)
    for c in changed[:30]:
        print("        *", c)
    if len(changed) > 30:
        print("        ... 共 %d 个" % len(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
