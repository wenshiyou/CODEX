# -*- coding: utf-8 -*-
"""判 T5b/T5c 两个 FAIL 是实装问题还是断言口径问题。"""
import os, re, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cur = open(os.path.join(ROOT, "dt_main.py"), encoding="utf-8").read()
base = subprocess.run(["git", "-C", ROOT, "show", "HEAD:dt_main.py"],
                      capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def sw(txt, lo, hi):
    L = txt.splitlines()
    return sum(1 for i in range(lo, min(hi, len(L)))
               if re.match(r"^\s*except Exception:\s*$", L[i - 1]) and re.match(r"^\s*pass\s*$", L[i]))


def as_e(txt, lo, hi):
    L = txt.splitlines()
    return [i for i in range(lo, min(hi, len(L))) if re.match(r"^\s*except Exception as _e:\s*$", L[i - 1])]


print("== T5b 口径核对: except:pass 计数 ==")
for lo, hi in ((10225, 12700), (10200, 12800), (10225, 12800), (10200, 12700)):
    print("   范围 %d-%d : HEAD=%d  当前=%d" % (lo, hi, sw(base, lo, hi), sw(cur, lo, hi)))
print("   全文件: HEAD=%d 当前=%d 差=%d" % (sw(base, 1, 10**9), sw(cur, 1, 10**9),
                                        sw(base, 1, 10**9) - sw(cur, 1, 10**9)))

print("\n== T5c 口径核对: `as _e` 是否为既有写法(非本轮新增) ==")
b1, c1 = as_e(base, 10200, 12800), as_e(cur, 10200, 12800)
print("   HEAD 原地段 as _e = %d 处" % len(b1))
print("   当前原地段 as _e = %d 处  (差 %d, 应=12)" % (len(c1), len(c1) - len(b1)))
L = cur.splitlines()
bad = [i for i in c1 if "self._ulog('异常'" not in L[i]]
mine = [i for i in c1 if "self._ulog('异常'" in L[i]]
print("   其中紧跟 _ulog('异常' 的 = %d (应=12)" % len(mine))
print("   不紧跟的(既有其它写法) = %d -> %s" % (len(bad), bad))
print("   这 %d 处是否 HEAD 里就存在? %s" % (len(bad), all(any(abs(b - x) < 40 for x in b1) for b in bad)))

print("\n== 既有写法的样本(看它们本来在干什么) ==")
for i in bad[:3]:
    print("   L%d: %s" % (i, L[i - 1].strip()))
    print("        下一行: %s" % L[i].strip()[:88])
