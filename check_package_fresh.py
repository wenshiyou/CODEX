# -*- coding: utf-8 -*-
"""build.bat 最后一步：从【交付 exe 内嵌归档】里把 dt_main 抠出来，与当前源码逐代码对象比对。

为什么必须做这一步（2026-10-25 实锤两次）：
  两条线共用同一个 dt_main.py、同一个 build\\ 缓存、同一个 D:\\DeskTools 出口——
  "我核验过源码是最新的"和"交付包里是那份源码"是两件事。18:15 那次我比的是
  "包 vs 当时那份被整体回退过的源码"，得出"0 差异 ✓ 最新"，形式对、结论误导人。
  本脚本只看两件事：① 交付 exe 里那份字节码 ② 现在磁盘上这份源码，不一致就非零退出。
"""
import hashlib
import marshal
import os
import sys
import tempfile
import types

from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader

HERE = os.path.dirname(os.path.abspath(__file__))
DIST_EXE = r"E:\DeskTools\DeskTools\DeskTools.exe"
SRC = os.path.join(HERE, "dt_main.py")


def _pkg_code():
    """从交付 exe 内嵌归档取出 dt_main 的 code 对象（不读 build\\，避免共用目录污染判断）"""
    car = CArchiveReader(DIST_EXE)
    name = next((n for n in car.toc if n.lower().endswith("pyz.pyz")), "PYZ.pyz")
    raw = car.extract(name)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pyz")
    tmp.write(raw)
    tmp.close()
    try:
        obj = ZlibArchiveReader(tmp.name).extract("dt_main")
        code = obj[1] if isinstance(obj, tuple) else obj
        if isinstance(code, (bytes, bytearray)):
            code = marshal.loads(code)
        return code
    finally:
        os.unlink(tmp.name)


def _fingerprint(code, path="", out=None):
    """递归给每个代码对象算指纹（字节码+名字表+非代码常量）"""
    out = {} if out is None else out
    key = path + "/" + code.co_name
    out[key] = hashlib.md5(code.co_code + repr(code.co_names).encode()
                           + repr([c for c in code.co_consts if not isinstance(c, types.CodeType)]).encode()).hexdigest()
    for k in code.co_consts:
        if isinstance(k, types.CodeType):
            _fingerprint(k, key, out)
    return out


def main():
    if not os.path.exists(DIST_EXE):
        print("[包新鲜度] FAIL 找不到交付 exe: %s" % DIST_EXE)
        return 1
    a = _fingerprint(_pkg_code())
    with open(SRC, encoding="utf-8") as f:
        b = _fingerprint(compile(f.read(), "dt_main.py", "exec"))
    diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    print("[包新鲜度] 交付exe %d 个代码对象 | 当前源码 %d 个 | 不一致 %d 个" % (len(a), len(b), len(diff)))
    for k in diff[:15]:
        print("    差异:", k)
    if diff:
        print("[包新鲜度] FAIL 交付包 ≠ 当前源码 → 包里是旧代码或别人又存过盘，必须重打")
        return 1
    print("[包新鲜度] OK 交付包 == 当前源码（这份唯一代码）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
