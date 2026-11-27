# -*- coding: utf-8 -*-
"""build.bat 第0步：把"这份唯一代码"的身份钉死成 build_info.py，供打包时烘进 exe。

为什么要它（用户 2026-10-25 原话：这什么要人记，只要代码改了就生效了）：
  BUILD_TAG 以前是手写的，两条线轮流改代码、轮流打包，谁忘改 TAG 就会出现
  "包是 18:10 的、横幅却写 18:55"这种误判，白烧时间还冤枉人。
  本脚本把身份改成【自动从代码本身算出来】：git 提交号 + 工作区是否脏 + dt_main.py 内容哈希 + 生成时刻。
  代码一改，哈希就变，包身份跟着变，不需要任何人记得改版本号。
"""
import datetime
import hashlib
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "dt_main.py")
OUT = os.path.join(HERE, "build_info.py")


def _git(*args):
    """取 git 信息；任何失败都返回空串（不打断打包），由调用方降级显示。"""
    try:
        r = subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=15)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception as e:
        print("[build_info] git %s 取不到: %r" % (" ".join(args), e))
        return ""


def main():
    with open(SRC, "rb") as f:
        src_sha = hashlib.sha256(f.read()).hexdigest()[:12]
    head = _git("rev-parse", "--short", "HEAD") or "无git"
    subject = _git("log", "-1", "--format=%s")[:40]
    # porcelain 非空 = 工作区有未提交改动（两条线共用一个文件时，这一项最关键）
    dirty = bool(_git("status", "--porcelain", "--", "dt_main.py"))
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    bid = "%s%s · dt_main=%s · %s · 生成%s" % (
        head, "+dirty(含未提交改动)" if dirty else "", src_sha, subject, stamp)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("# 由 make_build_info.py 自动生成，别手改、别提交进仓库(在 .gitignore 里)。\n"
                "BUILD_ID = %r\n" % bid)
    print("[build_info] BUILD_ID = %s" % bid)
    if dirty:
        print("[build_info] 注意: dt_main.py 有未提交改动 → 这个包含未进版本库的代码")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
