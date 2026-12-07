#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
打包后清理脚本 - 删除不需要的大型文件以减小打包体积
"""

import os
import shutil
import fnmatch

def get_size_mb(path):
    """获取文件或目录大小（MB）"""
    if os.path.isfile(path):
        return os.path.getsize(path) / (1024 * 1024)
    total = 0
    for root, dirs, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    return total / (1024 * 1024)

def clean_dist():
    """清理 dist 目录中不需要的文件"""
    dist_dir = os.path.join(os.path.dirname(__file__), 'dist', 'CaseMapper')
    
    if not os.path.exists(dist_dir):
        print("dist 目录不存在，请先运行打包")
        return
    
    print(f"清理前大小: {get_size_mb(dist_dir):.2f} MB")
    
    # 要删除的文件模式（WebEngine、OpenGL、FFmpeg、SciPy 等）
    # 使用 glob 模式匹配完整文件名，而非子串匹配，防止误删
    patterns_to_remove = [
        # WebEngine 相关（约 280 MB）
        '*webengine*', '*WebEngine*',
        # OpenGL 软件渲染器（约 20 MB）
        '*opengl32sw*',
        # FFmpeg 音视频编解码（约 20 MB）
        '*avcodec*', '*avformat*', '*avutil*', '*swscale*', '*swresample*',
        # 注意：不删除 OpenBLAS 相关文件，因为 NumPy 依赖它进行矩阵运算
        # '*scipy_openblas*',  # 已注释 - NumPy 必需
        # Qt Quick/QML（动态界面框架）
        '*Qt6Quick*', '*Qt6Qml*', '*qtquick*', '*qtqml*', '*QtQuick*',
        # Qt 3D
        '*Qt63D*', '*qt3d*', '*Qt3D*',
        # Qt 多媒体
        '*Qt6Multimedia*', '*qtmultimedia*', '*QtMultimedia*',
        # Qt Designer
        '*Qt6Designer*', '*qtdesigner*', '*QtDesigner*',
        # Qt Help
        '*Qt6Help*', '*qthelp*',
        # Qt Location/Positioning
        '*Qt6Location*', '*Qt6Positioning*',
        # Qt Sensors
        '*Qt6Sensors*',
        # Qt Serial Port
        '*Qt6SerialPort*',
        # Qt Bluetooth/NFC
        '*Qt6Bluetooth*', '*Qt6Nfc*',
        # Qt Charts
        '*Qt6Charts*',
        # Qt SQL
        '*Qt6Sql*',
        # Qt XML
        '*Qt6Xml*',
        # 其他不需要的
        '*qmlls*', '*qmllint*', '*qmlformat*', '*qmlsc*', '*qmlcachegen*',
        # V8 调试快照
        '*v8_context_snapshot.debug*',
        # 3D 模型导入
        '*assimp*',
        # Qt Graphs
        '*Qt6Graphs*', '*qtgraphs*',
        # Qt PDF
        '*Qt6Pdf*', '*qtpdf*',
        # OpenGL 软件渲染器（保留 QtOpenGL.pyd，它是 Qt GUI 需要的）
        '*opengl32sw*', '*openglrenderer*',
        # 注意：不删除 QtOpenGL.pyd，因为它是 Qt GUI 模块的依赖
    ]
    
    removed_size = 0
    removed_files = 0
    
    # 遍历并删除匹配的文件
    for root, dirs, files in os.walk(dist_dir, topdown=False):
        for f in files:
            file_path = os.path.join(root, f)
            should_remove = False
            
            for pattern in patterns_to_remove:
                if fnmatch.fnmatch(f.lower(), pattern.lower()):
                    should_remove = True
                    break
            
            if should_remove:
                size = os.path.getsize(file_path) / (1024 * 1024)
                try:
                    os.remove(file_path)
                    removed_size += size
                    removed_files += 1
                    print(f"  删除: {f} ({size:.2f} MB)")
                except Exception as e:
                    print(f"  无法删除 {f}: {e}")
        
        # 删除空目录
        if not os.listdir(root) and root != dist_dir:
            try:
                os.rmdir(root)
            except OSError:
                pass
    
    print(f"\n清理完成!")
    print(f"删除了 {removed_files} 个文件，共节省 {removed_size:.2f} MB")
    print(f"清理后大小: {get_size_mb(dist_dir):.2f} MB")

if __name__ == '__main__':
    clean_dist()
