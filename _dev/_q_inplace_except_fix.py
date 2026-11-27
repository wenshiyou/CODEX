# -*- coding: utf-8 -*-
"""原地验收链 12 处「吞真动作异常」补限频留痕。

口径(全部统一, 不新造机制):
  except Exception: pass  ->  except Exception as _e: self._ulog('异常', '[原地打怪·异常] <白话> %s: %s', key='吞口|<点位>')
  - _ulog 是现成统一出口(logger_hub), 异常类不受运行闸、自动进【异常】栏+debug.log、限频归因在 hub 内(默认 5000ms)。
  - 不新增时间戳字段、不新增函数、不改任何判定/发键逻辑。
纪律: 每处 old 必须全文唯一命中, 且必须紧跟 `except Exception:` + `pass` 两行;
      任一条断言不过 -> 整个脚本不写文件。
"""
import os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DT = os.path.join(ROOT, "dt_main.py")
SRC = open(DT, encoding="utf-8").read()

KEYS = {
    '掉台归位·算台心X失败': 'falljump_center_x',
    '掉台归位·起跳发键失败': 'falljump_start_hold',
    '掉台归位·收势松键失败': 'falljump_release_a',
    '掉台归位·跑动发键失败': 'falljump_run_hold',
    '掉台归位·到位松键失败': 'falljump_release_b',
    '掉台归位·补移向中心发键失败': 'falljump_center_hold',
    '挪动·窄台松攻击键失败': 'mvstart_release_narrow',
    '挪动·窄台分支整段失败': 'mvstart_narrow_block',
    '挪动·常规松攻击键失败': 'mvstart_release_norm',
    '挪动·后退到点松键失败': 'mvstep_release_back',
    '挪动·收尾松键失败': 'mvstep_release_end',
    '原地·归位后对朝向发键失败': 'inplace_cast_reface',
}

def key_of(tag):
    return KEYS[tag]

# 逐处显式给整段 old/new(含缩进与锚定行), 不靠行号定位。
PAIRS = [
    # 01 L10500 算台心X(在 try 里算 _cx)
    ("        except Exception:\n            pass\n        _mmp = getattr(self, \"_player_map_pos\", None)",
     "        except Exception as _e:\n            self._ulog('异常', '[原地打怪·异常] 掉台归位·算台心X失败 %s: %s' % (type(_e).__name__, _e),\n                       key='吞口|falljump_center_x')\n        _mmp = getattr(self, \"_player_map_pos\", None)"),
    # 02 L10528 起跳发键
    ("            self._combat_move_dir = \"right\" if _vk == VK_RIGHT else \"left\"\n        except Exception:\n            pass\n        self._inplace_falljump = {",
     "            self._combat_move_dir = \"right\" if _vk == VK_RIGHT else \"left\"\n        except Exception as _e:\n            self._ulog('异常', '[原地打怪·异常] 掉台归位·起跳发键失败 %s: %s' % (type(_e).__name__, _e),\n                       key='吞口|falljump_start_hold')\n        self._inplace_falljump = {"),
    # 03 L10651 收势松键
    ("                self._release_combat_move()\n            except Exception:\n                pass\n        _ph = str(_fj.get('phase', 'run'))",
     "                self._release_combat_move()\n            except Exception as _e:\n                self._ulog('异常', '[原地打怪·异常] 掉台归位·收势松键失败 %s: %s' % (type(_e).__name__, _e),\n                           key='吞口|falljump_release_a')\n        _ph = str(_fj.get('phase', 'run'))"),
    # 04 L10728 跑动发键
    ("                self._combat_move_dir = \"right\" if _vk == VK_RIGHT else \"left\"\n            except Exception:\n                pass\n            _fj['phase'] = 'run'",
     "                self._combat_move_dir = \"right\" if _vk == VK_RIGHT else \"left\"\n            except Exception as _e:\n                self._ulog('异常', '[原地打怪·异常] 掉台归位·跑动发键失败 %s: %s' % (type(_e).__name__, _e),\n                           key='吞口|falljump_run_hold')\n            _fj['phase'] = 'run'"),
    # 05 L10748 到位松键
    ("                    self._release_combat_move()\n                except Exception:\n                    pass\n                _fj['held'] = False",
     "                    self._release_combat_move()\n                except Exception as _e:\n                    self._ulog('异常', '[原地打怪·异常] 掉台归位·到位松键失败 %s: %s' % (type(_e).__name__, _e),\n                               key='吞口|falljump_release_b')\n                _fj['held'] = False"),
    # 06 L10772 补移向中心发键
    ("                self._combat_move_dir = 'right' if _vk == VK_RIGHT else 'left'\n            except Exception:\n                pass\n            _fj['tries'] = _t + 1",
     "                self._combat_move_dir = 'right' if _vk == VK_RIGHT else 'left'\n            except Exception as _e:\n                self._ulog('异常', '[原地打怪·异常] 掉台归位·补移向中心发键失败 %s: %s' % (type(_e).__name__, _e),\n                           key='吞口|falljump_center_hold')\n            _fj['tries'] = _t + 1"),
    # 07 L11634 窄台松攻击键
    ("                            self._inplace_release_atk_keys()\n                        except Exception:\n                            pass\n                        self._inplace_facing = _dir\n",
     "                            self._inplace_release_atk_keys()\n                        except Exception as _e:\n                            self._ulog('异常', '[原地打怪·异常] 挪动·窄台松攻击键失败 %s: %s' % (type(_e).__name__, _e),\n                                       key='吞口|mvstart_release_narrow')\n                        self._inplace_facing = _dir\n"),
    # 08 L11648 窄台整段
    ("        except Exception:\n            pass\n        # ★★[18:36用户「挪也是向后,不是向前」]退的方向 = 怪的反方向(远离怪)",
     "        except Exception as _e:\n            self._ulog('异常', '[原地打怪·异常] 挪动·窄台分支整段失败 %s: %s' % (type(_e).__name__, _e),\n                       key='吞口|mvstart_narrow_block')\n        # ★★[18:36用户「挪也是向后,不是向前」]退的方向 = 怪的反方向(远离怪)"),
    # 09 L11665 常规松攻击键
    ("                self._inplace_release_atk_keys()\n            except Exception:\n                pass\n            self._inplace_facing = _dir       # 挪动带动朝向,同步记录",
     "                self._inplace_release_atk_keys()\n            except Exception as _e:\n                self._ulog('异常', '[原地打怪·异常] 挪动·常规松攻击键失败 %s: %s' % (type(_e).__name__, _e),\n                           key='吞口|mvstart_release_norm')\n            self._inplace_facing = _dir       # 挪动带动朝向,同步记录"),
    # 10 L11737 后退到点松键
    ("                self._release_combat_move()\n            except Exception:\n                pass\n            _mv[\"phase\"] = \"pause\"",
     "                self._release_combat_move()\n            except Exception as _e:\n                self._ulog('异常', '[原地打怪·异常] 挪动·后退到点松键失败 %s: %s' % (type(_e).__name__, _e),\n                           key='吞口|mvstep_release_back')\n            _mv[\"phase\"] = \"pause\""),
    # 11 L11791 收尾松键
    ("            self._release_combat_move()\n        except Exception:\n            pass\n        self._inplace_mv = None               # 循环结束:重置定时+无伤监测重新武装",
     "            self._release_combat_move()\n        except Exception as _e:\n            self._ulog('异常', '[原地打怪·异常] 挪动·收尾松键失败 %s: %s' % (type(_e).__name__, _e),\n                       key='吞口|mvstep_release_end')\n        self._inplace_mv = None               # 循环结束:重置定时+无伤监测重新武装"),
    # 12 L12165 归位后对朝向发键
    ("                self._press_game_key(\"left\" if _side < 0 else \"right\", duration=_dpt)\n            except Exception:\n                pass",
     "                self._press_game_key(\"left\" if _side < 0 else \"right\", duration=_dpt)\n            except Exception as _e:\n                self._ulog('异常', '[原地打怪·异常] 归位后对朝向发键失败 %s: %s' % (type(_e).__name__, _e),\n                           key='吞口|inplace_cast_reface')"),
]

out = SRC
bad = []
for i, (o, n) in enumerate(PAIRS, 1):
    c = out.count(o)
    if c != 1:
        bad.append((i, c, o[:70]))
        continue
    out = out.replace(o, n, 1)

if bad:
    print("ABORT 以下片段命中次数不为 1, 未写文件:")
    for i, c, s in bad:
        print("  #%d 命中%d  %r" % (i, c, s))
    sys.exit(1)

# 反向自检: 补完必须仍是 12 个新 key, 且没碰任何判定/发键行
for k in KEYS.values():
    if out.count("吞口|" + k) != 1:
        print("ABORT key %s 出现 %d 次" % (k, out.count("吞口|" + k)))
        sys.exit(1)
print("OK 12 处全部唯一命中, 新 key 各 1 个")

open(DT, "w", encoding="utf-8", newline="").write(out)
print("净增行 = %d (预期 +24: 每处 1 行换 3 行)" % (len(out.splitlines()) - len(SRC.splitlines())))
print("剩余 except:pass(原地段) = %d (预期 63-12=51)" %
      sum(1 for i in range(10225, 12700)
          if re.match(r"^\s*except Exception:\s*$", out.splitlines()[i - 1])
          and re.match(r"^\s*pass\s*$", out.splitlines()[i])))
