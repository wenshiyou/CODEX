# -*- coding: utf-8 -*-
# 批10 L2 纯逻辑核验: 用真 _dir_rel + 复刻 home 拼串逻辑, 喂各态 _atk_win 断言输出=用户格式.
import sys
sys.path.insert(0, r"G:\DeskTools_src")
from logger_hub import _dir_rel


def assemble(_aw7, _run):
    """与 home.py 批10 段逐行同口径(复制而非 import, 因为 UI 段无法独立调用)."""
    if isinstance(_aw7, dict) and _run:
        _obj7 = str(_aw7.get('drive') or '').strip() or u"无"
        _hit7 = int(_aw7.get('hit', 0) or 0)
        _n7 = int(_aw7.get('n', 0) or 0)
        _cnt7 = (u"伤害 %d 次" % _hit7) if _hit7 > 0 else (u"空打 %d 次" % _n7)
        _dw7 = str(_aw7.get('dir') or '').strip()
        _rel7 = _dir_rel(_dw7, str(_aw7.get('align') or ''))
        _seg = [
            _obj7, _cnt7,
            (u"向" + _dw7) if _dw7 else u"向无",
            (u"人怪方向" + _rel7) if _rel7 else u"人怪方向比不了",
            u"相似度" + (str(_aw7.get('sim') or '').strip() or u"无"),
        ]
        return u"攻击结算  " + u"  ".join(_seg)
    return u"攻击结算 -"


def win(**kw):
    d = {'n': 0, 'hit': 0, 'drive': '怪物', 'dir': '右', 'align': '右', 'sim': '0.85'}
    d.update(kw)
    return d


cases = [
    # (说明, _aw7, _run, 期望)
    ("用户例句·空打向右人怪相反", win(drive='怪物', hit=0, n=3, dir='右', align='左', sim='0.85'), True,
     u"攻击结算  怪物  空打 3 次  向右  人怪方向相反  相似度0.85"),
    ("命中·伤害帧数18·人怪一致", win(drive='怪物', hit=18, n=20, dir='右', align='右', sim='0.75'), True,
     u"攻击结算  怪物  伤害 18 次  向右  人怪方向一致  相似度0.75"),
    ("血条对象·sim无兜底", win(drive='血条', hit=5, n=5, dir='左', align='左', sim='无'), True,
     u"攻击结算  血条  伤害 5 次  向左  人怪方向一致  相似度无"),
    ("纯上·_dir_rel返''→比不了", win(drive='怪物', hit=0, n=2, dir='上', align='右', sim='无'), True,
     u"攻击结算  怪物  空打 2 次  向上  人怪方向比不了  相似度无"),
    ("斜向右上·人怪一致", win(drive='怪物', hit=9, n=9, dir='右上', align='右', sim='0.9'), True,
     u"攻击结算  怪物  伤害 9 次  向右上  人怪方向一致  相似度0.9"),
    ("drive空→对象无", win(drive='', hit=0, n=1), True,
     u"攻击结算  无  空打 1 次  向右  人怪方向一致  相似度0.85"),
    ("未run→占位", win(hit=3), False, u"攻击结算 -"),
    ("停手(None)→占位", None, True, u"攻击结算 -"),
    ("脏值非dict→占位", "xx", True, u"攻击结算 -"),
    ("hit/n缺失→默认0→空打0次", {'drive': '伤害', 'dir': '右', 'align': '右'}, True,
     u"攻击结算  伤害  空打 0 次  向右  人怪方向一致  相似度无"),
]

for desc, aw7, run, exp in cases:
    got = assemble(aw7, run)
    assert got == exp, "FAIL[%s]\n  期望=%r\n  实得=%r" % (desc, exp, got)
    print("PASS[%s] -> %s" % (desc, got))

# 反向锚: _dir_rel 本身真值核对(确保不是我拼错)
assert _dir_rel('右', '左') == '相反'
assert _dir_rel('右', '右') == '一致'
assert _dir_rel('上', '右') == ''
assert _dir_rel('右下', '右') == '一致'
print("\nOK 批10 L2 纯逻辑 10 例全过 + _dir_rel 反锚 4 条全过")
