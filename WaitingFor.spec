# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_submodules

project = Path(SPECPATH)
draft = '--pet-draft' in sys.argv

hiddenimports = []
hiddenimports += collect_submodules('winrt.windows.media.ocr')
hiddenimports += collect_submodules('winrt.windows.ui.notifications')
hiddenimports += collect_submodules('winrt.windows.applicationmodel')


a = Analysis(
    [str(project / ('pet_draft.py' if draft else 'main.py'))],
    pathex=[],
    binaries=[],
    datas=[(str(project / 'assets' / 'messenger'), 'assets/messenger')],
    hiddenimports=hiddenimports,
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
    name='WaitingFor-Pet-Draft' if draft else 'WaitingFor',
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
    icon=[str(project / 'assets' / 'WaitingFor.ico')],
)
