# -*- coding: utf-8 -*-
"""交付包红线核对（B12 反向）：敏感文件必须在【包外】，关键资源必须在【包里】。

配合 build.bat 第[4/5]新鲜度复核使用：
  · check_package_fresh.py  → 包里的代码 == 此刻磁盘源码（验"货"是不是新的）
  · 本脚本                 → 包里没有不该有的东西（验"货"干不干净）

为什么单独写：spec 的排除清单原本是"文件名精确匹配"，
任何后缀变体（chat_color_config.json.bak / .old / .tmp）都会漏网进包。
本脚本按【主干名】判定，一个都不放过。

用法：
    python -X utf8 check_package_redline.py
退出码 0 = 全部通过；非 0 = 有红线被破，必须重打包。
"""
import os
import sys

PKG_ROOT = r"E:\DeskTools\DeskTools"
DATA = os.path.join(PKG_ROOT, "_internal", "data")

# 必须在包里（缺了程序跑不起来）
REQUIRED = [
    "screen_region.json",
    "minimap_region.json",
    "best.onnx",
]

# ★绝不能进包（B12 红线）：按【主干名】判定，连后缀变体一起排
FORBIDDEN_STEMS = [
    "chat_color_config.json",   # DeepSeek API key 明文
    "accounts.json",            # 游戏账号 + base64 密码
    "C服.json",                  # 自动登录录制方案（账号/密码/坐标/点击序列）
]
# 整目录不得进包
FORBIDDEN_DIRS = ["auto_login"]

# ★明文品牌词：交付产物里不该出现游戏品牌（exe 内部结构体名不算，查文件名+文本文件）
BRAND_WORDS = ["MapleBot", "MapleStory", "冒险岛", "QQdesktool", "maple_bot_v2"]

fail = []
warn = []
ok = []


def _all_files():
    for dp, dn, fns in os.walk(PKG_ROOT):
        for fn in fns:
            yield os.path.join(dp, fn)


def _stem(fn):
    return fn.rsplit(".", 1)[0] if "." in fn else fn


def main():
    if not os.path.isdir(PKG_ROOT):
        print("[红线] 交付目录不存在: %s" % PKG_ROOT)
        return 2

    files = list(_all_files())
    print("[红线] 交付目录: %s   文件总数 %d" % (PKG_ROOT, len(files)))

    # ── 1) 必须存在的关键资源 ──
    for f in REQUIRED:
        hit = [p for p in files if os.path.basename(p) == f]
        if hit:
            ok.append("关键资源在包里: %s" % f)
        else:
            fail.append("★关键资源缺失: %s" % f)

    # ── 2) 敏感文件不得进包（主干名判定，含所有后缀变体）──
    for p in files:
        bn = os.path.basename(p)
        st = _stem(bn)
        rel = os.path.relpath(p, PKG_ROOT)
        if st in FORBIDDEN_STEMS:
            fail.append("★★敏感文件进了包: %s" % rel)
        # 目录级：auto_login/ 下只允许空目录（运行时建的），有任何文件即红线
        for d in FORBIDDEN_DIRS:
            if ("%s%s" % (d, os.sep)) in (rel + os.sep) or rel.endswith(os.sep + d):
                if os.path.getsize(p) > 0:
                    fail.append("★★敏感目录里有文件进了包: %s" % rel)

    for st in FORBIDDEN_STEMS:
        hits = [os.path.relpath(p, PKG_ROOT) for p in files if _stem(os.path.basename(p)) == st]
        if not hits:
            ok.append("敏感文件确认不在包内(含一切后缀变体): %s" % st)

    # ── 3) 明文品牌词（文件名 + 文本文件内容）──
    for p in files:
        bn = os.path.basename(p)
        for w in BRAND_WORDS:
            if w.lower() in bn.lower():
                fail.append("★★文件名带品牌明文: %s" % os.path.relpath(p, PKG_ROOT))
                break
        if bn.lower().endswith((".bat", ".json", ".txt", ".md", ".log", ".ini", ".cfg")):
            try:
                with open(p, "rb") as f:
                    blob = f.read()
                txt = blob.decode("utf-8", "replace")
                for w in BRAND_WORDS:
                    if w.lower() in txt.lower():
                        warn.append("文本文件含品牌明文: %s (%s)" % (
                            os.path.relpath(p, PKG_ROOT), w))
                        break
            except Exception:
                pass

    # ── 报告 ──
    print()
    for o in ok:
        print("  OK   %s" % o)
    for w in warn:
        print("  WARN %s" % w)
    for f in fail:
        print("  FAIL %s" % f)
    print()
    print("[红线] 通过 %d 项 / 警告 %d 项 / 失败 %d 项" % (len(ok), len(warn), len(fail)))
    if fail:
        print("[红线] ★红线被破 → 必须重打包后再交付")
        return 1
    if warn:
        print("[红线] 有警告项(不阻断,但请确认是否有意为之)")
        return 0
    print("[红线] 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
