# -*- coding: utf-8 -*-
"""BUG-A 补丁: _krel_loop 里"点按到期遇到按住态就丢弃抬起义务"→ 交回唯一出口。

真因(代码定位, 非猜测): dt_main.py:32669-32676
  32670  due.append(self._krel_pending.pop(_vk) + (_vk,))   ← 先把待抬条目弹掉
  32672  if vk in _combat_held_keys or vk == _atk_hold_vk:
  32674      pass                                            ← 抬起义务被丢弃, 条目已不在表里
  32676  else: _inject_key(vk, up=True)
按住态一侧的抬键只在"还有怪要打/判死KILL收尾"等路径里发生; 一旦 有目标=否 让那些路径早退,
两边互相等对方抬 → 攻击键永远压着(真机: 02:03:34 之后再无 keyup, 直到 02:04:23 停止才补抬)。

修: 到期时若这根键在按住态名下, 就调用按住态的唯一出口 _release_atk_hold(force=True)
    让它"抬起 + 清 _atk_hold_vk/键册"一次做完; 出口本身幂等, 不会重复抬出副作用。
    不再出现"弹掉条目然后什么都不做"的第三种状态。

规矩: 每处替换前 assert 命中特征, 不符就整体中止不写文件。
"""
import io

P = r"C:\DeskTools_src\dt_main.py"
with io.open(P, encoding="utf-8") as f:
    L = f.read().split("\n")


def s(n):
    return L[n - 1]


def chk(n, must, why):
    got = s(n).strip()
    assert must in got, "行%d 预期含 %r 实际=%r (%s)" % (n, must, got[:80], why)


chk(32670, "self._krel_pending.pop(_vk)", "pending 弹出")
chk(32672, "_combat_held_keys", "按住态判定")
chk(32673, "_atk_hold_vk", "按住态判定")
chk(32674, "pass", "被丢弃的抬起义务")

NEW = [
    "                    # ★★[2026-11-15 BUG-A 根治] 原来这里是 `pass`(注释:正在按住的键不抬,否则只跳不走),",
    "                    #   但 32670 已经把这条 pending 条目 pop 走了 —— 抬起义务【就地作废】,",
    "                    #   而按住态那侧的抬键只挂在『还有怪要打/判死KILL收尾』这些路径上;",
    "                    #   一旦 有目标=否 让那些路径早退, 两边互相等对方抬 → 攻击键永远压着",
    "                    #   (真机: 02:03:34 之后再无 keyup, 直到 02:04:23 手动停止才补发抬起)。",
    "                    #   正确做法: 到期时这根键若挂在按住态名下, 就交回按住态的唯一出口",
    "                    #   _release_atk_hold(force=True) —— 它负责『抬起 + 清 _atk_hold_vk + 清键册』,",
    "                    #   幂等、不会重复抬; 从此不存在『条目被弹掉但没人抬』的第三种状态。",
    "                    self._release_atk_hold(force=True)",
]

# 那个 if 跨两行(32672 以反斜杠续行到 32673), 所以两行都要原样保留, 只替换 32674 的 pass。
assert s(32672).rstrip().endswith("\\"), "32672 应是续行, 实际=%r" % s(32672)[-30:]
L[32672 - 1:32674] = [s(32672), s(32673)] + NEW
with io.open(P, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(L))
print("OK: _krel_loop 的『pass 丢弃抬起义务』已改为交回 _release_atk_hold(force=True)")
