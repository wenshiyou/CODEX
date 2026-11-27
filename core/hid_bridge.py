"""
硬件 HID 桥接模块（Arduino Pro Micro / ATmega32U4）

通过串口把键鼠指令发给自定义固件，由单片机以真实硬件 HID 信号发出，
不经过 Windows SendInput / keybd_event / mouse_event，因此不带软件注入标志。

固件协议（文本行，以 '\\n' 结束，大小写不敏感）：
  PING          -> OK
  M dx dy       -> 鼠标相对移动（单步 -127..127，超出由本模块拆分）
  W wheel       -> 滚轮
  LD / LU       -> 左键 按下 / 抬起
  RD / RU       -> 右键 按下 / 抬起
  KD key / KU key -> 键盘 按下 / 抬起
  RL            -> 释放所有鼠标键与键盘
成功回 OK，无法识别回 ERR。

设计要点：
  - 懒连接 + 自动重连；连接异常时返回 False，由调用方回退到原软件方案。
    - 全方法加锁，可被主循环与异步抬键守护线程并发调用。
    - 大位移自动拆成多个 ±127 小步，避免被固件 clamp 截断。
    - [2026-11-17 闪退卡键根治] 连接成功即发 RL 清残留按住态（上个进程闪退/被强杀
      留给固件的 KD 态会一直留着，新进程键账本是空的、不知道要松哪个）；连接期间
      每 500ms 一条 PING 心跳喂固件看门狗（宿主闪退→串口静默>2.5s→固件自动全放）。
"""
import time
import threading

try:
    import serial  # pyserial
except Exception:  # pragma: no cover - 环境缺库时优雅降级
    serial = None


# Windows 虚拟键码 -> 固件键名
VK_TO_HID = {}
# A-Z
for _i in range(26):
    VK_TO_HID[0x41 + _i] = chr(ord("a") + _i)
# 0-9
for _i in range(10):
    VK_TO_HID[0x30 + _i] = str(_i)
# 命名键
VK_TO_HID.update({
    0x20: "SPACE",
    0x26: "UP", 0x28: "DOWN", 0x25: "LEFT", 0x27: "RIGHT",
    0x21: "PGUP", 0x22: "PGDN", 0x24: "HOME", 0x23: "END",
    0x0D: "RETURN", 0x1B: "ESC", 0x09: "TAB",
    0x10: "SHIFT", 0x11: "CTRL", 0x12: "ALT",
})
# F1-F12
for _i in range(1, 13):
    VK_TO_HID[0x6F + _i] = "F%d" % _i


def find_arduino_port():
    """自动发现 Arduino 板子所在串口。
    优先匹配 Arduino USB VID（0x2341），其次任意 USB 串口（排除主板自带 COM 口）。
    找不到返回 None。"""
    try:
        from serial.tools import list_ports
        ports = list(list_ports.comports())
    except Exception:
        return None
    # 1) Arduino/32U4 原生 VID
    for p in ports:
        if getattr(p, "vid", None) == 0x2341:
            return p.device
    # 2) 任意 USB 串口（hwid 含 USB），避开 ACPI 主板通信口
    for p in ports:
        if "USB" in (p.hwid or "").upper():
            return p.device
    return None


class HidBridge:
    """单块 Arduino HID 桥的线程安全封装。"""

    STEP_MAX = 127

    def __init__(self, port="COM5", baudrate=115200, timeout=1.0,
                 verbose=False, log_fn=None):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.verbose = verbose
        self.log_fn = log_fn
        self._ser = None
        self._lock = threading.RLock()
        self._last_fail_t = 0.0
        self._retry_gap = 1.0  # 连接失败后至少间隔多久再重试
        # ★[2026-11-17 卡键根治] 心跳线程: 每 500ms 发 PING 喂固件"主机死亡看门狗",
        #   宿主进程闪退/卡死时固件串口静默>2.5s 自动 releaseAll, 键不卡死。
        self._ka_thread = None
        self._ka_stop = threading.Event()

    # ---------- 日志 ----------
    def _log(self, msg):
        if self.log_fn:
            try:
                self.log_fn(msg)
            except Exception:
                pass
        elif self.verbose:
            print("[HidBridge] %s" % msg)

    # ---------- 连接管理 ----------
    @property
    def connected(self):
        return self._ser is not None

    def _open(self):
        """尝试打开并 PING 握手。成功返回 True。"""
        if serial is None:
            return False
        now = time.time()
        if now - self._last_fail_t < self._retry_gap:
            return False
        try:
            target = self.port
            if not target or str(target).lower() == "auto":
                target = find_arduino_port()
            if not target:
                self._last_fail_t = time.time()
                self._log("未发现 Arduino 串口（板子是否插好？）")
                return False
            s = serial.Serial(target, self.baudrate, timeout=self.timeout)
            # 打开串口会触发 32U4 软复位，等待固件就绪
            time.sleep(1.8)
            s.reset_input_buffer()
            s.write(b"PING\n")
            s.flush()
            line = s.readline().decode(errors="replace").strip()
            if line.upper().startswith("OK"):
                self._ser = s
                self._actual_port = target
                self._log("已连接 %s，握手成功" % target)
                # ★[2026-11-17 闪退卡键根治] 连接即清: 发一次 RL 全释放, 清掉上一个
                #   进程(可能已闪退)留给固件的按住态; 并启动心跳线程喂固件看门狗。
                try:
                    self._command("RL")
                except Exception:
                    pass
                self._ka_start()
                return True
            try:
                s.close()
            except Exception:
                pass
            self._last_fail_t = time.time()
            self._log("握手失败，响应=%r" % line)
            return False
        except Exception as e:
            self._last_fail_t = time.time()
            self._log("打开失败: %r" % e)
            return False

    def ensure_connected(self):
        """已连接返回 True，否则尝试连接一次。"""
        if self._ser is not None:
            return True
        return self._open()

    def close(self):
        self._ka_stop.set()
        _t = self._ka_thread
        if _t is not None:
            try:
                _t.join(timeout=1.0)
            except Exception:
                pass
        with self._lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None

    # ---------- 心跳(2026-11-17 卡键根治) ----------
    def _ka_start(self):
        """启动心跳线程(幂等): 每 500ms 发一条 PING, 喂固件看门狗。
        只有串口真正连上才会启动; 连接断开/ close() 时线程自动退出。"""
        with self._lock:                      # 与 _open/重连互斥, 防并发开出两个心跳线程
            if self._ka_thread is not None and self._ka_thread.is_alive():
                return
            self._ka_stop.clear()
            self._ka_thread = threading.Thread(target=self._ka_loop,
                                               name="HidKA", daemon=True)
            self._ka_thread.start()

    def _ka_loop(self):
        while not self._ka_stop.wait(0.5):
            try:
                if self._ser is None:
                    return          # 连接已断: 退出; 重连时 _open 会重启
                self._command("PING")
            except Exception:
                return

    # ---------- 底层收发 ----------
    def _command(self, line):
        """发一条命令并校验 OK；失败则关闭连接（触发后续重连），返回 False。"""
        with self._lock:
            if not self.ensure_connected():
                return False
            try:
                self._ser.write((line + "\n").encode())
                self._ser.flush()
                resp = self._ser.readline().decode(errors="replace").strip()
                if resp.upper().startswith("OK"):
                    return True
                self._log("固件返回错误: cmd=%r resp=%r" % (line, resp))
                # 通信仍可能有效，保留连接；仅返回失败
                return False
            except Exception as e:
                self._log("通信异常，关闭连接: %r" % e)
                try:
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None
                self._last_fail_t = time.time()
                return False

    # ---------- 键盘 ----------
    def key_down(self, vk):
        name = VK_TO_HID.get(int(vk))
        if not name:
            return False
        return self._command("KD " + name)

    def key_up(self, vk):
        name = VK_TO_HID.get(int(vk))
        if not name:
            return False
        return self._command("KU " + name)

    # ---------- 鼠标 ----------
    def mouse_move(self, dx, dy):
        """相对移动，自动拆成 ±127 小步。"""
        dx = int(dx)
        dy = int(dy)
        if dx == 0 and dy == 0:
            return True
        ok = True
        ax, ay = abs(dx), abs(dy)
        sx = 1 if dx >= 0 else -1
        sy = 1 if dy >= 0 else -1
        # 两个轴按较大轴的步数推进，每步都 clamp 到 ±127
        steps = max(1, (max(ax, ay) + self.STEP_MAX - 1) // self.STEP_MAX)
        rx, ry = ax, ay
        for _ in range(steps):
            cx = min(rx, self.STEP_MAX)
            cy = min(ry, self.STEP_MAX)
            if not self._command("M %d %d" % (sx * cx, sy * cy)):
                ok = False
                break
            rx -= cx
            ry -= cy
        return ok

    def mouse_down(self, button="left"):
        return self._command("RD" if button == "right" else "LD")

    def mouse_up(self, button="left"):
        return self._command("RU" if button == "right" else "LU")

    def wheel(self, delta):
        if int(delta) == 0:
            return True
        # 滚轮同样可能超出单步范围，拆分
        ok = True
        a = abs(int(delta))
        sgn = 1 if delta > 0 else -1
        rem = a
        while rem > 0:
            c = min(rem, self.STEP_MAX)
            if not self._command("W %d" % (sgn * c)):
                ok = False
                break
            rem -= c
        return ok

    def release_all(self):
        return self._command("RL")
