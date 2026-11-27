# -*- coding: utf-8 -*-
import struct
b = open(r"C:\Users\wenwen\AppData\Local\CrashDumps\python.exe.31196.dmp", "rb").read()
ns, drva = struct.unpack_from("<II", b, 8)
off = None
for i in range(ns):
    t, sz, rva = struct.unpack_from("<III", b, drva + i * 12)
    if t == 3:
        off = rva
cnt = struct.unpack_from("<I", b, off)[0]
# MINIDUMP_THREAD: ThreadId(4) SuspendCount(4) EntryStack(8) Memory(16) Context(8)
tids = []
for i in range(cnt):
    tid = struct.unpack_from("<I", b, off + 4 + i * 48)[0]
    tids.append(tid)
print("线程表首条(=主线程)tid=", tids[0], " 异常线程tid=7152  是否主线程=", tids[0] == 7152)
