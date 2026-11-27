# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

ca_datas = collect_data_files('certifi')

a = Analysis(
    ['gui.py'],
    pathex=[],
    binaries=[('G:\conda\envs\yolo26/Library/bin/tk86t.dll', '.'),
              ('G:\conda\envs\yolo26/Library/bin/tcl86t.dll', '.'),
              ('G:\conda\envs\yolo26/Library/bin/libssl-3-x64.dll', '.'),
              ('G:\conda\envs\yolo26/Library/bin/libcrypto-3-x64.dll', '.')],
    datas=ca_datas,
    hiddenimports=['certifi'],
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
    a.binaries,
    a.datas,
    [],
    name='BugDiagnoser',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
