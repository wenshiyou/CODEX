# -*- coding: utf-8 -*-
"""[2026-11-22 闪退方案B·提前抓实证] 只读 minidump 取证器(不依赖 WinDbg)。
用法: python _v_dump_forensics.py <dump路径>
输出: 异常码/异常地址落在哪个模块+偏移 / 异常线程栈上的模块返回地址序列 / 线程数。"""
import struct
import sys

TYPES = {3: 'ThreadList', 4: 'ModuleList', 5: 'MemoryList', 6: 'Exception',
         7: 'SystemInfo', 12: 'HandleData', 16: 'MemoryInfoList', 17: 'ThreadNames'}


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def u64(b, o):
    return struct.unpack_from('<Q', b, o)[0]


def read_string(b, rva):
    n = u32(b, rva)
    return b[rva + 4:rva + 4 + n].decode('utf-16-le', 'replace')


def main(path):
    b = open(path, 'rb').read()
    assert b[:4] == b'MDMP', '不是 minidump'
    ns, dir_rva = u32(b, 8), u32(b, 12)
    streams = {}
    for i in range(ns):
        o = dir_rva + i * 12
        streams[u32(b, o)] = (u32(b, o + 4), u32(b, o + 8))
    print('dump=%s  %dMB  streams=%s' % (path, len(b) // 1048576,
                                         ','.join(TYPES.get(k, str(k)) for k in streams)))

    mods = []
    if 4 in streams:
        sz, rva = streams[4]
        cnt = u32(b, rva)
        for i in range(cnt):
            e = rva + 4 + i * 108
            base = u64(b, e)
            size = u32(b, e + 8)
            name = read_string(b, u32(b, e + 20))
            mods.append((base, size, name.split('\\')[-1]))

    def where(addr):
        for base, size, name in mods:
            if base <= addr < base + size:
                return '%s+0x%x' % (name, addr - base)
        return None

    # 异常记录
    exc_tid = exc_code = None
    if 6 in streams:
        sz, rva = streams[6]
        exc_tid = u32(b, rva)
        code = u32(b, rva + 8)
        addr = u64(b, rva + 24)
        npar = u32(b, rva + 32)
        pars = [u64(b, rva + 40 + 8 * i) for i in range(min(npar, 3))]
        ctx_sz, ctx_rva = u32(b, rva + 160), u32(b, rva + 164)
        names = {0xC0000005: 'ACCESS_VIOLATION', 0xC00000FD: 'STACK_OVERFLOW',
                 0xC0000409: 'STACK_BUFFER_OVERRUN/fastfail', 0x80000003: 'BREAKPOINT'}
        rw = '写' if (pars and pars[0] == 1) else ('读' if pars else '?')
        print('异常线程=%s  异常码=0x%08X(%s)  崩点=%s  %s访问地址=0x%X'
              % (exc_tid, code, names.get(code, '?'), where(addr) or '不在任何模块',
                 rw, pars[0] if pars else addr))
        if ctx_sz and ctx_rva:
            rip, rsp = u64(b, ctx_rva + 0xF8), u64(b, ctx_rva + 0x98)
            print('线程Rip=%s  Rsp=0x%X' % (where(rip) or '0x%X' % rip, rsp))

    # 异常线程栈上的返回地址(模块链)
    if 3 in streams:
        sz, rva = streams[3]
        cnt = u32(b, rva)
        print('线程总数=%d' % cnt)
        for i in range(cnt):
            e = rva + 4 + i * 48
            tid = u32(b, e)
            if 6 in streams and tid != exc_tid:
                continue
            st_start = u64(b, e + 24)
            mem_sz, mem_rva = u32(b, e + 32), u32(b, e + 36)
            print('--- 异常线程栈 %d 字节 (栈底0x%X) ---' % (mem_sz, st_start))
            seen = []
            last = None
            for o in range(0, mem_sz - 8, 8):
                v = u64(b, mem_rva + o)
                m = where(v) if v else None
                if m and m != last:
                    seen.append(m)
                    last = m
                if len(seen) >= 40:
                    break
            for j, m in enumerate(seen):
                print('  [%02d] %s' % (j, m))
        if not (6 in streams):
            # 无异常流: 打全部线程栈首帧供参考
            print('(无异常流, 列各线程栈顶模块)')
            for i in range(min(cnt, 40)):
                e = rva + 4 + i * 48
                tid = u32(b, e)
                mem_sz, mem_rva = u32(b, e + 32), u32(b, e + 36)
                tops = []
                for o in range(0, mem_sz - 8, 8):
                    m = where(u64(b, mem_rva + o))
                    if m:
                        tops.append(m)
                        if len(tops) >= 4:
                            break
                print('  tid=%s: %s' % (tid, ' <- '.join(tops) if tops else '(栈内无模块返回地址)'))


if __name__ == '__main__':
    main(sys.argv[1])
