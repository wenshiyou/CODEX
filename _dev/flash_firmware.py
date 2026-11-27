"""
一键烧录脚本：自动找 Arduino 板子所在端口，编译并烧录 hid_firmware。
双击「一键烧录.bat」运行即可，无需手动记端口/命令。

[2026-11-21 更新] 固件升到 3.0-watchdog-always(主机死亡看门狗收口):
  · 2.0 版把"账上有键按着"当全放的前提, 一旦漏记那颗键就永远等不到释放;
    3.0 改为【串口静默 >2.5s 无条件全放】(没键按着时 releaseAll 是空操作, 只会更安全)。
  · 实测同一条手法(按住 Shift→掐掉串口=模拟宿主被强杀):
      烧 2.0 前板上固件不认 V 指令, Shift 8.2 秒全程压着不放;
      烧 3.0 后板子自报 OK VER=3.0-watchdog-always, Shift 2.0 秒自动松开。
  · 依赖电脑端每 500ms 一条 PING 心跳(core/hid_bridge.py 保活线程)——正常按住走路
    时心跳不断, 不会误放。
  · 本脚本烧录后自动发 V 命令, 用板上回执自证"烧进去的是哪一版"。

[2026-11-21 路径根治] 原来 CLI/SKETCH 写死 C:\DeskTools_src, 工程搬到 G 盘后这个入口
  整体失效(桌面 bat 又指 E 盘的 python, 两处都不存在)。改成从脚本自身位置推导——
  仓库再挪盘符也不用改这里, 不留"换盘即坏"的写死口径。
"""
import json
import os
import subprocess
import sys
import time


HERE = os.path.dirname(os.path.abspath(__file__))          # <仓库>\_dev
CLI = os.path.join(HERE, 'arduino-cli', 'arduino-cli.exe')
SKETCH = os.path.join(HERE, 'hid_firmware')
FQBN = "arduino:avr:micro"
FIRMWARE_VER = "3.0-watchdog-always"


def _dec(data):
    """把子进程输出解成文本, 绝不因为编码崩掉。
    实测(2026-11-21 端到端): 原来用 text=True, 在 bat 里设了 PYTHONUTF8=1 后, arduino-cli/avrdude
    混出来的 GBK 字节(0xbe)直接把读取线程炸了 -> proc.stdout 变 None -> 明明烧成功却报"烧录失败"。
    所以这里只拿字节, 按 utf-8 -> gbk -> utf-8(replace) 依次试, 保证永远有可读文本。"""
    if data is None:
        return ''
    if isinstance(data, str):
        return data
    for enc in ('utf-8', 'gbk'):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode('utf-8', errors='replace')


def _port_busy(addr):
    """★烧之前探测端口能不能用: 打不开=有程序占着(实测最常见就是挂机脚本还在跑, 它连着单片机的 HID 桥)。
    提前探测省掉白等的几十秒编译, 也避免把"占用"报成"板子坏了"。

    ★这函数自己踩过一个必须记死的大坑(2026-11-21): 第一版用 ctypes CreateFileW(GENERIC_ALL, share=0 独占)
      判占用, 口明明空闲(同一时刻 pyserial 和 .NET SerialPort 都打开成功)它却回 True——
      等于把以后每一次正常烧录都挡在门外, 还振振有词让你"先关脚本"。
      教训: 判"能不能用"必须用真正要用的那把尺。arduino-cli 就是按普通串口去开的,
      所以这里也直接用 pyserial 开一下: 开成功=空闲, 开失败且是权限/占用类=被占着。
      探完立刻关(32U4 会复位一次, 无害: 上传本来就要把它复位进 bootloader)。
    返回 True=被占用 / False=空闲 / None=判不了(没装 pyserial 等; 判不了就不拦路, 照常往下烧)。"""
    try:
        import serial as _s
    except Exception:
        return None
    try:
        ser = _s.Serial(addr, 115200, timeout=1.0)
        ser.close()
        return False
    except Exception as e:
        raw = str(e)
        low = raw.lower()
        if ('access' in low) or ('permission' in low) or ('busy' in low) or ('拒绝' in raw):
            return True
        return None


def _advise(out):
    """失败分类: 三种真机死法解法不同, 说错一句就得多一个来回。
    反面教材(2026-11-21 实测抓到): 中文系统回的是「拒绝访问」, 旧代码只认英文 access denied,
    于是把"端口被脚本占着"误报成"找不到端口/去按复位键"——白按键。"""
    txt = out or ''
    low = txt.lower()
    if ('拒绝访问' in txt) or ('access is denied' in low) or ('permission error' in low):
        print("       原因: COM 口【被占用】——十有八九是挂机脚本还在运行(它连着单片机)。")
        print("       解法: 先关掉脚本(点停止再关窗, 或直接结束进程), 然后再双击一次桌面图标。")
        return
    if ('not found' in low) or ('no such device' in low) or ('not responding' in low) or ('programmer' in low):
        print("       原因: 板子没进下载模式, 或系统此刻认不到它。")
        print("       解法: 快速按两下板子上的复位键(RST)后立刻再双击; 仍不行就拔插一次 USB 线。")
        return
    print("       原因未分类: 把上面报错那几行原样发我。可先拔插一次 USB 线再双击。")


def find_port():
    """问 arduino-cli 要检测到的端口; 优先返回已识别成本板的口, 退而求其次任取 USB 串口。"""
    if not os.path.exists(CLI):
        print("[错误] 找不到 arduino-cli: %s" % CLI)
        print("       (本脚本按自身位置推导路径, 请确认 _dev\\arduino-cli 还在仓库里)")
        return None
    try:
        p = subprocess.run([CLI, "board", "list", "--format", "json",
                            "--discovery-timeout", "5s"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
    except Exception as e:
        print("[错误] 询问端口失败: %r" % (e,))       # 异常不许静默吞(吞了就等于"入口悄悄不干活")
        return None
    try:
        data = json.loads(_dec(p.stdout) or "{}")
    except Exception:
        data = {}
    usb_fallback = None
    for item in data.get("detected_ports", []):
        port = item.get("port", {})
        addr = port.get("address")
        if not addr:
            continue
        if item.get("matching_boards"):
            return addr  # 已识别为板子，优先
        if "USB" in (port.get("protocol_label") or ""):
            usb_fallback = usb_fallback or addr
    return usb_fallback


def verify_version(port):
    """烧录后发 V 命令, 确认板上已是新版(看门狗)固件。32U4 开串口会软复位, 等它起来。"""
    try:
        import serial as _s
    except Exception:
        print("[提示] 未装 pyserial, 跳过烧录后版本确认。")
        return
    try:
        time.sleep(2.0)                       # 等烧录复位+枚举
        ser = _s.Serial(port, 115200, timeout=2.0)
        # 必须置 DTR/RTS: 实测(2026-11-21)不置这两位, 32U4 的 CDC 一个字节都不回,
        # 会被误判成"板子没响应/没烧进去"。
        try:
            ser.dtr = True
            ser.rts = True
        except Exception as _pe:
            print("[提示] 置 DTR/RTS 失败(可能导致板上不应答): %r" % (_pe,))
        time.sleep(1.8)                       # 开串口触发 32U4 软复位, 等固件 setup() 起来
        ser.reset_input_buffer()
        ser.write(b"V\n")
        ser.flush()
        line = ser.readline().decode(errors="replace").strip()
        ser.close()
        if "VER=" in line:
            print("[确认] 板上固件回复: %s  (期望含 %s)" % (line, FIRMWARE_VER))
            if FIRMWARE_VER in line:
                print("[确认] 看门狗版固件已在板上生效。")
            else:
                print("[警告] 板上不是 %s, 请重烧一次。" % FIRMWARE_VER)
        else:
            print("[提示] 板上 V 回复=%r (空=板子没响应, 可按一下复位键再试)" % line)
    except Exception as e:
        print("[提示] 版本确认失败(不影响烧录结果): %r" % (e,))


def main():
    port = find_port()
    if not port:
        print("[错误] 没找到 Arduino 板子。请确认：USB 线已插好、板子红灯亮，然后重试。")
        return 1
    if not os.path.isdir(SKETCH):
        print("[错误] 找不到固件源码目录: %s" % SKETCH)
        return 1
    print("检测到板子端口: %s" % port)
    if _port_busy(port) is True:
        print("[失败] %s 被别的程序占着, 还没开始编译就不会动板子。" % port)
        _advise('拒绝访问')          # 同一条分类口径, 不另写第二套解释
        return 1
    print("固件: %s %s(主机死亡看门狗: 静默>2.5s 无条件全放)" % (SKETCH, FIRMWARE_VER))
    print("开始编译并烧录（过程约几十秒，请勿拔线）...\n")
    cmd = [CLI, "compile", "--upload", "-p", port, "--fqbn", FQBN, SKETCH]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=600)          # 不写 text=True: 编码混杂会炸读取线程(见 _dec)
    except Exception as e:
        print("[错误] 调 arduino-cli 失败: %r" % (e,))
        return 1
    out = _dec(proc.stdout)
    print(out)
    if proc.returncode == 0:
        print("\n[成功] 烧录完成。端口可能从 %s 变到别的编号，属正常现象。" % port)
        verify_version(port)
    else:
        print("\n[失败] 烧录未成功（退出码 %s），可把上面的信息发我。" % proc.returncode)
        _advise(out)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
