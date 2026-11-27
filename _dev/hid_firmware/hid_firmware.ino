/*
 * DeskTools HID Bridge for Arduino Pro Micro (ATmega32U4)
 * ----------------------------------------------------------------
 * 作用: 电脑通过 USB 串口(CDC)发文本指令, 本固件把它转成真实硬件
 *       USB HID 鼠标 / 键盘动作。系统把本设备识别为真实 HID 鼠标+键盘。
 *
 * 串口协议(每行一条, 以 '\n' 结束; 大小写不敏感; 多余空格忽略):
 *   PING            -> 回复 "OK"
 *   M <dx> <dy>     -> 鼠标相对移动(像素, 可负; 范围 -127..127)
 *   W <wheel>       -> 滚轮(可负)
 *   LD / LU         -> 鼠标左键 按下 / 抬起
 *   RD / RU         -> 鼠标右键 按下 / 抬起
 *   KD <key>        -> 键盘按下
 *   KU <key>        -> 键盘抬起
 *   RL              -> 全部释放(鼠标左右键 + 所有键盘), 用于急停/复位
 *   V               -> 回复固件自证串(版本 + 当前按住状态 + 串口静默时长)
 *
 * 看门狗(宿主死亡自愈): 宿主(py进程)闪退/被强杀时, 最后一次 KD/LD 的按住状态会一直
 *   留在这块单片机里, 系统认为键还按着(拔插USB才能恢复, 手动按物理键无效)。
 *   串口静默超过 WATCHDOG_MS -> 自动全部释放。
 *   依赖宿主每 ~500ms 发一条 PING 心跳(core/hid_bridge.py 保活线程), 正常按住方向键
 *   走路时心跳不断, 不会误放。
 *
 * ★★[3.0-watchdog-always 2026-11-21 用户「一定要把键松开: 闪退后 / 脚本X掉了后 / 点停止后」]
 *   为什么还要改这一版: 实测(_dev\_test_fw_watchdog.py)板上旧固件(答 "ERR V", 不认 V 指令)
 *   在模拟宿主被杀后, Shift 按住状态撑满 8.2 秒一次没松, 直到重新连上发 RL 才抬起。
 *   本笔三处收口(都不是新增机制, 是把同一个机制的漏洞堵掉):
 *     ① 看门狗不再以"账上有键"为前提 —— 改为【静默超时无条件全放】。
 *        原写法把 anythingHeld() 当准入条件, 等于"记账漏了的键就永远不放开";
 *        没键按着时 releaseAll() 是纯空操作, 去掉这个前提没有任何副作用。
 *     ② 清账收进 releaseAll() 内部 —— RL/看门狗/setup 三条路径都自动同步账本,
 *        不再各处各调一次 clearHeldTracking()(漏一处就留脏账)。
 *     ③ V 指令回自证串 —— 版本/当前按住几个键/鼠标键状态/串口已静默多久,
 *        以后一眼就能确认"板子里跑的到底是哪一版", 不用靠猜。
 *
 * <key> 支持:
 *   - 单字符: a-z 0-9 空格(用 SPACE)
 *   - 命名键: UP DOWN LEFT RIGHT PGUP PGDN HOME END RETURN ESC TAB
 *             SHIFT CTRL ALT F1..F12 SPACE
 * 成功回复 "OK", 无法识别回复 "ERR <原行>"。
 * 注意: 固件启动时不做任何输入动作, 只响应指令。
 */

#include <Mouse.h>
#include <Keyboard.h>

static const unsigned long MAX_LINE = 64;
char lineBuf[MAX_LINE];
unsigned lineLen = 0;

struct NamedKey {
  const char *name;
  uint8_t code;
};

const NamedKey NAMED_KEYS[] = {
  {"UP", KEY_UP_ARROW},
  {"DOWN", KEY_DOWN_ARROW},
  {"LEFT", KEY_LEFT_ARROW},
  {"RIGHT", KEY_RIGHT_ARROW},
  {"PGUP", KEY_PAGE_UP},
  {"PGDN", KEY_PAGE_DOWN},
  {"HOME", KEY_HOME},
  {"END", KEY_END},
  {"RETURN", KEY_RETURN},
  {"ENTER", KEY_RETURN},
  {"ESC", KEY_ESC},
  {"TAB", KEY_TAB},
  {"SHIFT", KEY_LEFT_SHIFT},
  {"CTRL", KEY_LEFT_CTRL},
  {"ALT", KEY_LEFT_ALT},
  {"SPACE", ' '},
  {"F1", KEY_F1}, {"F2", KEY_F2}, {"F3", KEY_F3}, {"F4", KEY_F4},
  {"F5", KEY_F5}, {"F6", KEY_F6}, {"F7", KEY_F7}, {"F8", KEY_F8},
  {"F9", KEY_F9}, {"F10", KEY_F10}, {"F11", KEY_F11}, {"F12", KEY_F12},
};

// 把 key 文本解析成 HID 键码; 0 表示无法解析
uint8_t parseKey(const char *s) {
  if (s == nullptr || s[0] == '\0') {
    return 0;
  }
  // 单字符: 小写字母 / 数字, 直接用字符
  if (s[1] == '\0') {
    char c = s[0];
    if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) {
      return (uint8_t)c;
    }
    if (c >= 'A' && c <= 'Z') {
      return (uint8_t)(c - 'A' + 'a');
    }
  }
  for (const NamedKey &nk : NAMED_KEYS) {
    if (strcasecmp(nk.name, s) == 0) {
      return nk.code;
    }
  }
  return 0;
}

void replyOk() {
  Serial.println(F("OK"));
}

void replyErr(const char *raw) {
  Serial.print(F("ERR "));
  Serial.println(raw);
}

// 限制到 int8 范围(Mouse.move 单步范围)
int8_t clampMove(long v) {
  if (v > 127) v = 127;
  if (v < -127) v = -127;
  return (int8_t)v;
}

// === 主机死亡看门狗(2026-11-17 卡键根治; 2026-11-21 3.0 收口) ===
#define WATCHDOG_MS 2500        // 宿主心跳 500ms 一条, 2500ms 静默=5 条没到=宿主已死/卡死
uint8_t heldKb[8];              // 当前按住的键盘键(手工记账, 32U4 库无 isPressed 查询)
uint8_t heldKbN = 0;
bool mlHeld = false;            // 鼠标左键按住态
bool mrHeld = false;            // 鼠标右键按住态
unsigned long lastRxMs = 0;     // 最后收到宿主字节的时刻(任何字节都算宿主活着)

void clearHeldTracking();       // ★[3.0] releaseAll 内部要清账, 声明提前, 免定义顺序纠缠

// ★[3.0-②] 放键与清账绑死在同一个出口: 任何"全放"都必须把账本一起归零,
//   三条调用路径(RL指令/看门狗/上电setup)不再各自补一次 clearHeldTracking
void releaseAll() {
  Mouse.release(MOUSE_LEFT);
  Mouse.release(MOUSE_RIGHT);
  Keyboard.releaseAll();
  clearHeldTracking();
}

void kbTrackPress(uint8_t code) {
  for (uint8_t i = 0; i < heldKbN; i++) if (heldKb[i] == code) return;
  if (heldKbN < 8) heldKb[heldKbN++] = code;
}

void kbTrackRelease(uint8_t code) {
  for (uint8_t i = 0; i < heldKbN; i++) {
    if (heldKb[i] == code) {
      heldKb[i] = heldKb[--heldKbN];
      return;
    }
  }
}

void clearHeldTracking() {
  heldKbN = 0;
  mlHeld = false;
  mrHeld = false;
}

void handleLine(char *line) {
  // 去掉首尾空白
  char *p = line;
  while (*p == ' ' || *p == '\t' || *p == '\r') {
    p++;
  }
  int n = strlen(p);
  while (n > 0 && (p[n - 1] == ' ' || p[n - 1] == '\t' ||
                   p[n - 1] == '\r' || p[n - 1] == '\n')) {
    p[--n] = '\0';
  }
  if (n == 0) {
    return;
  }
  // 取第一个空格分隔的命令词
  char *cmd = p;
  char *args = strchr(p, ' ');
  if (args != nullptr) {
    *args = '\0';
    args++;
    while (*args == ' ') {
      args++;
    }
  }

  if (strcasecmp(cmd, "PING") == 0) {
    replyOk();
  } else if (strcasecmp(cmd, "RL") == 0) {
    releaseAll();                 // ★[3.0-②] 清账已在 releaseAll 内部, 这里不再重复调
    replyOk();
  } else if (strcasecmp(cmd, "LD") == 0) {
    Mouse.press(MOUSE_LEFT);
    mlHeld = true;
    replyOk();
  } else if (strcasecmp(cmd, "LU") == 0) {
    Mouse.release(MOUSE_LEFT);
    mlHeld = false;
    replyOk();
  } else if (strcasecmp(cmd, "RD") == 0) {
    Mouse.press(MOUSE_RIGHT);
    mrHeld = true;
    replyOk();
  } else if (strcasecmp(cmd, "RU") == 0) {
    Mouse.release(MOUSE_RIGHT);
    mrHeld = false;
    replyOk();
  } else if (strcasecmp(cmd, "M") == 0) {
    long dx = 0, dy = 0;
    if (args != nullptr && sscanf(args, "%ld %ld", &dx, &dy) >= 2) {
      Mouse.move(clampMove(dx), clampMove(dy), 0);
      replyOk();
    } else {
      replyErr(line);
    }
  } else if (strcasecmp(cmd, "W") == 0) {
    long wheel = 0;
    if (args != nullptr && sscanf(args, "%ld", &wheel) == 1) {
      Mouse.move(0, 0, clampMove(wheel));
      replyOk();
    } else {
      replyErr(line);
    }
  } else if (strcasecmp(cmd, "KD") == 0 || strcasecmp(cmd, "KU") == 0) {
    uint8_t code = parseKey(args);
    if (code != 0) {
      if (strcasecmp(cmd, "KD") == 0) {
        Keyboard.press(code);
        kbTrackPress(code);
      } else {
        Keyboard.release(code);
        kbTrackRelease(code);
      }
      replyOk();
    } else {
      replyErr(line);
    }
  } else if (strcasecmp(cmd, "V") == 0) {
    // ★[3.0-③] 自证串: 版本 + 账本状态 + 串口静默时长
    //   用途: 一眼确认板子里烧的是哪一版(旧版不认 V 会答 "ERR V"),
    //   并能在按住键时直接看到固件记着几个键, 不用拿症状猜。
    Serial.print(F("OK VER=3.0-watchdog-always held="));
    Serial.print((int)heldKbN);
    Serial.print(F(" ml="));
    Serial.print(mlHeld ? 1 : 0);
    Serial.print(F(" mr="));
    Serial.print(mrHeld ? 1 : 0);
    Serial.print(F(" silence_ms="));
    Serial.println(millis() - lastRxMs);
  } else {
    replyErr(line);
  }
}

void setup() {
  Serial.begin(115200);   // USB CDC 实际忽略波特率
  Mouse.begin();
  Keyboard.begin();
  releaseAll();           // 上电无残留按键(releaseAll 内部已含清账)
  lastRxMs = millis();
}

void loop() {
  while (Serial.available() > 0) {
    char c = Serial.read();
    lastRxMs = millis();      // 收到宿主任何字节=宿主活着, 喂看门狗
    if (c == '\n') {
      lineBuf[lineLen] = '\0';
      handleLine(lineBuf);
      lineLen = 0;
    } else if (lineLen < MAX_LINE - 1) {
      lineBuf[lineLen++] = c;
    } else {
      // 行过长: 丢弃并复位, 防止溢出
      lineLen = 0;
      lineBuf[0] = '\0';
    }
  }
  // ★[3.0-①] 看门狗: 静默超时就【无条件】全放, 不再拿"账上有键"当准入条件。
  //   原写法 anythingHeld() 一旦漏记(超出 8 个键的记账上限/任何分支忘了 track),
  //   那颗真按着的键就永远等不到释放——"一定要把键松开"不允许存在这种前提。
  //   没键按着时 releaseAll() 是无害空操作, 所以去掉前提只会更安全, 不会误放得更凶。
  if (millis() - lastRxMs > WATCHDOG_MS) {
    releaseAll();
    lastRxMs = millis();      // 放完重新计时, 避免每个循环都空放一次刷屏
  }
}
