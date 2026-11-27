# -*- coding: utf-8 -*-
"""
L2 行为卷: 验证 2026-11-26 拆除 CROSS_X_MAX 跨层X门槛 的效果与无害性。
手法: 真 import combat_logic, 直接调 build_buckets, 喂【真机 20:31 段实测坐标】。
判定: 只看外部可见行为(怪落进哪个桶), 不查静态文本。
坐标基准(真机 debug.log 20:31:44~45): 人物=(611,467) 射程 skill_range=300(面板 atk1_distance)
上层怪样例: 脚Y=235 → dy=-232 超主攻带; X中心=966 → x_gap=355 (旧闸正是拿这个X吞它的)
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import combat_logic as cl

PX, PY = 611, 467
SKR = 300
YUP, YDN = 100, 20

def mk(cx, foot_y, w=30, h=28):
    return (cx - w // 2, foot_y - h, cx + w // 2, foot_y, 0.9)

def call(monsters, mode='random', lock_fn=None, gl_fn=None, other_fn=None, allow_cross=True):
    # 实装 return 为 6 元组: cand, cross, cast_range, slope_rows, eff_up, eff_down
    _r = cl.build_buckets(PX, PY, monsters, [], SKR, YUP, YDN,
                          allow_cross=allow_cross, combat_mode=mode,
                          platform_lock_x_fn=lock_fn, same_greenline_fn=gl_fn,
                          other_platform_ok_fn=other_fn)
    return _r[0], _r[1], _r[2], _r[3]   # cand, cross, cast_range, slope_rows

R = []
def chk(name, ok, info=''):
    R.append((name, bool(ok), info))

# T1 旧常量必须已物理退场(不留尸体)
chk('T1 CROSS_X_MAX 常量已删', not hasattr(cl, 'CROSS_X_MAX'),
    '仍在=%s' % getattr(cl, 'CROSS_X_MAX', '无'))

# T2 核心: 自由模式下【上层远怪】(dy超带 + x_gap355≥旧闸300) 必须进 cross, 不进 cand
cand, cross, _cr, slope = call([mk(966, 235)])
chk('T2 上层X355怪落cross', len(cross) == 1 and len(cand) == 0,
    'cand=%d cross=%d' % (len(cand), len(cross)))
chk('T2b 上层X355怪不再占cand', (355, 966, 235) not in cand, 'cand=%s' % (cand,))

# T3 无害性: 【同层同距离】怪(X355 Y差32,真机那只)行为不变, 仍进 cand
cand2, cross2, _c2, slope2 = call([mk(966, 435)])
chk('T3 同层X355怪仍进cand(没改坏打怪)', len(cand2) == 1 and len(cross2) == 0,
    'cand=%d cross=%d' % (len(cand2), len(cross2)))
chk('T3b 同层怪x_gap值未被改动', cand2 and cand2[0][0] == 355, 'cand2=%s' % (cand2,))
chk('T3c 同层怪不落slope', len(slope2) == 0, 'slope=%d' % len(slope2))

# T4 更远的上层怪也不该再被吞(旧闸只放行X<300, 现X不限)
cand4, cross4, _c4, _s4 = call([mk(1127, 240)])
chk('T4 上层X516怪落cross', len(cross4) == 1 and len(cand4) == 0,
    'cand=%d cross=%d' % (len(cand4), len(cross4)))

# T5 X 向把关没有拆光: 平台模式 platform_lock_x_fn 返 False 的怪, 三档全不进
def lock_no(cx, cy, px):
    return False
cand5, cross5, _c5, slope5 = call([mk(966, 235), mk(966, 435)], mode='single',
                                  lock_fn=lock_no, gl_fn=lambda cx, cy: None)
chk('T5 锁窗False时cross不放水', len(cross5) == 0, 'cross=%d' % len(cross5))
chk('T5b 锁窗False时cand也空(别台不占位)', len(cand5) == 0, 'cand=%d' % len(cand5))

# T6 跨层开关关掉时不该凭空多出跨层候选(面板 allow_cross=False)
cand6, cross6, _c6, _s6 = call([mk(966, 235)], allow_cross=False)
chk('T6 allow_cross=False→cross仍空', len(cross6) == 0, 'cross=%d' % len(cross6))

# T7 混合场景(真机实况: 本层1只+上层1只): 上层必须进 cross 桶(有资格被选),
#    本层留 cand —— 是否最终锁上层由 pick_from_buckets 的『本台优先』决定(另案#47)
cand7, cross7, _c7, slope7 = call([mk(966, 435), mk(1127, 240)])
chk('T7 混合:上层怪拿到跨层资格', len(cross7) == 1, 'cross=%d cand=%d' % (len(cross7), len(cand7)))
chk('T7b 混合:本层怪仍优先在cand', len(cand7) == 1 and cand7[0][2] == 435, 'cand=%s' % (cand7,))

# T8 函数不再报错(拆段后缩进/分支完整性), 八类输入全跑零异常
try:
    for m in (mk(966, 235), mk(966, 435), mk(300, 480), mk(200, 200)):
        call([m]); call([m], mode='multi', lock_fn=lambda a, b, c: True,
                     gl_fn=lambda a, b: False, other_fn=lambda a, b: True)
    chk('T8 多组输入零异常', True)
except Exception as e:
    chk('T8 多组输入零异常', False, repr(e))

# T9 拆闸不许把同层Y带怪推成跨层(反向检查: 下方略超下带但差很小的仍按原样)
cand9, cross9, _c9, _s9 = call([mk(700, 480)])   # dy=+13 <= YDN=20 同层
chk('T9 下方dy13怪留cand', len(cand9) == 1 and len(cross9) == 0, 'cand=%d cross=%d' % (len(cand9), len(cross9)))

# ============ 2026-11-26 第二笔: 判台只认绿线, Y带判台三条旧腿清干净 ============
# 真机坐标基准: 人物=(611,467), 射程=300, 面板常规 Y上100/下20, 平台模式 multi
MULTI = 'multi'

def gl(ret):
    return lambda cx, cy: ret

def gl_map(d):
    # d: {(cx,cy): True/False/None} 按点返回三态; 未登记=None
    def _f(cx, cy):
        for (kx, ky), v in d.items():
            if abs(cx - kx) <= 6 and abs(cy - ky) <= 6:
                return v
        return None
    return _f

# T10 ★核心(2026-11-27 用户定稿·两套判台不能并存): 台子模式绿线 None = 给不出归属 = 不介入。
#        旧口径"None 落 Y 带兜底分档"已作废: 它把算不出归属的怪凭空定档(还会塞进 cross 造出跨台
#        目标), 正是用户点名的"台子模式兜底实际在乱触发, 经常人物乱动"(真机 slope 23 拍全 0,
#        判不出 4 条全是没吸附到绿线的背景误检: 锚差-11/-52/-127)。
#        成对硬断言: 台子模式近怪/上层怪都必须两桶全空; 若哪天 Y 差被接回台子模式, 这两支变红。
c10, x10, _r10, s10 = call([mk(966, 435)], mode=MULTI, lock_fn=lambda a, b, c: True,
                           gl_fn=gl(None), other_fn=lambda a, b: True)      # 近怪 dy=-32
c10b, x10b, _r10b, s10b = call([mk(966, 235)], mode=MULTI, lock_fn=lambda a, b, c: True,
                                gl_fn=gl(None), other_fn=lambda a, b: True)  # 上层怪 dy=-232
chk('T10 台子模式绿线None不介入(两桶全空·不吃Y差)',
    len(c10) == 0 and len(x10) == 0 and len(c10b) == 0 and len(x10b) == 0,
    '近cand=%d cross=%d | 上层cand=%d cross=%d slope=%d'
    % (len(c10), len(x10), len(c10b), len(x10b), len(s10b)))

# T10c ★绑定验证(用户「把这个Y差的绑定到自由打怪上, 不要让他在台子上生效」的另一半):
#        random 一支必须逐行等价保留——同样两只怪(只差 dy), 在 random 下仍按 Y 带翻转。
#        与 T10 成对: 同一输入, 台子模式全空 / 自由模式照常分档, 证明这把闸只拦台子。
c10c, x10c, _r10c, s10c = call([mk(966, 435)], gl_fn=gl(None), other_fn=lambda a, b: True)
c10d, x10d, _r10d, s10d = call([mk(966, 235)], gl_fn=gl(None), other_fn=lambda a, b: True)
chk('T10c random仍吃Y带分档(近→cand/上层→cross)',
    len(c10c) == 1 and len(x10c) == 0 and len(c10d) == 0 and len(x10d) == 1,
    '近cand=%d cross=%d | 上层cand=%d cross=%d'
    % (len(c10c), len(x10c), len(c10d), len(x10d)))

# T11 绿线 False(确认是别的台子) → 直接进 cross。与 None 不同路: False 定档跨台, None 走 T10 兜底分档
c11, x11, _r11, _s11 = call([mk(966, 435)], mode=MULTI, lock_fn=lambda a, b, c: True,
                            gl_fn=gl(False), other_fn=lambda a, b: True)
chk('T11 绿线False→cross', len(x11) == 1 and len(c11) == 0, 'cand=%d cross=%d' % (len(c11), len(x11)))

# T12 ★同台不看Y: 绿线 True 的坡上/高差怪(Y差-250)必须进 cand(走近打), 不落 cross
c12, x12, _r12, _s12 = call([mk(966, 217)], mode=MULTI, lock_fn=lambda a, b, c: True,
                            gl_fn=gl(True), other_fn=lambda a, b: True)
chk('T12 绿线True高差怪进cand(同台不看Y)', len(c12) == 1 and len(x12) == 0,
    'cand=%d cross=%d' % (len(c12), len(x12)))

# T13 勾选闸仍优先: 绿线 True 但 other_fn False(站未勾选台) → 三档全不进
c13, x13, _r13, s13 = call([mk(966, 217)], mode=MULTI, lock_fn=lambda a, b, c: True,
                           gl_fn=gl(True), other_fn=lambda a, b: False)
chk('T13 勾选闸不过则全不进', len(c13) == 0 and len(x13) == 0,
    'cand=%d cross=%d' % (len(c13), len(x13)))

# T14 X 闸没拆光: 绿线 None/False 的别台怪, 锁窗不过 → 三档全不进
c14, x14, _r14, _s14 = call([mk(966, 435)], mode=MULTI, lock_fn=lambda a, b, c: False,
                            gl_fn=gl(None), other_fn=lambda a, b: True)
chk('T14 别台+锁窗不过→不进水', len(c14) == 0 and len(x14) == 0, 'cand=%d cross=%d' % (len(c14), len(x14)))

# T15 自由模式 Y 带腿必须还在(本次没把它清掉): 无绿线时超带怪仍按 Y 带落 cross
c15, x15, _r15, _s15 = call([mk(966, 235)])
chk('T15 random 的Y带分档未受损', len(x15) == 1 and len(c15) == 0, 'cand=%d cross=%d' % (len(c15), len(x15)))
c15b, x15b, _r15b, _s15b = call([mk(966, 435)])
chk('T15b random 带内怪仍 cand', len(c15b) == 1 and len(x15b) == 0, 'cand=%d cross=%d' % (len(c15b), len(x15b)))

# ---- select_combat_target 层: L2(旧锁掉出台) / L3(原位补打) 改绿线后的行为差异 ----
def sel(target, monsters, gfn, alive=True, tier='in'):
    return cl.select_combat_target(PX, PY, monsters, [], SKR, 500,
                                   target[0], target[1], alive,
                                   attack_y_up=YUP, attack_y_down=YDN, allow_cross=True,
                                   lock_tier=tier, combat_mode=MULTI,
                                   platform_lock_x_fn=lambda a, b, c: True,
                                   same_greenline_fn=gfn,
                                   other_platform_ok_fn=lambda a, b: True)

# T20 ★L2 生效: 绿线 True=同台 → 旧锁不得被判成"掉出台"踢走; 且落点必须是【当帧真框】
#     (用户铁律: 锁怪/打怪一律取当贞最新框, 禁止沿用出手时刻旧点 → 期望值是真框 700,435 而非旧坐标 700,200)
_r20 = sel((700, 200), [mk(700, 435)], gl(True))
chk('T20 同台旧锁未被踢走(锁当帧真框)', _r20.get('target') == (700, 435)
    and _r20.get('state') in ('cast', 'pursue'),
    'state=%s target=%s' % (_r20.get('state'), _r20.get('target')))

# T21 ★L2 反向: 旧锁 Y差-27 在Y带内(旧口径会续锁别台空打), 但绿线 False=别台 → 必须落 pick 重选
_r21 = sel((700, 440), [mk(966, 435)], gl(False))
chk('T21 别台旧锁被绿线踢掉重选', _r21.get('target') != (700, 440),
    'state=%s target=%s' % (_r21.get('state'), _r21.get('target')))

# T20b 对照: 同一场景只换绿线结果(True/False), 结论必须不同 → 证明判台唯一来自绿线
chk('T20b 绿线True与False结论不同', _r20.get('target') != _r21.get('target')
    or _r20.get('state') != _r21.get('state'),
    'True:%s/%s vs False:%s/%s' % (_r20.get('state'), _r20.get('target'),
                                   _r21.get('state'), _r21.get('target')))

# T22 ★L3 生效: 旧锁脱检+X在射程内, Y差-17 在带内(旧会照旧坐标补打), 绿线 False → 不许补打
_r22 = sel((700, 450), [mk(966, 435)], gl(False), alive=False)
chk('T22 别台旧坐标不补打(改锁当帧真框)', _r22.get('target') == (966, 435),
    'state=%s target=%s' % (_r22.get('state'), _r22.get('target')))

# T23 ★与 T22 成对: 唯一差别是绿线返回值 → 同台(True)才允许沿旧坐标补打
_r23 = sel((700, 450), [mk(966, 435)], gl(True), alive=False)
chk('T23 同台旧坐标可补打', _r23.get('state') == 'cast' and _r23.get('target') == (700, 450),
    'state=%s target=%s' % (_r23.get('state'), _r23.get('target')))

# T24 符号级复查: 用 ast 判【代码引用】是否清零(字符串/docstring 里的沿革说明不算引用)
import ast as _ast
_src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         'combat_logic.py'), encoding='utf-8').read()
_tree = _ast.parse(_src)
import io as _io, tokenize as _tk
# 剥注释后的 token 流: 沿革注释里写的旧写法不该算"残留引用"(本轮第三次被注释骗, 立此为法)
_toks_joined = ' '.join(_t.string for _t in _tk.generate_tokens(_io.StringIO(_src).readline)
                        if _t.type != _tk.COMMENT)
_names = set()
for _nd in _ast.walk(_tree):
    if isinstance(_nd, (_ast.Name, _ast.Attribute)):
        _names.add(_nd.attr if isinstance(_nd, _ast.Attribute) else _nd.id)
    elif isinstance(_nd, _ast.Assign):  # 常量定义也算引用面
        for _t in _nd.targets:
            if isinstance(_t, _ast.Name):
                _names.add(_t.id)
chk('T24 CROSS_X_MAX 代码引用=0(ast)', 'CROSS_X_MAX' not in _names,
    'ast符号集命中=%s' % ('CROSS_X_MAX' in _names,))
chk('T24b 旧 _gdy 判台写法已清', '_gdy' not in _names and '_gdy0' not in _names,
    '命中=%s' % [n for n in _names if n.startswith('_gdy')])
# T24c ★按 11-26 二次定稿重写: 原断言验的是上一版口径("None 与 False 合一"), 口径已变→旧断言随旧口径退场。
#      新口径要证的是: 台子模式段内【绝不引用任何 Y 带变量】, 且 False/None 两支语义分开。
_a24 = _src.find("if combat_mode in ('single', 'multi') and same_greenline_fn is not None:")
_b24 = _src.find('# 自由模式(random)')
_seg = _src[_a24:_b24] if (_a24 > 0 and _b24 > _a24) else ''
_YW = ('eff_up', 'eff_down', '_pool_y_up', '_pool_y_down', '_in_band')
chk('T24c 台子模式段取到(非空, 防恒真)', len(_seg) > 200, 'seg_len=%d' % len(_seg))
chk('T24d 台子模式段零Y带引用(Y带兜底只留给random)',
    not [w for w in _YW if w in _seg],
    '段内命中=%s' % [w for w in _YW if w in _seg])
chk('T24f False→cross 与 None→丢弃 两支齐全',
    '_gl is False' in _seg and 'cross.append' in _seg and 'continue' in _seg,
    '见段内结构')
# T24e 非空断言: 证明 token 流真的取到了内容, 且对"已知仍存在"的写法能命中 → 防 T24c 恒真冒充 PASS
chk('T24e 元规则:token流非空且可搜到现存写法', len(_toks_joined) > 5000
    and 'same_greenline_fn' in _toks_joined, 'len=%d' % len(_toks_joined))

bad = [r for r in R if not r[1]]
for n, ok, info in R:
    print('%s %s%s' % ('PASS' if ok else 'FAIL', n, ('  <%s>' % info) if info else ''))
print('---\n%d/%d 通过' % (len(R) - len(bad), len(R)))
sys.exit(1 if bad else 0)
