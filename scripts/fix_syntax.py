# -*- coding: utf-8 -*-
"""修复 main_window.py 中的语法错误"""

from pathlib import Path

target = Path(__file__).parent / 'gui' / 'main_window.py'

with open(target, 'r', encoding='utf-8') as f:
    content = f.read()

# 修复未闭合的字符串 - 使用字符串拼接避免特殊字符问题
old_str = '"Excel 文件 (\u002a.xlsx \u002a.xls);;所有文件\n'
new_str = '"Excel 文件 (\u002a.xlsx \u002a.xls);;所有文件'

if old_str in content:
    content = content.replace(old_str, new_str)
    with open(target, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Done!")
else:
    print("Target string not found — file may already be fixed or content has changed.")
