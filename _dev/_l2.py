import io, re, collections
D = io.open('debug.log', encoding='utf-8', errors='replace').readlines()
c = collections.Counter()
last = {}
for i, l in enumerate(D):
    if '梯' in l and '动作时间线' not in l:
        k = re.sub(r'[\[(（].*', '', l.strip())[:60]
        c[k] += 1
        last[k] = (i + 1, l.strip()[:160])
for k, v in c.most_common(20):
    print(v, last[k][0], last[k][1])
