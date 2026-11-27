import io, re
L = io.open('debug.log', encoding='utf-8', errors='replace').read().splitlines()
print('总行数', len(L))
# 关键信号词
kws = ['提前交棒','进梯子区','锁定梯id','直接锁定','无合格录制梯','选不到','锁后Y不合格','解锁重选',
       '起跳','跑跳','直跳','精对','微移','fail_retry','回主线','NOPICK','够不着','to_ladder','climbing',
       '放弃','拉黑','不在录制表']
cnt = {}
hits = []
for i, l in enumerate(L):
    for k in kws:
        if k in l:
            cnt[k] = cnt.get(k, 0) + 1
            hits.append((i, l))
            break
print('=== 各信号出现次数 ===')
for k in kws:
    if cnt.get(k):
        print('%4d  %s' % (cnt[k], k))
print('=== 最后 40 条命中(带行号) ===')
for i, l in hits[-40:]:
    print('%5d | %s' % (i, l[:150]))