# -*- mode: python ; coding: utf-8 -*-

import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

# 收集相关依赖的数据文件与子模块
datas = [
    ('tools', 'tools'),
    ('app', 'app'),
    ('resources', 'resources'),
]

hiddenimports = [
    'qasync',
    'bleak',
    'bleak.backends.winrt.client',
    'bleak.backends.winrt.scanner',
    'winrt.windows.devices.bluetooth',
    'winrt.windows.devices.bluetooth.advertisement',
    'winrt.windows.devices.bluetooth.genericattributeprofile',
    'winrt.windows.devices.enumeration',
    'winrt.windows.devices.radios',
    'winrt.windows.foundation',
    'winrt.windows.foundation.collections',
    'winrt.windows.storage.streams',
    'soundcard',
    'soundcard.mediafoundation',
    '_cffi_backend',
    'PIL',
    'PIL.Image',
    'numpy',
    'app',
    'app.core',
    'app.core.audio_capture',
    'app.core.autostart',
    'app.core.ble_manager',
    'app.core.color_mapper',
    'app.core.preset_manager',
    'app.core.sync_service',
    'app.core.wallpaper_engine',
    'app.ui',
    'app.ui.animated_dome',
    'app.ui.audio_dome_widget',
    'app.ui.audio_studio_page',
    'app.ui.main_window',
    'app.ui.media_buttons',
    'app.ui.theme',
    'app.ui.tray_icon',
    'tools',
    'tools.ss5_protocol',
    'tools.ss5_actions',
]

# 动态扫描收集 Conda 环境下的 PySide6 / Shiboken / Qt6 二进制 DLL
conda_bin = r'D:\anaconda3\envs\soundsticks5-protocol-main\Library\bin'
pyside_dir = r'D:\anaconda3\envs\soundsticks5-protocol-main\Lib\site-packages\PySide6'
shiboken_dir = r'D:\anaconda3\envs\soundsticks5-protocol-main\Lib\site-packages\shiboken6'

binaries = []
try:
    import pefile
    modules = ['QtCore', 'QtGui', 'QtWidgets', 'QtNetwork', 'QtSvg', 'QtSvgWidgets', 'QtOpenGL', 'QtOpenGLWidgets']
    initial_files = [os.path.join(pyside_dir, f'{m}.cp313-win_amd64.pyd') for m in modules if os.path.exists(os.path.join(pyside_dir, f'{m}.cp313-win_amd64.pyd'))]
    if os.path.exists(os.path.join(shiboken_dir, 'Shiboken.cp313-win_amd64.pyd')):
        initial_files.append(os.path.join(shiboken_dir, 'Shiboken.cp313-win_amd64.pyd'))

    needed_dlls = set()
    to_scan = list(initial_files)
    scanned = set()
    while to_scan:
        f = to_scan.pop()
        if f in scanned:
            continue
        scanned.add(f)
        try:
            pe = pefile.PE(f)
            for entry in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', []):
                dll_name = entry.dll.decode().lower()
                target_p = os.path.join(conda_bin, dll_name)
                if os.path.exists(target_p):
                    needed_dlls.add(dll_name)
                    to_scan.append(target_p)
        except Exception:
            pass

    for dll_name in needed_dlls:
        src = os.path.join(conda_bin, dll_name)
        binaries.append((src, '.'))

    shib_dll = os.path.join(conda_bin, 'shiboken6.cp313-win_amd64.dll')
    pyside_dll = os.path.join(conda_bin, 'pyside6.cp313-win_amd64.dll')
    if os.path.exists(shib_dll):
        binaries.append((shib_dll, 'shiboken6'))
        binaries.append((shib_dll, '.'))
    if os.path.exists(pyside_dll):
        binaries.append((pyside_dll, 'PySide6'))
        binaries.append((pyside_dll, '.'))
except Exception as e:
    print("Warning during binary resolution:", e)

a = Analysis(
    ['run_app.py'],
    pathex=[conda_bin, '.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'scipy',
        'pandas',
        'winrt.windows.media',
        'winrt.windows.media.control',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SoundStick 5 声光控制中心',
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
    icon='resources/soundsticks5.ico',
    version='version_info.txt',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='SoundStick 5 声光控制中心',
)
