# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec 文件 - 极致优化版
打包成单个独立的 .exe 文件，排除所有不需要的大型 Qt 组件
目标：将打包体积从 262MB 减少到 50MB 以内
"""

import os
import sys

# 使用自定义钩子目录
hookspath = ['hooks']

# 收集必要的数据文件（最小化）
datas = [
    ('config', 'config'),
    ('标准模板', '标准模板'),
    ('gui/icon.ico', 'gui'),
]

binaries = []

# 只导入实际需要的 PySide6 模块
hiddenimports = [
    'PySide6.QtCore',
    'PySide6.QtGui',
    'PySide6.QtWidgets',
    # 项目模块（延迟导入的模块需显式列出）
    'base',
    'base.base_parser',
    'models',
    'models.test_case',
    'parsers',
    'parsers.emmx_parser',
    'parsers.mmap_parser',
    'parsers.xmind_parser',
    'utils',
    'utils.excel_exporter',
    'utils.excel_importer',
    'utils.format_manager',
    'utils.safe_xml',
    'utils.zip_archive',
    'utils.logging_config',
    # 第三方库
    'pynput.keyboard',
    'pynput.mouse',
]

# 排除不需要的大型模块 - 这是减小的关键！
excludes = [
    # ============ Qt WebEngine (约 200MB+) ============
    'PySide6.QtWebEngine',
    'PySide6.QtWebEngineCore',
    'PySide6.QtWebEngineWidgets',
    'PySide6.QtWebEngineQuick',
    
    # ============ Qt 3D (约 20MB) ============
    'PySide6.Qt3DAnimation',
    'PySide6.Qt3DCore',
    'PySide6.Qt3DExtras',
    'PySide6.Qt3DInput',
    'PySide6.Qt3DLogic',
    'PySide6.Qt3DRender',
    
    # ============ Qt Multimedia (约 15MB) ============
    'PySide6.QtMultimedia',
    'PySide6.QtMultimediaWidgets',
    
    # ============ Qt Quick/QML (约 30MB) ============
    'PySide6.QtQuick',
    'PySide6.QtQuickWidgets',
    'PySide6.QtQml',
    'PySide6.QtQuickControls2',
    'PySide6.QtQuickLayouts',
    'PySide6.QtQuickTemplates2',
    
    # ============ Qt 网络/位置/传感器 ============
    'PySide6.QtPositioning',
    'PySide6.QtLocation',
    'PySide6.QtSensors',
    'PySide6.QtSerialPort',
    'PySide6.QtBluetooth',
    'PySide6.QtNfc',
    'PySide6.QtNetworkAuth',
    
    # ============ Qt 数据库/XML ============
    'PySide6.QtSql',
    'PySide6.QtXml',
    'PySide6.QtXmlPatterns',
    
    # ============ Qt 图表/数据可视化 ============
    'PySide6.QtCharts',
    'PySide6.QtDataVisualization',
    'PySide6.QtGraphs',
    
    # ============ Qt 其他大型模块 ============
    'PySide6.QtDesigner',
    'PySide6.QtHelp',
    'PySide6.QtOpenGL',
    'PySide6.QtOpenGLWidgets',
    'PySide6.QtPdf',
    'PySide6.QtPdfWidgets',
    'PySide6.QtPurchasing',
    'PySide6.QtRemoteObjects',
    'PySide6.QtScxml',
    'PySide6.QtTextToSpeech',
    'PySide6.QtUiTools',
    'PySide6.QtShaderTools',
    'PySide6.QtAsyncio',
    
    # ============ Python 不需要的库 ============
    'scipy',
    'numpy.f2py',
    'matplotlib',
    'PIL.ImageQt',
    'IPython',
    'jupyter',
    'notebook',
    'sphinx',
    'docutils',
    'tkinter',
    'unittest',
    'pydoc',
    'doctest',
]

a = Analysis(
    ['gui\\gui_main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=hookspath,
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=2,
)

pyz = PYZ(a.pure)

# 单文件模式：所有内容打包到一个 exe 中
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='CaseMapper',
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
    icon='gui/icon.ico',
)
