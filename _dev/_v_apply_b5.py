# -*- coding: utf-8 -*-
"""批5 实装: 出手对象常驻上屏 + 对象四类口径(2026-11-23)。

用户口径(本轮原话):
  「我要的是 只要打的对像, 空打的也算, 都要显示出来」
  「我不想看到, 有哪一次空打, 找不到对像是什么的, 显示不出来的」
  「对像只能有血条, 伤害数字, 怪物, 和其他【写明是什么】」
  「你现在是要让这个画面同步, 不是去改他的攻击代码」

已取证三条根因(全在显示侧, 攻击链一行不动):
  R1 dt_main  _atk_mark 只算 1500ms 新鲜, 过期下发 None
  R2 fight.py 全文无任何绘制 atk_mark 的代码(那笔留痕只喂了快速添加窗, 视觉窗从没画过)
  R3 fight.py 锁框/对象名/"空打" 整块挂在 `if _lk:` 上, 锁一解除画面即空白
  R4 fight.py 吸附不到时写含糊的「无」(11-21 旧口径), 不说明是什么

纪律(实测后修正):
  - 本仓 core.autocrlf=true: dt_main 工作区全 CRLF / blob 全 LF, fight 两边都 LF。
    故 ①"工作区是否与 HEAD 一致"用 `git diff --quiet HEAD -- path` 判, 不比字节(上一版就是这么误报的);
        ②替换串按各文件真实行尾归一, 不写死。
  - 整段唯一文本匹配 + count==1; 断言不过不写文件; 二进制读写; 双写(工作区+提交副本)。
"""
import os
import subprocess
import sys

REPO = r'G:\DeskTools_src'
DEV = os.path.join(REPO, '_dev')
TARGETS = ('dt_main.py', 'ui_pages/fight.py')
SNAP_TAG = 'snap_vision_b5_before_20261123'


def run(args, cwd=REPO):
    return subprocess.run(args, cwd=cwd, capture_output=True)


def must(args):
    r = run(args)
    if r.returncode != 0:
        raise SystemExit('命令失败 %s\n%s' % (args, r.stderr.decode('utf-8', 'replace')))
    return r.stdout


def eol_of(data):
    crlf = data.count(b'\r\n')
    lf = data.count(b'\n') - crlf
    if crlf and lf:
        raise SystemExit('中止: 文件内 CRLF=%d 与 LF=%d 混用, 需人工定夺, 不自动改行尾' % (crlf, lf))
    return '\r\n' if crlf else '\n'


def norm(s, eol):
    return s.replace('\n', eol)


# ---------------------------------------------------------------- 替换
# (标签, 文件, old, new, 新文本特征断言列表)
REPL = [
    # B5-1 出手那一贞: 钉死证据 + 当场算出对象标签(四类), 异常不许静默吞
    ('B5-1 record 钉证据+四类标签', 'dt_main.py',
     """            self._atk_mark = {'cx': int(cx), 'cy': int(cy), 'n': len(_ids),
                              'ids': ",".join(_ids[:4]), 'dx': int(abs(int(cx) - int(px))),
                              'dy': int(abs(int(cy) - int(py))), 't': float(now)}
        except Exception:
            pass""",
     """            # ★★[2026-11-23 批5 用户「只要打的对像, 空打的也算, 都要显示出来」
            #   「对像只能有血条, 伤害数字, 怪物, 和其他【写明是什么】」]
            #   出手这一贞把现场证据钉死, 并【当场算出对象标签 what】—— 一个结论只在这一处算,
            #   UI 只读不再自己判。之后怪表清空、锁解除都改不了这一笔, 只有下一刀才覆盖它。
            #   全部读现成值/现成唯一出口(怪表=YOLO _raw_monsters, 血条=_vital_hp_boxes,
            #   伤害=_vital_hits_dmg, 锁=_b_lock, 来源标签=_atk_src_tag), 不新增任何判据, 纯显示。
            _mon5 = (getattr(self, '_raw_monsters', None) or [])
            _hp5 = (getattr(self, '_vital_hp_boxes', None) or [])
            _dmg5 = (getattr(self, '_vital_hits_dmg', None) or [])
            _lock5 = bool(getattr(self, '_b_lock', None))
            _dx5 = int(abs(int(cx) - int(px)))
            _dy5 = int(abs(int(cy) - int(py)))
            _best5 = 0.0
            for _fb5 in _mon5:
                try:
                    if (len(_fb5) > 4
                            and abs((int(_fb5[0]) + int(_fb5[2])) // 2 - int(cx)) <= _ltx
                            and abs(int(_fb5[3]) - int(cy)) <= _lty):
                        _best5 = max(_best5, float(_fb5[4]))
                except Exception:
                    continue
            if _ids:
                _what5 = u"怪物%.2f" % _best5          # 关联窗内有 YOLO 框 → 打的是真怪, 带分
            elif _hp5:
                _what5 = u"血条"                       # 血条模板当贞有命中
            elif _dmg5:
                _what5 = u"伤害数字"                    # 只剩伤害数字
            else:
                # 「其他」必须写明是什么 —— 旧写法在这里统一报"无", 等于什么都没告诉人
                _rng5 = 0
                try:
                    _rng5 = int((self._get_fight_config() or {}).get('atk1_distance', 0) or 0)
                except Exception:
                    _rng5 = 0
                if not _lock5:
                    _what5 = u"其他·无锁"               # 出手那贞根本没锁 = 无锁乱打
                elif not _mon5:
                    _what5 = u"其他·过期锁"             # 有锁但当贞怪表已空(包过期/表差帧)
                elif _rng5 and _dx5 > _rng5:
                    _what5 = u"其他·射程外"             # 框在, 但够不着(X差超面板主攻距离)
                else:
                    _what5 = u"其他·容差外"             # 框在射程内, 但都不在怪物关联窗里
            self._atk_mark = {'cx': int(cx), 'cy': int(cy), 'n': len(_ids),
                              'ids': ",".join(_ids[:4]), 'dx': _dx5, 'dy': _dy5,
                              't': float(now),
                              'what': _what5,
                              'src': self._atk_src_tag(cx, cy),
                              'monN': len(_mon5), 'hpN': len(_hp5), 'dmgN': len(_dmg5),
                              'locked': _lock5}
        except Exception as _e5:
            # ★★[2026-11-23 批5] 原 `except Exception: pass` 在本函数内是禁区:
            #   留痕一旦静默失败, 那一刀在画面上就彻底查不出对象 —— 正是用户明确不能接受的那一种。
            #   本函数只在真按下攻击键时到达(全工程唯一调用点), 失败极罕见, 逐条写不会刷屏。
            _debug_log("[出手留痕] 写atk_mark失败 坐标=(%d,%d) 异常=%r 栈尾=%s" % (
                int(cx), int(cy), _e5,
                (traceback.format_exc().strip().splitlines() or [''])[-1]))""",
     ["'what': _what5", "u\"其他·过期锁\""]),

    # B5-2 后端取消 1500ms 掐发(R1)
    ('B5-2 payload 取消1.5秒掐发', 'dt_main.py',
     """            _amk2 = getattr(self, '_atk_mark', None)
            _amk_fresh = bool(_amk2) and (now_ms - float(_amk2.get('t', 0) or 0)) <= 1500""",
     """            _amk2 = getattr(self, '_atk_mark', None)
            # ★★[2026-11-23 批5 用户「我不想看到, 有哪一次空打, 找不到对像是什么的, 显示不出来的」]
            #   旧的 1500ms「新鲜度门」整条删除(R1): 出手证据只算 1.5 秒内新鲜, 过期即下发 None ——
            #   视野窗刷新/人一眼看过去早过 1.5 秒, 那一刀就在画面上"凭空消失",
            #   这正是「打了一会儿想查刚才那刀打了什么, 画面上什么都没有」的直接来源。
            #   现在出手留痕【常驻】, 只被下一次出手覆盖; age_ms 仅供画面标注"这是几秒前那一刀",
            #   不再参与是否下发。空打与否仍由 n(与 lock_feat 同表同尺)说了算, 不在这里另判。
            #   注: 快速添加窗(dt_main 24020 段)自己那份 1.5 秒淡出属另一显示面, 本次未并入, 已挂账。
            _amk_age = (int(now_ms - float(_amk2.get('t', 0) or 0)) if _amk2 else None)""",
     ["_amk_age = (int(now_ms"]),

    # B5-3 下发: 旧元组无任何读取方 -> 带证据的字典(常驻)
    ('B5-3 payload 下发证据字典', 'dt_main.py',
     """                "atk_mark": ((int(_amk2['cx']) - x1, int(_amk2['cy']) - y1,
                              int(_amk2.get('n', 0) or 0), str(_amk2.get('ids', '') or ''),
                              int(_amk2.get('dx', 0) or 0), int(_amk2.get('dy', 0) or 0))
                             if _amk_fresh else None),""",
     """                "atk_mark": ({'cx': int(_amk2['cx']) - x1, 'cy': int(_amk2['cy']) - y1,
                              'n': int(_amk2.get('n', 0) or 0),
                              'ids': str(_amk2.get('ids', '') or ''),
                              'dx': int(_amk2.get('dx', 0) or 0),
                              'dy': int(_amk2.get('dy', 0) or 0),
                              # ★[2026-11-23 批5] 出手那贞的证据与对象标签常驻下发(见 _atk_mark_record)。
                              #   旧写法是 6 元组且被 R1 掐时效, 更关键: 全工程 fight.py 没有任何一处读取它
                              #   (R2 —— 视觉窗从来没画过出手点), 所以扩成字典零风险, 消费方只有本页。
                              'what': str(_amk2.get('what') or u''),
                              'src': str(_amk2.get('src') or u''),
                              'monN': int(_amk2.get('monN', 0) or 0),
                              'hpN': int(_amk2.get('hpN', 0) or 0),
                              'dmgN': int(_amk2.get('dmgN', 0) or 0),
                              'locked': bool(_amk2.get('locked')),
                              'age_ms': _amk_age}
                             if _amk2 else None),""",
     ["'what': str(_amk2.get('what') or u'')"]),

    # B5-4 顶掉含糊的「无」(R4) —— 按新口径写明是哪一种空
    ('B5-4 fight 对象名不再写"无"', 'ui_pages/fight.py',
     """                    elif _is_empty:
                        _box_text(_brc.adjusted(0, -30, 0, -4), u"无", QColor(255, 90, 90))""",
     """                    elif _is_empty:
                        # ★★[2026-11-23 批5 用户「对像只能有血条, 伤害数字, 怪物, 和其他【写明是什么】」]
                        #   11-21 你定的「实在不是那三个对象就最后用这个无代替」按本轮新口径顶掉:
                        #   "无"不说明任何东西。改成写明是哪一种空 —— 只数本页现成的当贞怪表(mon_all),
                        #   不在 UI 新增任何判据; 框位置/尺寸/配色一律不动(只动文字, 用户 11-12 铁律)。
                        _box_text(_brc.adjusted(0, -30, 0, -4),
                                  (u"容差外怪" if (p.get("mon_all") or []) else u"当贞无怪"),
                                  QColor(255, 90, 90))""",
     ['(u"容差外怪" if (p.get("mon_all") or []) else u"当贞无怪")']),

    # B5-5 复活这条现成绘制出口, 喂出手留痕, 且不挂 if _lk(R2+R3)
    ('B5-5 fight 出手点常驻绘制', 'ui_pages/fight.py',
     """                # ★[2026-11-04] 空打点(原地连打5次无血伤):红框+叉号持续钉在画面,
                #   标注编号/坐标/次数;命中血伤或换目标后后端清空,标记自动消失
                _es = None  # 2026-11-13 用户:视野窗不画空打框(原 p.get("empty_spot"))
                if isinstance(_es, dict):
                    _ecx, _ecy = int(_es.get("cx", 0) or 0), int(_es.get("cy", 0) or 0)
                    _ex, _ey = int(_ecx * _kx), int(_ecy * _ky)
                    _en = int(_es.get("n", 5) or 5)
                    _ew, _eh = max(20, int(48 * _kx)), max(30, int(72 * _ky))
                    _ex1, _ey1 = _ex - _ew // 2, _ey - _eh // 2
                    pt.setPen(QPen(QColor(255, 0, 0), 2))
                    pt.setBrush(Qt.BrushStyle.NoBrush)
                    pt.drawRect(_ex1, _ey1, _ew, _eh)
                    pt.drawLine(_ex1, _ey1, _ex1 + _ew, _ey1 + _eh)
                    pt.drawLine(_ex1 + _ew, _ey1, _ex1, _ey1 + _eh)
                    _et = "空打点 #%s (%d,%d) 连打%d次" % (
                        str(p.get("lock_tids") or "?"), _ecx, _ecy, _en)
                    _etx, _ety = _ex1, max(12, _ey1 - 4)
                    pt.setPen(QPen(QColor(0, 0, 0), 1))
                    for _ddx, _ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        pt.drawText(_etx + _ddx, _ety + _ddy, _et)
                    pt.setPen(QPen(QColor(255, 80, 80), 1))
                    pt.drawText(_etx, _ety, _et)""",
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
     ['_am5 = p.get("atk_mark")', 'def _txt5(']),
]

# ---------------------------------------------------------------- 前置断言
MINE = [
    ('批1 表源已接 YOLO', "for _fb in (getattr(self, '_raw_monsters', None) or []):"),
    ('批2 吸附并尺', "<= _ltx and abs(_mcy - int(lock[1])) <= _lty"),
    ('批3 血条直读', "for b in (getattr(self, '_vital_hp_boxes', None) or [])]"),
    ('批4 marks 断发', '                "marks": [],'),
    ('批1 _feat_sim_near 已删(应无)', None),
]
THEIRS = [
    ('dt_main.py', '刀I 哨兵字段', 'self._sn_thread = None'),
    ('dt_main.py', '刀I 哨兵主循环', 'def _sn_loop'),
    ('dt_main.py', '刀I 启动函数', 'def _start_combat_sentinel'),
    ('dt_main.py', '刀I 门锁读快照', '_sn_frozen'),
    ('dt_main.py', '攻击发键段(红线, 必须原样在场)', "self._atk_mark_record(t_cx, t_cy, px, py_layer, now)"),
    ('target_state.py', '刀J 判死只看伤害单源', 'not self._r_dmg'),
    ('combat_core.py', '8821d2c0 巡游极限停距', 'stop_d = random.uniform(30.0, 35.0)'),
    ('ui_pages/fight.py', '批1 UI 颜色只认 lock_feat', '_lf = bool(p.get("lock_feat"))'),
]


def main():
    head = must(['git', 'rev-parse', '--short', 'HEAD']).decode().strip()
    print('HEAD = %s   改前快照 tag = %s' % (head, SNAP_TAG))
    if run(['git', 'tag', '-l', SNAP_TAG]).stdout.decode().strip() != SNAP_TAG:
        raise SystemExit('中止: 快照 tag 不存在, 未打快照不许动手')
    if must(['git', 'rev-list', '-n1', SNAP_TAG]).decode().strip() != must(['git', 'rev-parse', 'HEAD']).decode().strip():
        raise SystemExit('中止: 快照 tag 不指向当前 HEAD, 说明打完快照后有人推进了历史')

    work_txt, eols, raws = {}, {}, {}
    for path in TARGETS:
        fp = os.path.join(REPO, path.replace('/', os.sep))
        with open(fp, 'rb') as f:
            raw = f.read()
        raws[path], eols[path] = raw, eol_of(raw)
        # 权威口径: 允许 autocrlf 的行尾差异, 内容必须与 HEAD 一致(否则是对方未提交改动)
        d = run(['git', 'diff', '--quiet', 'HEAD', '--', path])
        if d.returncode != 0:
            raise SystemExit('中止: %s 工作区含未提交改动(可能是对方在写), 不就地改' % path)
        # 强证: 工作区经 clean filter 后的 blob 必须等于 HEAD blob
        h1 = must(['git', 'rev-parse', 'HEAD:%s' % path]).decode().strip()
        h2 = local_hash(raw)
        print('%-20s 行尾=%s blob=%s 一致=%s'
              % (path, 'CRLF' if eols[path] == '\r\n' else 'LF', h1[:12], h1 == h2))
        assert h1 == h2, '中止: %s 工作区内容与 HEAD 不一致' % path
        work_txt[path] = raw.decode('utf-8')

    print('--- 我方前四批在基线内? ---')
    for name, needle in MINE:
        if needle is None:
            ok = 'def _feat_sim_near' not in work_txt['dt_main.py']
        else:
            ok = needle in work_txt['dt_main.py']
        print('  %-6s %s' % ('OK' if ok else 'FAIL', name))
        assert ok, '中止: 前批状态异常 %s' % name

    print('--- 对方代码与我方红线在场? ---')
    for path, name, needle in THEIRS:
        body = work_txt[path] if path in work_txt else must(
            ['git', 'show', 'HEAD:%s' % path]).decode('utf-8')
        ok = needle in body
        print('  %-30s %s' % (name, ok))
        assert ok, '中止: 缺 %s (%s) —— 可能重演覆盖事故' % (name, path)

    for tag, path, old, new, feats in REPL:
        eol = eols[path]
        old_n, new_n = norm(old, eol), norm(new, eol)
        body = work_txt[path]
        cnt = body.count(old_n)
        if cnt != 1:
            raise SystemExit('中止: [%s] 在 %s 命中 %d 次(须 1), 不写文件' % (tag, path, cnt))
        for feat in feats:
            assert norm(feat, eol) in new_n, '中止: [%s] 新文本缺特征 %s' % (tag, feat)
        work_txt[path] = body.replace(old_n, new_n, 1)
        print('已应用 %s' % tag)

    dt, ft = work_txt['dt_main.py'], work_txt['ui_pages/fight.py']
    print('--- 改后反证(应全部为 True) ---')
    post = [
        ('R1 掐发变量整条消失', '_amk_fresh' not in dt),
        ('R1 旧下发条件消失', 'if _amk_fresh else None' not in dt),
        ('R2 UI 已有 atk_mark 读取方', 'p.get("atk_mark")' in ft),
        ('R2 旧空打点死分支已被改造', 'if isinstance(_es, dict):' not in ft),
        ('R4 含糊"无"字硬写消失', '_box_text(_brc.adjusted(0, -30, 0, -4), u"无"' not in ft),
        ('红线 发键调用行未动',
         'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)' in dt),
        ('红线 起手门/判死/无熔断文本未动',
         "self._target_state.note_strike(" in dt
         and "self._release_combat_move()   # 先按攻击再松移动" in dt),
        ('旧 except pass 未残留在本函数',
         norm("            pass\n\n    def _note_stale_target_attack",
              eols['dt_main.py']) not in dt),
    ]
    for name, ok in post:
        print('  %-34s %s' % (name, ok))
        assert ok, '中止: 反证不过 %s' % name

    for path in TARGETS:
        data = work_txt[path].encode('utf-8')
        with open(os.path.join(REPO, path.replace('/', os.sep)), 'wb') as f:
            f.write(data)
        cp = os.path.join(DEV, '_v_mine5_%s' % os.path.basename(path))
        with open(cp, 'wb') as f:
            f.write(data)
        assert open(cp, 'rb').read() == data
        print('写出 %-20s + 提交副本 %s' % (path, os.path.basename(cp)))

    for path in TARGETS:
        rc = subprocess.run([sys.executable, '-m', 'py_compile',
                             os.path.join(REPO, path.replace('/', os.sep))]).returncode
        print('py_compile %-20s exit=%d  ★仅 L0' % (path, rc))
        if rc:
            raise SystemExit('中止: 编译不过, 请回滚快照 %s' % SNAP_TAG)

    print('批5 实装完成: dt_main.py + ui_pages/fight.py (副本在 _dev\\_v_mine5_*)')
    return 0


def local_hash(data):
    p = os.path.join(DEV, '_v_hash_tmp.bin')
    with open(p, 'wb') as f:
        f.write(data)
    oid = must(['git', 'hash-object', '-w', p]).decode().strip()
    os.remove(p)
    return oid


if __name__ == '__main__':
    raise SystemExit(main())
