# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec for the directory (faster-start) build.
# Lives in builder/ and resolves every path against the project root
# (the parent of this file), so it works regardless of the current directory.

import glob
import os
# SPECPATH is provided by PyInstaller and points at this spec's folder.
BUILDER_DIR = os.path.abspath(SPECPATH)  # noqa: F821 (injected by PyInstaller)
PROJECT_ROOT = os.path.dirname(BUILDER_DIR)

def proj(*parts):
    return os.path.join(PROJECT_ROOT, *parts)

hiddenimports = ["yaml"]

icon_file = proj("icon.ico")
icon_path = icon_file if os.path.isfile(icon_file) else None
datas = [(icon_file, ".")] if icon_path else []

# Language packs (langs/*.json) are data files loaded at runtime.
langs_dir = proj("langs")
if os.path.isdir(langs_dir):
    datas += [(path, "langs") for path in glob.glob(os.path.join(langs_dir, "*.json"))]


a = Analysis(
    [proj("file_structure_builder.py")],
    pathex=[PROJECT_ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    [],
    name="FileStructureBuilder",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=proj("builder", "file_structure_builder_version.txt"),
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="FileStructureBuilder",
)
