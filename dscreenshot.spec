# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('templates', 'templates'),
        ('static',    'static'),
    ],
    hiddenimports=[
        # pywin32
        'win32api', 'win32gui', 'win32con', 'win32process', 'pywintypes',
        # mss platform backend
        'mss.windows',
        # Pillow image format plugins needed at runtime
        'PIL.JpegImagePlugin', 'PIL.PngImagePlugin',
        'PIL.WebPImagePlugin', 'PIL._imaging',
        # Flask internals PyInstaller sometimes misses
        'flask', 'jinja2', 'werkzeug', 'werkzeug.serving',
        'werkzeug.middleware.proxy_fix', 'click',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'scipy', 'pandas', 'IPython'],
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
    name='DScreenshot',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX disabled — avoids AV false positives
    runtime_tmpdir=None,
    console=True,       # Console window shows status; closing it stops the app
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
