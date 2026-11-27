# DeskTools 原生UI启动方案说明书

## 目标
把 `ui-design/DeskTools控制面板设计.html`（网页版设计稿）直接变成原生窗口，不手写tkinter/PyQt控件，效果和网页版一模一样。

## 转换工具：Microsoft Edge 浏览器 --app 模式

### 用的什么工具
**Microsoft Edge**（Windows系统自带，不用额外安装），不是第三方转换工具。
直接用Edge的`--app`命令行参数把本地HTML文件"伪装"成原生桌面窗口。

### 原理
用Windows自带的Microsoft Edge浏览器的`--app`参数启动，直接打开本地HTML文件。
这样出来的窗口是**原生窗口壳**：无地址栏、无标签页、无书签栏、无扩展按钮，看起来就像独立桌面软件。

### 优点
- 不用装任何东西（Windows自带Edge）
- HTML里写什么样，原生窗口就显示什么样，100%一致
- 改UI只需要改HTML/CSS，不用碰Python代码
- 后面对接功能：HTML按钮加`onclick`，通过`window.chrome.webview.postMessage`或后续桥接调Python

### 启动bat（启动界面.bat）
```bat
@echo off
cd /d "E:\DeskTools_src"
start "" "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" ^
  --app="file:///E:/DeskTools_src/ui-design/index.html" ^
  --window-size=720,900 ^
  --window-position=0,0
```

### 参数说明
| 参数 | 作用 |
|------|------|
| `--app=URL` | app模式打开，无浏览器外壳 |
| `--window-size=W,H` | 窗口初始大小 |
| `--window-position=X,Y` | 窗口初始位置 |

## HTML改造要点（已做）
1. 把设计稿复制成`index.html`（英文名，避免中文路径问题）
2. 改CSS去掉灰色背景和外边距：
   - `body`去掉`background:#c8c8c8`和`padding:26px 0`
   - `.win`去掉`width:720px;height:900px;box-shadow;border:1px solid`
   - 改成`width:100vw;height:100vh`，让主体填满整个窗口

## 试过但放弃的方案
1. **tkinter原生控件**：控件太丑，和Win10设计稿差太远，怎么调都不像
2. **PyQt5 + QSS**：手写工作量大，和网页版对不上
3. **pywebview**：Python 3.7太老，WebView2加载黑屏，不稳定

## 后面对接功能
HTML里按钮点了之后，通过以下方式调Python：
- 短期：按钮先留空，后面再桥接
- 长期：用`pywebview`或`Edge WebView2`的JS桥接，HTML里`window.pywebview.api.xxx()`调Python函数
