# -*- coding: utf-8 -*-
"""[2026-10-30] 部署校验：C 盘运行 exe 是否 == E 盘打包产物 exe。

为什么必须有（用户 10:31 原话："要注意一下同步的问题，不要改了后，打开不是最新的，很麻烦"）：
    打包输出在 E 盘、运行盘在 C 盘，两份 exe 是【拷贝】关系。
    拷贝可能因权限/占用/静默失败而不一致 → 用户双击 C 盘那份却是旧版，排查极痛苦。
    本脚本逐字节比 SHA256，不一致直接非零退出（build.bat 会报错停下）。

用法：
    python _dev/_verify_deploy.py <packed_exe> <deployed_exe>
    python _dev/_verify_deploy.py          # 默认用 build.bat 的那对路径
"""
import hashlib
import os
import sys

DEFAULT_PACKED = r"E:/DeskTools/DeskTools/DeskTools.exe"
DEFAULT_DEPLOYED = r"C:/DeskTools/DeskTools/DeskTools.exe"


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    packed = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PACKED
    deployed = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_DEPLOYED
    for p in (packed, deployed):
        if not os.path.exists(p):
            print("[部署校验] FAIL 找不到文件: %s" % p)
            return 2
    hp, hd = _sha256(packed), _sha256(deployed)
    if hp == hd:
        print("[部署校验] OK  C盘运行exe == E盘打包exe  sha256=%s" % hp)
        return 0
    print("[部署校验] *** MISMATCH *** C盘运行exe != E盘打包exe")
    print("   E(打包) %s  %s" % (packed, hp))
    print("   C(运行) %s  %s" % (deployed, hd))
    print("   请重跑 build.bat；在修好之前不要用 C 盘那份。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
