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

excludes = [
    'PySide6.QtWebEngineCore',
    'PySide6.QtWebEngineWidgets',
    'PySide6.QtWebEngineQuick',
    'PySide6.QtPdf',
    'PySide6.QtPdfWidgets',
    'PySide6.QtDataVisualization',
    'PySide6.Qt3DCore',
    'PySide6.Qt3DRender',
    'PySide6.Qt3DInput',
    'PySide6.Qt3DLogic',
    'PySide6.Qt3DAnimation',
    'PySide6.Qt3DExtras',
    'PySide6.QtMultimedia',
    'PySide6.QtMultimediaWidgets',
    'PySide6.QtCharts',
    'PySide6.QtQuick',
    'PySide6.QtQml',
    'PySide6.QtOpenGL',
    'PySide6.QtSql',
    'PySide6.QtTest',
    'PySide6.QtNetwork',
    'PySide6.QtBluetooth',
    'PySide6.QtNfc',
    'PySide6.QtPositioning',
    'PySide6.QtLocation',
    'PySide6.QtSensors',
    'PySide6.QtSerialPort',
    'PySide6.QtWebChannel',
    'PySide6.QtWebSockets',
    'tkinter',
    'matplotlib',
    'numpy',
    'scipy',
    'pandas',
]

a = Analysis(
    ['main_pyside.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# GitHub Actions(Windows Server + SDK) 환경에서 번들되는 UCRT/api-ms-win DLL이
# Windows 10/11 사용자 PC에서 python312.dll 초기화 오류를 유발하는 문제 방지
a.binaries = [
    b for b in a.binaries
    if not b[0].lower().startswith('api-ms-win-') and b[0].lower() != 'ucrtbase.dll'
]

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
    upx=False,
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
