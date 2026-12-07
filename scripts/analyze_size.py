#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""分析打包后文件夹大小"""

import os
from pathlib import Path
from collections import defaultdict

def analyze_size():
    base = Path('dist/CaseMapper/_internal')
    
    if not base.exists():
        print("目录不存在，请先执行打包")
        return
    
    # 分析各目录大小
    dir_sizes = defaultdict(int)
    file_count = defaultdict(int)
    
    for f in base.rglob('*'):
        if f.is_file():
            # 获取顶级目录名
            rel_path = f.relative_to(base)
            top_dir = rel_path.parts[0] if len(rel_path.parts) > 1 else '根目录'
            dir_sizes[top_dir] += f.stat().st_size
            file_count[top_dir] += 1
    
    # 排序输出
    total = sum(dir_sizes.values())
    print(f"总大小: {total / 1024 / 1024:.2f} MB\n")
    print("各目录大小:")
    print("-" * 60)
    
    for name, size in sorted(dir_sizes.items(), key=lambda x: x[1], reverse=True):
        pct = size / total * 100
        print(f"{size / 1024 / 1024:8.2f} MB ({pct:5.1f}%) - {name} ({file_count[name]} 文件)")
    
    # 分析大文件
    print("\n" + "=" * 60)
    print("最大的 20 个文件:")
    print("-" * 60)
    
    large_files = []
    for f in base.rglob('*'):
        if f.is_file() and f.stat().st_size > 1 * 1024 * 1024:  # > 1MB
            large_files.append((f, f.stat().st_size))
    
    large_files.sort(key=lambda x: x[1], reverse=True)
    
    for f, size in large_files[:20]:
        rel_path = f.relative_to(base)
        print(f"{size / 1024 / 1024:8.2f} MB - {rel_path}")

if __name__ == '__main__':
    analyze_size()
