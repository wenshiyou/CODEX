# -*- coding: utf-8 -*-
"""批4 前置准备与实装(2026-11-23)。

流程固化(上一批事故换来的):
  1) 基线必须从 <最新HEAD> 字节级重导(git show, 不走 PowerShell 管道防转码), 并用
     git rev-parse <rev>:path 与 git hash-object <file> 双向校验字节一致。
  2) 基线里必须"同时"断言存在: 我的批1/2/3 + 对方最近的代码标志。
     缺任何一项说明基线选错, 立即中止 —— 这就是上批抹掉哨兵 109 行的直接防线。
  3) 替换一律整段唯一文本匹配 + 命中数断言(命中≠1 不写文件), 保持 CRLF。
  4) 双写: 工作区文件 与 提交副本; 提交只走提交副本, 工作区留给对方继续写。
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _v_apply_vision import EDITS, _apply   # noqa: E402

REPO = r'G:\DeskTools_src'
WORK = os.path.join(REPO, 'dt_main.py')
MINE = os.path.join(REPO, '_dev', '_v_mine4_dtmain.py')


def _git(*args, binary=False):
    r = subprocess.run(['git', '-C', REPO] + list(args), capture_output=True)
    if r.returncode != 0:
        raise RuntimeError('git %s 失败: %s' % (' '.join(args), r.stderr.decode('utf-8', 'replace')))
    return r.stdout if binary else r.stdout.decode('utf-8', 'replace').strip()


def main():
    head = _git('rev-parse', 'HEAD')
    print('最新 HEAD =', head[:8])

    # 1) 字节级重导基线
    blob = _git('show', 'HEAD:dt_main.py', binary=True)
    with open(MINE, 'wb') as f:
        f.write(blob)
    want = _git('rev-parse', 'HEAD:dt_main.py')
    got = _git('hash-object', MINE)
    print('基线字节校验 want=%s got=%s ok=%s' % (want[:12], got[:12], want == got))
    assert want == got, '[中止] 基线导出字节被改'

    txt = blob.decode('utf-8')

    # 2a) 我的三批必须都在(证明基线含我的成果, 不会把已完成的东西退回)
    mine_keys = [
        ("批1 表源已换 _raw_monsters", "for _fb in (getattr(self, '_raw_monsters', None) or []):"),
        ("批1 死表读点已无", "for _fb in (getattr(self, '_monster_feature_all'"),
        ("批2 吸附并尺", "if abs(_mcx - int(lock[0])) <= _ltx and abs(_mcy - int(lock[1])) <= _lty"),
        ("批2 绿红并尺", "int(lock[0])) <= _gfx"),
        ("批3 血条直读", "for b in (getattr(self, '_vital_hp_boxes', None) or [])]"),
        ("批1 _feat_sim_near 已删", "def _feat_sim_near"),
    ]
    print('--- 我方成果在基线内? ---')
    for name, key in mine_keys:
        present = key in txt
        need = not name.endswith('已无') and '已删' not in name
        print('  %-24s 出现=%s  %s' % (name, present, 'OK' if present == need else '异常'))
        assert present == need, '[中止] 基线缺少我方已完成改动: ' + name

    # 2b) 对方的代码必须都在(上批事故就是把它删了) —— 按【各自所属文件】校验, 不拿 dt_main 硬套
    other_keys_self = [
        ('刀I 哨兵字段 _sn_thread', '_sn_thread = None'),
        ('刀I 哨兵线程启动', 'def _start_combat_sentinel'),
        ('刀I 哨兵主循环', 'def _sn_loop'),
        ('刀I 门锁读快照 _sn_frozen', '_sn_frozen'),
    ]
    print('--- 对方代码在 dt_main 基线内? ---')
    for name, key in other_keys_self:
        print('  %-36s %s' % (name, key in txt))
        assert key in txt, '[中止] dt_main 基线缺对方代码, 选错基线: ' + name

    # 同一次 HEAD 快照里对方的其它文件也必须是我实装时看到的那份(防"基线只对新文件、旧文件回退")
    cross = [
        ('target_state.py', '刀J 判死只看伤害单源', 'not self._r_dmg'),
        # 断言取【现场真实文本】(847 行实为 30.0/35.0 带小数), 不照 commit message 的 (30, 35) 猜
        ('combat_core.py', '8821d2c0 巡游极限停距 30~35', 'stop_d = random.uniform(30.0, 35.0)'),
    ]
    print('--- 对方代码在其所属文件内?(同一 HEAD) ---')
    for fname, name, key in cross:
        body = _git('show', 'HEAD:' + fname, binary=True).decode('utf-8')
        print('  %-20s %-28s %s' % (fname, name, key in body))
        assert key in body, '[中止] HEAD 里 %s 缺 %s' % (fname, name)

    # 3) 批4 落点必须还在(未被人代做)
    old_key = '"marks": _rel(_cache.get("marks")),'
    print('--- 批4 落点现状: 未改=%s 已改=%s' % (old_key in txt, '"marks": [],' in txt))
    assert old_key in txt, '[中止] marks 出口已不是旧写法(可能已被别人代提交), 不动'

    # 4) 双写应用批4
    for p in (WORK, MINE):
        n = _apply(p, EDITS['4'])
        print('批4 已应用 %d 处 -> %s' % (n, p))

    # 5) L0
    for p in (WORK, MINE):
        r = subprocess.run([sys.executable, '-m', 'py_compile', p], capture_output=True)
        print('py_compile %s exit=%d' % (os.path.basename(p), r.returncode))
        if r.returncode != 0:
            print(r.stderr.decode('utf-8', 'replace')[:1500])
            return 1
    print('批4 实装完成, 可提交副本:', MINE)
    return 0


if __name__ == '__main__':
    sys.exit(main())
