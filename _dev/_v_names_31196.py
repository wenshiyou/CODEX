# -*- coding: utf-8 -*-
"""刀⑥后第10次闪退取证: 从31196.dump抽线程名清单, 点破64条线程里谁是大头。"""
import struct
from collections import Counter
b = open(r"C:\Users\wenwen\AppData\Local\CrashDumps\python.exe.31196.dmp", "rb").read()
ns, drva = struct.unpack_from("<II", b, 8)
st = {}
for i in range(ns):
    t, sz, rva = struct.unpack_from("<III", b, drva + i * 12)
    st[t] = (sz, rva)
names = []
if 17 in st:
    sz, rva = st[17]
    cnt = struct.unpack_from("<I", b, rva)[0]
    for i in range(cnt):
        tid, slen = struct.unpack_from("<IQ", b, rva + 4 + i * 20)
        raw = b[rva + 12 + i * 20 + 8: rva + 12 + i * 20 + 8 + slen] if False else None
    # MINIDUMP_THREAD_NAME: ThreadId(4) padding(4) StringLength(8) String RVA(8) = 24B? 规范=20: tid4+pad4+len8+rva8? 实为24
    names = []
    for i in range(cnt):
        o = rva + 4 + i * 24
        tid = struct.unpack_from("<I", b, o)[0]
        slen = struct.unpack_from("<Q", b, o + 8)[0]
        srva = struct.unpack_from("<Q", b, o + 16)[0]
        nm = b[srva:srva + slen].decode("utf-16-le", "replace").strip("\x00")
        names.append((tid, nm))
print("带名线程数:", len(names))
c = Counter(n for _, n in names)
for nm, k in c.most_common(20):
    print("%3d x %s" % (k, nm))
