# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec shared by Windows, Linux, and macOS portable builds.

The native JUCE audio bridge is picked from the per-platform build directory
created by the Makefile targets (`make windows` / `make linux` / `make macos`).
"""

import subprocess
import sys
from pathlib import Path

is_windows = sys.platform == "win32"
is_macos = sys.platform == "darwin"

if is_windows:
    bridge_rel = Path("audio/build-msvc/Release/RagbaarAudioBridge.dll")
    icon = "RagbaarIcon_Icon.ico"
elif is_macos:
    bridge_rel = Path("audio/build-macos/libRagbaarAudioBridge.dylib")
    icon = "build/RagbaarHCI.icns"
else:
    bridge_rel = Path("audio/build-linux/libRagbaarAudioBridge.so")
    icon = None

bridge_path = Path(bridge_rel)
if not bridge_path.is_file():
    raise SystemExit(
        f"Native audio bridge not found at {bridge_path}. Build it first with "
        "the matching Makefile target (`make linux`, `make windows`, or "
        "`make macos`)."
    )

datas = [
    ("ragbaarhci/assets", "ragbaarhci/assets"),
    (str(bridge_path), bridge_path.parent.as_posix()),
]

if not is_windows and not is_macos:
    # Bundle the ALSA runtime next to the bridge ($ORIGIN rpath) so the
    # portable build also runs on minimal desktops and container images.
    ldd = subprocess.run(
        ["ldd", str(bridge_path)], capture_output=True, text=True, check=True,
    ).stdout
    for line in ldd.splitlines():
        if "libasound" in line and "=>" in line:
            alsa_path = line.split("=>", 1)[1].strip().split(" ", 1)[0]
            datas.append((alsa_path, bridge_path.parent.as_posix()))
            break

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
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
    if not (is_windows
            and entry[0].replace("/", "\\").lower() == "pyside6\\opengl32sw.dll")
]
if not is_windows and not is_macos:
    # Desktop-only bundle: drop embedded-Linux display integration and GTK
    # theming (the app ships its own complete stylesheet).
    linux_trim_markers = (
        "eglfs", "eglfskms", "kms", "gtk", "xdgdesktopportal", "atspi",
    )
    a.binaries = [
        entry for entry in a.binaries
        if not any(marker in entry[0].replace("\\", "/").lower()
                   for marker in linux_trim_markers)
    ]
a.datas = [
    entry for entry in a.datas
    if not entry[0].replace("\\", "/").lower().startswith("pyside6/translations/")
]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RagbaarHCI",
    icon=icon if icon and Path(icon).is_file() else None,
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
    name="RagbaarHCI",
)

if is_macos:
    app = BUNDLE(
        coll,
        name="RagbaarHCI.app",
        icon=icon if icon and Path(icon).is_file() else None,
        bundle_identifier="org.ragbaar.hci",
        info_plist={
            "CFBundleName": "RagbaarHCI",
            "CFBundleDisplayName": "RagbaarHCI",
            "CFBundleShortVersionString": "0.1.0",
            "CFBundleVersion": "1",
            "NSMicrophoneUsageDescription": (
                "RagbaarHCI does not use the microphone. This key is included "
                "only because the audio framework requests it."
            ),
            "LSMinimumSystemVersion": "11.0",
        },
    )
