# -*- coding: utf-8 -*-
"""视野窗显示同步 · 分批实装脚本（2026-11-23）。

用法: python _dev/_v_apply_vision.py <批次号 1|2|3|4>

规矩落点:
  · 硬规则1 —— 不按行号切片, 全部用整段唯一文本匹配(带结构行 def/if/try/缩进)。
  · 硬规则5 —— 每处替换前 assert 命中特征串, 且 count==1; 断言失败立即中止, 不写文件。
  · 一次一处 —— 一个批次一次调用, 改完立刻 py_compile。
  · 双写: 同时应用到 工作区 dt_main.py(含并行会话未提交改动) 与 _dev/_v_mine_dtmain.py
    (HEAD 纯净副本, 只叠我的改动)。后者用于构造"只含本模块改动"的提交, 不碰别人的行。
  · 全程二进制读写, 保持原 CRLF 与 UTF-8 编码不变(换行一变 git diff 就全文件爆炸)。
"""
import sys
import io

DEFAULT_TARGETS = [
    r'G:\DeskTools_src\dt_main.py',
    r'G:\DeskTools_src\_dev\_v_mine_dtmain.py',
]

EDITS = {
    # ============ 批次1 · 主案: atk_mark 摘掉死表接 YOLO; 相似度直取 YOLO 分; 删死查表 ============
    '1': [
        (
            "def _atk_mark_record",
            '''    def _atk_mark_record(self, cx, cy, px, py, now):
        """[2026-11-02 19:29 用户「空打的对象显示出来,画到快速选择上,我要自己看」]
        主攻出手瞬间记录:锁定点+45px内特征点数(与[空怪诊断]"特征近锁X45内"同口径,
        读 _monster_feature_all)+模板号+离人物X/Y差。快速添加窗每帧读 _atk_mark 画
        绿框(有特征)/红框+「空打」(没特征)。纯显示,不进任何决策。"""
        try:
            _ids = []
            for _fb in (getattr(self, '_monster_feature_all', []) or []):
                try:
                    if abs(int(_fb[0]) - int(cx)) <= 45:
                        _ids.append("#%s" % _fb[2])
                except Exception:
                    continue
            self._atk_mark = {'cx': int(cx), 'cy': int(cy), 'n': len(_ids),
                              'ids': ",".join(_ids[:4]), 'dx': int(abs(int(cx) - int(px))),
                              'dy': int(abs(int(cy) - int(py))), 't': float(now)}
        except Exception:
            pass
''',
            '''    def _atk_mark_record(self, cx, cy, px, py, now):
        """[2026-11-02 19:29 用户「空打的对象显示出来,画到快速选择上,我要自己看」]
        ★★[2026-11-23 用户「OpenCV上只有血条和伤害数字这二个模板, 怪物都是YOLO」]
        主攻出手瞬间记录: 锁定点在「怪物关联窗」(lock_tol 唯一出口)内的【当贞 YOLO 怪框】个数 n,
        ids=这些框的 YOLO 分(旧存 #模板号, 编号机制 11-18 已废, YOLO 本就无编号), dx/dy=离人物X/Y差。
        ★为什么换源(它就是"打真怪也报空打"的根): 旧版读 _monster_feature_all, 该表在 11-18 怪池退场后
          全工程只剩初始化与 5 处清零(4060/9617/26088/26120/26153/26265)、没有任何填表点 → n 恒 0,
          而视野窗 UI 第一优先信 n(n==0 即强制红框+「空打」), 把 lock_feat(锁点附近当贞 YOLO 有无框)
          这条正确判据整个跳过 —— 所以压着 0.88 分真怪框出手, 画面也只能报"空打、无对象"。
        现在 n 与 lock_feat 同表(_raw_monsters)同尺(lock_tol)同源, 两者不可能再打架。
        纯显示, 不进任何决策(不进选锁/起手门/判死/发键)。"""
        try:
            _ids = []
            _ltx, _lty = combat_logic.lock_tol()
            for _fb in (getattr(self, '_raw_monsters', None) or []):
                try:
                    if abs((int(_fb[0]) + int(_fb[2])) // 2 - int(cx)) <= _ltx \\
                            and abs(int(_fb[3]) - int(cy)) <= _lty:
                        _ids.append("%.2f" % (float(_fb[4]) if len(_fb) > 4 else 0.0))
                except Exception:
                    continue
            self._atk_mark = {'cx': int(cx), 'cy': int(cy), 'n': len(_ids),
                              'ids': ",".join(_ids[:4]), 'dx': int(abs(int(cx) - int(px))),
                              'dy': int(abs(int(cy) - int(py))), 't': float(now)}
        except Exception:
            pass
''',
        ),
        (
            "def _feat_sim_near",
            '''    def _feat_sim_near(self, cx, cy, r=60):
        """★[2026-11-12 用户「以当前的相似度为准,相似度变了也同步一起变」] 该点附近最好的模板相似度(0~1)。
        取值表=_monster_feature_all[(cx,cy,模板号,分,w,h)], 与 _feat_ids_near 同表同半径;
        没有=0.0(预览写「相似度无」)。只读, 不进决策。"""
        try:
            _best = 0.0
            for _t in (getattr(self, '_monster_feature_all', None) or []):
                try:
                    if abs(int(_t[0]) - int(cx)) <= int(r) and abs(int(_t[1]) - int(cy)) <= int(r):
                        _c = float(_t[3] or 0.0)
                        if _c > _best:
                            _best = _c
                except Exception:
                    continue
            return _best
        except Exception:
            return 0.0

''',
            '',
        ),
        (
            '"sim": self._feat_sim_near(',
            '''                             # ★[2026-11-12 用户「以当前的相似度为准」] 预览标相似度, 与决策同表
                             "sim": self._feat_sim_near(int((_b[0] + _b[2]) // 2),
                                                       int((_b[1] + _b[3]) // 2)),
''',
            '''                             # ★★[2026-11-23 用户「怪物都是YOLO」] 相似度直取该框自带的 YOLO 分。
                             #   旧走 _feat_sim_near 查 _monster_feature_all —— 该表 11-18 起无人填(恒空)
                             #   → 恒 0.0 → UI 侧 sim>0 不成立, 分数从来没上屏过。本行 _b[4] 与 "sc" 同源同值。
                             "sim": float(_b[4]),
''',
        ),
    ],

    # ============ 批次2 · 并尺: 视野窗两把写死 45/50 并入 lock_tol() 唯一出口 ============
    '2': [
        (
            "if abs(_mcx - int(lock[0])) <= 45",
            '''            if lock is not None:
                try:
                    _bx, _by, _bd = None, None, 1e9
                    for _mb in (getattr(self, '_raw_monsters', None) or []):
                        _mcx = (int(_mb[0]) + int(_mb[2])) // 2
                        _mcy = int(_mb[3])
                        _dd = abs(_mcx - int(lock[0])) + abs(_mcy - int(lock[1]))
                        if abs(_mcx - int(lock[0])) <= 45 and abs(_mcy - int(lock[1])) <= 50 and _dd < _bd:
                            _bd, _bx, _by = _dd, _mcx, _mcy
                            _lk_mb = _mb          # ★[视野窗对象名]记住吸附到的是哪一只(仅显示)
''',
            '''            if lock is not None:
                try:
                    # ★★[2026-11-23 用户「画面要和实际打怪同步」] 容差并尺: 旧写死 X45/Y50, 而决策续锁/
                    #   起手门/无熔断吃的是 combat_logic.lock_tol()=面板「怪物关联窗」(默认100)。
                    #   两把尺的后果: 决策认"还是同一只"(差<=100)照打, 视野窗却吸附不到(差>45)→ 标"无"画红,
                    #   看着像空打, 其实打的是同一只。现并进唯一出口, 面板调多大窗就吸多大。
                    _ltx, _lty = combat_logic.lock_tol()
                    _bx, _by, _bd = None, None, 1e9
                    for _mb in (getattr(self, '_raw_monsters', None) or []):
                        _mcx = (int(_mb[0]) + int(_mb[2])) // 2
                        _mcy = int(_mb[3])
                        _dd = abs(_mcx - int(lock[0])) + abs(_mcy - int(lock[1]))
                        if abs(_mcx - int(lock[0])) <= _ltx and abs(_mcy - int(lock[1])) <= _lty and _dd < _bd:
                            _bd, _bx, _by = _dd, _mcx, _mcy
                            _lk_mb = _mb          # ★[视野窗对象名]记住吸附到的是哪一只(仅显示)
''',
        ),
        (
            "and abs(int(_fb2[3]) - int(lock[1])) <= 50:",
            '''                try:
                    for _fb2 in (getattr(self, '_raw_monsters', None) or []):
                        if abs((int(_fb2[0]) + int(_fb2[2])) // 2 - int(lock[0])) <= 45 \\
                                and abs(int(_fb2[3]) - int(lock[1])) <= 50:
                            _lk_feat = True
                            break
                except Exception:
                    pass
''',
            '''                try:
                    # ★★[2026-11-23 并尺] 同上一处: 绿/红判据的容差也用 lock_tol() 唯一出口,
                    #   并与 _atk_mark_record 的 n 严格同表同尺 —— 一个结论只在一个地方算。
                    _gfx, _gfy = combat_logic.lock_tol()
                    for _fb2 in (getattr(self, '_raw_monsters', None) or []):
                        if abs((int(_fb2[0]) + int(_fb2[2])) // 2 - int(lock[0])) <= _gfx \\
                                and abs(int(_fb2[3]) - int(lock[1])) <= _gfy:
                            _lk_feat = True
                            break
                except Exception:
                    pass
''',
        ),
    ],

    # ============ 批次3 · 血条显示改直读 OpenCV 模板真命中(不再被 YOLO 空表连坐清空) ============
    '3': [
        (
            "for b in (getattr(self, '_monster_hp_bars', None) or [])]",
            '''                try:
                    _cache["hp"] = [(int(b[0]), int(b[1]), int(b[2]), int(b[3]))
                                    for b in (getattr(self, '_monster_hp_bars', None) or [])]
                except Exception:
                    _cache["hp"] = []
''',
            '''                try:
                    # ★★[2026-11-23 用户「OpenCV上只有血条和伤害这二个模板」] 血条显示改直读血条模板的
                    #   真命中 _vital_hp_boxes —— 这正是判活链与起手门实际采信的那一份, 画面上看见的
                    #   就是决策吃到的。旧读 _monster_hp_bars(=_raw_hp_bars): 那份在 40954-40975 又过了一道
                    #   "中心X 须落在当贞 YOLO 怪框关联窗内"的过滤, YOLO 当贞空时整张被清空
                    #   (真机 [血伤扫描] 血条命中=5 而视野窗一个血条框都不画, 就是这条)。
                    #   只改视野窗读哪一份, 那道过滤本体一行未动(它还喂下游)。
                    _cache["hp"] = [(int(b[0]), int(b[1]), int(b[2]), int(b[3]))
                                    for b in (getattr(self, '_vital_hp_boxes', None) or [])]
                except Exception:
                    _cache["hp"] = []
''',
        ),
    ],

    # ============ 批次4 · 依口径退役 marks(怪物模板产物, 不属三源) ============
    '4': [
        (
            '"marks": _rel(_cache.get("marks")),',
            '''                "marks": _rel(_cache.get("marks")),
''',
            '''                # ★★[2026-11-23 用户「OpenCV上只有血条和伤害数字这二个模板, 怪物都是YOLO」]
                #   marks 是"怪物模板"全图 NCC 命中, 按此口径不属于三源(怪=YOLO/血条/伤害), 画面上
                #   那些绿点是 YOLO 里根本不存在的对象, 只会继续误导"在打什么"。出口断发(UI 消费方
                #   仅 fight.py:693 纯绘制, 无决策下游, 已核)。录入功能未动, 只断显示消费。
                "marks": [],
''',
        ),
    ],
}


def _apply(path, edits):
    with open(path, 'rb') as f:
        raw = f.read()
    crlf = b'\r\n' in raw
    txt = raw.decode('utf-8')
    for i, (marker, old, new) in enumerate(edits):
        if crlf:
            old_c = old.replace('\n', '\r\n')
            new_c = new.replace('\n', '\r\n')
        else:
            old_c, new_c = old, new
        # 断言1: 目标结构确实存在(硬规则2/5)
        assert marker in txt, "[中止] %s 第%d处: 找不到特征串 %r" % (path, i, marker)
        c = txt.count(old_c)
        # 断言2: 整段唯一命中, 不靠行号
        assert c == 1, "[中止] %s 第%d处: 整段命中 %d 次(应为1), 不写文件" % (path, i, c)
        txt = txt.replace(old_c, new_c, 1)
    with open(path, 'wb') as f:
        f.write(txt.encode('utf-8'))
    return len(edits)


def main():
    batch = sys.argv[1] if len(sys.argv) > 1 else ''
    if batch not in EDITS:
        print("用法: python _v_apply_vision.py <1|2|3|4>")
        return 2
    edits = EDITS[batch]
    for p in (sys.argv[2:] or DEFAULT_TARGETS):
        n = _apply(p, edits)
        print("批次%s · %s: 已应用 %d 处" % (batch, p, n))
    print("批次%s 应用完成" % batch)
    return 0


if __name__ == '__main__':
    sys.exit(main())
