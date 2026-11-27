# -*- coding: utf-8 -*-
"""批5-6 实装: 让「攻击 对象=」这一条日志与画面同源(2026-11-23)。

起因(用户本轮口径): 「对像只能有血条, 伤害数字, 怪物, 和其他【写明是什么】」
  B5 已把画面四类闭合, 但扫行发现动作行仍是另一把尺:
    dt_main 44955 一带  "攻击 对象=%s" % self._atk_src_tag(t_cx, t_cy)
  _atk_src_tag 只看当贞三项证据(怪框/血条/伤害), 三者全无时返回 '无'
  → 真机日志里那 18 条「[动作] 攻击 对象=无」就是这么来的, 用户要查的那一刀仍然查不到。

改法(不动按键/判据, 只改这一条已有日志的对象名取数):
  取 _atk_mark_record 出手那一贞已经算好并钉在画面上的 what;
  为防"留痕失败时读到上一刀旧值"误导本刀, 用 t==now 严格确认这一笔确属本刀,
  不成立才退回原只读 _atk_src_tag —— 结论仍只在一处算(record), 日志与画面一字不差。
"""
import os
import subprocess
import sys

REPO = r'G:\DeskTools_src'
DEV = os.path.join(REPO, '_dev')
TARGET = 'dt_main.py'
SNAP_TAG = 'snap_vision_b5_before_20261123'

OLD = """                    self._ulog('动作', "攻击 对象=%s 坐标=(%d,%d)" % (
                        self._atk_src_tag(t_cx, t_cy),
                        int(t_cx), int(t_cy)),
                               key='act|atk|on', ttl_ms=0)"""

NEW = """                    # ★★[2026-11-23 批5-6 用户「对像只能有血条, 伤害数字, 怪物, 和其他【写明是什么】」]
                    #   同一条动作行、同一个意图(11-17 定稿「攻击对象写明白…唯一出手上报点, 原地扩展
                    #   "攻击"这条, 不另加行」), 只把对象名的取数换成出手那一贞【已算好并钉在画面上】的
                    #   what —— 画面与日志从此一字不差, 不再各算一套:
                    #   旧写法在此调 _atk_src_tag(只看当贞怪框/血条/伤害三项), 三项全无只能报"对象=无",
                    #   所以真机日志里那 18 条「攻击 对象=无」根本查不出打了什么(用户本轮要闭合的正是它)。
                    #   加 t==now 严格确认这一笔确属本刀(留痕若失败, 不许拿上一刀的旧值冒充本刀),
                    #   不成立才退回原只读函数。一个结论仍只在一处算(_atk_mark_record), UI 与日志都只读。
                    _am6 = getattr(self, '_atk_mark', None)
                    _wh6 = (str(_am6.get('what') or '')
                            if (_am6 and float(_am6.get('t', 0) or 0) == float(now)) else '')
                    self._ulog('动作', "攻击 对象=%s 坐标=(%d,%d)" % (
                        _wh6 or self._atk_src_tag(t_cx, t_cy),
                        int(t_cx), int(t_cy)),
                               key='act|atk|on', ttl_ms=0)"""

MINE = [
    ('批1 表源 YOLO', "for _fb in (getattr(self, '_raw_monsters', None) or []):"),
    ('批2 吸附并尺', "<= _ltx and abs(_mcy - int(lock[1])) <= _lty"),
    ('批3 血条直读', "for b in (getattr(self, '_vital_hp_boxes', None) or [])]"),
    ('批4 marks 断发', '                "marks": [],'),
    ('批5 what 四类已算', "'what': _what5"),
    ('批5 取消掐发', "_amk_age = (int(now_ms"),
]
THEIRS = [
    ('刀I 哨兵主循环', 'def _sn_loop'),
    ('刀I 启动函数', 'def _start_combat_sentinel'),
    ('红线 发键注入未动', 'self._inject_key(_avk, up=False, ext=_ext)'),
    ('红线 出手留痕调用行未动', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)'),
    ('红线 note_strike 未动', 'self._target_state.note_strike('),
    ('红线 先按攻击再松移动未动', "self._release_combat_move()   # 先按攻击再松移动"),
    ('红线 起手门委托未动', 'return _h.can_strike('),
]


def run(a):
    return subprocess.run(a, cwd=REPO, capture_output=True)


def must(a):
    r = run(a)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s\n%s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout


def eol_of(data):
    c = data.count(b'\r\n')
    l = data.count(b'\n') - c
    if c and l:
        raise SystemExit('中止: CRLF=%d LF=%d 混用, 不自动改行尾' % (c, l))
    return '\r\n' if c else '\n'


def main():
    head = must(['git', 'rev-parse', '--short', 'HEAD']).decode().strip()
    print('HEAD = %s   批5 改前快照 = %s' % (head, SNAP_TAG))
    fp = os.path.join(REPO, TARGET)
    with open(fp, 'rb') as f:
        raw = f.read()
    eol = eol_of(raw)
    if run(['git', 'diff', '--quiet', 'HEAD', '--', TARGET]).returncode != 0:
        raise SystemExit('中止: %s 含未提交改动(可能对方在写), 不就地改' % TARGET)
    h1 = must(['git', 'rev-parse', 'HEAD:%s' % TARGET]).decode().strip()
    tmp = os.path.join(DEV, '_v_hash_tmp.bin')
    open(tmp, 'wb').write(raw)
    h2 = must(['git', 'hash-object', '-w', tmp]).decode().strip()
    os.remove(tmp)
    print('%s 行尾=%s blob=%s 一致=%s' % (TARGET, 'CRLF' if eol == '\r\n' else 'LF',
                                          h1[:12], h1 == h2))
    assert h1 == h2, '中止: 工作区内容与 HEAD 不一致'
    body = raw.decode('utf-8')

    print('--- 我方前五处 + 对方代码/攻击链红线 ---')
    for name, needle in MINE + THEIRS:
        ok = needle in body
        print('  %-34s %s' % (name, ok))
        assert ok, '中止: 缺 %s' % name

    old_n, new_n = OLD.replace('\n', eol), NEW.replace('\n', eol)
    cnt = body.count(old_n)
    if cnt != 1:
        raise SystemExit('中止: 落点命中 %d 次(须 1), 不写文件' % cnt)
    assert "str(_am6.get('what') or '')" in new_n
    body = body.replace(old_n, new_n, 1)

    print('--- 改后反证 ---')
    post = [
        ('本刀优先用 record 算好的 what',
         '_wh6 or self._atk_src_tag(t_cx, t_cy),' in body),
        ('旧写法(首参直接 _atk_src_tag)消失',
         ('"攻击 对象=%s 坐标=(%d,%d)" % (' + eol +
          '                        self._atk_src_tag(t_cx, t_cy),') not in body),
        ('发键行为原文未变', 'self._inject_key(_avk, up=False, ext=_ext)' in body),
        ('出手留痕调用行原文未变',
         'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)' in body),
        ('群攻那条越界未改(仍只调旧只读函数)',
         "aoe_key, in_range, self._atk_src_tag(t_cx, t_cy)," in body),
    ]
    for name, ok in post:
        print('  %-46s %s' % (name, ok))
        assert ok, '中止: 反证不过 %s' % name

    data = body.encode('utf-8')
    with open(fp, 'wb') as f:
        f.write(data)
    cp = os.path.join(DEV, '_v_mine6_dt_main.py')
    with open(cp, 'wb') as f:
        f.write(data)
    assert open(cp, 'rb').read() == data
    rc = subprocess.run([sys.executable, '-m', 'py_compile', fp]).returncode
    print('写出 %s + 副本 _v_mine6_dt_main.py; py_compile exit=%d ★仅 L0' % (TARGET, rc))
    if rc:
        raise SystemExit('中止: 编译不过, 回滚 %s' % SNAP_TAG)
    print('批5-6 实装完成, 可提交')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
