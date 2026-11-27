# -*- coding: utf-8 -*-
"""批5/5-6 落账自查(2026-11-23)。只读 HEAD 入库内容, 不改任何文件。

覆盖: 前四批 13 项 + 批5 五处 + 攻击链红线原文 + 对方代码 + 旧口径归零复查。
"""
import subprocess

REPO = r'G:\DeskTools_src'


def blob(rev, path):
    r = subprocess.run(['git', '-C', REPO, 'show', '%s:%s' % (rev, path)], capture_output=True)
    assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')
    return r.stdout.decode('utf-8', 'replace')


def main():
    head = subprocess.run(['git', '-C', REPO, 'rev-parse', '--short', 'HEAD'],
                          capture_output=True).stdout.decode().strip()
    dt = blob('HEAD', 'dt_main.py')
    ft = blob('HEAD', 'ui_pages/fight.py')

    checks = [
        # ---- 前四批(未回归) ----
        ('present', '批1 表源已接 YOLO', "for _fb in (getattr(self, '_raw_monsters', None) or []):", dt),
        ('absent',  '批1 死表读点', "for _fb in (getattr(self, '_monster_feature_all'", dt),
        ('absent',  '批1 _feat_sim_near', 'def _feat_sim_near', dt),
        ('present', '批1 UI 只认 lock_feat', '_lf = bool(p.get("lock_feat"))', ft),
        ('absent',  '批1 n==0 颜色劫持', 'if _am_n == 0:', ft),
        ('present', '批2 吸附并尺', 'if abs(_mcx - int(lock[0])) <= _ltx and abs(_mcy - int(lock[1])) <= _lty', dt),
        ('present', '批3 血条直读', "for b in (getattr(self, '_vital_hp_boxes', None) or [])]", dt),
        ('present', '批4 marks 断发', '                "marks": [],', dt),
        ('absent',  '批4 旧出口下发', '"marks": _rel(_cache.get("marks")),', dt),
        # ---- 批5 ----
        ('present', '批5 出手钉 src/monN/hpN/dmgN/locked', "'monN': len(_mon5), 'hpN': len(_hp5)", dt),
        ('present', '批5 四类 what 已算(怪物分支)', '_what5 = u"怪物%.2f" % _best5', dt),
        ('present', '批5 四类 what 已算(其他·过期锁)', '_what5 = u"其他·过期锁"', dt),
        ('present', '批5 四类 what 已算(其他·射程外)', '_what5 = u"其他·射程外"', dt),
        ('present', '批5 四类 what 已算(其他·无锁)', '_what5 = u"其他·无锁"', dt),
        ('present', '批5 留痕失败已有声(不再静默吞)', '_debug_log("[出手留痕] 写atk_mark失败', dt),
        ('present', '批5 age 标注下发', "'age_ms': _amk_age}", dt),
        ('present', '批5 what 下发', "'what': str(_amk2.get('what') or u''),", dt),
        ('present', '批5 UI 常驻绘制读 atk_mark', '_am5 = p.get("atk_mark")', ft),
        ('present', '批5 UI 主行「这刀 …」', 'u"这刀 %s%s"', ft),
        ('present', '批5 UI 副行计数', 'u"框%d 怪%d 血%d 伤%d%s%s"', ft),
        ('absent',  '批5 旧空打点死分支', 'if isinstance(_es, dict):', ft),
        ('absent',  '批5-4 吸附不到不再写单字"无"',
         '_box_text(_brc.adjusted(0, -30, 0, -4), u"无", QColor(255, 90, 90))', ft),
        ('present', '批5-4 写明"容差外怪/当贞无怪"', '(u"容差外怪" if (p.get("mon_all") or []) else u"当贞无怪")', ft),
        # ---- 批5-6 ----
        ('present', '批5-6 日志优先用同一贞 what', '_wh6 or self._atk_src_tag(t_cx, t_cy),', dt),
        ('present', '批5-6 本刀归属严确认(t==now)',
         "float(_am6.get('t', 0) or 0) == float(now)", dt),
        # ---- 旧口径归零复查(用户规矩: 定了要全落点, 不留旧名) ----
        ('absent',  'R1 1500ms 新鲜度门彻底消失(连注释)', '_amk_fresh', dt),
        ('absent',  'R1 旧下发条件', 'if _amk_fresh else None', dt),
        ('absent',  'R3 出手框仍不该挂 if _lk(本段独立)', 'p.get("empty_spot")', ft),
    ]

    bad = []
    print('HEAD =', head)
    print('=' * 76)
    for expect, name, needle, body in checks:
        n = body.count(needle)
        ok = (n >= 1) if expect == 'present' else (n == 0)
        print('%-6s %-42s 命中=%d' % ('OK' if ok else 'FAIL', name, n))
        if not ok:
            bad.append(name)

    # 攻击链红线原文必须一字未动(用户两次明令: 不改攻击代码)
    print('-' * 76)
    redlines = [
        ('发键注入', 'self._inject_key(_avk, up=False, ext=_ext)'),
        ('血伤时间门', 'self._target_state.note_attack(now)'),
        ('判死锚', 'self._target_state.note_strike('),
        ('先按攻击再松移动', 'self._release_combat_move()   # 先按攻击再松移动'),
        ('起手门委托', 'return _h.can_strike('),
        ('出手留痕调用', 'self._atk_mark_record(t_cx, t_cy, px, py_layer, now)'),
        ('保持窗起算', 'self._atk_hold_start = now'),
        ('失帧计数清零', 'self._vital_miss_count = 0'),
    ]
    for name, needle in redlines:
        ok = needle in dt
        print('%-6s 红线 %-36s 命中=%d' % ('OK' if ok else 'FAIL', name, dt.count(needle)))
        if not ok:
            bad.append('红线' + name)

    # 对方代码存活(防覆盖) + 他人未提交脏项不许被我提
    print('-' * 76)
    ts = blob('HEAD', 'target_state.py')
    cc = blob('HEAD', 'combat_core.py')
    for name, needle, body in [
        ('刀I 哨兵主循环', 'def _sn_loop', dt),
        ('刀I 哨兵启动', 'def _start_combat_sentinel', dt),
        ('刀I 门锁读快照', '_sn_frozen', dt),
        ('刀J 判死只看伤害', 'not self._r_dmg', ts),
        ('8821d2c0 巡游停距30~35', 'stop_d = random.uniform(30.0, 35.0)', cc),
    ]:
        ok = needle in body
        print('%-6s %-34s 命中=%d' % ('OK' if ok else 'FAIL', name, body.count(needle)))
        if not ok:
            bad.append(name)

    # 群攻日志越界未改(本轮只并主攻一条, 其余挂账)
    ok = "aoe_key, in_range, self._atk_src_tag(t_cx, t_cy)," in dt
    print('%-6s 群攻日志未被顺手改动(挂账留待点名)' % ('OK' if ok else 'FAIL'))
    if not ok:
        bad.append('群攻日志被误改')

    print('=' * 76)
    print('自查结论: %s' % ('全部通过' if not bad else '有问题 -> ' + '; '.join(bad)))
    return 0 if not bad else 1


if __name__ == '__main__':
    raise SystemExit(main())
