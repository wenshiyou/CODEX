# -*- mode: python ; coding: utf-8 -*-
# onedir 模式：输出 dist/DeskTools/ 目录，内含 exe 和所有依赖（路径稳定）
#
# [命名统一·2026-10-23]产物名从 QQdesktool 改为 DeskTools,与面板标题(_BOT_WIN_TITLE="DeskTools")/
# 蒙板类名 DTOverlay_*/方案格式串 DT_plans_v2/BAT 标题 "DT Launcher"/运行目录 D:\DeskTools 全部对齐。
# 去掉 "QQ" 前缀的理由：仿冒知名品牌进程名本身就是恶意软件的典型形态（启发式更爱盯），
# 而且它是全项目唯一带 QQ 的孤例，改名后对外标识只剩一个中性词 DeskTools。
#
# [B7·2026-10-23防封]两项打包数据卫生 + 一项存量缺陷修复：
#  ①排除运行期垃圾：data/real_capture(82M 游戏截图批次) / data/char_capture(9.2M 字符批次图)
#    / data/debug.log(2M 日志) 全部不进包——它们是运行产物，不是资源。
#  ②补 collect_all('rapidocr_openvino')：聊天 OCR 在打包版是坏的（存量缺陷，旧包同样报 148 次），
#    根因=_internal 里缺 rapidocr_openvino 的数据目录（config.yaml + 3 个 onnx 模型），
#    collect_all 会把 datas/binaries/hiddenimports 一次带全。
#  ③data/auto_login_config.json 的 game_path 改指中性名快捷方式 dt_profile.lnk，
#    消掉打进 bundle 的最后一处游戏明文（"MapleStory Classic World.lnk"）。
#    [2026-10-28 更新] 该 lnk 已从 D:\DeskTools 搬到 E:\DeskTools_src\data\dt_profile.lnk，
#    game_path = E:/DeskTools_src/data/dt_profile.lnk；lnk 真实目标本来就是
#    E:\Nexon Launcher\nexon_launcher.exe（不是 D 盘），搬动不影响启动。
#    ★历史坑：本 spec 只写注释，没有任何代码在打包时改写 game_path——路径全靠 data 里的
#    这份 json 本身，改配置只需改 json（源码 + 打包版 _internal/data 各一份），不用重打包。
#
# [B12·2026-10-23防封·资产泄露]★最高优先级：排除【用户数据】★
#   实锤(2026-10-23 认证):旧打包产物 dist/QQdesktool/_internal/data/ 里带着
#     ① auto_login/accounts.json —— 2 个游戏账号 + base64 密码(ODg5OTk=→88999 / NjY0Ng==→6646,
#        一行代码即可还原,base64 不是加密);
#     ② chat_color_config.json —— DeepSeek API key 明文(sk-fde5b...);
#     ③ auto_login/C服.json —— 自动登录录制方案(账号/密码/坐标/点击序列)。
#   危害等级:这三条不是"被反作弊封号",是【游戏账号资产直接泄露】——包发给谁,谁的号就归谁,
#   被异地登录还会直接触发风控=加速封号。讽刺:我们为防封号做了所有改造,资产却明晃晃躺在包里。
#   处置:账号库/用户配置属于【运行时用户数据】,只该在用户自己机器上生成,绝不该预置进分发包。
#     ① auto_login/ 整目录排除(账号库+录制方案+存活模板)
#     ② chat_color_config.json 排除(含 api_key)
#   副作用(可接受):打包版首次运行需自行采基点/配账号——这些数据本来就只有用户机器上有正确值。
#   若要用打包版自动登录,账号库放在 exe 同级目录的 data/auto_login/ 下即可(程序按相对路径读)。
# 注意：本 spec 改完不打包，等 T 线句柄收口落地后由 T 线统一出一版，避免两版互相覆盖。

from PyInstaller.utils.hooks import collect_all

# ---- 运行期垃圾排除清单（相对 data/ 的路径）----
# 注意：real_capture / char_capture 是【目录】，只排目录及其内容；
#      同前缀的 char_capture_config.json 是【真配置】必须保留，故排除项精确到目录边界。
_DATA_EXCLUDE_DIRS = [
    'real_capture',        # 游戏画面批次截图（82M）
    'char_capture',        # 单字批次图（9.2M）
    # ★[B12]账号库 + 自动登录录制方案(账号/密码/坐标/点击序列)——绝不进包
    'auto_login',
]
_DATA_EXCLUDE_FILES = [
    'debug.log',           # 运行日志（2M）
    '_hotzone_preview.png',  # 预览临时图
    # ★[B12]含 DeepSeek API key 明文的用户配置——绝不进包
    'chat_color_config.json',
]

# ★[2026-10-25 加固]敏感文件的【所有后缀变体】一律排除。
#   起因: 排除清单原本是"文件名精确匹配" → 任何变体(如 chat_color_config.json.bak)
#   都会漏网进包。本次实测打包版里确实出现了 chat_color_config.json.bak。
#   规则: 文件【主干名】命中排除清单 → 连同 .bak/.old/.tmp/.copy/带日期后缀 等一切变体全排。
#   (实测当前 .bak 里没有 key、auto_login/ 是空目录,故本次不是泄密,
#    但规则必须按"最坏情况"写死,不能靠"这次恰好没有"。)
_SENSITIVE_STEMS = [
    'chat_color_config.json',
    'accounts.json',
]


def _data_tree():
    """遍历 data/ 生成 (src, 'data/xxx') 形式的 datas 条目，跳过运行期垃圾。
    目录级排除按路径边界匹配（只排 real_capture/ 与 char_capture/ 两个目录本身及其子树，
    不误伤同前缀的 char_capture_config.json）。"""
    import os
    out = []
    root = 'data'
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir = '' if rel_dir == '.' else rel_dir.replace('\\', '/')
        # 目录级排除：rel_dir 恰为被排目录，或在被排目录之下
        skip_dir = any(rel_dir == d or rel_dir.startswith(d + '/') for d in _DATA_EXCLUDE_DIRS)
        if skip_dir:
            dirnames[:] = []
            continue
        # 被排目录本身不要进包
        dirnames[:] = [d for d in dirnames if d not in _DATA_EXCLUDE_DIRS]
        for fn in filenames:
            rel = (rel_dir + '/' + fn) if rel_dir else fn
            if any(rel == f or rel.endswith('/' + f) for f in _DATA_EXCLUDE_FILES):
                continue
            # ★[2026-10-25 加固]敏感文件的主干名命中 → 连同一切后缀变体全排
            #   (chat_color_config.json.bak / .old / .tmp / 带日期后缀 等)
            #   判定: 文件名去掉最后一个扩展名后,若等于任一敏感主干名 → 排除。
            #   例: chat_color_config.json.bak → 去掉 .bak → chat_color_config.json ✓命中
            _stem = fn.rsplit('.', 1)[0] if '.' in fn else fn
            if _stem in _SENSITIVE_STEMS:
                continue
            # [修2026-10-23·PyInstaller 6.22 datas语义]文件条目的 dst 只能给"目标目录",不能带文件名:
            # 6.22 会把 dst 整体当目录再塞同名文件 → 'data/templates/mp_label.png' 实际生成
            # data/templates/mp_label.png/mp_label.png(目录套文件),185个资源全变空目录,
            # 打包版启动即崩(cv2.imread 读目录返回 None → .shape 抛异常,18:28 包实锤)。
            # 旧 MapleBot.spec 用 ('data','data') 整目录条目所以从没踩过;逐文件枚举必须按"目录"给 dst。
            out.append((os.path.join(dirpath, fn), 'data/' + rel_dir))
    return out


# rapidocr_openvino 全量收集（数据目录 + 模型 + 隐式导入）
_ocr_datas, _ocr_binaries, _ocr_hidden = collect_all('rapidocr_openvino')

# ★[2026-10-28 修"聊天OCR打包版初始化失败:Unable to read the model(frontends只有pytorch tf)"]
#   PyInstaller 的 openvino hook 漏收 10 个 DLL（openvino_onnx_frontend/intel_cpu_plugin/
#   ir_frontend/auto_plugin 等）→ 包内 OpenVINO 读不了 onnx 模型，聊天 OCR 永远初始化失败
#   （存量缺陷：10-25 起打包版一直如此，被关闭开关掩盖，2026-10-28 用户开开关后才暴露）。
#   修：显式把 conda openvino/libs 全量补进 binaries（幂等，多收无害）。
import glob as _glob_ov
for _ov_dll in _glob_ov.glob(r'G:\conda\envs\yolo26/lib/site-packages/openvino/libs/*.dll'):
    _ocr_binaries.append((_ov_dll, os.path.join('openvino', 'libs')))

# ★[2026-10-28] AI角色定义.md 收进包(打包态 Qt _ROOT 与后端 app_dir 都指 _internal,
#   漏收=聊天页 AI 三按钮内容空)。源码根这份是用户编辑的正本,打包时同步。
if os.path.exists('AI角色定义.md'):
    _ocr_datas.append(('AI角色定义.md', '.'))

a = Analysis(
    # [2026-10-26] 入口 = dt_ui_pyqt.py：手写 PyQt6 控件版 UI（用户最终定为手写 PyQt6，非嵌入）。
    # dt_ui_pyqt 内部 lazy import dt_main.MinimapRouteRecorder，PyInstaller 静态分析仍会
    # 把 dt_main 及其 torch/onnx/cv2 依赖一并打进包——功能不受影响，仅 UI 外壳是原生 PyQt6 控件。
    ['dt_ui_pyqt.py'],
    pathex=['.'],
    binaries=[('G:\conda\envs\yolo26/Library/bin/expat.dll', '.'),
              ('G:\conda\envs\yolo26/Library/bin/libexpat.dll', '.'),
              ('G:\conda\envs\yolo26/Library/bin/tk86t.dll', '.'),
              ('G:\conda\envs\yolo26/Library/bin/tcl86t.dll', '.'),
              ('G:\conda\envs\yolo26/Library/bin/ffi.dll', '.'),
              ('G:\conda\envs\yolo26/Library/bin/ffi-8.dll', '.')] + _ocr_binaries,
    datas=[('config', 'config')] + _data_tree() + _ocr_datas,
    hiddenimports=['cv2', 'mss', 'PyQt6', 'PyQt6.QtWidgets', 'PyQt6.QtCore', 'PyQt6.QtGui',
                   'PyQt6.QtWebEngineWidgets', 'PyQt6.QtWebEngineCore', 'PyQt6.QtWebEngineQuick'] + _ocr_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DeskTools',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # v73防灰屏：upx压缩DLL会被Defender解压扫描导致冷启动极慢
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # console模式，避免灰屏，同时显示运行日志
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # ★[2026-10-26 01:33]UIPI 根治：exe 自带"要求管理员"声明。
    #   实测事故：用户直接双击 DeskTools.exe（而非启动器 BAT）→ 进程是普通权限(Medium IL)，
    #   而游戏是管理员权限(High IL) → UIPI 禁止低完整性进程收高完整性进程的键 → F5/F6 全失效。
    #   加上这一项后，无论双击 exe 还是 BAT，系统都会弹 UAC 要求提权，杜绝"没走 BAT 就没权限"。
    uac_admin=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,  # v73防灰屏：upx压缩DLL会被Defender解压扫描导致冷启动极慢
    upx_exclude=[],
    name='DeskTools',
)
