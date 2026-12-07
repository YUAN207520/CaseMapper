import re
p = r'(?:(?<=\s)|(?<=\u3000)|(?<=^))(?=\d+[\.、）)](?!\d))'

tests = [
    '13.5V电池',
    '1.测试步骤1 2.测试步骤2',
    '1）第一步 2）第二步',
    '1、第一步 2、第二步',
    '1.1.3 子步骤说明',
    '',
    '直接写内容',
    '1. 第一行',
    '13. 测试',
    '13.5',
]

for t in tests:
    parts = re.split(p, t)
    parts = [pt.strip() for pt in parts if pt.strip()]
    print(f'Input: {t!r}')
    print(f'  -> {parts}')
    print()
