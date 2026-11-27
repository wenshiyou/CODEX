# -*- coding: utf-8 -*-
"""离线最小复现: 只喂『有怪+无伤害』, 看 _empty_frames 为什么涨不上去, 卡在哪个闸。
   对照两种攻击戳: ①攻击戳比喂账戳新(真机跨钟) ②同戳(不跨钟)。"""
import io, re, inspect, sys
src = io.open(r'G:\DeskTools_src\target_state.py', encoding='utf-8', errors='ignore').read()
cls = re.search(r'class\s+(\w+)', src)
print('模块内类名:', cls.group(1) if cls else '无(可能是函数式)')
ns = {}
exec(compile(src, 'target_state.py', 'exec'), ns)
CN = cls.group(1)
C = ns[CN]
try:
    print('构造签名:', inspect.signature(C.__init__))
except Exception as e:
    print('签名失败', e)

def build():
    for args in ((), (None,), (), ):
        try:
            return C(*args)
        except TypeError:
            continue
    try:
        return C()
    except TypeError as e:
        print('构造失败:', e); return None

for tag, skew in (('①攻击戳晚于喂账戳(真机跨钟)', 110.0), ('②攻击戳=喂账戳(不跨钟)', 0.0)):
    st = build()
    if st is None:
        break
    try:
        st._miss_max = 3
    except Exception:
        pass
    print('\n================ %s ================' % tag)
    print('%-6s %-9s %-7s %-9s %-8s %-8s %-7s %s' % ('轮', 'now', 'empty', 'watch', '_strike', '_r_atk', 'dead', '备注'))
    base = 3000000.0
    for k in range(6):
        now = base + k * 250.0
        # 按下攻击: 真机上主线程刷账的时刻比这一帧的喂账戳晚 skew
        try:
            st.note_attack(now + skew)
            st.note_strike(now + skew, side=1)
        except Exception as e:
            print('note 失败', e)
        try:
            st.feed_monsters([(100, 100, 140, 130, 0.8)], now_ms=now)
        except Exception as e:
            print('feed_monsters 失败', e)
        try:
            st.feed_dmg(now_ms=now)
        except Exception:
            try:
                st.feed_dmg(now, [])
            except Exception as e:
                print('feed_dmg 失败', e)
        w = st._in_dead_watch() if hasattr(st, '_in_dead_watch') else '?'
        print('%-6d %-9.0f %-7s %-9s %-8s %-8s %-7s' % (
            k, now, getattr(st, '_empty_frames', '?'), w,
            round(float(getattr(st, '_strike_ms', 0) or 0)),
            getattr(st, '_r_atk', '?'),
            st.dead(now) if hasattr(st, 'dead') else '?'))
    print('最终: empty=%s dead=%s kind=%s' % (getattr(st, '_empty_frames', '?'),
          st.dead(base + 6 * 250.0) if hasattr(st, 'dead') else '?',
          getattr(st, '_dead_pub_kind', '?') or getattr(st, 'dead_kind', '?')))
