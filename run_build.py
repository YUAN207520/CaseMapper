#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""打包脚本 - 使用 subprocess 运行 PyInstaller 并清理不需要的文件"""

import subprocess
import sys
import os
import shutil
import fnmatch

def get_size_mb(path):
    """获取目录大小（MB）"""
    total = 0
    for root, dirs, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    return total / (1024 * 1024)

def clean_dist(dist_dir):
    """清理不需要的大型文件"""
    print()
    print("=" * 60)
    print("  清理不需要的文件...")
    print("=" * 60)
    
    # 要删除的文件模式（使用 glob 模式匹配完整文件名）
    patterns_to_remove = [
        # WebEngine 相关（约 280 MB）
        '*webengine*', '*WebEngine*',
        # OpenGL 软件渲染器（约 20 MB）
        '*opengl32sw*',
        # FFmpeg 音视频编解码（约 20 MB）
        '*avcodec*', '*avformat*', '*avutil*', '*swscale*', '*swresample*',
        # 注意：不删除 OpenBLAS，因为 NumPy 依赖它进行矩阵运算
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
        # OpenGL 模块
        '*QtOpenGL*', '*openglrenderer*',
        # QML 工具
        '*qmlls*', '*qmllint*',
    ]
    
    removed_size = 0
    removed_files = 0
    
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
    
    print()
    print(f"删除了 {removed_files} 个文件，共节省 {removed_size:.2f} MB")
    return removed_size

def main():
    print("=" * 60)
    print("  CaseMapper - 打包脚本")
    print("=" * 60)
    print()
    print("此过程需要 3-5 分钟，请耐心等待...")
    print("请勿关闭此窗口！")
    print()
    
    # 清理旧的构建文件
    if os.path.exists('build'):
        print("清理 build 目录...")
        shutil.rmtree('build', ignore_errors=True)
    if os.path.exists('dist'):
        print("清理 dist 目录...")
        shutil.rmtree('dist', ignore_errors=True)
    
    # 运行 PyInstaller
    cmd = [sys.executable, '-m', 'PyInstaller', 'CaseMapper.spec', '--noconfirm']
    print(f"运行命令: {' '.join(cmd)}")
    print()
    
    try:
        subprocess.run(cmd, cwd=os.getcwd(), check=True)
        
        dist_dir = os.path.join('dist', 'CaseMapper')
        exe_path = os.path.join(dist_dir, 'CaseMapper.exe')

        # CaseMapper.spec 为 onefile 模式，产物是 dist/CaseMapper.exe
        if not os.path.isdir(dist_dir):
            dist_dir = 'dist'
            exe_path = os.path.join(dist_dir, 'CaseMapper.exe')

        # 清理前大小
        size_before = get_size_mb(dist_dir)
        print()
        print(f"打包完成，初始大小: {size_before:.2f} MB")

        # 清理不需要的文件
        removed = clean_dist(dist_dir)

        # 清理后大小
        size_after = get_size_mb(dist_dir)

        print()
        print("=" * 60)
        print("  打包成功！")
        print("=" * 60)
        print()
        print(f"初始大小: {size_before:.2f} MB")
        print(f"清理后大小: {size_after:.2f} MB")
        print(f"节省空间: {removed:.2f} MB")
        print()

        if os.path.exists(exe_path):
            print(f"生成的文件: {os.path.abspath(exe_path)}")
            print()
            
            # 打开输出目录
            if sys.platform == 'win32':
                os.startfile(dist_dir)
                
    except subprocess.CalledProcessError as e:
        print()
        print("=" * 60)
        print("  打包失败！")
        print("=" * 60)
        print(f"错误代码: {e.returncode}")
    except Exception as e:
        print(f"发生错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    main()
