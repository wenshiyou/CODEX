import io,re
L=io.open('combat_core.py',encoding='utf-8',errors='replace').read().splitlines()
def show(pat, n=0):
    for i,t in enumerate(L):
        if re.search(pat,t): print('%5d| %s' % (i+1, t.rstrip()[:118]))
print('--- 函数边界(_roam_feed_goal / def _feed_dest / feed 归位 / 切下层) ---')
show(r'^\s{4}def _roam_feed_goal|^\s{8}def _feed_dest|m\.feed\(.\u5faa\u5750\u6807., _rp|m\.feed\(.\u5faa\u5750\u6807.')
print('--- \u5224\u5c42\u5c3a: \u4e0b\u65b9\u53f0/\u0394y \u53e3\u5f84\u5b9a\u4e49 ---')
show(r'def _clear_lower_platform_point|CLEAR_LOWER|_dy >|dy >=|DESCEND_DY')
print('--- now_ms \u5728\u5f52\u4f4d\u5206\u652f\u662f\u5426\u53ef\u7528(\u542b\u51fd\u6570\u7b7e\u540d) ---')
show(r'def _roam_feed_goal')
