import ast, os, re, sys

ROOT = r"C:\DeskTools_src"
LEGACY = os.path.join(ROOT, "roam_legacy.py")
OTHERS = ["dt_main.py", "roam_mod.py", "roam.py"]

src = open(LEGACY, encoding="utf-8").read()
tree = ast.parse(src)
methods = []
for n in ast.walk(tree):
    if isinstance(n, ast.FunctionDef):
        methods.append(n.name)

hits = {}
for fn in OTHERS:
    t = open(os.path.join(ROOT, fn), encoding="utf-8").read()
    for m in methods:
        pats = [r"self\.%s\s*\(" % m, r"target\s*=\s*self\.%s" % m,
                r"getattr\(\s*self\s*,\s*['\"]%s['\"]" % m]
        c = sum(len(re.findall(p, t)) for p in pats)
        if c:
            hits.setdefault(m, []).append("%s×%d" % (fn, c))

print("legacy 方法总数:", len(methods))
print("被主程序引用的:", len(hits))
for m, where in sorted(hits.items()):
    print("  %-32s %s" % (m, "、".join(where)))
print()
print("未被任何主程序代码引用的（= 死代码）：")
dead = [m for m in methods if m not in hits]
for m in dead:
    print("  " + m)
