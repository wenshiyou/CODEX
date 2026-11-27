# -*- coding: utf8 -*-
# ★[2026-11-23 L2终版] 名字认人"更像者赢"(用户定稿: 对比真实人名只要比别人更像; 不设及格字数线; <0.5不算可能是背景)。
# 从主线 dt_main.py 原文截取 _role_text_binarize→_role_remove_anchor 全段真码, data/role_recognize/c0(真名)c1(别人名)
# 实模板+合成12字模板驱动。两侧断言: 认自己(完整/挡1字/挡3露3/只露中间4字全排最前) + 拦别人(全名/半挡/窄窗都够不到0.5地板)。
import io, re, sys
import numpy as np
import cv2

SRC = io.open(r'G:\DeskTools_src\dt_main.py', encoding='utf8').read()
A = '    def _role_text_binarize(self, vv, mask=None, denoise=True):'
B = '    def _role_remove_anchor(self, key):'
i = SRC.index(A); j = SRC.index(B)
assert SRC.count(A) == 1 and SRC.count(B) == 1, '段锚点不唯一'
SEG = SRC[i:j]

LOGS = []
ns = {'np': np, 'cv2': cv2, 'time': __import__('time'), '_debug_log': lambda m, **kw: LOGS.append(m)}
m = re.search(r'^ROLE_NAME_MIN_SUB_CHARS = (\d+)', SRC, re.M)
assert m, 'ROLE_NAME_MIN_SUB_CHARS 缺失'
ns['ROLE_NAME_MIN_SUB_CHARS'] = int(m.group(1))
for n in ('DETECT_TOP_MARGIN', 'DETECT_BOTTOM_MARGIN'):
    mm = re.search(r'^' + n + r' = ([\d.]+)', SRC, re.M)
    ns[n] = int(mm.group(1))
exec(compile("class BACKPORT:\n" + SEG, '<backport>', 'exec'), ns)
BACKPORT = ns['BACKPORT']
SUBMIN = ns['ROLE_NAME_MIN_SUB_CHARS']

FAILS = []
def ck(name, cond):
    print(('OK   ' if cond else 'FAIL ') + name)
    if not cond:
        FAILS.append(name)

def mk(tpl):
    o = BACKPORT()
    o._role_rec = {'params': {'thr': 0.62}, 'anchors': {}}
    o._role_bin_cache = {}
    o._name_char_cache = {}
    o._name_sub_cache = {}
    o._role_has_anchor = lambda k: True
    o._role_anchor_path = lambda k: tpl
    return o

P0 = r'G:\DeskTools_src\data\role_recognize\c0\name.png'
P1 = r'G:\DeskTools_src\data\role_recognize\c1\name.png'
tpl0 = cv2.imdecode(np.fromfile(P0, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
tpl1 = cv2.imdecode(np.fromfile(P1, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
assert tpl0 is not None and tpl1 is not None, '模板读取失败'
H0, W0 = tpl0.shape[:2]
t = mk(P0)
chars = t._name_split_chars(tpl0)
subs0 = t._name_sub_tpls(tpl0)

# ── A1 结构: 切字/子串表(下限=SUBMIN, 非及格线只是"凑出顺序"的最小模板) ──
ck('A1a 真名切出字数>=3 (n=%d)' % len(chars), len(chars) >= 3)
ck('A1b 子串表最短=%d(=min(%d,n))且降序首条最长' % (min(s[2] for s in subs0), SUBMIN),
   bool(subs0) and min(s[2] for s in subs0) == min(SUBMIN, len(chars)) and subs0[0][2] == len(chars))

# ── A2 完整名字: 整条命中+逐字满分, 相似度=形状×均分 接近1 ──
fr = np.zeros((200, 600, 3), np.uint8)
fr[80:80 + H0, 150:150 + W0] = cv2.cvtColor(tpl0, cv2.COLOR_GRAY2BGR)
s2, xy2, _ = t._role_match_in(fr, 'name', (120, 60, 520, 180))
ck('A2a 完整真名相似度=%.2f>=0.9' % s2, s2 is not None and s2 >= 0.9)
scene2 = t._role_text_binarize(cv2.cvtColor(fr[60:180, 120:520], cv2.COLOR_BGR2HSV)[:, :, 2], denoise=False)
_tot, _mean, _sc = t._name_char_ratio(scene2, tpl0, (30, 20))
ck('A2b 逐字均分=%.2f(字数%d)' % (_mean, _tot), _tot >= 3 and _mean >= 0.95)

# ── A3 挡中间1字(17:50真机误毙场景): 乘法只让它分略降, 不再有任何否决 ──
fr3 = fr.copy()
cv2.rectangle(fr3, (150 + chars[3][0] - 1, 80), (150 + chars[3][1] + 1, 80 + H0), (0, 0, 0), -1)
t3 = mk(P0)
LOGS.clear()
s3, xy3, _ = t3._role_match_in(fr3, 'name', (120, 60, 520, 180))
ck('A3a 挡中间1字 相似度=%.2f>=0.62(仲裁线) 位置对' % s3, s3 is not None and s3 >= 0.62 and xy3 is not None and 150 <= xy3[0] <= 150 + W0)
ck('A3b 无任何"判非/压分"否决(尺子全拆)', not any('判非' in m_ for m_ in LOGS))

# ── A4 真名挡前3字露3字: 子串认出=形状×逐字均 最像≥0.5 ──
if len(chars) <= 6:
    fr4 = fr.copy()
    cutx = chars[2][1] + 1
    cv2.rectangle(fr4, (150, 80), (150 + cutx, 80 + H0), (0, 0, 0), -1)
    t4 = mk(P0)
    s4, xy4, _ = t4._role_match_in(fr4, 'name', (150 + chars[3][0] - 3, 70, 150 + W0 + 20, 80 + H0 + 20))
    ck('A4 挡3字露3字: 子串认回 相似度=%s' % (('%.2f' % s4) if s4 is not None else 'None'),
       s4 is not None and s4 >= 0.9 and xy4 is not None)

# ── A5 12字合成: 挡前3露9 / 只露中间4字(头尾各挡) ──
tpl12 = np.hstack([tpl0, np.zeros((H0, 3), np.uint8), tpl0])
P12 = r'G:\DeskTools_src\_dev\_tpl12.png'
ok_w, buf = cv2.imencode('.png', tpl12)
assert ok_w; buf.tofile(P12)
H12, W12 = tpl12.shape[:2]
t12 = mk(P12)
chars12 = t12._name_split_chars(tpl12)
fr5 = np.zeros((200, 600, 3), np.uint8)
fr5[80:80 + H12, 150:150 + W12] = cv2.cvtColor(tpl12, cv2.COLOR_GRAY2BGR)
cv2.rectangle(fr5, (150, 80), (150 + chars12[2][1] + 1, 80 + H12), (0, 0, 0), -1)
s5, xy5, _ = t12._role_match_in(fr5, 'name', (150 + chars12[3][0] - 3, 70, 150 + W12 + 20, 80 + H12 + 20))
ck('A5a 12字挡前3露9: 认回 相似度=%s' % (('%.2f' % s5) if s5 else 'None'), s5 is not None and s5 >= 0.9)
fr6 = np.zeros((200, 600, 3), np.uint8)
fr6[80:80 + H12, 150:150 + W12] = cv2.cvtColor(tpl12, cv2.COLOR_GRAY2BGR)
cv2.rectangle(fr6, (150, 80), (150 + chars12[3][1] + 1, 80 + H12), (0, 0, 0), -1)
cv2.rectangle(fr6, (150 + chars12[8][0] - 1, 80), (150 + W12, 80 + H12), (0, 0, 0), -1)
box6 = (150 + chars12[4][0] - 3, 70, 150 + chars12[7][1] + 3, 80 + H12 + 20)
s6, xy6, _ = t12._role_match_in(fr6, 'name', box6)
ck('A5b 只露中间4字: 认回 相似度=%s 且x在窗内' % (('%.2f' % s6) if s6 else 'None'),
   s6 is not None and s6 >= 0.9 and xy6 is not None and box6[0] <= xy6[0] <= box6[2])

# ── A6 别人名: 全名/半挡/窄窗子串 都够不到地板(比下面背景线还不如真名露3字) ──
H1, W1 = tpl1.shape[:2]
frA = np.zeros((200, 600, 3), np.uint8)
frA[80:80 + H1, 150:150 + W1] = cv2.cvtColor(tpl1, cv2.COLOR_GRAY2BGR)
tA = mk(P0)
sA, xyA, _ = tA._role_match_in(frA, 'name', (120, 60, 520, 180))
ck('A6a 别人全名 相似度=%.2f<0.5(0.5以下不算)' % sA, sA < 0.5)
frB = frA.copy()
c1ch = tA._name_split_chars(tpl1)
cv2.rectangle(frB, (150, 80), (150 + c1ch[1][1] + 1, 80 + H1), (0, 0, 0), -1)
sB, xyB, _ = tA._role_match_in(frB, 'name', (120, 60, 520, 180))
ck('A6b 别人名挡2字 相似度=%s<0.5' % (('%.2f' % sB) if sB is not None else 'None'),
   xyB is None or sB < 0.5)
rC = tA._name_sub_search(frA, tpl0, (150, 60, 220, 180))
ck('A6c 别人名窄窗子串: 无>=0.5候选', rC is None or rC[0] < 0.5)

# ── A7 废除残留: 旧三把及格尺+面板字段 全工程只剩说明性注释 ──
ck('A7a 旧常量已拆(只剩枚举下限=%d)' % SUBMIN,
   len(re.findall(r'^ROLE_NAME_CHAR_THR =', SRC, re.M)) == 0 and
   len(re.findall(r'^ROLE_NAME_MIN_CHARS =', SRC, re.M)) == 0 and
   len(re.findall(r'^ROLE_NAME_MIN_SUB_CHARS =', SRC, re.M)) == 1 and SUBMIN == 3)
ck('A7b 面板字段/默认值/及格函数无引用残留',
   len(re.findall(r'"name_hit_ratio"', SRC)) == 0 and 'def _name_hit_ratio_pct' not in SRC)

print('---')
print('FAILS=%d' % len(FAILS))
sys.exit(1 if FAILS else 0)
