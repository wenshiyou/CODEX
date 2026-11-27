# -*- coding: utf-8 -*-
"""小位移重锚口 L2 专卷  [2026-11-27用户定稿"偏移要修:没运行也要准,检测到移位要能自己复位刷新"]

背景实锤(23:21:58 那次启动):档案 rect=(8,48) 而窗口真在 (16,38),小窗校验同帧高分(0.993)命中基点、
偏差 (+8,-10) 已知,却没人改 rect —— 唯一会改 rect 的全屏找回被血条槽见证(:5267)拦住,
结果偏了 100 秒,只有等点运行才恢复。本卷钉新重锚口 `_reanchor_from_frame_hit` 的五条口径。

手法:从盘上源码切出 _rect_from_anchor_hit / _reanchor_from_frame_hit / _rect_on_screen
三段真码,绑到同一个桩宿主上跑(不用桩函数替身,防"测了个假的")。
"""
import os
import re
import sys
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []
LOGS = []


def check(name, cond, detail=''):
    if cond:
        print('  [PASS] %s' % name)
    else:
        print('  [FAIL] %s  %s' % (name, str(detail)[:170]))
        FAILS.append(name)


SRC = open(os.path.join(ROOT, 'dt_main.py'), 'r', encoding='utf-8').read()


def grab(fn_name):
    i = SRC.index('    def %s(self' % fn_name)
    m = re.search(r'\n    def ', SRC[i + 10:])
    end = SRC.index('\n    def ', i + 10)
    return SRC[i:end]


blk = '\n'.join(grab(n) for n in ('_rect_from_anchor_hit', '_reanchor_from_frame_hit', '_rect_on_screen'))
check('Z0 三段真码都切到', all(n in blk for n in ('_rect_from_anchor_hit', '_reanchor_from_frame_hit', '_rect_on_screen')),
      '切块失败 len=%d' % len(blk))

SR = {"rect": {"left": 8, "top": 48, "width": 1280, "height": 720},
      "anchor": {"offset": [249, 693], "margins": [249, 693, 1003, 6], "w": 28, "h": 21, "template": "anchor_base.png"}}
ANC = SR["anchor"]
DESK_W, DESK_H = 1920, 1080


def _dbg(msg, force=False, **kw):
    LOGS.append(str(msg))


class _StubUser32:
    """桌面尺寸必须是桩:不桩就读到跑卷这台机的真屏,A10(超桌面拒绝)会因屏大而假通过。"""

    @staticmethod
    def GetSystemMetrics(idx):
        return DESK_W if idx == 0 else DESK_H


ns = {'_debug_log': _dbg, 'os': os, 'time': __import__('time'), 'getattr': getattr, 'user32': _StubUser32}
exec(compile('class Host:\n' + blk, '<sliced>', 'exec'), ns)
Host = ns['Host']
Host.REANCHOR_MAX_PX = 24
Host.ANCHOR_DRIFT_TOL_PX = 6


class Stub(Host):
    """补上重锚口要碰的外部动作,并记录有没有被调。"""

    def __init__(self, running=False, rect=None, wr=(8, 48), pend=None):
        self._running = running
        self.window_rect = {"left": wr[0], "top": wr[1], "width": 1280, "height": 720}
        self._screen_region_cache = {"rect": dict(rect or SR["rect"]), "anchor": dict(ANC)}
        self._rect_pending = dict(pend) if pend is not None else None
        self.calls = {"upd": 0, "lock": 0, "save": 0}

    def _anchor_margins(self, anc, sr):
        m = anc.get("margins") or []
        return tuple(m) if len(m) == 4 else None

    def _load_screen_region(self):
        return dict(self._screen_region_cache)

    def _update_window_rect(self):
        self.calls["upd"] += 1
        r = self._screen_region_cache["rect"]
        self.window_rect = {"left": r["left"], "top": r["top"], "width": r["width"], "height": r["height"]}

    def _set_screen_locked(self, v):
        self.calls["lock"] += 1

    def _save_screen_region_rect(self, r):
        self.calls["save"] += 1
        return True

    def _game_parked(self):
        return False


# 本次实锤现场: 帧内命中位 (257,683),记录位 (249,693) → 位移 (+8,-10);正确 rect 应为 (16,38)
HX, HY = 257, 683
DDX, DDY = 8, -10

# ================= Z组:桩自证(先证明尺子是准的) =================
_z = Stub()
check('Z1 桌面桩生效:合法rect判真', _z._rect_on_screen({"left": 16, "top": 38, "width": 1280, "height": 720}) is True,
      '桩没装好,后面全假')
check('Z2 跑飞的rect判假', _z._rect_on_screen({"left": 1908, "top": 38, "width": 1280, "height": 720}) is False, '')
check('Z3 唯一推导口算出的就是档案真值(16,38)',
      _z._rect_from_anchor_hit(8 + HX, 48 + HY, ANC, _z._screen_region_cache)
      == {"left": 16, "top": 38, "width": 1280, "height": 720},
      _z._rect_from_anchor_hit(8 + HX, 48 + HY, ANC, _z._screen_region_cache))

# ================= A组:真码行为 =================
s = Stub(running=False)
ok = s._reanchor_from_frame_hit(HX, HY, ANC, "base1", DDX, DDY)
for _d in LOGS:
    print('  [LOG] %s' % _d[:150])
check('A1 未运行态照样复位(返回True)', ok is True, ok)
check('A2 rect 被改成正确值(16,38)',
      s._screen_region_cache["rect"]["left"] == 16 and s._screen_region_cache["rect"]["top"] == 38,
      s._screen_region_cache["rect"])
check('A3 重建了 window_rect(11-12那个坑,漏这步=白做)', s.calls["upd"] == 1, s.calls)
check('A4 抓屏闸保持开(锁屏置真)', s.calls["lock"] == 1, s.calls)
check('A5 内存生效后 window_rect 与档案一致',
      s.window_rect["left"] == 16 and s.window_rect["top"] == 38, s.window_rect)
check('A6 第一次不写档案(等连续两次同值)', s.calls["save"] == 0, s.calls)

s2 = Stub(running=False, pend={"left": 16, "top": 38, "width": 1280, "height": 720})
s2._reanchor_from_frame_hit(HX, HY, ANC, "base1", DDX, DDY)
check('A7 第二次同值才落盘(与全屏找回同一把闸)', s2.calls["save"] == 1, s2.calls)

s3 = Stub(running=True)
ok3 = s3._reanchor_from_frame_hit(HX, HY, ANC, "base1", DDX, DDY)
check('A8 运行态也能复位(不改停止语义,只让rect先跟上)', ok3 is True and s3.calls["upd"] == 1, s3.calls)

for ddx, ddy, tag in ((31, 0, "31px=标题栏同分镜像位"), (0, 40, "Y向40px"), (-25, 0, "-25px")):
    s4 = Stub()
    _before = dict(s4._screen_region_cache["rect"])
    ok4 = s4._reanchor_from_frame_hit(HX, HY + (ddy - DDY), ANC, "base1", ddx, ddy)
    check('A9 超24px一律不动rect (%s)' % tag,
          ok4 is False and s4._screen_region_cache["rect"] == _before and s4.calls["upd"] == 0,
          'ret=%r rect=%r calls=%r' % (ok4, s4._screen_region_cache["rect"], s4.calls))

s5 = Stub(wr=(1900, 1070))          # 窗口原点在桌面角外,推导出的新矩形必超桌面
ok5 = s5._reanchor_from_frame_hit(HX, HY, ANC, "base1", DDX, DDY)
check('A10 新矩形超桌面=拒绝(脏值保护)', ok5 is False, 'ret=%r rect=%r' % (ok5, s5._screen_region_cache["rect"]))

s6 = Stub()
s6._screen_region_cache = {}
check('A11 无档案不动手', s6._reanchor_from_frame_hit(HX, HY, ANC, "base1", DDX, DDY) is False, '')
s7 = Stub()
s7.window_rect = {}
check('A12 无 window_rect 不炸(False)',
      s7._reanchor_from_frame_hit(HX, HY, ANC, "base1", DDX, DDY) in (False, True), '')
check('A13 边界值 24px 采纳、25px 拒绝',
      Stub()._reanchor_from_frame_hit(HX, HY, ANC, "base1", 24, -24) is True
      and Stub()._reanchor_from_frame_hit(HX, HY, ANC, "base1", 25, 0) is False, '')

# ================= B组:源码钉(口径唯一 + 不许回潮) =================
body = grab('_reanchor_from_frame_hit')
check('B1 rect 推导只走唯一口 _rect_from_anchor_hit',
      '_rect_from_anchor_hit(' in body and body.count('["left"] =') == 0
      and re.search(r'"left":\s*_?[a-z]', body) is None, '重锚口里出现手算 left')
check('B2 落盘闸复用同一个 _rect_pending(不留第二套)',
      '_rect_pending' in body and '_save_screen_region_rect' in body, '没复用现成闸')
check('B3 必须重建 window_rect', '_update_window_rect()' in body, '漏了=11-12 老坑复发')
check('B4 异常不许静默吞(带槽名+force)',
      'force=True' in body and 'slot' in body and 'pass' not in body.split('except Exception as _re')[1],
      'except 分支退回静默')
check('B5 重锚口内不看运行态(不分运行/不运行)',
      '_running' not in body, '出现 _running 判定=又把未运行态挡在外面')

# 调用点必须不在运行态分支里
call_idx = SRC.index('self._reanchor_from_frame_hit(_hx, _hy, anc, slot, _ddx, _ddy)')
seg = SRC[max(0, call_idx - 1400):call_idx]
check('B6 调用点挂在"超容差"分支内、且在报警之前',
      ('ANCHOR_DRIFT_TOL_PX' in seg and SRC.index('self._base_drift_alarm(slot, _ddx, _ddy)', call_idx - 500) > call_idx),
      '调用点位置不对')
check('B7 调用点未被 _running 包住',
      not re.search(r'if\s+.*_running.*:\s*(?:#[^\n]*\n\s*)*(?:try:\s*\n\s*)?self\._reanchor_from_frame_hit', SRC),
      '又被运行态挡了')

# 用户 10-27 定稿的三道保护一条不许少
check('B8 全屏找回的血条见证未被削弱', '_witness_slots_on_screen(screen, _new_rect)' in SRC, '见证被删=越过定稿')
check('B9 运行中漂移仍照旧停止', "_stop_all('基点漂移报警')" in SRC, '停止语义被动过')
check('B10 报警去重 30s 未改', "_base_drift_fired_t" in SRC and "30.0" in SRC, '')
check('B11 上限常量只有一个定义(=24)',
      len(re.findall(r'REANCHOR_MAX_PX\s*=\s*\d+', SRC)) == 1 and 'REANCHOR_MAX_PX = 24' in SRC,
      '出现多套值')
check('B12 重锚口全工程唯一实现、唯一调用',
      len(re.findall(r'def _reanchor_from_frame_hit', SRC)) == 1
      and len(re.findall(r'self\._reanchor_from_frame_hit\(', SRC)) == 1,
      '出现第二套/第二调用点')

# ★旧口径文案不许回潮(用户规矩:日志/注释必须与判据同步;口径已改成"移位当场复位")
check('B13 旧字样"运行期零查找"已清干净(易被读成"运行期什么都不纠")',
      SRC.count('运行期零查找') == 0, '残留 %d 处' % SRC.count('运行期零查找'))
check('B14 旧字样"只记录不报警"已清干净(现未运行也复位)',
      SRC.count('只记录不报警') == 0, '残留 %d 处' % SRC.count('只记录不报警'))
check('B15 报警函数文档串已写明分工(报警归它、复位归重锚口且不分运行态)',
      '_reanchor_from_frame_hit 完成' in grab('_base_drift_alarm')
      and '不分运行态' in grab('_base_drift_alarm'), '文案没跟判据')
check('B16 采集/启动两处文案已加"移位会自动复位"限定',
      SRC.count('移位会自动复位') + SRC.count('当场改 rect') + SRC.count('当场复位') >= 2,
      '仍留着"永久保存"的旧印象')

print('\n失败 %d' % len(FAILS))
if FAILS:
    print('清单: ' + ', '.join(FAILS))
sys.exit(1 if FAILS else 0)
