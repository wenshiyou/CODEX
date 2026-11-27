# -*- coding: utf-8 -*-
"""批7b 纠偏: 撤掉我本轮在 dt_main 自造的那套显示计数, 改成直接消费现成结算出口。

来龙去脉(全部实测/代码实据, 非推断):
  1. logger_hub 最后一次提交是 a7a2c048(11-16 日志重构), 11-22 你拍板删的"空打连击计数+拉黑"
     根本没碰这套 → attack_beat / _whiff_streak / _atk_parts_ui 是 11-12 定稿、活到现在的机制。
  2. attack_beat 全工程唯一调用点 = dt_main.py:43532, 所在函数 _combat_tick(L43305, 每贞必过),
     所以各模式都在刷; debug.log 实测 [攻击结算]47 条 + [空打]29 条, 例:
       [空打] 空打 右边 人怪方向一致 对象是怪物 偏移x=+104 偏移y=-11 编号无 相似度0.90
     → 你要的「对象/相似度/方向/方向是否一致」四件事, 这一行现成文案全有。
  3. _whiff_streak = 连续无血伤窗计数(有血伤归零, logger_hub:792/818) → 就是「空打次数」;
     _atk_win['hit'] = 本 0.5 秒窗内(_rh or _rdmg)见血伤的帧数 → 是「血伤」不是纯伤害数字,
     所以列名写「血伤 N 次」, 与判据同步(规矩: 文案必须与判据一致)。
  4. 结论: 我 B7-1 自写的 _wf7/_dr7/_rl7 与 B7-2 下发四键 = 另起一套, 全部撤销;
     B7-1 里唯一非重复的 'sim'(_best5 已算好的出手贞最高分)也一并撤 —— 首页改用现成文案后无消费方,
     按「不留无用代码」清干净。dt_main 撤销后应与 HEAD 完全一致(用 blob 号硬验证)。

  5. home 的 build 是【模块级函数】(L334), _tick 里没有 self → 节流时刻用闭包列表, 不挂后端/不挂 loghub。
     home 从未 import logger_hub → 本笔也不新增 import, 只读它的公开数据
     (behavior_logs 的现成 msg + _atk_win/_whiff_streak 现成属性), UI 零判据计算。
"""
import os
import subprocess
import sys

REPO = r'G:\DeskTools_src'
DEV = os.path.join(REPO, '_dev')
PARENT = 'c56f0096'

# ── 撤销: 把 B7-1/B7-2 从我写的 new 换回 HEAD 原样(new→old) ──
REVERT = [
    ('RV-1 撤 record 自造计数', 'dt_main.py',
     # B7-1 我写的 new(整段) → 原 old
     """            # ★★[2026-11-23 批7 用户要字段「攻击对像:X 相似度X 空打次数 空打方向 方向是否一致」]
            #   仍然只在出手这一贞算完, UI 只读不判(一个结论只在一处算):
            #   相似度 sim = 上面【已算好的 _best5】(关联窗内最高 YOLO 分), 直接复用不再扫第二遍表;
            #     血条/伤害按 11-12 定稿本就没有分 → UI 侧那列显示占位 "-", 不硬造数值。
            #   空打次数 whiffN = 「在同一处连续空打第几刀」: 本刀关联窗内没框(_ids 空)→ 若落点与
            #     上一刀互为窗内同一点就 上一笔+1, 换地方从 1 重起; 只要打到框立刻清零。尺复用上面
            #     现成的 _ltx/_lty(lock_tol 唯一出口), 不新增常量、不引入跨帧状态机, 只读上一笔留痕。
            #     注: 旧的"空打连击计数+拉黑"机制 11-22 已由你拍板整套退役, 这里不是把它请回来,
            #     它只写显示字段, 不参与任何决策。
            _pv7 = getattr(self, '_atk_mark', None) or {}
            if _ids:
                _wf7 = 0
            else:
                _same7 = bool(_pv7) \\
                    and abs(int(cx) - int(_pv7.get('cx', 0) or 0)) <= _ltx \\
                    and abs(int(cy) - int(_pv7.get('cy', 0) or 0)) <= _lty
                _wf7 = (int(_pv7.get('whiffN', 0) or 0) + 1) if _same7 else 1
            # 方向 dir = 八方位唯一出口 _mon_dir(现成函数); 一致性 = logger_hub._dir_rel 现成函数,
            #   align 只喂 role_direction 模块的输出 value_cn —— 该模块 11-21 已封条, 外部只读,
            #   本模块绝不自行换算朝向(用户铁律)。返回值原样透传, 零换算。
            _dr7 = self._mon_dir(cx, cy, px, py)
            _rl7 = logger_hub._dir_rel(
                _dr7, str(getattr(getattr(self, '_role_dir', None), 'value_cn', '') or ''))
            self._atk_mark = {'cx': int(cx), 'cy': int(cy), 'n': len(_ids),
                              'ids': ",".join(_ids[:4]), 'dx': _dx5, 'dy': _dy5,
                              't': float(now),
                              'what': _what5,
                              'src': self._atk_src_tag(cx, cy),
                              'monN': len(_mon5), 'hpN': len(_hp5), 'dmgN': len(_dmg5),
                              'locked': _lock5,
                              'sim': float(_best5), 'whiffN': int(_wf7),
                              'dir': str(_dr7 or ''), 'dir_rel': str(_rl7 or '')}""",
     """            self._atk_mark = {'cx': int(cx), 'cy': int(cy), 'n': len(_ids),
                              'ids': ",".join(_ids[:4]), 'dx': _dx5, 'dy': _dy5,
                              't': float(now),
                              'what': _what5,
                              'src': self._atk_src_tag(cx, cy),
                              'monN': len(_mon5), 'hpN': len(_hp5), 'dmgN': len(_dmg5),
                              'locked': _lock5}"""),
    ('RV-2 撤 payload 四键下发', 'dt_main.py',
     """                              'locked': bool(_amk2.get('locked')),
                              'age_ms': _amk_age,
                              # ★[2026-11-23 批7] 首页小地图下方那排字要的四项(后端出手贞已算好)
                              'sim': float(_amk2.get('sim', 0.0) or 0.0),
                              'whiffN': int(_amk2.get('whiffN', 0) or 0),
                              'dir': str(_amk2.get('dir') or ''),
                              'dir_rel': str(_amk2.get('dir_rel') or '')}""",
     """                              'locked': bool(_amk2.get('locked')),
                              'age_ms': _amk_age}"""),
]

# ── 重做 home: 显示现成结算文案 + 次数(0.5 秒一刷) ──
REWORK = [
    ('RW-1 home 占位与节流变量', 'ui_pages/home.py',
     """    # ★★[2026-11-23 批7 用户「把这一排字放在首页的小地图下面的空白处」「如果小地图放大,
    #   这个字也跟着下移, 不要重叠在小地图上」]
    #   做法=插进【body 布局流】里 prev 的下一格: 位置由布局管, 预览框将来变大它必然被顶下去,
    #   结构上不可能压住小地图(不用 setGeometry/父子叠放等绝对定位)。
    #   只读后端出手那一贞算好的现成值(_atk_mark: what/sim/whiffN/dir/dir_rel), UI 不重算判据;
    #   字号走页面统一 label 工厂, 不在此处单独设(避免第二处字号落点)。
    lab_atk = label(u"攻击对象 -    相似度 -    空打 - 次\\n空打方向 -    方向是否一致 -", "label")
    lab_atk.setWordWrap(True)          # 万一字号/宽度变化导致放不下: 换行, 绝不缩控件
    body.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)""",
     """    # ★★[2026-11-23 批7 用户「把这一排字放在首页的小地图下面的空白处」「小地图放大这字也跟着
    #   下移, 不要重叠在小地图上」+ 批7b「你都看下 不要另起一套」]
    #   ①位置: 插进 body【布局流】里 prev 的下一格 → 由布局管位置, 预览框变大它必被顶下去,
    #     结构上不可能压住小地图(不用 setGeometry / 父子叠放这类绝对定位)。
    #   ②内容: 【不在本模块拼字段、不算判据】, 直接显示 logger_hub 攻击结算的面板文案
    #     (_atk_parts_ui 11-13 定稿的精简行, 与 debug.log 同源同行族: 开头是「空打/正常攻击」,
    #     自带 方位 / 向一致或相反 / 对象(怪·血条·伤害) / 似0.90) + 追加一个次数列。
    #     → 你要的「攻击对像/相似度/空打方向/方向是否一致」四件事全是现成的, 不另起一套。
    #   ③占位: 没结算过就一直是 "-", 不猜不编。
    lab_atk = label(u"攻击结算 -", "label")
    lab_atk.setWordWrap(True)          # 放不下就换行, 绝不缩控件(用户 11-12 铁律)
    body.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)
    # 0.5 秒一刷的时间戳, 只给这行显示用。build 是模块级函数(本文件 L334), _tick 里没有 self,
    # 所以放闭包列表 —— 不挂到后端实例、不挂到 loghub, 免得给别人对象添字段。
    _line_t = [0.0]"""),
    ('RW-2 home 刷新改读现成结算行', 'ui_pages/home.py',
     """        # ★[2026-11-23 批7] 小地图下方"出手对象"一行 —— 挂在同一个 100ms 节拍上,
        #   不新建第二个 QTimer(机制唯一)。全程 try: PyQt6 槽抛异常=qFatal 闪退且无痕迹
        #   (本页 _sync_bound_ui 同一教训)。没出过手=显示占位"-"，不猜不编。
        #   口径取舍: 「攻击对象」列原样透传后端 what(怪物分支本身就带分, 如 怪物0.88),
        #     这样画面用词与动作日志「攻击 对象=」保持一字不差(批5-6 定的同源口径);
        #     「相似度」列再把同一个值单独给一遍, 血条/伤害没有分 → 占位"-", 不硬造。
        try:
            _m7 = getattr(rec, '_atk_mark', None)
            if isinstance(_m7, dict):
                _w7 = str(_m7.get('what') or u'')
                _s7 = _m7.get('sim', 0.0) or 0.0
                lab_atk.setText(u"攻击对象 %s    相似度 %s    空打 %d 次\\n"
                                u"空打方向 %s    方向是否一致 %s" % (
                                    _w7 or u'-',
                                    (u'%.2f' % float(_s7)) if _w7.startswith(u'怪物') and _s7 > 0 else u'-',
                                    int(_m7.get('whiffN', 0) or 0),
                                    str(_m7.get('dir') or u'-') or u'-',
                                    str(_m7.get('dir_rel') or u'') or u'-'))
        except Exception:
            pass""",
     """        # ★[2026-11-23 批7b] 小地图下方"攻击结算"一行: 显示 logger_hub 现成结算文案 + 次数列。
        #   刷新节拍 = 0.5 秒(与结算窗 ATK_WIN_MS=500 同尺, 用户「每0.5秒刷新一次统计」),
        #   挂在首页【现成 100ms 节拍 _tick】上做时间门, 不新建第二个 QTimer(机制唯一)。
        #   全程 try: PyQt6 槽里抛异常=qFatal 直接闪退且不留痕迹(本页 _sync_bound_ui 同一教训)。
        #   数据全是读现成值, UI 零判据计算:
        #     文案   = behavior_logs 里最近一条以「空打/正常攻击」开头的 msg(就是日志那行)
        #     空打次数 = _whiff_streak(连续无血伤窗数, 见血伤自动归零 —— 既有机制, 我没新造)
        #     血伤次数 = _atk_win['hit'](本窗 _rh or _rdmg 见血伤的帧数) —— 口径含血条,
        #               所以列名【如实写"血伤"不写"伤害"】, 文案与判据同步是硬规矩。
        #   空打>0 显示空打次数, 归零(=刚见血伤)才显示血伤次数: 正是你要的「空打没有时这位置写伤害」。
        try:
            _now7 = time.time()
            if _now7 - _line_t[0] >= 0.5:
                _line_t[0] = _now7
                _lh7 = getattr(rec, '_loghub', None)
                _bh7 = list(getattr(_lh7, 'behavior_logs', None) or [])
                _txt7 = u''
                for _e7 in reversed(_bh7[-12:]):
                    _m7 = str(_e7.get('msg') or '') if isinstance(_e7, dict) else ''
                    if _m7.startswith(u'空打') or _m7.startswith(u'正常攻击'):
                        _txt7 = _m7
                        break
                if _txt7:
                    _st7 = int(getattr(_lh7, '_whiff_streak', 0) or 0)
                    if _st7 > 0:
                        _txt7 += u"  空打 %d 次" % _st7
                    else:
                        _aw7 = getattr(_lh7, '_atk_win', None) or {}
                        _txt7 += u"  血伤 %d 次" % int(_aw7.get('hit', 0) or 0)
                    lab_atk.setText(_txt7)
        except Exception:
            pass"""),
]

FILES = ('dt_main.py', 'ui_pages/home.py')
KEEP = ['_v_mine7_fight.py']   # fight.py 的 B7-3 撤框保留, 不重做


def run(a):
    return subprocess.run(a, cwd=REPO, capture_output=True)


def must(a):
    r = run(a)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s\n%s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout


def eol_of(data, path):
    c, l = data.count(b'\r\n'), data.count(b'\n') - data.count(b'\r\n')
    if c and l:
        raise SystemExit('中止: %s 行尾混用 CRLF=%d LF=%d' % (path, c, l))
    return '\r\n' if c else '\n'


def oid_of(raw):
    p = os.path.join(DEV, '_v_hash_tmp.bin')
    with open(p, 'wb') as f:
        f.write(raw)
    o = must(['git', 'hash-object', '-w', p]).decode().strip()
    os.remove(p)
    return o


def main():
    print('HEAD=%s 父=%s 同一条=%s' % (
        must(['git', 'rev-parse', 'HEAD']).decode().strip()[:7], PARENT[:7],
        must(['git', 'rev-parse', 'HEAD']).decode().strip() ==
        must(['git', 'rev-parse', PARENT]).decode().strip()))

    # 载入两份基线: 工作区(含批7 未提交改动) 与 副本(HEAD+批7, 待撤销)
    W, C, E = {}, {}, {}
    for path in FILES:
        fp = os.path.join(REPO, path.replace('/', os.sep))
        with open(fp, 'rb') as f:
            raw = f.read()
        W[path], E[path] = raw.decode('utf-8'), eol_of(raw, path)
        cp = os.path.join(DEV, '_v_mine7_%s' % os.path.basename(path))
        with open(cp, 'rb') as f:
            Craw = f.read()
        C[path] = (Craw.decode('utf-8'), eol_of(Craw, cp))
        print('%-20s 工作区eol=%s 副本eol=%s' % (path, 'CRLF' if E[path] == '\r\n' else 'LF',
                                               'CRLF' if C[path][1] == '\r\n' else 'LF'))

    def apply(tag, path, old, new, slot):
        eol = E[path] if slot is W else C[path][1]
        o, n = old.replace('\n', eol), new.replace('\n', eol)
        body = slot[path] if slot is W else slot[path][0]
        cnt = body.count(o)
        if cnt != 1:
            raise SystemExit('中止: [%s] 在 %s(%s) 命中 %d 次(须 1)'
                             % (tag, path, '工作区' if slot is W else '副本', cnt))
        if slot is W:
            slot[path] = body.replace(o, n, 1)
        else:
            slot[path] = (body.replace(o, n, 1), eol)
        print('已应用 %s (%s)' % (tag, path))

    print('--- 撤销 dt_main(工作区+副本), 让后端回到 HEAD 原样 ---')
    for tag, path, new_txt, old_txt in REVERT:      # 注意: new→old 反向
        apply(tag, path, new_txt, old_txt, W)
        apply(tag + '/副本', path, new_txt, old_txt, C)

    print('--- 重做 home(工作区+副本) ---')
    for tag, path, old, new in REWORK:
        apply(tag, path, old, new, W)
        apply(tag + '/副本', path, old, new, C)

    print('\n--- 硬验证 ---')
    w_dt, c_dt = W['dt_main.py'], C['dt_main.py'][0]
    head_dt = must(['git', 'show', 'HEAD:dt_main.py']).decode('utf-8')
    # 副本必须【逐字等于】HEAD → 证明后端一行没动、也没带对方的东西
    same = c_dt == head_dt
    print('  dt_main 副本 == HEAD 逐字一致: %s' % same)
    assert same, '中止: 撤销后 dt_main 副本仍与 HEAD 有差异'
    # 工作区 = HEAD + 对方未提交改动(应只有对方那几处, 不含我的任何新代码)
    for junk in ('_wf7', '_dr7', '_rl7', '_same7', '_pv7', "'whiffN'", "'dir_rel'", "'sim': float"):
        assert junk not in w_dt, '中止: 工作区仍残留我本轮代码 %s' % junk
    print('  工作区 dt_main 已无本轮自造字段(8 项残留检查全过): True')
    assert 'COMBAT_FAR_RANGE = 1300' in w_dt
    print('  对方既有行仍在工作区: True')

    import difflib
    hl, wl = head_dt.splitlines(), w_dt.splitlines()
    hunks = [op for op in difflib.SequenceMatcher(None, hl, wl, autojunk=False).get_opcodes()
             if op[0] != 'equal']
    print('  工作区 dt_main 相对 HEAD 的变更块数(应=对方未提交的那几处): %d' % len(hunks))
    for tag, i1, i2, j1, j2 in hunks:
        print('     [%-7s] HEAD L%d-%d -> 工作区L%d-%d  %s'
              % (tag, i1 + 1, i2, j1 + 1, j2,
                 ' | '.join(x.strip()[:48] for x in wl[j1:j2 + 2][:2])[:104]))

    hw = W['ui_pages/home.py']
    hc = C['ui_pages/home.py'][0]
    for name, ok in (
            ('home 占位 label 在', 'lab_atk = label(u"攻击结算 -", "label")' in hw),
            ('home 节流变量用闭包列表', '_line_t = [0.0]' in hw),
            ('home 未 import logger_hub(零新增依赖)',
             '\nimport logger_hub' not in hw and 'from logger_hub' not in hw),
            ('home 读现成 behavior_logs 文案', "behavior_logs', None) or []" in hw),
            ('home 空打次数取 _whiff_streak 现成属性', "'_whiff_streak', 0) or 0)" in hw),
            ('home 血伤次数取 _atk_win[hit]', "_aw7.get('hit', 0) or 0" in hw),
            ('home 已不再读 _atk_mark 自造字段', "_atk_mark" not in hw.split('T2 小地图刷新')[1]),
            ('home 0.5 秒节流门在', '_now7 - _line_t[0] >= 0.5' in hw),
            ('副本同稿一致', hw.replace('\r\n', '\n') == hc.replace('\r\n', '\n'))):
        print('  %-38s %s' % (name, ok))
        assert ok, '中止: 反证不过 %s' % name

    print('\n--- 落盘(工作区保留对方未提交行 / 副本只带我改动) ---')
    for path in FILES:
        fp = os.path.join(REPO, path.replace('/', os.sep))
        with open(fp, 'wb') as f:
            f.write(W[path].encode('utf-8'))
        cp = os.path.join(DEV, '_v_mine7_%s' % os.path.basename(path))
        with open(cp, 'wb') as f:
            f.write(C[path][0].encode('utf-8'))
        print('  %-20s 工作区blob=%s 副本blob=%s' % (path, oid_of(W[path].encode('utf-8'))[:10],
                                                  oid_of(C[path][0].encode('utf-8'))[:10]))
        assert run([sys.executable, '-m', 'py_compile', fp]).returncode == 0, '编译不过 %s' % path
        assert run([sys.executable, '-m', 'py_compile', cp]).returncode == 0, '副本编译不过'
        print('    py_compile OK (L0)')
    print('\n批7b 完成: dt_main 副本==HEAD(后端零改动), 提交只需 fight.py + home.py 两个文件')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
