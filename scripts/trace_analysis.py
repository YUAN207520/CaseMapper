# -*- coding: utf-8 -*-
"""
Trace analysis of the regex and path logic.
Written to help verify understanding since Python execution is unreliable.
"""

import re
import sys

# The regex from line 75:
# re.split(r'(?:(?<=\s)|(?<=\u3000)|(?<=^))(?=\d+[\.、）)](?!\d))', content)
#
# Breakdown:
# (?:(?<=\s)|(?<=\u3000)|(?<=^))  - Lookbehind: prev char is whitespace, full-width space, or start of string
# (?=\d+[\.、）)](?!\d))            - Lookahead: next chars are digit(s) + separator + non-digit

def test_regex():
    """Test the regex behavior by tracing through examples."""
    pattern = r'(?:(?<=\s)|(?<=\u3000)|(?<=^))(?=\d+[\.、）)](?!\d))'
    
    test_cases = [
        ("13.5V电池", "数, 不应分割"),
        ("13.5", "纯小数, 不应分割"),
        ("1.测试步骤1 2.测试步骤2", "编号带空格分隔, 应分割但2前是'1'非空白"),
        ("1.测试步骤1\n2.测试步骤2", "编号带换行分隔, 应分割"),
        ("1）第一步 2）第二步", "编号带右括号, 2前是'1'非空白"),
        ("1、第一步 2、第二步", "编号顿号, 2前是'1'非空白"),
        ("1.1.3 子步骤说明", "多级编号"),
        ("", "空字符串"),
        ("直接写内容", "无编号"),
        ("1. 第一行", "编号带空格"),
        ("13. 测试内容", "两位数编号"),
        ("1)第一步 2)第二步", "英文括号"),
    ]
    
    for content, desc in test_cases:
        if not content:
            print(f"Input: {content!r}")
            print(f"  Description: {desc}")
            print(f"  -> [] (empty)")
            print()
            continue
            
        # Manual trace of re.split
        result = re.split(pattern, content)
        parts = [p.strip() for p in result if p.strip()]
        print(f"Input: {content!r}")
        print(f"  Description: {desc}")
        print(f"  re.split result: {result}")
        print(f"  After filter: {parts}")
        print(f"  Number of parts: {len(parts)}")
        print()

def test_path_logic():
    """Trace the path-to-testcase conversion logic for various path lengths."""
    
    # Simulate path indices for different lengths
    # Path structure: [0=根, 1=..., 2=..., 3=..., 4=..., 5=前置条件(-3), 6=测试步骤(-2), 7=预期结果(-1)]
    
    scenarios = [
        (4, "[根, 前置条件, 测试步骤, 预期结果]"),
        (5, "[根, A, 前置条件, 测试步骤, 预期结果]"),
        (6, "[根, A, B, 前置条件, 测试步骤, 预期结果]"),
        (7, "[根, A, B, C, 前置条件, 测试步骤, 预期结果]"),
        (8, "[根, A, B, C, D, 前置条件, 测试步骤, 预期结果]"),
        (3, "[根, 测试步骤, 预期结果]"),
        (2, "[根, 预期结果]"),
        (1, "[根]"),
    ]
    
    for length, desc in scenarios:
        print(f"Path length = {length}: {desc}")
        
        if length < 4:
            print(f"  -> Returns None (len < 4)")
        elif length >= 5:
            # Line 182: tc.用例标题 = _safe_content(path[-4])
            title_idx = -4
            print(f"  用例标题 = path[{title_idx}]")
            
            # Line 186: range(1, len(path) - 4)
            start = 1
            end = length - 4
            indices = list(range(start, end))
            print(f"  range(1, {length} - 4) = range({start}, {end}) = {indices}")
            print(f"  所属模块 = '/'.join([path[i] for i in {indices}])")
            if indices:
                print(f"  -> module = path[1]/path[2]/.../path[{indices[-1]}]")
            else:
                print(f"  -> module = '' (empty)")
        else:
            # length == 4, goes to else branch
            print(f"  用例标题 = '' (empty)")
            print(f"  所属模块 = '' (empty)")
        print()

def test_empty_node_content():
    """Test what happens when intermediate nodes have empty content."""
    # Path: [根, A, '', C, 前置条件, 测试步骤, 预期结果]
    # len=7, range(1, 7-4) = range(1, 3) = [1, 2]
    # module_parts = [A, '']
    # '/'.join([A, '']) = 'A/'
    print("Empty intermediate node:")
    parts = ['A', '']
    result = '/'.join(parts)
    print(f"  '/'.join(['A', '']) = '{result}'")
    # This creates 'A/' which is a double-slash issue when there's another empty part
    parts2 = ['A', '', 'B']
    result2 = '/'.join(parts2)
    print(f"  '/'.join(['A', '', 'B']) = '{result2}'")
    # This creates 'A//B' which is a BUG

def test_max_cases():
    """Test index overflow."""
    # TC-{index+1:04d}
    # index = 9999 -> TC-10000 -> '10000' (5 digits)
    # This is NOT a bug per se, just a wider format
    for idx in [9998, 9999, 10000, 10001]:
        tc_id = f'TC-{idx+1:04d}'
        print(f"  index={idx} -> {tc_id}")

if __name__ == '__main__':
    print("=" * 60)
    print("REGEX TEST")
    print("=" * 60)
    test_regex()
    
    print("=" * 60)
    print("PATH LOGIC TEST")
    print("=" * 60)
    test_path_logic()
    
    print("=" * 60)
    print("EMPTY NODE CONTENT TEST")
    print("=" * 60)
    test_empty_node_content()
    
    print("=" * 60)
    print("MAX CASES / INDEX TEST")
    print("=" * 60)
    test_max_cases()
