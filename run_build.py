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
    """报告产物大小。

    说明：onedir 模式下不必要的 Qt 模块已由 CaseMapper.spec 的 excludes 在
    打包阶段排除，此处不再做文件级删除——按文件名通配删除 DLL 极易误删
    PySide6 实际依赖的文件（例如 Qt6Quick 与 QtCore 的共享依赖）。
    """
    print()
    print("=" * 60)
    print("  产物统计")
    print("=" * 60)
    print(f"  目录: {os.path.abspath(dist_dir)}")
    print(f"  大小: {get_size_mb(dist_dir):.2f} MB")
    return 0.0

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

        # CaseMapper.spec 为 onedir 模式，产物是 dist/CaseMapper/ 目录
        if not os.path.isdir(dist_dir):
            dist_dir = 'dist'
            exe_path = os.path.join(dist_dir, 'CaseMapper.exe')

        # 产物大小
        size_before = get_size_mb(dist_dir)
        print()
        print(f"打包完成，产物大小: {size_before:.2f} MB")

        # 统计（不再做文件级删除）
        clean_dist(dist_dir)

        size_after = get_size_mb(dist_dir)

        print()
        print("=" * 60)
        print("  打包成功！")
        print("=" * 60)
        print()
        print(f"产物大小: {size_after:.2f} MB")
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
