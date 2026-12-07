# Edge case analysis script - written for manual review

# Key regex from line 75:
# re.split(r'(?:(?<=\s)|(?<=\u3000)|(?<=^))(?=\d+[\.、）)](?!\d))', content)
#
# This regex splits on positions where:
#   - Lookbehind: preceded by whitespace, full-width space, or start of string
#   - Lookahead: followed by "digit+separator" where separator is . or 、 or ） or )
#   - And the separator is NOT followed by another digit (negative lookahead (?!\d))
#
# This is designed to distinguish list numbering from decimal numbers.

# Case 1: "13.5V电池"
# At position before "13", lookbehind matches (?<=^) (start of string)
# Lookahead: "13" matches \d+, then "." matches [\.、）)], then "5" matches (?!\d)? 
# NO: "5" IS a digit, so (?!\d) FAILS. The split does NOT happen.
# Result: ['13.5V电池'] -> correct, not split.

# Case 2: "1.测试步骤1 2.测试步骤2"
# At start: (?<=^) matches, then "1." then "测" is not a digit -> (?!\d) succeeds
# Split at position 0 (start of string). re.split with a match at position 0
# produces an empty string as first element.
# So: ['', '1.测试步骤1 2.测试步骤2']
# After strip+filter: ['1.测试步骤1 2.测试步骤2']
# Wait - the lookahead is (?=\d+[\.、）)](?!\d)) which is a ZERO-WIDTH assertion.
# The split happens at the position, but the character "1" is NOT consumed.
# So for string "1.测试步骤1 2.测试步骤2":
# - Position 0: (?<=^) matches, (?=\d+[\.、）)](?!\d)) matches -> SPLIT here
#   Result: ['', '1.测试步骤1 2.测试步骤2']
# After filtering empty strings: ['1.测试步骤1 2.测试步骤2']
# 
# BUT WAIT - this means "1.测试步骤1 2.测试步骤2" is NOT split!
# The issue is the lookahead (?=\d+...) doesn't consume, so "1" is at position 0.
# The second occurrence "2." at position ~7 is preceded by "1" which is NOT \s.
# So it doesn't split there either.
# Result: returns the whole string as one part.

# Case 3: "1.测试步骤1\n2.测试步骤2" (with newline)
# Position 0: (?<=^) matches -> split
# Position after newline: (?<=\s) matches, "2." -> split
# Result: ['', '1.测试步骤1', '\n2.测试步骤2']
# After filtering: ['1.测试步骤1', '2.测试步骤2']

# Case 4: "1.测试 2.测试" (space between)
# Position 0: (?<=^) matches, "1." then "测" not digit -> split
# Position after space: (?<=\s) matches, "2." -> split
# Result: ['', '1.测试', ' 2.测试']
# After filtering: ['1.测试', '2.测试']

# CRITICAL BUG in Case 2: "1.测试步骤1 2.测试步骤2" with SPACE between steps
# will NOT be split because "2" is preceded by "1" (not whitespace).
# The user's content "1.测试步骤1 2.测试步骤2" would be treated as a single part.

print("Analysis complete")
