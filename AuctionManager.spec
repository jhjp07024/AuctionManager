# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

datas = [
    ('light_theme.qss', '.'),
    ('dark_theme.qss', '.'),
    ('selectors.ini', '.'),
    ('config.ini', '.'),
    ('img/icon.ico', 'img'),
]
datas += collect_data_files('qtawesome')

hiddenimports = [
    'pymysql',
    'werkzeug.security',
    'undetected_chromedriver',
    'psutil',
    'apscheduler.triggers.interval',
    'apscheduler.schedulers.background',
    'apscheduler.executors.pool',
    'apscheduler.jobstores.memory',
]
hiddenimports += collect_submodules('qtawesome')

a = Analysis(
    ['main_pyside.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='AuctionManager',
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
    icon='img/icon.ico',
)
