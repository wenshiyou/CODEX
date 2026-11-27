import io
L = io.open('debug.log', encoding='utf-8', errors='replace').read().splitlines()
# 30198(跑跳) -> 30890(放弃) 窗口, 只留有信息量的行(去掉纯TRACE刷屏)
lo, hi = 30190, 30895
skip = ['0-feed入口','1-tick入口','4-本段','2-算路','3-']
for i in range(lo, min(hi,len(L))):
    l = L[i]
    if any(s in l for s in skip):
        continue
    print('%5d | %s'%(i, l[:160]))