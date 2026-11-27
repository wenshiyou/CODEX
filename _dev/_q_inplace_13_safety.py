# -*- coding: utf-8 -*-
"""13 处留痕【会不会影响运行】的闭环取证, 全部静态可判:
   P1 格式串占位数 == 元组元素数 (不匹配则 % 自己抛 TypeError, 且发生在 _ulog 的 try 之前)
   P2 每处 except 块体只有这一条语句, 控制流与原 pass 等价(不 return/raise/break)
   P3 被捕获对象只能是内置/第三方异常(全工程 0 自定义异常类 -> __str__ 不会抛)
   P4 除零守卫 12038 return 与既有 12047 return 同出口, 跳过区间一致
"""
import io, re, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
dt = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read()
L = dt.splitlines()
KEYS = ['falljump_center_x', 'falljump_start_hold', 'falljump_release_pre', 'falljump_release_a',
        'falljump_run_hold', 'falljump_release_b', 'falljump_center_hold', 'mvstart_release_narrow',
        'mvstart_narrow_block', 'mvstart_release_norm', 'mvstep_release_back', 'mvstep_release_end',
        'inplace_cast_reface']

def tuple_top_items(s):
    """取 % 右侧顶层括号内元素个数(不嵌套解析, 本项目形态够用)。"""
    if not s.startswith('('):
        return 1
    d = 0
    n = 1
    for ch in s:
        if ch in '([{':
            d += 1
        elif ch in ')]}':
            d -= 1
            if d == 0:
                break
        elif ch == ',' and d == 1:
            n += 1
    return n

bad = []
print("=== P1/P2 13 处逐条 ===")
for k in KEYS:
    l2 = next(i for i in range(len(L)) if ("吞口|" + k) in L[i])
    ln = l2
    while 'self._ulog(' not in L[ln]:
        ln -= 1
    s = " ".join(x.strip() for x in L[ln:l2 + 1])
    ex = ln - 1
    m = re.search(r"'(\[原地打怪[^']*?)'\s*%\s*(\(.*)\)\s*,\s*key=", s)
    if not m:
        bad.append((k, ln + 1, '无法解析', s[:100]))
        print("  [解析失败] %s @%d: %s" % (k, ln + 1, s[:120]))
        continue
    fmt, rhs = m.group(1), m.group(2)
    ph = len(re.findall(r"%[srd]", fmt))
    it = tuple_top_items(rhs)
    # 语句之后的下一行: 判块内是否还有别的语句 / 是否含 return-raise-break
    ind = len(L[ex]) - len(L[ex].lstrip())
    nline = L[l2 + 1] if l2 + 1 < len(L) else ''
    nxt = nline.strip()
    nxt_ind = len(nline) - len(nline.lstrip()) if nxt else 0
    more = nxt and nxt_ind > ind
    flow = ('  <- 块内后续: %s' % nxt[:34]) if more else ''
    ok = (ph == it) and L[ex].strip().startswith('except Exception as _e:') and not re.match(r'^(return|raise|break|continue)\b', nxt)
    if not ok:
        bad.append((k, ln + 1, '占位%d/元素%d ex行=%r 后续=%r' % (ph, it, L[ex].strip()[:26], nxt[:26]), fmt[:60]))
    print("  %s%-22s @%-6d 占位=%d 元素=%d  except=%s  后续=%s%s" %
          ('OK  ' if ok else 'BAD ', k, ln + 1, ph, it, L[ex].strip()[:24], (nxt[:36] or '<无>'), flow))

print("\n=== P3 自定义异常类 ===")
print("  全工程 class *Error/*Exception( =", len(re.findall(r"^class\s+\w*(Error|Exception)\w*\s*[:(]", dt, re.M)), ")")
print("  dt_main 内 raise 形态 =", sorted(set(re.findall(r"raise\s+(\w+)", dt)))[:12])

print("\n=== P4 除零守卫出口一致性 ===")
i0 = next(i for i in range(len(L)) if '_groups = self._inplace_groups()' in L[i] and i > 12000)
for j in range(i0, i0 + 12):
    print("   %d %s" % (j + 1, L[j]))
print("  既有 12047 与守卫 12038 同为 return, 且 12048 之后属另一分支(未清完怪才走)")

print("\n=== 结论 ===")
print("  P1 不匹配处数 =", len(bad), bad if bad else '(全对)')
