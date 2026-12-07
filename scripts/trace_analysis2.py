import re

# Test 1: regex split on "13.5V电池"
# The lookbehind (?<=^) matches at position 0
# The lookahead (?=\d+[\.、）)](?!\d)) checks: "13" matches \d+, "." matches [\.、）)], "5" is checked by (?!\d)
# "5" IS a digit, so (?!\d) FAILS -> no split at position 0
result1 = re.split(r'(?:(?<=\s)|(?<=\u3000)|(?<=^))(?=\d+[\.、）)](?!\d))', '13.5V电池')
print(f'13.5V电池 split: {result1}')
print(f'  -> Not split. Correct: "13.5V" preserved as one unit')

# Test 2: "1.测试步骤1 2.测试步骤2"
# Position 0: (?<=^) matches, "1." then "测" not digit -> split here
# Position ~7 (before "2"): prev char is "1", not whitespace -> (?<=\s) fails, (?<=^) fails -> no split
# Wait, but "2" is preceded by space " " at position ~6. Let me check: "1.测试步骤1 2.测试步骤2"
s = '1.测试步骤1 2.测试步骤2'
print(f'String: {s}')
for i, c in enumerate(s):
    print(f'  pos {i}: {c!r}')

# Actually the string is: "1.测试步骤1 2.测试步骤2"
# Position 0: '1'
# Position 1: '.'
# Position 2-7: '测试步骤1' (6 chars)
# Position 8: ' ' (space)
# Position 9: '2'
# Position 10: '.'
# 
# At position 0: (?<=^) matches, lookahead "1.测" -> '测' not digit -> split
# At position 9: (?<=\s) because position 8 is ' ', lookahead "2.测" -> split
result2 = re.split(r'(?:(?<=\s)|(?<=\u3000)|(?<=^))(?=\d+[\.、）)](?!\d))', '1.测试步骤1 2.测试步骤2')
print(f'"1.测试步骤1 2.测试步骤2" split: {result2}')

# Test 3: "1）第一步 2）第二步"
result3 = re.split(r'(?:(?<=\s)|(?<=\u3000)|(?<=^))(?=\d+[\.、）)](?!\d))', '1）第一步 2）第二步')
print(f'"1）第一步 2）第二步" split: {result3}')

# Test 4: empty string
result4 = re.split(r'(?:(?<=\s)|(?<=\u3000)|(?<=^))(?=\d+[\.、）)](?!\d))', '')
print(f'empty split: {result4}')

# Test 5: None passed to _format_content
# _format_content checks: if not content or not isinstance(content, str): return ''
print(f'_format_content(None) returns: empty string (handled by guard clause)')

# Test 6: Path logic verification
for length in [1, 2, 3, 4, 5, 6, 7, 8]:
    print(f'\nPath length {length}:')
    if length < 4:
        print(f'  -> Returns None (len < 4)')
    elif length == 4:
        print(f'  -> 用例标题="", 所属模块="" (else branch)')
    else:
        title_idx = -4
        indices = list(range(1, length - 4))
        print(f'  用例标题 = path[{title_idx}]')
        print(f'  range(1, {length}-4) = {indices}')
        print(f'  所属模块 = "/".join(path[i] for i in {indices})')
        if indices:
            print(f'  -> module = path[1]/.../path[{indices[-1]}]')
        else:
            print(f'  -> module = "" (empty)')

# Test 7: Empty node content -> double slash
parts = ['A', '', 'B']
result = '/'.join(parts)
print(f'\nEmpty node content: "/".join(["A", "", "B"]) = "{result}"')
print(f'  -> BUG: Creates "A//B" double slash')

# Test 8: Root node empty
# path[0].content = '' -> tc.模块标题 = ''
print(f'\nRoot node empty: 模块标题 = ""')
print(f'  -> Not strictly a bug, but exported data will have empty module title')

# Test 9: index overflow
for idx in [9998, 9999, 10000, 10001]:
    print(f'  TC-{{idx+1:04d}} with idx={idx} -> TC-{idx+1:04d}')

# Test 10: Single node path
print(f'\nSingle node path [root]: len=1 < 4 -> Returns None')
print(f'  -> Correct: cannot build a valid test case from 1 node')
