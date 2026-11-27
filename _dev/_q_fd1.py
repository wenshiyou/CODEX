# -*- coding: utf-8 -*-
"""取证A: 判死的计贞链与"新怪首攻"有没有分开。
① target_state 对外方法清单 + 计贞函数全文(谁每贞喂它)
② miss_max 从哪来(面板哪把尺) ③ 首攻/新怪相关标志(_ever_dmg/_strike_ms/attacking/has_target)
④ dt_main 里喂计贞的调用点及其所在频率位置
"""
import io
import re

t = io.open('target_state.py', encoding='utf-8', errors='ignore').read()
TL = t.split('\n')

print('########## 1. target_state 的方法清单 ##########')
for i, l in enumerate(TL, 1):
    m = re.match(r'\s*def (\w+)', l)
    if m:
        print('  %5d  %s' % (i, m.group(1)))

print('\n########## 2. 计贞(空帧)所在函数全文 ##########')
for i, l in enumerate(TL, 1):
    if '_empty_frames += 1' in l:
        # 往上找 def
        j = i
        while j > 0 and not re.match(r'\s*def ', TL[j - 1]):
            j -= 1
        k = i
        while k < len(TL) and not (re.match(r'\s*def ', TL[k]) and k > i + 2):
            k += 1
        print('----- 行 %d~%d -----' % (j, k))
        for x in range(j - 1, min(k, len(TL))):
            print('%5d| %s' % (x + 1, TL[x][:170]))
        break

print('\n########## 3. miss_max 来源 ##########')
for i, l in enumerate(TL, 1):
    if re.search(r'miss_max', l) and not l.strip().startswith('#'):
        print('  target_state %5d| %s' % (i, l.strip()[:160]))

dt = io.open('dt_main.py', encoding='utf-8', errors='ignore').read()
DL = dt.split('\n')
print('\n  ---- dt_main 里喂判死账的调用点 ----')
for i, l in enumerate(DL, 1):
    if re.search(r'_target_state\.(note|on_|feed|update|set_)\w*\(', l) and not l.strip().startswith('#'):
        print('  dt_main %6d| %s' % (i, l.strip()[:150]))

print('\n########## 4. 首攻/新怪标志(是否存在"第一次打"的独立分支) ##########')
for i, l in enumerate(TL, 1):
    if re.search(r'first|新怪|首攻|_ever_dmg|_strike_ms|attacking', l) and not l.strip().startswith('#'):
        print('  target_state %5d| %s' % (i, l.strip()[:160]))
