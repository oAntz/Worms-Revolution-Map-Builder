# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['wormsmap_builder.py'],
    pathex=[],
    binaries=[],
    datas=[('blank.wul', '.')],
    hiddenimports=['image_to_map', 'make_character', 'ink_relief', 'maze_gen', 'make_trickshot', 'mask_ops', 'propslib', 'scipy.ndimage', 'wormsmap_gui'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['torch', 'torchvision', 'torchaudio', 'tensorflow', 'cv2', 'matplotlib', 'pandas', 'IPython', 'notebook', 'transformers', 'sympy', 'pytest', 'tkinterdnd2'],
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
    name='WormsMapBuilder',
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
