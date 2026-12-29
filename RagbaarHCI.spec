# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('ragbaarhci/assets', 'ragbaarhci/assets'), ('audio/build-msvc/Release/RagbaarAudioBridge.dll', 'audio/build-msvc/Release')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
a.binaries = [
    entry for entry in a.binaries
    if entry[0].replace('/', '\\').lower() != 'pyside6\\opengl32sw.dll'
]
a.datas = [
    entry for entry in a.datas
    if not entry[0].replace('\\', '/').lower().startswith('pyside6/translations/')
]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='RagbaarHCI',
    icon='RagbaarIcon_Icon.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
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
    name='RagbaarHCI',
)
