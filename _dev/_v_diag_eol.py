# -*- coding: utf-8 -*-
"""行尾诊断(2026-11-23 批5 前置)。只读, 不改任何文件。

起因: _v_apply_b5.py 用「git show HEAD:path 的字节」== 「工作区字节」判并行写入,
在 core.autocrlf=true 的仓库里必然误报(blob 存 LF, 工作区可能是 CRLF)。
本脚本把两边的换行风格实测出来, 决定替换串该用 \n 还是 \r\n。
"""
import subprocess

REPO = r'G:\DeskTools_src'


def stat(data):
    crlf = data.count(b'\r\n')
    lf = data.count(b'\n') - crlf
    return crlf, lf, len(data)


def show(rev_path):
    r = subprocess.run(['git', '-C', REPO, 'show', rev_path], capture_output=True)
    assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')
    return r.stdout


def main():
    print('autocrlf =', subprocess.run(
        ['git', '-C', REPO, 'config', '--get', 'core.autocrlf'],
        capture_output=True).stdout.decode().strip())
    for path in ('dt_main.py', 'ui_pages/fight.py'):
        with open(REPO + '\\' + path.replace('/', '\\'), 'rb') as f:
            work = f.read()
        blob = show('HEAD:' + path)
        wc, wl, ws = stat(work)
        bc, bl, bs = stat(blob)
        print('%-20s 工作区 CRLF=%d LF=%d 字节=%d | HEAD blob CRLF=%d LF=%d 字节=%d | 字节相等=%s'
              % (path, wc, wl, ws, bc, bl, bs, work == blob))
        # git 权威口径
        d = subprocess.run(['git', '-C', REPO, 'diff', '--quiet', 'HEAD', '--', path],
                           capture_output=True)
        print('%-20s git diff --quiet HEAD 退出码=%d (%s)'
              % ('', d.returncode, '一致' if d.returncode == 0 else '有差异'))
        # 结论: 用哪一种换行做替换串
        print('%-20s => 替换串应使用: %s' % ('', 'CRLF(\\r\\n)' if wc > 0 and wl == 0
                                            else 'LF(\\n)' if bc > 0 and bl == 0 and wc == 0
                                            else '混合! 须逐串探测'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
