# -*- coding: utf-8 -*-
"""[2026-11-26 刀16-G] 选台器四出口留痕对账卷。

性质: 留痕刀, 零行为变化。本卷静态对账 + 引用顺序核验(L1)。
★为什么这么设计(教训固化):
  1) 16-F 那次"卷绿了但没修真问题" = 断言了中间写法而不是外部可见结果
     → 本卷每条都落在【真机上会被看到的东西】: 出口有没有对应留痕、走哪个栏、
       带不带限频 key、文案是否与判据同步("→ 不跨层")。
  2) 本轮实踩: 数 return None 时被自己注释里那句"四个 return None 出口"骗过一次
     → 本卷所有计数一律先剥注释行再算。
  3) 留痕本身引用了函数内变量(_pkt0/_pid_by_id/_cur_y), 顺序错了就是 NameError,
     而 NameError 会被 _ulog 外层 try 吞成"悄悄不打" → 单独立 T8/T9 验引用顺序。
真机 L3 未做: 留痕是否真上屏/限频是否真 5s 一条, 须跑一轮看异常栏。
"""
import re
import sys

CC = r'G:\DeskTools_src\combat_core.py'
raw = open(CC, encoding='utf-8').read()
lines = raw.split('\n')

R = []


def ck(name, ok, got=''):
    R.append((name, bool(ok), got))
    print('[%s] %s%s' % ('PASS' if ok else 'FAIL', name,
                         ('  <- ' + str(got)) if not ok else ''))


# 函数体范围
i0 = next(i for i, l in enumerate(lines) if 'def _pick_cross_target_platform' in l)
i1 = next(i for i in range(i0 + 1, len(lines))
          if re.match(r'^    def ', lines[i]))
body = lines[i0:i1]

# 剥注释后的有效行(带原行号)
code = [(i0 + k + 1, l) for k, l in enumerate(body) if l.strip() and not l.strip().startswith('#')]
ck('T1 函数体取全(头尾锚对上了)', len(code) > 60, '有效行=%d' % len(code))


def ulog_blocks():
    """把每条 self._ulog(...) 的【完整调用】抽出来(含续行), 按括号配平。
    ★教训: 上一版只在同一行找 key/文案 → 跨行写的调用一律漏抓, 于是 T8 抓空、
      T9 又用 all([]) 恒真冒充 PASS = 双重假绿。本函数就是为了根治这个。"""
    out = []
    buf, depth, start = [], 0, None
    for n, l in code:
        if start is None:
            if 'self._ulog(' in l:
                start = n
                buf = [l]
                depth = l.count('(') - l.count(')')
                if depth <= 0:
                    out.append((start, ' '.join(buf)))
                    start, buf, depth = None, [], 0
            continue
        buf.append(l)
        depth += l.count('(') - l.count(')')
        if depth <= 0:
            out.append((start, ' '.join(buf)))
            start, buf, depth = None, [], 0
    return out


BLOCKS = ulog_blocks()
traces = [(n, b) for n, b in BLOCKS if '出口' in b]
ret_lines = [(n, l) for n, l in code if re.search(r'\breturn None\b', l)]
ck('T2 return None 出口数(剥注释后)=6', len(ret_lines) == 6,
   '实际=%d @%s' % (len(ret_lines), [n for n, _ in ret_lines]))
ck('T3 留痕条数==出口数(无哑出口)', len(traces) == len(ret_lines),
   '留痕=%d 出口=%d @%s' % (len(traces), len(ret_lines), [n for n, _ in traces]))
bad = []
for tn, _tb in traces:
    nxt = [n for n, l in code if n > tn][:14]      # 跨行文案可达 10+ 行, 阈值放宽到 14
    if not any(n == x and 'return None' in l for n, l in ret_lines for x in nxt):
        bad.append(tn)
ck('T4 每条留痕都通向自己的 return None(不是挂在别处)', not bad, str(bad))
miss = []
for rn, _rl in ret_lines:
    if not any(tn < rn and rn - tn <= 14 for tn, _t in traces):
        miss.append(rn)
ck('T5 每个出口都有前置留痕(不会又有哑出口)', not miss, str(miss))

# ---- 归类机制在用(用户点名: 用自动归类, 别绕) ----
ALL_T = ' '.join(b for _, b in traces)
N = len(traces)
ck('T6 一律走 _ulog 统一出口, 零 _rlog 绕归类',
   all('_ulog(' in b for _, b in traces) and '_rlog(' not in ALL_T, '')
kinds = re.findall(r"_ulog\('(.*?)',", ALL_T)
ck('T7 全部留痕进异常栏且条数对得上(防抓空冒充)',
   len(kinds) == N and set(kinds) == {'异常'}, 'kinds=%s N=%s' % (kinds, N))
keys = re.findall(r"key='([^']+)'", ALL_T)
ck('T8 每条都带 key 且互不相同(hub 限频才生效)',
   len(keys) == N and len(set(keys)) == N, 'keys=%s N=%s' % (keys, N))
# ★all([]) 恒真是假绿源, 凡 all() 判据必须先断言非空
ck('T9 key 前缀统一 act|pk| 便于整体检索/以后收口',
   bool(keys) and all(k.startswith('act|pk|') for k in keys), str(keys))


def texts(block):
    """把一个 _ulog 调用里相邻字符串字面量按 Python 隐式拼接规则连成整句。"""
    return ''.join(re.findall(r'"([^"]*)"', block))


msgs = [texts(b) for _, b in traces]
ck('T10 文案条数与留痕一致且编号齐 1~6', len(msgs) == N
   and all('出口%d=' % k in ''.join(msgs) for k in range(1, 7)), '抓到=%d' % len(msgs))
ck('T11 每条文案都明写结果「不跨层」(与判据一字对应, 不含糊)',
   bool(msgs) and all('不跨层' in m for m in msgs),
   str([m[:20] for m in msgs if '不跨层' not in m]))
ck('T12 每条都带当时可观测量(%s/=), 不是光一句"失败"',
   bool(msgs) and all(('%' in m or '=' in m) for m in msgs), '')
ck('T13 ★每条都指明归因方向(不让人误改判据/误怪选台)',
   bool(msgs) and all('归因' in m for m in msgs),
   str([m[:24] for m in msgs if '归因' not in m]))
ck('T13b 出口6 落异常原句+栈尾(修既存静默吞, 规矩5)',
   any('_pk_e' in b and 'format_exc' in b and '%s: %s' in b for _, b in traces), '')

# ---- 零行为变化(留痕不许夹带逻辑) ----
seg = ALL_T
ck('T14 留痕块零赋值(不改 self.* 也不动候选/阈值)',
   not re.search(r'self\.\w+\s*=[^=]', seg) and not re.search(r'_cands\s*=|_lay\s*=', seg), '')
# ★元规则(本轮实踩两次): 凡计数/判据一律在【剥注释后的代码行】上跑, 不许用 raw 全文搜——
#   本函数注释里写着"原样是 except Exception: return None", 用 raw 数就把注释算成代码, 当场假红。
_real_naked = [(n, l) for k, (n, l) in enumerate(code)
               if re.search(r'^\s*except Exception:\s*$', l)
               and k + 1 < len(code) and re.search(r'return None', code[k + 1][1])]
ck('T15 真代码里无裸吞 except(注释引用不算; 规矩5)', not _real_naked,
   str(_real_naked[:2]))
ck('T15b 选台器 except 已带异常名并落原句',
   re.search(r'except Exception as _pk_e:', '\n'.join(l for _, l in code)) is not None, '')
ck('T16 本轮没引入 pass 兜底', 'pass' not in seg, '')

# ---- 引用顺序(错序=NameError 被吞成悄悄不打) ----
def first(pat):
    m = re.search(pat, '\n'.join(l for _, l in code))
    return m.start() if m else -1


flat = '\n'.join(l for _, l in code)
for nm in ('_pkt0 = ', '_pid_by_id = ', '_cur_y = ', '_sel_ids = '):
    p = flat.find(nm)
    us = [m.start() for m in re.finditer(re.escape(nm.strip(' =')), flat) if m.start() > p and p >= 0]
    ck('T17 %s 先定义后被留痕引用' % nm.strip(' ='), p >= 0 and bool(us), 'def@%s use@%s' % (p, us[:1]))
ck('T18 出口3 引用 _pkt0 在 出口3 之前',
   flat.find('_pkt0 = ') < flat.find('出口3='), '')
ck('T19 出口4 引用 _pid_by_id 在 出口4 之前',
   flat.find('_pid_by_id = ') < flat.find('出口4='), '')

bad_all = [x for x in R if not x[1]]
print('\n===== 结果: %d 项, 失败 %d =====' % (len(R), len(bad_all)))
sys.exit(1 if bad_all else 0)
