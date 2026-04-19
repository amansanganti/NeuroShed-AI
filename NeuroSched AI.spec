# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['backend.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('neurosched_live_tab_detection.html', '.'),
        ('config.json', '.'),
        ('dashboard_state.json', '.'),
        ('consent_state.json', '.'),
        ('scoring_state.json', '.'),
        ('config', 'config'),
    ],
    hiddenimports=['win32process', 'win32con', 'win32job', 'waitress'],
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
    name='NeuroSched AI',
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
    name='NeuroSched AI',
)
app = BUNDLE(
    coll,
    name='NeuroSched AI.app',
    icon=None,
    bundle_identifier=None,
)
