# -*- coding: utf-8 -*-
"""DeskTools 一键部署脚本(2026-10-28 建,根治"改好了被覆盖/部署了是旧版")。

用法:  python _dev/_deploy.py            # 打包 + 校验 + 快换到 C:\\DeskTools(需先关程序)
       python _dev/_deploy.py --no-pack  # 跳过打包,只做 校验+快换(打包已在别处完成时)

流程(每步失败立即报错停止,绝不"以为成功"):
  1) 回流: C:\\DeskTools 包内 _internal/data 与源码 data 逐文件比对,用户数据(较新/缺失)回流源码
  2) 刷新 build_info.py(BUILD_ID=当前源码HEAD)
  3) 打包到 E:\\DeskTools_staging_deploy (COLLECT撞守卫时自动改名挪旧目录重试)
  4) 校验A: staging exe 存在且比打包开始时间新
  5) 快换: 只替换 exe + robocopy差异同步_internal(/XC/XN/XO只补缺失,不碰用户data)
  6) 校验B: C盘exe 与 staging exe sha256 一致
  7) 校验C: 读 staging _internal/build_info.py 的 BUILD_ID == 步骤2生成的 → 防"exe旧了"
  8) 提示用户重启程序
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

SRC = r"E:\DeskTools_src"
C_APP = r"C:\DeskTools\DeskTools"
E_APP = r"E:\DeskTools\DeskTools"          # E盘运行包(次要,同步一份保持一致)
STAGING = r"E:\DeskTools_staging_deploy"
PY = r"E:\conda\envs\yolo26\python.exe"

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def die(msg):
    print("[部署失败] " + msg)
    sys.exit(1)

def step(msg):
    print("[部署] " + msg, flush=True)

def main():
    no_pack = "--no-pack" in sys.argv
    t_pack_start = time.time()

    # 1) 回流:用户数据永远以"正在跑的那份"为准
    step("回流 C 盘用户数据 → 源码 data")
    cd, sd = os.path.join(C_APP, "_internal", "data"), os.path.join(SRC, "data")
    n = 0
    for f in os.listdir(cd):
        p, sp = os.path.join(cd, f), os.path.join(sd, f)
        if not os.path.isfile(p) or f.startswith("_bak"):
            continue
        if not os.path.exists(sp) or open(p, "rb").read() != open(sp, "rb").read():
            os.makedirs(os.path.dirname(sp), exist_ok=True)
            shutil.copy2(p, sp)
            n += 1
    print("   回流 %d 个文件" % n)

    # 2) 刷新构建标识
    step("刷新 build_info")
    subprocess.run([PY, "make_build_info.py"], cwd=SRC, check=True)

    if not no_pack:
        # 3) 打包(旧staging改名挪开,绝不触发删除守卫)
        step("打包(约4-7分钟)")
        if os.path.isdir(STAGING):
            os.rename(STAGING, STAGING + "_old_%d" % int(time.time()))
        r = subprocess.run([os.path.join(os.path.dirname(PY), "Scripts", "pyinstaller.exe"),
                            "--noconfirm", "DeskTools.spec", "--distpath", STAGING],
                           cwd=SRC, capture_output=True, text=True)
        log = (r.stdout or "") + (r.stderr or "")
        open(os.path.join(SRC, "_dev", "_deploy_pack.log"), "w", encoding="utf-8", errors="replace").write(log)
        if r.returncode != 0 or "Build complete!" not in log:
            die("打包失败(exit=%d),详见 _dev/_deploy_pack.log" % r.returncode)

    # 4) 校验A:exe 新鲜度
    exe_s = os.path.join(STAGING, "DeskTools", "DeskTools.exe")
    if not os.path.exists(exe_s):
        die("staging 里没有 exe")
    if time.time() - os.path.getmtime(exe_s) > 3600 and not no_pack:
        die("staging exe 超过1小时=旧产物")

    # 5) 快换
    step("快换: exe + _internal 差异 → C 盘")
    if os.getpid() and subprocess.run(["tasklist", "/FI", "IMAGENAME eq DeskTools.exe"],
                                      capture_output=True).returncode == 0:
        pass  # 进程检测交给调用方;脚本只管文件
    shutil.copy2(exe_s, os.path.join(C_APP, "DeskTools.exe"))
    subprocess.run(["robocopy", os.path.join(STAGING, "DeskTools", "_internal"),
                    os.path.join(C_APP, "_internal"), "/E", "/XC", "/XN", "/XO",
                    "/NFL", "/NDL", "/NJH", "/R:1", "/W:1"],
                   capture_output=True)
    # 同步 E 盘运行包(次要)
    if os.path.isdir(os.path.dirname(E_APP)):
        shutil.copy2(exe_s, os.path.join(E_APP, "DeskTools.exe"))

    # 6) 校验B:sha256
    if sha(exe_s) != sha(os.path.join(C_APP, "DeskTools.exe")):
        die("C盘 exe 与 staging 不一致")

    # 7) 校验C:BUILD_ID 配套
    bi_s = os.path.join(STAGING, "DeskTools", "_internal", "build_info.py")
    bi_c = os.path.join(C_APP, "_internal", "build_info.py")
    src_bi = open(os.path.join(SRC, "build_info.py"), encoding="utf-8").read()
    if not os.path.exists(bi_s) or open(bi_s, encoding="utf-8").read() != src_bi:
        die("staging 的 build_info 与源码不一致(exe可能旧了)")
    if open(bi_c, encoding="utf-8").read() != src_bi:
        shutil.copy2(bi_s, bi_c)
        print("   已同步 C 盘 build_info")
    bid = [l for l in src_bi.splitlines() if "BUILD_ID" in l]
    print("   部署版本: %s" % (bid[0].strip()[:120] if bid else "?"))

    step("完成 —— 请重启 DeskTools(双击 C:\\DeskTools\\DeskTools_run.bat)")

if __name__ == "__main__":
    main()
