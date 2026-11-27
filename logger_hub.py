# -*- coding: utf-8 -*-
"""LoggerHub —— 独立日志模块（对接打怪，但不与打怪绑死）。

【职责边界】
  只做"日志 / 自动归因 / 争抢检测 / 落盘"，不做任何打怪决策、不发键、不截图。
  决策侧（dt_main / combat_logic）只通过本模块的接口记录动作与行为，不把判定写进来。

【四分类（沿用 2026-11-06 定稿）】
  动作：纯动作（正在攻击/向右走/起跳），不带理由 → 打怪栏 + debug.log
  行为：带原因（向怪移动-原因锁怪） → 行为栏 + debug.log
  状态：状态事件，一去一回成套（state_gone/state_back） → 行为栏 + debug.log
  异常：应做未做/争抢/无归属，条件触发，红字，不受运行闸 → 异常栏 + debug.log

【自动归因】
  每个动作沿调用栈自动找来源业务函数 → 机制名；已知来源用正式名，新来源自动登记函数名；
  找不到来源的动作自动走异常。新功能无需专门写日志，本模块自动追到根因。

【争抢检测】
  同一时刻两个机制对同一自由度（水平/垂直/攻击）发相反指令，自动识别并写异常栏；
  本模块只记录、不仲裁，不影响决策。
"""

import os
import re
import sys
import time
import threading

MODULE_NAME = "日志中心"

# 异常红字（BGR，与 dt_main LOG_RED 同口径）
LOG_RED = (0, 0, 220)

# 已知来源 → 正式机制名（没列到的来源自动用函数名当机制名）
_MV_SRC_NAME = {
    '_platform_retreat_tick': '掉台归位·拉回',
    '_inplace_edge_check_once': '端点拉回',
    '_fall_begin_and_run': '掉台归位·跑跳',
    '_fall_return_tick': '掉台归位',
    '_transit_step': '跨层走位',
    '_gap_cross_tick': '跨层走位',
    # ★[2026-11-11 用户定稿] 打怪=原地打(不走位), 走路=巡路; 两者绝不混写成「打怪走位」
    '_dt_approach_step': '巡路',
    '_direct_tick': '巡路',
    '_combat_tick': '打怪',
    '_roam_tick': '巡路',
    # ★[2026-11-11] 停止松键是【动作】不是机制: 换成真正触发它的功能名。
    '_stop_random': '停止运行',
    '_stop_by_hotkey': 'F12热键停止',
    '_start_inplace': '启动原地打怪',
    '_stop_inplace': '退出原地打怪',
    '_vital_scan_tick': '血伤检测',
    # ★★[2026-11-13 用户「从函数名到模块名或机制名, 转换成中文自动填上去, 不要填一串英文」]
    #   下面是 AST 扫出的【全部 _press_game_key 真实调用者】, 中文机制名按各函数
    #   docstring 的职责登记(有据可查, 不猜); 未登记的新来源仍由 _cn_owner 自动
    #   归类成中文。栈归因会跳过发键管道停在这里, 所以「由【X】发起」直接用中文,
    #   日志里绝不出现 _xxx 这类英文函数名。
    '_inplace_cast': '原地打怪·转身出手',
    '_inplace_hold_tick': '原地打怪',
    '_inplace_turn_check': '原地打怪·朝向校验',
    '_inplace_goto_arrived': '原地打怪·归位到站',
    '_inplace_jump_key': '掉台归位·起跳',
    '_inplace_pk_finish': '定点捡物·收工',
    '_pk_passive_tick': '被动捡物',
    '_pickup_tick': '自动捡物',
    '_check_auto_potion': '加药',
    '_check_timed_potions': '加药·定时',
    '_descend_step': '跨层走位·下行',
    '_ladder_mm_start_jump': '跨层走位·上梯起跳',
    '_climb_state_machine': '跨层走位·爬梯',
    '_jump_marks_tick': '跳跃标记',
    '_jump_do_jump': '跳跃标记·起跳',
    '_do_teleport': '瞬移',
    '_chat_press_enter': '聊天回车',
    # ★★[2026-11-12 用户「『发键结束』要写模块或机制名称」] 下面这些是【发键管道】,
    #   不是机制: 栈归因绝不停在这里, 必须越过它们找到真正发起按键的业务模块
    #   (巡路/打怪/掉台归位/跨层走位/加药/捡物...)。已挪进 _SKIP_FUNCS。
}
# 运行中其它模块用的旧名 → 正式中文名(只在日志显示层归一, 不改判定)
_ALIAS_CN = {
    '打怪走位': '打怪',
    '巡路走位': '巡路',
    '追怪走位': '巡路',
    '无怪对向巡游': '巡路',
    '无怪巡游': '巡路',
}

# ★★[2026-11-12 用户「日志自动添加功能:有动作没来源地的,主动查出模块名或完整机制名,
#   绑定上并打印出来」] 机制名全集(命中任一=这条日志已有来头,不再自动绑来源):
#   由 归因表值 + 别名表键值 + 散用机制名 合成, 唯一一份, 新机制名在这里登记。
_MECH_WORDS = frozenset(
    list(_MV_SRC_NAME.values()) + list(_ALIAS_CN.keys()) + list(_ALIAS_CN.values()) + [
        '原地打怪', '捡物', '加药', '自动登录', '血伤检测', '识别线程', '检测线程',
        '没伤害后退', '选台跨层', '解卡', '瞬移', '学习', '巡游', '待机', '跳高打',
        '掉台归位·端点跑跳', '掉台归位·对中', '归位补台中心', '拉回后回脸',
    ])

# ★[2026-11-11 用户定稿] 归属自解析: 【所有日志都要有归属(发键机制)】。
#   第一次没有归属、正文里出现「未知 / 无方向 / 无来源 / 无...」是正常的;
#   但出现之后必须能被【自动发现并归类】: 沿调用栈追到真实业务函数 → 中文机制名,
#   登记进本表, 之后同类日志直接用学到的归属替换占位词, 下次不再出现那些空词。
#   ★只在日志唯一模块里做, 不新建第二套归因; 不碰用户单独定稿的日志文案。
_OWNER_UNKNOWN = ('未知', '无方向', '无来源', '无归属', '无机制', '无原因')
# 未登记的英文函数名 → 中文机制名(按函数名关键字自动归类, 不逐函数硬编码)
_OWNER_RULE = (
    ('vital', '血伤检测'), ('dmg', '血伤检测'), ('hp_', '血伤检测'),
    # ★★[2026-11-12 用户「『发键』要写模块或机制名称」] 未知函数按关键字归类成
    # 【机制名】, 不再归类成"发键/攻击发键"这种动作词(动作词不是来头)。
    ('attack', '打怪'), ('atk', '打怪'),
    ('roam', '巡路'), ('ladder', '跨层走位'), ('transit', '跨层走位'),
    ('gap_', '跨层走位'), ('pick', '捡物'), ('potion', '加药'),
    ('detect', '识别线程'), ('monster', '识别线程'), ('yolo', '识别线程'),
    ('combat', '打怪'), ('direct', '巡路'), ('approach', '巡路'),
    ('move', '走位'), ('walk', '走位'), ('fall', '掉台归位'),
    ('stuck', '解卡'), ('unstick', '解卡'),
    ('scan', '检测线程'), ('tick', '检测线程'),
)


def _cn_owner(name):
    """★归属唯一归一: 已知中文机制名直接返回; 英文函数名按关键字自动归类成中文。
    ★[2026-11-11 用户定稿] 打怪=原地打, 走路=巡路, 两者不许混写成「打怪走位」。
    ★★[2026-11-12 用户「『发键结束』要写模块或机制名称」] 发键/抬键这类【动作词】
      不是机制、不是来头 → 返回空串(=无归属), 由调用方沿栈/登记机制补真实来头。
      绝不再让"发键/点按发键/异步抬键"出现在"原因"里。"""
    if not name:
        return ''
    s = str(name).strip()
    if not s:
        return ''
    if s in ('发键', '点按发键', '攻击发键', '异步抬键', '巡路按键', '巡路抬键',
             '点按定时抬起'):
        return ''    # ★动作词不是机制名(2026-11-12 用户定稿)
    # ★[2026-11-11] 只要含中文就是已归一的机制名(F12热键停止 这类字母开头也算),
    #   不再因为首字符是 ASCII 被下面关键字规则兜底成「打怪」。
    if not s.startswith('_') and (not s[:1].isascii()
                                   or any('\u4e00' <= _c <= '\u9fff' for _c in s)):
        return _ALIAS_CN.get(s, s)    # 旧名归一: 打怪走位→打怪, 追怪走位→巡路
    low = s.lower()
    # 先判"停止松键"一整类(函数名里常带 key, 会被下面的 key 规则抢走)
    if 'stop' in low or ('release' in low and 'key' in low):
        return '停止松键'
    for _kw, _cn in _OWNER_RULE:
        if _kw in low:
            return _cn
    return '打怪'                     # 兜底=战斗主线程, 绝不返回英文/未知


def _owner_fp(msg):
    """日志指纹: 去掉数字/空白, 同类日志共用一个已学到的归属(下次不再出现空词)。"""
    try:
        return re.sub(r'\s+', '', re.sub(r'[+-]?\d+(?:\.\d+)?', '#', str(msg)))[:120]
    except Exception:
        return str(msg)[:120]


# 沿调用栈跳过的底层函数名（不是真实业务来源）
_SKIP_FUNCS = (
    '_set_combat_move', '_release_combat_move', '_release_keys_on_stop', '_hold_combat_key',
    '_release_combat_key', '_release_move_conflicts',
    '_release_atk_hold', '_mv_auto_src',
    # ★★[2026-11-12 用户「『发键结束』要写模块或机制名称」] 发键管道函数整类跳过:
    #   归因绝不停在"发键/点按发键/异步抬键"这种动作词上, 必须越过它们找到
    #   真正发起按键的业务模块(机制名), 这样"X结束,Y开始"两边才都是真实来头。
    '_inject_key', '_send_win_key', '_press_game_key',
    '_key_down', '_key_up', '_krel_loop', '_release_all_keys',
    '_flush_attack_before_action', '_lift_four_log',
    # hub 自身的入口
    'action', 'behavior', 'state_gone', 'state_back', 'exception',
    'whiff', 'rlog', 'rlog_throttle', 'behavior_state', 'add_log',
    'intent', '_emit', 'attack_beat', '_ulog',
    'state_once', '_state_once',
    '_dir_rel', '_learn_owner', '_owner_fp', '_cn_owner',
)


# ★[2026-11-11 用户定稿] 「一致/相反」唯一比对处(纯显示, 不进决策)。
#   人物朝向【直接同步唯一方向模块 role_direction.value_cn 的中文输出】, 日志侧
#   一点换算都不做; 目标方位取唯一方位模块 _combat_dir_word。
#   旧 bug: dt_main 曾拿 str(value) 的首字符 '1' 去比中文「右」→ 永远「无关」
#   (真机193条全是无关, 一致/相反 0 条)。★判定方向只发生在 role_direction。
# ★[2026-11-11 用户定稿] 没有左右分量(纯上/下) → 返回 '' 由调用方省略该段, 绝不写「无关」。
# ★[2026-11-12 09:14 判定改固定 Y 阈值后] 方位词一律带左/右前缀(右上/左上/右下/左下/左/右),
#   故实际必有一致/相反; 此处保留无左右分量时省略的兜底, 比对逻辑一字未改。
# ★★[2026-11-12 10:56 八方向定稿] 上面「一律带左/右前缀」只对左/右/四个斜向成立;
#   纯「上」「下」(X 在 ±100 带内) 没有左右分量 → 本函数返回 '', 调用方省略该段即可,
#   比对逻辑与兜底依然正确, 无需改动。
def _dir_rel(dir_word, align):
    """目标方位 vs 角色方向模块输出的中文朝向 → 一致/相反; 无左右分量返回 ''。
    ★本模块零换算: align 已是 role_direction.value_cn, 只做相等比较。"""
    try:
        a = str(dir_word or '').strip()[:1]
        b = str(align or '').strip()[:1]
        if a in ('左', '右') and b in ('左', '右'):
            return '一致' if a == b else '相反'
    except Exception:
        pass
    return ''


def _obj_norm(obj):
    """★[2026-11-28 收口] 结算行"对象"字段的【唯一】归一口: 非 怪物/血条/伤害 一律算怪物。

    原来这段逻辑在 _atk_parts 与 _atk_parts_ui 里各复制一份(一字不差), 兜底腿要第三份就成
    三把尺, 会出现"面板显示对象是怪物、兜底却判成不是怪物"这种自相矛盾(规矩: 一个结论只在一处算)。
    空/非法值算怪物这条口径本身【未改动】, 只是收成一口 —— 三处调用行为逐字等价。"""
    _o = str(obj or "").strip()
    if _o not in ("怪物", "血条", "伤害"):
        _o = "怪物"
    return _o


def _atk_parts(tag, obj, pos, px, py, dir_word, align, sim, feat, note=""):
    """★★[2026-11-12 用户定稿] 攻击结算一行 —— 【正常攻击】和【空打】共用同一套字段,
    只有开头两个字不同(用户:「正常攻击也是一样的弄出来,和空打一样」「五百MS内一共出一条」):
        空打 左边 人怪方向一致 对象是怪物 偏移x=-58 偏移y=-9 编号#161 相似度0.64
    ①方位=八方向长词形(左边/右边/上边/下边, 斜向=左上角…), 同一个方位模块
    ②人怪方向=人物朝向 vs 目标方位, 比不了(纯上下)写无
    ③对象=怪物/血条/伤害, 永远这三种之一(不可能"对象无")
    ④偏移=打点-人物点, 算不出写无
    ⑤编号/相似度: 只有对象是【怪物】才填(YOLO上真有的值, 没有写无); 血条和伤害不填
    ⑥备注: 只有调用方核实过的「超出范围攻击」, 没有就不写
    多一个字都不加。"""
    try:
        _o = _obj_norm(obj)      # ★2026-11-28 原三份里的第一份复制删除, 改调唯一归一口
        _p = [str(tag)]
        _p.append(str(dir_word or "右"))
        _p.append("人怪方向" + (_dir_rel(dir_word, align) or "无"))
        _p.append("对象是" + _o)
        try:
            if pos:
                _p.append("偏移x=%+d 偏移y=%+d" % (int(pos[0]) - int(px or 0),
                                                  int(pos[1]) - int(py or 0)))
            else:
                _p.append("偏移无")
        except Exception:
            _p.append("偏移无")
        if _o == "怪物":
            _f = str(feat or "").strip()
            _p.append("编号" + (_f if _f and _f != "无" else "无"))
            _s = str(sim or "").strip()
            _p.append("相似度" + (_s if _s and _s != "无" else "无"))
        if note:
            _p.append(str(note))
        return " ".join(_p)
    except Exception:
        return str(tag)


def _atk_parts_ui(tag, obj, pos, px, py, dir_word, align, sim, feat, note=""):
    """★[2026-11-13 用户定稿] 攻击结算【面板精简版】, 与落盘完整版 _atk_parts 同签名:
      ①字段标签缩短(人怪方向一致→向一致, 对象是怪物→怪, 相似度→似, 编号→#);
      ②算不出的字段(人怪方向/偏移/编号/相似度)整段省略, 绝不写'无', 不强制固定格式;
      ③方位去'边/角'(左边→左, 左上角→左上)。落盘 debug.log 仍用 _atk_parts 完整长句。"""
    try:
        _o = _obj_norm(obj)      # ★2026-11-28 原三份里的第二份复制删除, 与 _atk_parts 同一口
        _p = [str(tag)]
        _p.append(str(dir_word or "右").replace("边", "").replace("角", ""))
        _rel = _dir_rel(dir_word, align)
        if _rel:
            _p.append("向" + _rel)
        _p.append({"怪物": "怪", "血条": "血", "伤害": "伤"}[_o])
        if pos:
            try:
                _p.append("x=%+d y=%+d" % (int(pos[0]) - int(px or 0),
                                            int(pos[1]) - int(py or 0)))
            except Exception:
                pass
        if _o == "怪物":
            _f = str(feat or "").strip().lstrip("#")
            if _f and _f != "无":
                _p.append("#" + _f)
            _s = str(sim or "").strip()
            if _s and _s != "无":
                _p.append("似" + _s)
        if note:
            _p.append(str(note))
        return " ".join(_p)
    except Exception:
        return str(tag)


# ★[2026-11-13 用户定稿] 普通动作/行为/异常的【面板显示层】精简表(有序, 长串在前):
#   只做固定子串缩短, 不删数字/原因/模块名; debug.log 落盘仍用原文, 这里只影响面板。
_UI_SUBS = (
    ("向左移动", "左移"), ("向右移动", "右移"),
    ("向上移动", "上移"), ("向下移动", "下移"),
    ("找不到控制来源(没有模块登记原因)", "无来源"),
    ("未运行(停止闸)", "停止闸"),
    ("游戏不在前台(禁止抢焦点)", "非前台"),
    ("停止移动", "停移"),
    ("角色转身-向", "转身 向"),
    ("追怪走位", "追怪"),
    ("跨层走位:", "跨层 "),
    ("距离差", "距"),
    ("按下", "按"), ("抬起", "抬"),
    ("原因：", "因："),
)


def _ui_text(text):
    """普通日志面板精简: 按 _UI_SUBS 缩短固定短语; 其余原样, 信息不丢。"""
    try:
        s = str(text)
        for _a, _b in _UI_SUBS:
            s = s.replace(_a, _b)
        return s
    except Exception:
        return str(text)


class LoggerHub(object):
    """独立日志中心：自包含三栏存储、自动归因、限频、争抢检测、debug.log 落盘。"""

    def __init__(self, log_max=50, script_dir=None):
        # ---- 运行闸 / 限频 / 状态成套 ----
        self._run = True
        self._last = {}                 # 限频时间戳（毫秒）
        # ★[2026-11-11 用户「预览看不到空打的是什么」] 空打回调: 每结算一条空打把
        #   (点, 编号, 说明) 抛给主循环, 由主循环记成画面标记(预览红框+文字)。
        self._whiff_sink = None
        # ★[2026-11-28 兜底腿] 上面 :750 异常报警的限频账, 在本类唯一初值点显式登记(不许 getattr 默认裸跑:
        #   一旦别处也读写它, 排查时看不出这是谁的账)。它不参与任何判定, 只限频一条报警。
        self._whiff_sink_err_t = 0
        self._state_open = {}          # 状态成套登记
        self._state_token = {}         # ★[2026-11-11]状态去重: key -> 上次发出的状态身份(token)
        # ---- 自动归因 ----
        self._mv_src = {}             # {来源函数名: 机制名}（自动学习，进程内有效）
        # ★[2026-11-11 用户定稿] 归属自学习: 日志指纹 → 已学到的中文发键机制。
        #   第一次出现空词属正常(登记+自动归类), 之后同类日志绝不再显示空词。
        self._owner_learned = {}      # {日志指纹: 中文归属}
        self._owner_first = set()     # 已完成"首次发现并自动归类"的指纹
        # ---- 三栏存储 ----
        self.log_max = log_max
        self.runtime_logs = []        # 打怪动作
        self.behavior_logs = []       # 行为原因
        self.exception_logs = []      # 异常
        self._logs = []               # UI 底部日志（去重）
        # ---- UI 滚动/悬停状态 ----
        self.log_hover = False
        self.log_leave_t = 0.0
        self.log_scroll = 0
        self.behavior_scroll = 0
        self.exception_scroll = 0
        # ---- 热路径限频 / 状态上屏 ----
        self._rlog_last = {}
        self._bstate_last_msg = None
        self._bstate_last_t = 0
        self._lock_times = []
        # ---- 争抢检测：{(axis): {mechanism: value}} 当前时间窗 ----
        self._intents = {}            # axis -> {mechanism: (value, ts_ms)}
        self._conflict_last = {}      # 争抢限频
        # ---- 落盘目录 ----
        self.script_dir = script_dir or self._default_dir()
        # ---- 停止原因 ----
        self.stop_reason = ''
        # ---- 可注入的写栏/落盘回调（解耦：宿主提供则走宿主，默认走自存储）----
        self._w_rlog = None        # fn(msg, color, log)
        self._w_addlog = None      # fn(msg)
        self._w_debug = None       # fn(msg, force)

    def set_writers(self, rlog_fn=None, addlog_fn=None, debug_fn=None):
        """宿主注入写栏/落盘回调。注入后 hub 只做归因/限频/分类/争抢，落地交宿主，UI 零改动。"""
        if callable(rlog_fn):
            self._w_rlog = rlog_fn
        if callable(addlog_fn):
            self._w_addlog = addlog_fn
        if callable(debug_fn):
            self._w_debug = debug_fn



    # ============================================================
    # 基础配置
    # ============================================================
    @staticmethod
    def _default_dir():
        if getattr(sys, 'frozen', False):
            return os.path.dirname(sys.executable)
        return os.path.dirname(os.path.abspath(__file__))

    def set_run(self, on):
        """同步运行闸（异常不受闸）。"""
        on = bool(on)
        if on != self._run:
            # ★[2026-11-11] 运行态切换才重置状态身份: 开机第一条状态日志必报;
            #   绝不能每帧清(主循环每帧调 set_run), 否则去重全失效=照旧刷屏。
            self._run = on
            self._state_token.clear()

    def set_hover(self, hovering):
        self.log_hover = bool(hovering)

    def set_leave_t(self, t):
        self.log_leave_t = float(t)

    # ============================================================
    # 落盘 debug.log（含 20MB 轮转）
    # ============================================================
    def debug_log(self, msg, force=False):
        """写 debug.log；非运行态不写（force=True 豁免：异常/停止必须落盘）。"""
        try:
            if not force and not self._run:
                return
            if self._w_debug is not None:
                self._w_debug(msg, force)
                return
            path = os.path.join(self.script_dir, "debug.log")
            if os.path.exists(path) and os.path.getsize(path) > 20 * 1024 * 1024:
                bak = path + ".bak"
                if os.path.exists(bak):
                    os.remove(bak)
                os.rename(path, bak)
            with open(path, "a", encoding="utf-8") as f:
                f.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), msg))
        except Exception:
            pass

    def log_stop(self, reason):
        """停止带原因：当场写一行 [停止]，并记下原因供 atexit 带出。"""
        try:
            self.stop_reason = str(reason)
            self.debug_log("[停止] 原因=%s 线程=%s" % (
                self.stop_reason, threading.current_thread().name), force=True)
        except Exception:
            pass

    # ============================================================
    # 自动归因
    # ============================================================
    def _auto_src(self):
        """沿调用栈找第一个真实业务函数 → 【中文】机制名；找不到返回 None。
        ★[2026-11-11 用户定稿] 未登记的新来源自动归类: 英文函数名按关键字
        映射成中文机制名(发键/打怪/巡路/检测...), 绝不返回英文或"无来源"。"""
        try:
            _f = sys._getframe(1)
            for _ in range(10):
                _fn = _f.f_code.co_name
                if _fn not in _SKIP_FUNCS:
                    _name = self._mv_src.get(_fn)
                    if _name is None:
                        _name = self._mv_src.setdefault(
                            _fn, _cn_owner(_MV_SRC_NAME.get(_fn) or _fn))
                    else:
                        _name = _cn_owner(_name)
                    return _name
                _f = _f.f_back
        except Exception:
            pass
        return None

    def _learn_owner(self, msg, src, kind=None):
        """★归属自学习唯一入口: 返回 (处理后的正文, 中文归属)。
        第一次出现「未知/无方向/无来源/无...」= 正常, 但当场自动查出发键机制、
        归类并登记; 下一次同类日志就用学到的归属把空词替换掉, 不再出现空词。
        归属永远来自调用栈(真实业务函数), 日志侧零猜测。
        ★★[2026-11-12 用户「日志自动添加功能:有动作没来源地的,主动查出模块名或
        完整机制名,绑定上并打印出来」] 动作/行为行正文里【没有任何机制名】、也没有
        来源=/原因：标记 → 主动把查到的模块名/完整机制名【绑定】到这条日志上打印
        (「 来源=X」), 并记进学习表——同类日志以后直接带, 异步线程栈归因拿不到时
        用学到的归属顶上。"""
        try:
            _owner = _cn_owner(src) or '打怪'
            _s = str(msg)
            _fp = _owner_fp(_s)
            _bads = [_w for _w in _OWNER_UNKNOWN if _w in _s]
            if _fp not in self._owner_learned:
                self._owner_learned[_fp] = _owner
                if len(self._owner_learned) > 400:
                    self._owner_learned.clear()
                    self._owner_first.clear()
                    self._owner_learned[_fp] = _owner
                if _bads:
                    self._owner_first.add(_fp)
                    # 第一次: 让"没有归属"这件事本身可见, 并写明已自动归到哪个机制
                    self._raw_exception(
                        "归属自动归类 原因：首次出现空词%s 归属=%s" % (_bads[0], _owner))
            elif _bads and _fp in self._owner_first:
                # 下次起: 同类日志用学到的真实归属顶掉【所有】空词
                for _w in _bads:
                    _s = _s.replace(_w, self._owner_learned[_fp])
            # ★自动绑定来源: 只认动作/行为行; 已有机制名或 来源=/原因： 的不再重复绑。
            # ★★[2026-11-12 用户「空打 … 来源=打怪, 来源=打怪这几个字不要」]
            #   空打/正常攻击 是【固定七项】的结算行(方位/人怪方向/对象/偏移/编号/相似度),
            #   末尾再挂一个「来源=打怪」就是多出来的字 → 这两类行一律不自动绑来源。
            if kind in ('动作', '行为') \
                    and not _s.startswith('空打 ') and not _s.startswith('正常攻击 ') \
                    and not any(_w in _s for _w in _MECH_WORDS) \
                    and '来源=' not in _s and '原因：' not in _s:
                _owner_use = self._owner_learned.get(_fp) or _owner
                _s = "%s 来源=%s" % (_s, _owner_use)
            return _s, _owner
        except Exception:
            return str(msg), '打怪'

    # ============================================================
    # 三栏分发
    # ============================================================
    def add_log(self, msg):
        """UI 底部日志：和上一条完全相同则吞掉（同一问题只发一次）。"""
        if self._w_addlog is not None:
            self._w_addlog(msg)
            return
        if self._logs and self._logs[-1] == msg:
            return
        self._logs.append(msg)
        if len(self._logs) > 20:
            self._logs = self._logs[-20:]

    def rlog(self, msg, color=None, log='combat'):
        """三栏分发（新信息在顶部方向的存储，UI 侧按自己的顺序渲染），并同步 UI 底部。"""
        if color is None:
            color = (40, 40, 40)
        if self._w_rlog is not None:
            self._w_rlog(msg, color, log)
            return
        entry = {"t": time.strftime("%H:%M:%S"), "msg": msg, "color": color}
        can_scroll = (not self.log_hover) and (
            time.time() - self.log_leave_t >= 2.0)
        if log == 'behavior':
            self.behavior_logs.append(entry)
            if len(self.behavior_logs) > self.log_max:
                self.behavior_logs = self.behavior_logs[-self.log_max:]
            if can_scroll:
                self.behavior_scroll = 0
            self.add_log("[%s] %s" % (entry["t"], msg))
        elif log == 'exception':
            self.exception_logs.append(entry)
            if len(self.exception_logs) > self.log_max:
                self.exception_logs = self.exception_logs[-self.log_max:]
            if can_scroll:
                self.exception_scroll = 0
            self.add_log("[%s] %s" % (entry["t"], msg))
        else:
            self.runtime_logs.append(entry)
            if len(self.runtime_logs) > self.log_max:
                self.runtime_logs = self.runtime_logs[-self.log_max:]
            if can_scroll:
                self.log_scroll = 0

    def rlog_throttle(self, key, msg, interval_ms=700, color=None, log='combat'):
        """同一 key 限频上屏，用于每帧热路径，避免刷屏。"""
        now = int(time.time() * 1000)
        if now - self._rlog_last.get(key, 0) >= interval_ms:
            self._rlog_last[key] = now
            self.rlog(msg, color, log=log)

    def behavior_state(self, msg, color=None, log='behavior'):
        """当前状态实时上屏：文案一变立即打，同一状态持续每满 1 秒再打一条。"""
        if not msg:
            return
        now = int(time.time() * 1000)
        if msg == self._bstate_last_msg:
            if now - self._bstate_last_t >= 1000:
                self._bstate_last_t = now
                self.rlog(msg, color, log=log)
        else:
            self._bstate_last_msg = msg
            self._bstate_last_t = now
            self.rlog(msg, color, log=log)

    # ============================================================
    # 统一出口（四分类 + 自动归因 + 限频）
    # ============================================================
    def _emit(self, kind, msg, key=None, color=None, ttl_ms=5000, allow_stopped=False):
        """统一日志出口。返回 True=真的发出。
        ★[2026-11-11 用户定稿] '统计'=纯检测/计数数字类, 统一落【打怪栏】,
          不占行为栏/异常栏; 与动作/行为/异常共用同一套限频+归因, 不新造第二套。"""
        try:
            # 先运行闸（异常不受闸），再限频；被闸拦下不消耗限频名额。
            # ★★[2026-11-13] 例外: 面板输入值变动(allow_stopped) 非运行态照常打印。
            if kind != '异常' and not self._run and not allow_stopped:
                return False
            # ★★[2026-11-16 用户「动作不变不报一次」] 动作只认"变了才报":
            #   同一动作文案没变就吞掉; 时间节流对动作不生效(否则 锁怪→清怪→锁怪 1 秒内会被压掉)。
            if kind == '动作':
                _raw = str(msg)
                if getattr(self, '_last_act', None) == _raw:
                    return False
                self._last_act = _raw
            else:
                k = str(key) if key else (str(kind) + "|" + str(msg))
                now = int(time.time() * 1000)
                if now - int(self._last.get(k, 0) or 0) < int(ttl_ms):
                    return False
                self._last[k] = now
                if len(self._last) > 500:
                    self._last.clear()
                    self._last[k] = now

            # ★[2026-11-11 用户定稿] 每条日志都必须有归属:
            #   沿调用栈自动查发键机制 → 中文名; 出现「未知/无方向/无来源」时
            #   首次正常(当场自动归类并登记), 下次同类日志用学到的归属顶掉空词。
            # ★[2026-11-10] 不拼 (%s) 前缀: 归因名以前是英文函数名, 每条带一遍又长又乱;
            #   现在已统一成中文短名, 正文保持原样, 归属只在需要时写进正文。
            full, _owner = self._learn_owner(msg, self._auto_src(), kind=kind)
            if not _owner:
                _owner = '打怪'

            if kind == '异常':
                self.rlog("[异常] %s" % _ui_text(full),
                          color=LOG_RED, log='exception')
                self.debug_log("[异常] " + str(full), force=True)
                return True
            # ★[2026-11-11 用户定稿] 统计/检测数字类统一进【打怪栏】,
            #   不占行为栏(行为栏只留"动作+原因"), 异常栏只留真异常。
            if kind == '统计':
                self.rlog(_ui_text(full), color=color, log='combat')
                self.debug_log("[统计] " + str(full))
                return True
            if kind == '动作':
                self.rlog(_ui_text(full), log='combat')
                self.debug_log("[动作] " + str(full))
            else:
                self.rlog(_ui_text(full), color=color, log='behavior')
                self.debug_log("[%s] %s" % (kind, str(full)))
            return True
        except Exception:
            return False

    def _raw_exception(self, msg):
        """内部异常直写（不受限频/归因影响）。"""
        try:
            self.rlog("[异常] %s" % msg, color=LOG_RED, log='exception')
            self.debug_log("[异常] " + str(msg), force=True)
        except Exception:
            pass

    # ---- 对外四分类接口 ----
    def action(self, msg, key=None, color=None, ttl_ms=5000):
        return self._emit('动作', msg, key=key, color=color, ttl_ms=ttl_ms)

    def behavior(self, msg, key=None, color=None, ttl_ms=5000):
        return self._emit('行为', msg, key=key, color=color, ttl_ms=ttl_ms)

    def exception(self, msg, key=None, color=None, ttl_ms=5000):
        return self._emit('异常', msg, key=key, color=color, ttl_ms=ttl_ms)

    def conflict(self, should, actual, reason, by, key=None, ttl_ms=5000):
        """★[2026-11-10 用户定稿]「本当要做什么 / 实际没做成 / 原因 / 被哪个机制挡」
        这类"两个机制对着干, 该做的事没做成"的事件统一走这里 → 异常栏 + debug.log。
        只复用现成的 exception 出口(独一性), 不新开第二条通道; 默认同类 5 秒一条。"""
        try:
            msg = "本当%s 实际%s 原因：%s 挡下原因：%s" % (
                str(should), str(actual), str(reason), str(by))
            return self.exception(msg, key=key or ('conflict|' + str(by)),
                                  ttl_ms=ttl_ms)
        except Exception:
            return False

    def state_once(self, key, token, msg, kind='行为', color=None):
        """★[2026-11-11 用户定稿「没有换锁就不要一直显示,别的也一样,不要重复刷屏」]
        状态类日志唯一出口: 状态身份(token)没变就不重复上屏, 变了立即出一条。
        token 由调用方给【现成的状态结果】(如 B 线程的 _b_lock_time), 本模块只做相等比较,
        不自己另算"换没换", 保证同一功能只有一个判定口径。
        ★逐次事件(按键按下/抬起、攻击起手)不要走这里, 那些一条都不能丢。"""
        try:
            if kind != '异常' and not self._run:
                return False
            k = str(key)
            t = str(token)
            if self._state_token.get(k) == t:
                return False
            self._state_token[k] = t
            if len(self._state_token) > 300:
                self._state_token.clear()
                self._state_token[k] = t
            # ttl_ms=0: 状态真变了就必须立刻出, 不受 5 秒时间窗压制
            return self._emit(kind, msg, key=k, color=color, ttl_ms=0)
        except Exception:
            return False

    # ---- 状态成套 ----
    def state_gone(self, key, msg):
        try:
            if self._state_open.get(str(key)):
                return False
            self._state_open[str(key)] = True
            return self._emit('状态', msg, key='gone|' + str(key))
        except Exception:
            return False

    def state_back(self, key, msg):
        try:
            if not self._state_open.get(str(key)):
                return False
            self._state_open.pop(str(key), None)
            return self._emit('状态', msg, key='back|' + str(key))
        except Exception:
            return False

    # ---- 锁怪频繁异常 ----
    def note_lock_switch(self, cur_target, dir_word=""):
        try:
            now = int(time.time() * 1000)
            lst = [t for t in self._lock_times if now - t <= 1000]
            lst.append(now)
            self._lock_times = lst[-10:]
            if len(lst) >= 5:
                # ★[2026-11-12 用户「只要是和怪相关的,都加上去」「全部八方向」]
                #   原句一字不动, 只在句尾追加八方向方位(由调用方算好传入, 日志侧零换算)
                _dw = str(dir_word or "").strip()
                self.exception(
                    "锁怪频繁:1秒内换锁%d次(目标乱跳/两套逻辑抢锁?) 当前目标=%s%s" % (
                        len(lst), str(cur_target), (" 方位=" + _dw) if _dw else ""),
                    key='lock|frequent')
        except Exception:
            pass

    # ============================================================
    # 空打逐次记录（单独通道，不被限频吞）
    # ============================================================
    def whiff(self, target_sim, pos, side, round_no, reason="", align="未知",
              drive="", win_n=0, win_ms=500, mech="打怪",
              dir_word="右", dist=0, feat="", px=0, py=0, note=""):
        """0.5 秒窗口内【无血伤】的攻击结算（每窗一条，由 attack_beat 调用）。
        ★★[2026-11-11 用户定稿·空打六项] 一行必须说清六件事:
          ① 对象 = 怪物/血条/伤害（三选一，调用方已选好，本函数不再拼多项）
          ② 方位 = 八方向(打的点 - 人物)，来自唯一模块 _combat_dir_word
          ③ 方向 = 一致/相反（人物朝向 role_direction.value_cn 比对；纯上/下无左右分量→省略）
          ④ 相似度 = 锁点那一框的分（YOLO score / 血伤模板分），没有就"无"
          ⑤ 坐标 = 点(锁点) + 人(人物点)
          ⑥ 编号 = 怪池自增编号(#12) 或 "无"
        不再写「背景点/特征表过期」这类分不清的词(用户:你根本分不清)。"""
        try:
            # ★★[2026-11-12 用户「可以就按你这个,最后一笔的;正常攻击也是一样的弄出来,
            #   和空打一样」] 这一行的字段全部搬进 _atk_parts, 正常攻击与空打共用同一套,
            #   只有开头两个字不同; 本函数只负责"什么时候发"(0.5秒窗口, 一窗一条)。
            msg = _atk_parts("空打", drive, pos, px, py, dir_word, align,
                             target_sim, feat, note)
            msg_ui = _atk_parts_ui("空打", drive, pos, px, py, dir_word, align,
                                   target_sim, feat, note)
            # ★[2026-11-16 用户「攻击没有血伤也是异常, 连续5次以上才显示, 500MS一次」]
            #   预览红框照旧每窗画(_whiff_sink 非日志, 不动); 只有连续 >=5 窗无血伤
            #   才上【异常】栏, 之后每窗(500ms)一条; 前 4 窗静默(线索留 debug.log)。
            _streak = int(getattr(self, '_whiff_streak', 0) or 0)
            if _streak >= 5:
                self.rlog(msg_ui, color=LOG_RED, log='exception')
            self.debug_log("[空打] " + msg, force=True)
            # ★[2026-11-28 兜底腿] 把兜底要用的两条结论一并传成【结构化值】, 全用现成纯函数:
            #   · _dir_rel(dir_word, align)  = 面板那句"人怪方向相反"就是它(:218/:251), 同一纯函数
            #     同一对入参, 无状态同结果 → 不算第二把尺;
            #   · _obj_norm(drive)           = 面板那句"对象是怪物"的同一归一口。
            #   为什么不从 msg 文本里正则抠: 文案漂一个字兜底就瞎(与规矩4"日志与判据同步"同理)。
            try:
                if callable(getattr(self, '_whiff_sink', None)):
                    self._whiff_sink(pos, feat, msg, _dir_rel(dir_word, align), _obj_norm(drive))
            except Exception as _e:
                # 规矩5[2026-11-28] 原样 except:pass 整删。兜底腿的全部输入就挂在这条 sink 上,
                #   形参对不上/下游抛错一旦被静默吞, 表现就是"兜底悄悄不干活、日志零条"
                #   (11-26 实测先例: 执行器每帧抛 bool.lower 被吞 18 次、上梯段一次都没驱动过)。
                _now_e = int(time.time() * 1000)
                if _now_e - int(getattr(self, '_whiff_sink_err_t', 0) or 0) >= 5000:
                    self._whiff_sink_err_t = _now_e
                    self.debug_log("[空打钩子异常] %s: %s | 转向兜底将失效, 查 _whiff_sink 形参个数"
                                   % (type(_e).__name__, _e), force=True)
            return True
        except Exception:
            return False

    # ============================================================
    # 攻击结算唯一收口：0.5 秒一个窗口，正常攻击 / 空打二选一
    # ============================================================
    ATK_WIN_MS = 500

    def attack_beat(self, now_ms, striking, hit, drive, pos, side, align,
                    target_sim="无", mech="", dir_word="右", dir_h="右",
                    dist=0, feat='', px=0, py=0, note='', dir_cn=''):
        """★[2026-11-10 用户定稿] 每帧喂一次；每 0.5s 只出【一条】攻击结算日志：
            窗口内出现过血伤反馈 → "正常攻击"；否则 → "空打"(走 whiff)。
        口径统一：不再"空打按帧、攻击按按键次数"各算一套。
        hit / drive 由唯一模块 target_state 给(本函数不重复计算判据)，
        align 直接取唯一模块 role_direction 的 value_cn(中文输出, 日志侧零换算)。
        dir_word=八方向(空打专用), dir_h=水平词左/右(正常攻击专用), 均来自唯一方位模块。
        ★[2026-11-12 10:56 八方向定稿] 上面「八方向」的叫法从 01:04 沿用; 按 09:14 固定 Y 阈值
          (上>=90 / 下>=80, 中间带不带上下) + 10:56 X 分 ±100 两闸(带内=正上/正下不带左右,
          带外才带左/右) 组合, 唯一模块实际输出【8 个词】左/右/上/下/左上/右上/左下/右下,
          纯「上」「下」会产生; 正常攻击与空打都取同一份 dir, dir_h 只作兜底, 词形必须是纯字词。
        走 rlog + debug_log(force)，绕开 _emit 的 5 秒限频，保证 0.5s 一条不丢。"""
        emitted = False
        try:
            if not self._run:
                self._atk_win = None
                return False
            now = float(now_ms if now_ms else time.time() * 1000.0)
            st = getattr(self, '_atk_win', None)
            # ★★[2026-11-12 用户「只要检测到攻击就开始计时,在攻击后500MS内报一条」
            #   「500MS一条 不要多也不要少,空打和正常攻击五百MS内一共出一条」]
            #   ①没有攻击就【不计时】(原来每帧无条件开窗, 和"打没打"无关);
            #   ②一检出攻击就从那一帧开窗计时; ③满 500ms 结算一条(正常攻击/空打二选一, 只一条);
            #   ④结算完还在打 → 从这一帧重新计时(于是连续打 = 每 500ms 恰好一条, 不多不少);
            #     已经不打了 → 关窗, 等下次检出攻击再重新开始计时。
            if st is None:
                if not striking:
                    return False
                st = self._atk_win = {
                    't0': now, 'n': 0, 'hit': 0, 'striking': False,
                    'drive': drive, 'pos': pos, 'side': side, 'align': align,
                    'sim': target_sim, 'mech': mech,
                    'dir': dir_word, 'dir_h': dir_h, 'feat': feat,
                    'dist': dist, 'px': px, 'py': py, 'note': note, 'dir_cn': dir_cn,
                }
            # ★★结算必须【先于】本帧累计：满 0.5s 的旧窗只用旧窗自己的累计值出日志，
            #   当前帧的 striking/hit 一律归新窗。否则边界那一帧的血伤会串进旧窗,
            #   造成"明明有血伤却算成空打 / 没血伤却算成命中"的错位。
            if now - st['t0'] >= self.ATK_WIN_MS:
                if st['striking'] and st['n'] > 0:
                    _mech_cn = str(st['mech'] or "打怪")
                    if _mech_cn.startswith('_'):
                        _mech_cn = "打怪"
                    # ★[2026-11-11 用户定稿] 不人为按方位强制判空打: 纯上/下(离太远、
                    #   够不着)按正常机制走, 窗口内没有血伤反馈自然结算成「空打」。
                    #   方位只用于【显示】(正常攻击只用水平词, 空打才用八方向), 不进命中判据。
                    if st['hit'] > 0:
                        self._whiff_streak = 0      # ★有血伤 → 连续无血伤计数归零
                        _sig = str(st['drive'] or "").strip()
                        _reason_cn = ("识别到" + _sig) if _sig and _sig != "无信号" else "无信号"
                        # ★[2026-11-11 用户定稿] 正常攻击【只分左和右】: 用水平词 dir_h,
                        #   上/下与斜方向只在空打出现; 水平词必有左右分量 ⇒ 必有一致/相反。
                        # ★★[2026-11-12 00:51 用户定稿]「全部八方向」「你只加方向,别的不要动」
                        #   → 正常攻击也改八方向(与空打同一套词), 只用 dir(八方向) 替掉水平词,
                        #     其它各项(原因/相似度/方向一致)一字不动。
                        #     方向一致/相反仍由 _dir_rel 取首字比, 八方向首字就是左/右, 判据不变。
                        # ★★[2026-11-12 用户「正常攻击也是一样的弄出来,和空打一样」
                        #   「五百MS内一共出一条」] 字段与空打完全同一套(_atk_parts):
                        #   方位/人怪方向/对象/偏移/[编号/相似度]/[备注], 只有开头两字不同。
                        #   不再自带「原因：识别到血条」「来源=…」这些空打没有的项。
                        msg = _atk_parts("正常攻击", st.get('drive'), st.get('pos'),
                                         st.get('px'), st.get('py'),
                                         st.get('dir_cn') or st.get('dir'),
                                         st.get('align'), st.get('sim'),
                                         st.get('feat'), st.get('note') or '')
                        msg_ui = _atk_parts_ui("正常攻击", st.get('drive'), st.get('pos'),
                                               st.get('px'), st.get('py'),
                                               st.get('dir_cn') or st.get('dir'),
                                               st.get('align'), st.get('sim'),
                                               st.get('feat'), st.get('note') or '')
                        self.rlog(msg_ui, log='behavior')
                        self.debug_log("[攻击结算] " + msg, force=True)
                    else:
                        self._whiff_streak = int(getattr(self, '_whiff_streak', 0) or 0) + 1
                        self.whiff(st['sim'], st['pos'], st['side'], st['n'],
                                   reason="本窗无血伤", align=st['align'],
                                   drive=st['drive'], win_n=st['n'],
                                   win_ms=self.ATK_WIN_MS, mech=_mech_cn,
                                   dir_word=st.get('dir_cn') or st.get('dir') or "右",
                                   dist=st.get('dist') or 0, feat=st.get('feat') or '',
                                   px=st.get('px') or 0, py=st.get('py') or 0,
                                   note=st.get('note') or '')
                    emitted = True
                # 结算完: 这一帧还在打 → 从这一帧重新计时; 不打了 → 关窗等下次检出攻击
                if striking:
                    self._atk_win = {
                        't0': now, 'n': 0, 'hit': 0, 'striking': False,
                        'drive': drive, 'pos': pos, 'side': side, 'align': align,
                        'sim': target_sim, 'mech': mech,
                        'dir': dir_word, 'dir_h': dir_h, 'feat': feat,
                        'dist': dist, 'px': px, 'py': py, 'note': note, 'dir_cn': dir_cn,
                    }
                    st = self._atk_win
                else:
                    self._atk_win = None
                    return emitted
            if striking:
                st['striking'] = True
                st['n'] += 1
                st['pos'], st['side'], st['align'] = pos, side, align
                st['sim'], st['mech'], st['drive'] = target_sim, mech, drive
                st['dir'], st['dir_h'] = dir_word, dir_h
                st['dist'] = dist
                # ★★[2026-11-12 用户「编号也没」] 编号/人点原来只在窗口开窗那一帧登记一次,
                #   而点/相似度每帧都在刷新 → 同一行里「点」是最后一刀的位置、「编号」是第一刀
                #   的位置, 两半说的不是同一只怪(读数的人自然找不到编号)。跟点同帧一起刷新。
                st['feat'], st['px'], st['py'] = feat, px, py
                st['note'] = note
                st['dir_cn'] = dir_cn
            if hit:
                st['hit'] += 1
                st['drive'] = drive
            return emitted
        except Exception:
            return False

    # ============================================================
    # 主动权争抢 / 冲突自动检测
    # ============================================================
    def intent(self, axis, value, mechanism=None, now_ms=None):
        """记录某机制对某自由度的当前意图。
        axis: 'h'(水平) / 'v'(垂直) / 'atk'(攻击)；value: -1/0/1。
        同一时间窗内同一轴出现相反非零值 → 自动写异常。"""
        try:
            mech = mechanism or (self._auto_src() or "无来源")
            now = int(now_ms if now_ms is not None else time.time() * 1000)
            window = self._intents.setdefault(str(axis), {})
            # 清理 1000ms 以外的旧意图
            for m in list(window.keys()):
                if now - window[m][1] > 1000:
                    window.pop(m, None)
            window[mech] = (int(value), now)
            # 冲突判定：同一轴存在相反的非零方向
            signs = set(v for (v, t) in window.values() if v != 0)
            if 1 in signs and -1 in signs:
                detail = ", ".join(
                    "%s=%s" % (m, ("+" if v > 0 else str(v)))
                    for m, (v, t) in window.items() if v != 0)
                ck = "conflict|" + str(axis)
                if now - self._conflict_last.get(ck, 0) >= 5000:
                    self._conflict_last[ck] = now
                    self._raw_exception(
                        "争抢: 两个来源同时抢%s向主动权 (%s), 实际以决策侧为准, 帧=%d" % (
                            {"h": "水平", "v": "垂直", "atk": "攻击"}.get(str(axis), str(axis)),
                            detail, now))
        except Exception:
            pass

    # ============================================================
    # 给 UI 的只读快照
    # ============================================================
    def snapshot(self):
        return {
            'runtime': self.runtime_logs,
            'behavior': self.behavior_logs,
            'exception': self.exception_logs,
            'logs': self._logs,
            'scrolls': (self.log_scroll, self.behavior_scroll, self.exception_scroll),
        }
