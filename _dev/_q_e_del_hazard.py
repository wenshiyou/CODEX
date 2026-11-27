# -*- coding: utf-8 -*-
"""隐式 del _e 危害扫描: 本轮把 13 处 `except Exception:` 改成 `except Exception as _e:`。
   Python3 在 except 块【结束时】隐式 del 掉 _e —— 若同一函数内在块【之外】还引用 _e
   (先前定义/先前 except 留下的值), 新增的 as _e 会让那次引用变 NameError / 或删掉外层同名值。
   判据: 逐函数取所有 _e 出现行, 标记哪些行落在某个 except-as 块体内, 剩下的即"块外引用"。"""
import io, re, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
dt = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read()
L = dt.splitlines()


def func_span(name):
    for i, s in enumerate(L):
        if re.match(r"^    def %s\(" % re.escape(name), s):
            j = i + 1
            while j < len(L):
                if re.match(r"^    def |^class ", L[j]):
                    break
                j += 1
            return i + 1, j
    return None, None


# 先算 13 处新块体范围
in_block = set()
for i in range(len(L) - 1):
    if re.match(r"^\s*except Exception as _e:\s*$", L[i]):
        ind = len(L[i]) - len(L[i].lstrip())
        j = i + 1
        while j < len(L):
            s = L[j]
            if s.strip():
                k = len(s) - len(s.lstrip())
                if k <= ind:
                    break
                in_block.add(j)
            j += 1

haz = []
for i, s in enumerate(L):
    if re.search(r"\b_e\b", s) and i not in in_block:
        if re.match(r"^\s*(except|finally)\b.*\b_e\b", s):
            continue                      # except 行自身不算"块外使用"
        if s.strip().startswith('#'):
            continue
        haz.append((i + 1, s.strip()[:110]))

def owner_func(ln):
    for i in range(ln - 1, -1, -1):
        m = re.match(r"^    def (\w+)", L[i])
        if m:
            return m.group(1)
        if re.match(r"^class ", L[i]):
            return '<module>'
    return '?'


print("=== 块外 _e 引用(真正的块外使用) ===")
for ln, txt in haz:
    print("  %6d %-20s %s" % (ln, owner_func(ln), txt))
print("  小计 = %d 处" % len(haz))

changed_funcs = set()
for k in ['falljump_center_x', 'falljump_start_hold', 'falljump_release_pre', 'falljump_release_a',
          'falljump_run_hold', 'falljump_release_b', 'falljump_center_hold', 'mvstart_release_narrow',
          'mvstart_narrow_block', 'mvstart_release_norm', 'mvstep_release_back', 'mvstep_release_end',
          'inplace_cast_reface']:
    ln = next(i for i in range(len(L)) if ("吞口|" + k) in L[i])
    for i in range(ln, -1, -1):
        m = re.match(r"^    def (\w+)", L[i])
        if m:
            changed_funcs.add(m.group(1))
            break
hit = [(x[0], x[1]) for x in haz if owner_func(x[0]) in changed_funcs]
print("\n=== 落在 13 处改动所在函数体内的块外 _e 使用 ===")
print("    %s" % (hit if hit else "0 处 —— 13 处改动所在函数内没有任何块外 _e 引用, 隐式 del 无害"))
print("\n=== 反向确认: 这些函数是否在改动前就有 as _e(即 _e 本来就存在) ===")
for f in sorted(changed_funcs):
    a, b = func_span(f)
    if not a:
        continue
    seg = "\n".join(L[a - 1:b])
    print("  %-26s 全函数 as _e 次数=%d  _e 出现在行外块=%d" %
          (f, len(re.findall(r"except Exception as _e:", seg)),
           sum(1 for i in range(a - 1, b) if re.search(r"\b_e\b", L[i]) and i not in in_block)))
