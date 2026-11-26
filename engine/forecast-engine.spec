# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['requests_cache', 'lxml.etree', 'lxml.html']
hiddenimports += collect_submodules('uvicorn')
hiddenimports += collect_submodules('forecast')
hiddenimports += collect_submodules('reportlab')


a = Analysis(
    ['launcher.py'],
    pathex=['.'],
    binaries=[],
    datas=[('forecast/config', 'forecast/config'), ('forecast/content', 'forecast/content'), ('forecast/db/schema.sql', 'forecast/db'), ('forecast/db/migrations', 'forecast/db/migrations'), ('forecast/assets', 'forecast/assets')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['scipy', 'matplotlib', 'tkinter', 'IPython', 'pytest', 'PyInstaller'],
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
    name='forecast-engine',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
