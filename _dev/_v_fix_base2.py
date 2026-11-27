# -*- coding: utf-8 -*-
"""事故修复(2026-11-23): 批2 提交 e6156b43 误用旧基线副本, 把别人已提交的
「刀I·战斗哨兵独立线程」109 行从 HEAD 删掉了。

本脚本重建正确基线并只叠加我的改动:
  正确基线 = commit 1b92ff98 的 dt_main.py  (= base + 我的批1 + 别人的刀I)
  提交内容 = 正确基线 + 我的批2 + 我的批3
做法: git show 拿 blob 原始字节直接落盘(不走 PowerShell 管道, 避免编码/换行被改),
      用 git rev-parse 与 git hash-object 双向校验字节一致, 再断言哨兵代码确实在里面。
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _v_apply_vision import EDITS, _apply   # noqa: E402

REPO = r'G:\DeskTools_src'
TARGET = os.path.join(REPO, '_dev', '_v_mine2_dtmain.py')
GOOD_BASE = '1b92ff98'


def _git(*args, binary=False):
    r = subprocess.run(['git', '-C', REPO] + list(args), capture_output=True)
    if r.returncode != 0:
        raise RuntimeError('git %s 失败: %s' % (' '.join(args), r.stderr.decode('utf-8', 'replace')))
    return r.stdout if binary else r.stdout.decode('utf-8', 'replace').strip()


def main():
    # 1) 字节级导出正确基线
    blob = _git('show', GOOD_BASE + ':dt_main.py', binary=True)
    with open(TARGET, 'wb') as f:
        f.write(blob)

    # 2) 校验: 落盘文件的对象号必须等于仓库里那个 blob 的号
    want = _git('rev-parse', GOOD_BASE + ':dt_main.py')
    got = _git('hash-object', TARGET)
    print('基线字节校验 want=%s got=%s ok=%s' % (want, got, want == got))
    assert want == got, '导出被改了字节, 中止'

    txt = blob.decode('utf-8')
    # 3) 断言别人的刀I 确实在基线里(这次事故就是把它删了)
    for key in ('_sn_thread', '_start_combat_sentinel', '_stop_combat_sentinel',
                '_sn_kill_pos', '_sn_frozen', '战斗哨兵线程已启动'):
        print('  基线含刀I 标志 %-26s : %s' % (key, key in txt))
        assert key in txt, '基线缺哨兵标志 %s, 中止' % key
    # 4) 断言我的批1 也已在基线里(1b92ff98 的父就是批1)
    print('  基线含批1 标志 lock_tol@_atk_mark_record : %s'
          % ('_ltx, _lty = combat_logic.lock_tol()' in txt))
    assert '_ltx, _lty = combat_logic.lock_tol()' in txt, '基线缺批1, 中止'
    print('  基线仍含死表显示读点(应为 False): %s'
          % ("for _fb in (getattr(self, '_monster_feature_all'" in txt))

    # 5) 只叠加我的批3
    #    (批2 经实测已被别人的 1b92ff98 顺手带进历史, 故此处不可重复应用, 重复会命中 0 次被断言挡下)
    for batch in ('3',):
        n = _apply(TARGET, EDITS[batch])
        print('已叠加批%s · %d 处' % (batch, n))

    # 6) L0
    r = subprocess.run([sys.executable, '-m', 'py_compile', TARGET], capture_output=True)
    print('py_compile 提交版 exit=%d' % r.returncode)
    if r.returncode != 0:
        print(r.stderr.decode('utf-8', 'replace')[:2000])
        return 1
    print('重建完成 ->', TARGET)
    return 0


if __name__ == '__main__':
    sys.exit(main())
