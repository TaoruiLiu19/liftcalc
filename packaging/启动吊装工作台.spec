# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.hooks import collect_dynamic_libs

datas = [('D:/学习日志/吊装/liftcalc/src/liftcalc/dusk_static', 'liftcalc/dusk_static'), ('D:/学习日志/吊装/liftcalc/src/liftcalc/data/pack', 'liftcalc/data/pack'), ('D:/学习日志/吊装/liftcalc/src/liftcalc/data/schema.sql', 'liftcalc/data')]
binaries = []
datas += collect_data_files('webview')
datas += collect_data_files('pythonnet')
datas += collect_data_files('pint')
datas += collect_data_files('ezdxf')
datas += collect_data_files('docx')
binaries += collect_dynamic_libs('clr_loader')


a = Analysis(
    ['D:/学习日志/吊装/liftcalc/packaging/entry.py'],
    pathex=['D:/学习日志/吊装/liftcalc/src', 'D:/学习日志/吊装/liftcalc/.venv/Lib/site-packages'],
    binaries=binaries,
    datas=datas,
    hiddenimports=['liftcalc.dusk', 'liftcalc.cli.main', 'numpy', 'pydantic', 'pydantic_core', 'pint', 'yaml', 'docx', 'ezdxf', 'typer', 'bottle', 'PIL', 'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageFont', 'clr', 'clr_loader', 'clr_loader.netfx', 'pythonnet', 'webview', 'webview.platforms.edgechromium', 'webview.platforms.winforms', 'webview.platforms.win32'],
    hookspath=['D:/学习日志/吊装/liftcalc/.venv/Lib/site-packages/webview/__pyinstaller'],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['pytest', '_pytest', 'hypothesis', 'sympy', 'docxtpl', 'tkinter', 'PyQt5', 'PySide6', 'matplotlib', 'pandas', 'scipy', 'IPython', 'notebook'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='启动吊装工作台',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='启动吊装工作台',
)
