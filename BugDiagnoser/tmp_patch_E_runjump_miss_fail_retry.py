# -*- coding: utf-8 -*-
# E·跑跳 miss 马上进直跳保底(用户2026-11-15定稿·跨台/打怪上梯):
#   旧: 跑跳满窗没后脑 → _ladder_mm_realign(回goto)。半跳后人Y漂 → goto height_ok连续不合格 →
#       拉黑重选 → 原地选不到合格梯 → picked=None 就 key_up 站桩 = 发呆(真机"跑跳没跳上去就发呆";
#       日志31次提前交棒仅1次真跳, 大多卡在这条收尾)。
#   改: 跑跳miss → _enter_ladder_fail_retry(now_ms,why): 停100ms→(ad<1 或 ad≤3且停稳)直跳;
#       否则朝梯微移≤3次→仍不符才 give_up 回主线。确定性、有轮次上限、不再站桩。
#       直跳(vert)满窗没后脑 维持原 _ladder_mm_realign 不动。
# 命中唯一串才改, 否则中止; 幂等。
import io

F = 'dt_main.py'
L = io.open(F, encoding='utf-8').read().split('\n')

if '马上进直跳保底序列' in '\n'.join(L):
    print('SKIP: 已修过(含新日志串), 未改动')
    raise SystemExit(0)

anchor = [i for i, l in enumerate(L)
          if 'return self._ladder_mm_realign(py, now_ms, ("跑跳满窗没后脑" if _is_run else "直跳满窗没后脑"))' in l]
assert len(anchor) == 1, '收尾return命中=%d(应1)' % len(anchor)
ret = anchor[0]

# 结构核对(0-based): L[ret] 是收尾 return realalign; 上面 _debug_log 因 % 换行占两行(12773+12774), _is_run 在 12772。
assert L[ret].strip().startswith('return self._ladder_mm_realign('), '收尾return行不符: %r' % L[ret]
assert '_is_run = getattr' in L[ret - 3], '_is_run 赋值不在 ret-3: %r' % L[ret-3]
assert '进校准' in L[ret - 2] and '_debug_log' in L[ret - 2], '收尾日志首行(%(在ret-2)不符: %r' % L[ret-2]
assert '_ladder_back_peak' in L[ret - 1], '收尾日志续行不在 ret-1: %r' % L[ret-1]

# 缩进取自 _is_run 那行
IS_RUN_LINE = L[ret - 3]
IND = IS_RUN_LINE[:len(IS_RUN_LINE) - len(IS_RUN_LINE.lstrip())]

# 替换 [ret-2 .. ret] (原 _debug_log 两行 + return realalign) 为分模式收尾; 保留 ret-3 的 _is_run 赋值
NEW = '\n'.join([
    IND + "# ★[2026-11-15 用户定稿·跨台/打怪上梯·检测优先] 跑跳没抓住【第一时间先测距离再决定】, 不是先移动:",
    IND + "#   旧收尾把跑跳满窗没后脑交给 _ladder_mm_realign→mm_goto→_ladder_mm_goto_tick, 而 goto_tick 一进去",
    IND + "#   就 _hold_toward_ladder 先朝梯走(移动优先); 半跳后人 Y 漂 → height_ok 连续不合格 → 拉黑重选 → 原地",
    IND + "#   选不到合格梯 → picked=None key_up 站桩 = 发呆(真机31次提前交棒仅1次真跳, 大多卡在此)。",
    IND + "#   改: 跑跳 miss → _enter_ladder_fail_retry(停100ms先测 ad=梯X-光点X→符合(ad<1 或 ad≤3且停稳)直跳;",
    IND + "#   否则朝梯微移60ms≤3次→仍不符才 give_up 回主线)。检测优先、有轮次上限、不再站桩。",
    IND + "#   跨台/打怪模式 _fall_home_target=None, 该序列本就允许(与 12748/绿线掉下同源)。直跳(vert)维持原 realalign 不动。",
    IND + "if _is_run:",
    IND + "    _debug_log('[爬梯·小地图] 跑跳%dms后没抓住(窗内峰值%.2f)→检测优先: 进 fail_retry 先停稳测ad再定直跳/微移' % (",
    IND + "        _el, getattr(self, '_ladder_back_peak', 0.0)))",
    IND + "    return self._enter_ladder_fail_retry(now_ms, why='跑跳满窗没后脑')",
    IND + "_debug_log('[爬梯·小地图] 直跳%dms后仍看不到后脑(窗内峰值%.2f)=没抓住,进校准' % (",
    IND + "    _el, getattr(self, '_ladder_back_peak', 0.0)))",
    IND + "return self._ladder_mm_realign(py, now_ms, '直跳满窗没后脑')",
])

io.open(F, 'w', encoding='utf-8', newline='\n').write('\n'.join(L[:ret - 2] + NEW.split('\n') + L[ret + 1:]))
print('OK: 行 %d..%d 收尾改为【跑跳miss→_enter_ladder_fail_retry(检测优先) / 直跳miss→realign不变】' % (ret - 1, ret + 1))
