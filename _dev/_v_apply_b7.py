# -*- coding: utf-8 -*-
"""批7 实装: 出手对象那排字从视觉窗挪到首页小地图预览框【正下方】(2026-11-23 用户拍板)。

用户口径链:
  「只要字 把这一排字放在这里吧, 首页的 小地图下面的空白处」
  「放在小地图下面, 如果小地图放大, 这个字也跟着下移, 不要重叠在小地图上」
  字段: 「攻击对像:X  相似度X  空打次数  空打方向  方向是否一致」

要点:
  - 用 body.addWidget 插进【布局流】(预览框 prev 之后), 由 Qt 布局自动顶开 → 结构上不可能重叠,
    预览框将来若放大, 这行字必然随之下移。不用 setGeometry/overlay 等绝对定位。
  - 刷新复用首页现成 100ms 节拍 _tick(1352), 不新建第二个 QTimer。
  - 撤掉批5 画在实时视觉窗里的那个框+十字+两行字(用户嫌"绿框一直显示"就是它)。
  - 四个新字段全在后端出手那一贞算好(结论只算一处), UI 只读:
      sim     = 关联窗内最高 YOLO 分(血条/伤害按 11-12 定稿不填)
      whiffN  = 在同一处连续空打第几刀(尺=同一个 lock_tol(); 打到框即清零; 换地方从1重起)
      dir     = 八方位唯一出口 _mon_dir
      dir_rel = logger_hub._dir_rel(dir, role_direction.value_cn) —— 只读角色方向模块输出,
                绝不自行换算朝向(用户铁律 + role_direction 11-21 已封条)
  - dt_main.py 工作区含对方 2 行未提交改动(22/1417 区) → 双写: 就地替换保留他的行;
    提交副本从 HEAD 派生, 只带我自己的段。写入前再校验工作区未被中途改动。
"""
import os
import subprocess
import sys

REPO = r'G:\DeskTools_src'
DEV = os.path.join(REPO, '_dev')
SNAP_TAG = 'snap_vision_b7_before_20261123'
FILES = ('dt_main.py', 'ui_pages/fight.py', 'ui_pages/home.py')

REPL = [
    # ---- 后端: 出手那一贞补四个字段 ----
    ('B7-1 record 补 sim/whiffN/dir/dir_rel', 'dt_main.py',
     """            self._atk_mark = {'cx': int(cx), 'cy': int(cy), 'n': len(_ids),
                              'ids': ",".join(_ids[:4]), 'dx': _dx5, 'dy': _dy5,
                              't': float(now),
                              'what': _what5,
                              'src': self._atk_src_tag(cx, cy),
                              'monN': len(_mon5), 'hpN': len(_hp5), 'dmgN': len(_dmg5),
                              'locked': _lock5}""",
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
     ["'sim': float(_best5), 'whiffN': int(_wf7)"]),

    # ---- 后端: 下发这四个字段 ----
    ('B7-2 payload 下发新字段', 'dt_main.py',
     """                              'locked': bool(_amk2.get('locked')),
                              'age_ms': _amk_age}""",
     """                              'locked': bool(_amk2.get('locked')),
                              'age_ms': _amk_age,
                              # ★[2026-11-23 批7] 首页小地图下方那排字要的四项(后端出手贞已算好)
                              'sim': float(_amk2.get('sim', 0.0) or 0.0),
                              'whiffN': int(_amk2.get('whiffN', 0) or 0),
                              'dir': str(_amk2.get('dir') or ''),
                              'dir_rel': str(_amk2.get('dir_rel') or '')}""",
     ["'dir_rel': str(_amk2.get('dir_rel') or '')}"]),

    # ---- 撤掉视觉窗里画在打怪位置上的框(用户: 绿框一直显示是什么玩意) ----
    ('B7-3 视觉窗撤框', 'ui_pages/fight.py',
     """                # ★★[2026-11-23 批5 用户「只要打的对像, 空打的也算, 都要显示出来」
                #   「不想看到有哪一次空打, 找不到对像是什么的, 显示不出来的」]
                #   这段原本画的是「空打点(原地连打5次)」红叉: 11-13 被你令关掉(_es=None 写死),
                #   且它引用的 empty_spot / lock_tids 后端早在 11-22 随拉黑机制整套退役 → 死分支。
                #   这里【复用这条现成绘制出口】, 数据源换成后端出手留痕 atk_mark, 语义改为
                #   「上一刀打的是谁」, 于是同时解决 R2(视觉窗从没画过出手点) 与 R3(本段位置
                #   本就在上面 if _lk 之外, 不挂锁 → 锁解除、怪表清空后它照样钉在画面,
                #   直到下一刀覆盖), 空打也照画并标「(空打)」。
                #   文字只读后端出手那贞算好的现成值(what/n/monN/hpN/dmgN/locked/age_ms),
                #   UI 不重算任何判据; 配色沿用本页既有对象语言; 框尺寸沿用原 48x72 口径不动,
                #   两行字写在框上/下沿外侧(不挤框内、不裁字, 用户 11-12 铁律)。
                _am5 = p.get("atk_mark")
                if isinstance(_am5, dict):
                    _ax5 = int(_am5.get("cx", 0) or 0) * _kx
                    _ay5 = int(_am5.get("cy", 0) or 0) * _ky
                    _n5 = int(_am5.get("n", 0) or 0)
                    _what5 = str(_am5.get("what") or u"")
                    if _what5.startswith(u"怪物"):
                        _c5 = QColor(0, 230, 90)
                    elif _what5.startswith(u"血条"):
                        _c5 = QColor(255, 150, 0)
                    elif _what5.startswith(u"伤害"):
                        _c5 = QColor(80, 190, 240)
                    else:
                        _c5 = QColor(255, 80, 80)
                    _ew, _eh = max(20, int(48 * _kx)), max(30, int(72 * _ky))
                    _ex1, _ey1 = int(_ax5 - _ew // 2), int(_ay5 - _eh // 2)
                    pt.setBrush(Qt.BrushStyle.NoBrush)
                    pt.setPen(QPen(_c5, 2))
                    pt.drawRect(_ex1, _ey1, _ew, _eh)
                    # 出手那一针: 打的精确就是这个点, 与「当贞还剩不剩框」无关, 所以永不消失
                    pt.setPen(QPen(_c5, 1))
                    pt.drawLine(int(_ax5) - 6, int(_ay5), int(_ax5) + 6, int(_ay5))
                    pt.drawLine(int(_ax5), int(_ay5) - 6, int(_ax5), int(_ay5) + 6)
                    _age5 = _am5.get("age_ms")
                    _t1 = u"这刀 %s%s" % (_what5, u"(空打)" if _n5 == 0 else u"")
                    _t2 = u"框%d 怪%d 血%d 伤%d%s%s" % (
                        _n5, int(_am5.get("monN", 0) or 0),
                        int(_am5.get("hpN", 0) or 0), int(_am5.get("dmgN", 0) or 0),
                        u"" if bool(_am5.get("locked")) else u" 无锁",
                        (u" %.1fs前" % (max(0, int(_age5)) / 1000.0))
                        if _age5 is not None else u"")

                    def _txt5(_ty, _tt, _tc):
                        pt.setPen(QPen(QColor(0, 0, 0), 1))
                        for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                            pt.drawText(_ex1 + _ddx, int(_ty) + _ddy, _tt)
                        pt.setPen(QPen(_tc, 1))
                        pt.drawText(_ex1, int(_ty), _tt)

                    _txt5(max(12, _ey1 - 4), _t1, _c5)
                    _txt5(_ey1 + _eh + 12, _t2, QColor(235, 235, 235))""",
     """                # ★★[2026-11-23 批7 用户「有个绿框一直显示, 叫这刀的, 是什么玩意」
                #   「只要字 把这一排字放在这里吧, 首页的 小地图下面的空白处」]
                #   批5 把出手对象画在本窗打怪位置上的那段(48x72 框+十字+两行字)整段删除:
                #   它常驻不消失, 挂在画面里容易被当成"多出来的怪" —— 用户实际反馈就是这句。
                #   数据没丢: 出手留痕 atk_mark 仍在后端, 现改由【首页小地图预览框正下方】一行
                #   文字呈现(ui_pages/home.py B7-4/5), 字段=攻击对象/相似度/空打次数/空打方向/
                #   方向是否一致。本窗只保留原有的锁框(对象名/空打/锁定N 那套)不动。
                #   顺带说明: 批5 解决 R2/R3 的"必须看得见每一刀"这条继续成立, 只是换了显示位置。""",
     ["批7 用户「有个绿框一直显示"]),

    # ---- 首页: 预览框正下方插一行字(布局流, 自动跟随下移) ----
    ('B7-4 home 预览框下方加字', 'ui_pages/home.py',
     """    prev.setFixedSize(415, 200)
    body.addWidget(prev, 0, Qt.AlignmentFlag.AlignTop)   # 卡片在编辑态变高时预览贴顶,不跟着拉伸""",
     """    prev.setFixedSize(415, 200)
    body.addWidget(prev, 0, Qt.AlignmentFlag.AlignTop)   # 卡片在编辑态变高时预览贴顶,不跟着拉伸

    # ★★[2026-11-23 批7 用户「把这一排字放在首页的小地图下面的空白处」「如果小地图放大,
    #   这个字也跟着下移, 不要重叠在小地图上」]
    #   做法=插进【body 布局流】里 prev 的下一格: 位置由布局管, 预览框将来变大它必然被顶下去,
    #   结构上不可能压住小地图(不用 setGeometry/父子叠放等绝对定位)。
    #   只读后端出手那一贞算好的现成值(_atk_mark: what/sim/whiffN/dir/dir_rel), UI 不重算判据;
    #   字号走页面统一 label 工厂, 不在此处单独设(避免第二处字号落点)。
    lab_atk = label(u"攻击对象 -    相似度 -    空打 - 次\\n空打方向 -    方向是否一致 -", "label")
    lab_atk.setWordWrap(True)          # 万一字号/宽度变化导致放不下: 换行, 绝不缩控件
    body.addWidget(lab_atk, 0, Qt.AlignmentFlag.AlignTop)""",
     ["lab_atk = label("]),

    # ---- 首页: 复用现成 100ms 节拍刷新这行字 ----
    ('B7-5 home 复用 _tick 刷新', 'ui_pages/home.py',
     """    # T2 小地图刷新
    def _tick():
        # 光点已由 tick_minimap 按老面板画法(红十字+红实心点)画进预览图,数据源=后端 _player_map_pos
        tick_minimap(mm, rec)""",
     """    # T2 小地图刷新
    def _tick():
        # 光点已由 tick_minimap 按老面板画法(红十字+红实心点)画进预览图,数据源=后端 _player_map_pos
        tick_minimap(mm, rec)
        # ★[2026-11-23 批7] 小地图下方"出手对象"一行 —— 挂在同一个 100ms 节拍上,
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
     ["lab_atk.setText("]),
]

MINE = [
    ('dt_main.py', '批5 what 四类', "'what': _what5"),
    ('dt_main.py', '批5 取消掐发', "_amk_age = (int(now_ms"),
    ('dt_main.py', '批4 marks 断发', '                "marks": [],'),
    ('dt_main.py', '批3 血条直读', "for b in (getattr(self, '_vital_hp_boxes', None) or [])]"),
    ('dt_main.py', '批5-6 日志同源', '_wh6 or self._atk_src_tag(t_cx, t_cy),'),
    ('ui_pages/fight.py', '批5 UI 常驻段(将被撤)', '_am5 = p.get("atk_mark")'),
    ('ui_pages/fight.py', '批1 UI 颜色只认 lock_feat', '_lf = bool(p.get("lock_feat"))'),
    ('ui_pages/home.py', '首页预览框钉死尺寸(锚点)', 'prev.setFixedSize(415, 200)'),
    ('ui_pages/home.py', '首页 100ms 节拍(锚点)', 'tick_minimap(mm, rec)'),
]
THEIRS = [
    ('dt_main.py', '刀I 哨兵主循环', 'def _sn_loop'),
    ('dt_main.py', '红线 发键注入', 'self._inject_key(_avk, up=False, ext=_ext)'),
    ('dt_main.py', '红线 出手留痕调用', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)'),
    ('dt_main.py', '红线 判死锚', 'self._target_state.note_strike('),
    ('target_state.py', '刀J 判死只看伤害', 'not self._r_dmg'),
    ('combat_core.py', '巡游极限停距', 'stop_d = random.uniform(30.0, 35.0)'),
    ('monster_pipeline.py', '663118e0 两贞准入改贞号(对方新刀)', '_prev_seq'),
]


def run(a):
    return subprocess.run(a, cwd=REPO, capture_output=True)


def must(a):
    r = run(a)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s\n%s' % (a, r.stderr.decode('utf-8', 'replace')))
    return r.stdout


def eol_of(data, path):
    c = data.count(b'\r\n')
    l = data.count(b'\n') - c
    if c and l:
        raise SystemExit('中止: %s 行尾混用 CRLF=%d LF=%d, 不自动改' % (path, c, l))
    return '\r\n' if c else '\n'


def blob_of(data):
    p = os.path.join(DEV, '_v_hash_tmp.bin')
    with open(p, 'wb') as f:
        f.write(data)
    oid = must(['git', 'hash-object', '-w', p]).decode().strip()
    os.remove(p)
    return oid


def main():
    head = must(['git', 'rev-parse', '--short', 'HEAD']).decode().strip()
    tagt = must(['git', 'rev-list', '-n1', SNAP_TAG]).decode().strip()
    print('HEAD = %s   快照 %s -> %s   指向当前HEAD=%s'
          % (head, SNAP_TAG, tagt[:7], tagt == must(['git', 'rev-parse', 'HEAD']).decode().strip()))
    if tagt != must(['git', 'rev-parse', 'HEAD']).decode().strip():
        raise SystemExit('中止: 快照 tag 不指向当前 HEAD(打完快照后历史又推进了), 需重打快照')

    print('--- 我方前批 + 对方代码(含对方 663118e0 新刀) 基线核验 ---')
    for path, name, needle in MINE + THEIRS:
        body = must(['git', 'show', 'HEAD:%s' % path]).decode('utf-8')
        ok = needle in body
        print('  %-30s %-26s %s' % (path, name, ok))
        assert ok, '中止: 基线缺 %s (%s)' % (name, path)

    work, headb, weol, heol, orig = {}, {}, {}, {}, {}
    for path in FILES:
        fp = os.path.join(REPO, path.replace('/', os.sep))
        with open(fp, 'rb') as f:
            raw = f.read()
        work[path] = raw.decode('utf-8')
        headb[path] = must(['git', 'show', 'HEAD:%s' % path]).decode('utf-8')
        weol[path], heol[path] = eol_of(raw, path), eol_of(headb[path].encode('utf-8'), path)
        orig[path] = work[path]
        print('%-22s 工作区行尾=%s HEAD行尾=%s 工作区含对方未提交改动=%s'
              % (path, 'CRLF' if weol[path] == '\r\n' else 'LF',
                 'CRLF' if heol[path] == '\r\n' else 'LF',
                 '是(走双写, 保留他的行)' if work[path] != headb[path] else '否'))

    for tag, path, old, new, feats in REPL:
        # 每份基线按【各自的行尾】归一: dt_main/fight/home 的工作区是 CRLF,
        # 而 git show 出来的 HEAD blob 是 LF(仓库 autocrlf=true) —— 混用必然 0 命中。
        for kind, body, eol in (('工作区', work, weol[path]), ('HEAD', headb, heol[path])):
            o, n = old.replace('\n', eol), new.replace('\n', eol)
            cnt = body[path].count(o)
            if cnt != 1:
                raise SystemExit('中止: [%s] 在 %s(%s) 命中 %d 次(须 1), 不写文件'
                                 % (tag, path, kind, cnt))
            body[path] = body[path].replace(o, n, 1)
        for feat in feats:
            for eol in (weol[path], heol[path]):
                assert norm_feat(feat, eol) in new.replace('\n', eol), \
                    '中止: [%s] 新文本缺特征 %s' % (tag, feat)
        print('已应用 %s  (工作区eol=%s / HEADeol=%s)'
              % (tag, 'CRLF' if weol[path] == '\r\n' else 'LF',
                 'CRLF' if heol[path] == '\r\n' else 'LF'))

    print('--- 改后反证 ---')
    dw, dh = work['dt_main.py'], headb['dt_main.py']
    fw, fh = work['ui_pages/fight.py'], headb['ui_pages/fight.py']
    hw, hh = work['ui_pages/home.py'], headb['ui_pages/home.py']
    post = [
        ('视觉窗内已无出手框绘制', 'p.get("atk_mark")' not in fw and 'p.get("atk_mark")' not in fh),
        ('视觉窗内无 48x72 那套变量', '_ax5 = int(_am5.get("cx"' not in fw),
        ('首页已插入布局流的一行字', 'body.addWidget(lab_atk' in hw and 'body.addWidget(lab_atk' in hh),
        ('首页刷新挂在既有 _tick 内', 'lab_atk.setText(' in hw and 'lab_atk.setText(' in hh),
        ('未新建第二个 QTimer 刷这行字', hw.count('QTimer(page)') == hh.count('QTimer(page)')),
        ('后端四字段已进留痕', "'sim': float(_best5), 'whiffN': int(_wf7)" in dw),
        ('后端四字段已下发', "'dir_rel': str(_amk2.get('dir_rel') or '')}" in dw),
        ('相似度复用现成 _best5 未重复扫表', '_best7' not in dw and "float(_fb5[4])" in dw),
        ('朝向只读 role_direction 输出', "getattr(self, '_role_dir', None), 'value_cn'" in dw),
        ('方位仍走唯一出口 _mon_dir', "_dr7 = self._mon_dir(cx, cy, px, py)" in dw),
        ('红线 发键注入原文未动', 'self._inject_key(_avk, up=False, ext=_ext)' in dw),
        ('红线 出手留痕调用行未动', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)' in dw),
        ('红线 判死锚未动', 'self._target_state.note_strike(' in dw),
        ('对方未提交那 2 行仍在工作区', 'COMBAT_FAR_RANGE = 1300' in dw),
    ]
    for name, ok in post:
        print('  %-38s %s' % (name, ok))
        assert ok, '中止: 反证不过 %s' % name

    # 写入前二次确认工作区没被中途改动(对方随时可能写同一文件); 变了就中止不写
    for path in FILES:
        fp = os.path.join(REPO, path.replace('/', os.sep))
        with open(fp, 'rb') as f:
            cur = f.read().decode('utf-8')
        if cur != orig[path]:
            raise SystemExit('中止: %s 在我替换期间被其它会话改过, 不写文件' % path)
    print('写入前二次校验: 三个文件期间未被他人改动 OK')
    print('--- 双写落盘 ---')
    for path in FILES:
        fp = os.path.join(REPO, path.replace('/', os.sep))
        w_data = work[path].encode('utf-8')
        h_data = headb[path].encode('utf-8')
        with open(fp, 'wb') as f:
            f.write(w_data)                       # 工作区: 含对方未提交的行 + 我的改动
        cp = os.path.join(DEV, '_v_mine7_%s' % os.path.basename(path))
        with open(cp, 'wb') as f:
            f.write(h_data)                       # 提交副本: 只有 HEAD 基线 + 我的改动
        print('  %-22s 工作区 blob=%s 副本 blob=%s (两者不同=对方有未提交行, 正常)'
              % (path, blob_of(w_data)[:10], blob_of(h_data)[:10]))
        rc1 = run([sys.executable, '-m', 'py_compile', fp]).returncode
        rc2 = run([sys.executable, '-m', 'py_compile', cp]).returncode
        assert rc1 == 0, '中止: %s 编译不过' % path
        assert rc2 == 0, '中止: 副本 %s 编译不过' % cp
        print('  py_compile OK (L0) %s' % path)

    print('批7 实装完成: 副本 _v_mine7_dt_main.py / _v_mine7_fight.py / _v_mine7_home.py')
    return 0


def norm_feat(s, eol):
    return s.replace('\n', eol)


if __name__ == '__main__':
    raise SystemExit(main())
