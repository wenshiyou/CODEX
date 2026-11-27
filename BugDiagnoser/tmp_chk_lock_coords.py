import io, re
L = io.open('debug.log', encoding='utf-8', errors='replace').read().splitlines()
print('=== 锁定成功 (光点坐标) ===')
for i,l in enumerate(L):
    if '直接锁定梯id' in l or ('锁定梯id' in l and 'behavior' not in l):
        print('%5d | %s'%(i,l[:150]))
print()
print('=== 选不到梯 (光点坐标) 最后12条 ===')
fails=[(i,l) for i,l in enumerate(L) if '无合格录制梯' in l]
for i,l in fails[-12:]:
    print('%5d | %s'%(i,l[:150]))
print()
print('=== 锁后Y不合格 ===')
for i,l in enumerate(L):
    if '锁后Y不合格' in l:
        print('%5d | %s'%(i,l[:170]))
print()
print('=== 起跳行(人梯X差/光点) 全部 ===')
for i,l in enumerate(L):
    if '起跳' in l and ('人梯X差' in l or '光点' in l):
        print('%5d | %s'%(i,l[:150]))