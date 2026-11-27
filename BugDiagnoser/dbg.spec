# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
ca_datas = collect_data_files('certifi')
a = Analysis(['gui.py'], pathex=[], binaries=[('G:\conda\envs\yolo26/Library/bin/tk86t.dll','.'),('G:\conda\envs\yolo26/Library/bin/tcl86t.dll','.')], datas=ca_datas, hiddenimports=['certifi'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='BugDiagnoser_dbg', debug=False, console=True, upx=False)
