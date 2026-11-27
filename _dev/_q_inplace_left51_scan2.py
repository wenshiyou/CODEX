# -*- coding: utf-8 -*-
"""原地段剩余 except:pass 扫描【修正版】: 取 try 块体(不是 except 块体)分类。
   上一版把 pass 自己当块体 → A/B 恒 0 是假结果, 已作废。"""
import io, re, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
dt = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf-8').read()
L = dt.splitlines()


def host(i):
    t = i
    while t >= 0:
        m = re.match(r"^    def (\w+)", L[t])
        if m:
            return m.group(1)
        t -= 1
    return '?'


def try_body(ei):
    """ei: except 行(0基). 返回 (try行1基, try块体文本行list)"""
    ind = len(L[ei]) - len(L[ei].lstrip())
    t = ei - 1
    while t >= 0:
        s = L[t]
        if s.strip():
            k = len(s) - len(s.lstrip())
            if k < ind:
                break
            if k == ind and s.strip() == 'try:':
                return t + 1, [x for x in L[t + 1:ei] if x.strip()]
            if k == ind and s.strip().startswith(('except', 'finally')):
                t -= 1
                continue
        t -= 1
    return None, []


LOGK = ('_add_log(', '_rlog(', '_debug_log(', '_ulog(', '_rlog_throttle(', 'print(')
ACTK = ('_press_game_key(', '_hold_combat_key(', '_release_combat_key(', '_release_combat_move(',
        '_inplace_release_atk_keys(', '_inject_key(', '_goto(', 'set_goal(', 'clear_goal(',
        '_platform_point', 'return_platform', 'roam_mod', 'InplaceRetreat', '_save', '_snap',
        'os.', 'open(', 'cv2.', 'json.', 'thread', 'start()', 'stop()', 'join(', 'capture',
        '_monster', '_vital', '_role_face', 'snapshot(', 'get_goal', '_dt_', 'self._inplace_')

cats = {'A 包真动作': [], 'B 纯日志': [], 'C 无调用(纯赋值/计算/空)': [], 'D 既有留痕不属本次': []}
detail = []
for i in range(10224, min(12760, len(L))):
    if not (re.match(r"^\s*except Exception:\s*$", L[i]) and re.match(r"^\s*pass\s*$", L[i + 1])):
        continue
    tr, body = try_body(i)
    txt = "\n".join(body)
    a = sorted({k for k in ACTK if k in txt})
    g = sorted({k for k in LOGK if k in txt})
    if not a and g:
        cat = 'B 纯日志'
    elif a:
        cat = 'A 包真动作'
    else:
        cat = 'C 无调用(纯赋值/计算/空)'
    cats[cat].append(i + 1)
    detail.append((i + 1, host(i), cat, len(body), a[:3], g[:2]))

for k in ('A 包真动作', 'B 纯日志', 'C 无调用(纯赋值/计算/空)'):
    print("=== %s : %d 处 ===" % (k, len(cats[k])))
    for d in detail:
        if d[2] == k:
            print("  %5d %-26s 体%2d行  动作=%-40s 日志=%s" % (d[0], d[1], d[3], (",".join(d[4]) or '-')[:40], ",".join(d[5]) or '-'))
    print()

print("总计 = %d" % sum(len(v) for v in cats.values()))

print("\n=== _debug_log 外层 except 形态(判自守) ===")
for i in range(364, 430):
    if L[i].strip().startswith('except') or L[i].strip().startswith('return'):
        print("  %4d %s" % (i + 1, L[i].strip()[:80]))

print("\n=== 既有留痕 14 处出口原文(前2行) ===")
n = 0
for i in range(10224, min(12760, len(L))):
    if re.match(r"^\s*except Exception as _e:\s*$", L[i]) and "self._ulog('异常'" not in L[i + 1]:
        n += 1
        print("  %5d %-26s %s" % (i + 1, host(i), L[i + 1].strip()[:100]))
print("  小计 %d 处" % n)
