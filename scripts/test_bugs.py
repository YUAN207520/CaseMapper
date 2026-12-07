# -*- coding: utf-8 -*-
"""Test bugs in emmx_parser.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.safe_xml import safe_xml_fromstring as ET_fromstring

# Test 1: What does iter() return on an element that has no children?
# When root_elem has a Shape child, iter() yields root_elem first, then Shape.
# But iter() also finds nested elements. Does it find Shape nested inside another Shape?
xml1 = '''<Page>
    <Shape ID="root" Type="MainIdea">
        <LevelData><SubLevel V="child1;child2"/></LevelData>
        <Text><TextBlock><Text><tp>Root</tp></Text></TextBlock></Text>
    </Shape>
    <Shape ID="child1" Type="SubTopic">
        <Text><TextBlock><Text><tp>Child1</tp></Text></TextBlock></Text>
    </Shape>
    <Shape ID="child2" Type="SubTopic">
        <Text><TextBlock><Text><tp>Child2</tp></Text></TextBlock></Text>
    </Shape>
</Page>'''

root = ET_fromstring(xml1)
all_shapes = [elem for elem in root.iter() if elem.tag == 'Shape']
print(f"Test 1 - all_shapes count: {len(all_shapes)}")  # Should be 3
for s in all_shapes:
    print(f"  Shape ID={s.get('ID')} Type={s.get('Type')}")

# Test 2: Does iter() find Shape nested inside another element?
xml2 = '''<Page>
    <Shape ID="root" Type="MainIdea">
        <SomeChild>
            <Shape ID="nested" Type="SubTopic">
                <Text><TextBlock><Text><tp>Nested</tp></Text></TextBlock></Text>
            </Shape>
        </SomeChild>
    </Shape>
</Page>'''
root2 = ET_fromstring(xml2)
shapes2 = [elem for elem in root2.iter() if elem.tag == 'Shape']
print(f"Test 2 - all_shapes with nested: {len(shapes2)}")  # iter() finds nested Shape too
for s in shapes2:
    print(f"  Shape ID={s.get('ID')}")

# Test 3: _build_xmap_tree depth check - what happens at the depth limit?
# The code at depth limit returns TreeNode WITHOUT adding to parent.
# BUG: When depth limit is hit, the node is NOT added to parent_node.
# Let's verify: _build_xmap_tree returns the leaf node, but never calls parent_node.add_child(node)
# Actually, look at line 181-182: if parent_node: parent_node.add_child(node)
# But if depth > limit, it returns early at line 173, skipping add_child.
print("\nTest 3 - depth limit early return does NOT add to parent:")
print("  Line 173: return TreeNode(...) -- parent_node.add_child(node) is SKIPPED")

# Test 4: _build_tree has the same issue at line 223
print("Test 4 - _build_tree depth limit early return also does NOT add to parent:")
print("  Line 223: return TreeNode(...) -- parent_node.add_child(node) is SKIPPED")

# Test 5: What if shape has no 'ID' attribute at all?
xml3 = '''<Page>
    <Shape Type="MainIdea">
        <Text><TextBlock><Text><tp>Root</tp></Text></TextBlock></Text>
    </Shape>
</Page>'''
root3 = ET_fromstring(xml3)
shapes3 = [elem for elem in root3.iter() if elem.tag == 'Shape']
for s in shapes3:
    sid = s.get('ID', '')
    print(f"Test 5 - Shape without ID: ID='{sid}'")  # Returns empty string

# Test 6: When shape_id is '', it's stored in shape_map[''] which could collide
# With no ID, root_shape.get('ID', '') returns ''.
# Then shape_map doesn't store it (line 92: if shape_id and ...)
# But root_shape is found via Type check, not shape_map.
# root_id = '' -> visited_init = set() -> fine for root
# But SubLevel IDs are looked up in shape_map - if a child has no ID, it won't be found.

# Test 7: What about nodes that ONLY appear as children of LevelData, never as top-level?
# If shape_map only stores shapes found at the top level, and all shapes ARE at top level, it's fine.
# But what about shapes nested inside another Shape? iter() finds them, but they may have duplicate IDs.
# shape_map keeps the FIRST one found.

# Test 8: Check if LevelData/SubLevel is the ONLY way to find children
# In MindMaster, children can ALSO be linked via Connection elements
# The code ONLY looks at LevelData/SubLevel. If a diagram uses Connections, children are missed.

# Test 9: _get_node_text method 4 - _exclude_tags uses local_tag
# But the loop iterates over direct children of shape_elem.
# If shape_elem has no direct children with text, it returns ''
# The _exclude_tags check is correct but the logic at line 284-288 has a subtle issue:
# It returns elem.text.strip() - but this could pick up random text from sibling elements
# that are not meant to be part of the node content.

# Test 10: In _parse_xmap_format, what if a topic has no <title> but has <RichText>?
# XMind files sometimes use <RichText><p>text</p></RichText> instead of <title>
# _get_xmap_topic_text only looks for <title>, so RichText topics return empty string.

# Test 11: Connection-based child relationships
# In MindMaster, when a topic has a child, it can be linked via:
# 1. LevelData > SubLevel (V="id1;id2;id3") - used in the code
# 2. Connection elements with From/To attributes - NOT used in the code
# If the MindMaster version uses Connections instead of SubLevel, all children are missed.

# Test 12: What if a Shape has no LevelData element at all?
# Then level_data = shape_elem.find('LevelData') returns None
# The code correctly skips to return the node with no children.
# But this means leaf nodes are correctly handled, and nodes without LevelData are treated as leaves.

# Test 13: _build_tree line 243: visited check
# visited is a set passed by reference. But the code does `visited | {cid}` which creates a NEW set.
# This is correct - each branch gets its own copy of the visited set.
# However, the INITIAL visited is created from root_id: {root_id}
# This means the root is never added as a child of itself, which is correct.

# Test 14: Potential issue with shape_map building
# Line 84: all_shapes = [elem for elem in root_elem.iter() if elem.tag == 'Shape']
# iter() is recursive - it yields all descendants. If a Shape is nested inside another Shape,
# it will be found. But nested Shapes in MindMaster are NOT child relationships - they are
# just formatting elements. The code treats ALL Shapes equally, which could cause issues.
# However, in practice, MindMaster keeps Shapes at the same level under Page, not nested.

# Let's verify: does iter() yield the root element itself?
xml4 = '<Page><Shape ID="s1" Type="MainIdea"><Text><TextBlock><Text><tp>T</tp></Text></TextBlock></Text></Shape></Page>'
root4 = ET_fromstring(xml4)
print(f"\nTest 14 - iter() includes root: {'Page' == root4.tag}")  # True
shapes4 = [elem for elem in root4.iter() if elem.tag == 'Shape']
print(f"Test 14 - iter() finds Shape: {len(shapes4)} shapes")  # 1

# Test 15: What if a Shape has both LevelData and Connection children?
# The code only looks at LevelData. Connection-based relationships are ignored.

# Test 16: _get_node_text method 1 - text_block.findall('tp') vs text_block.iter('tp')
# If the structure is deeper than expected (e.g., <tp><tp>inner</tp></tp>),
# findall only gets direct children, iter gets all descendants.
# The fallback at lines 261-264 handles this, so it should be okay.

# Test 17: What if tp.text is None but tp has child elements with text?
# The code only checks tp.text, not tp.itertext() or combining child texts.
# If tp is <tp></tp><tp>hello</tp>, only 'hello' is captured.
# If tp is <tp><b>bold</b></tp>, tp.text is None, and the text is in the child element.
# This is a BUG - HTML-like markup within tp would be lost.

# Test 18: Verify - what if a <tp> element has child elements instead of direct text?
xml5 = '<Text><tp><b>bold text</b></tp></Text>'
te = ET_fromstring(xml5)
text_block = te  # This is the <Text> element in the real path, but for test:
tp = te.find('tp')
print(f"\nTest 18 - tp.text with child element: tp.text={tp.text!r}")  # None
# This means text inside <tp><b>text</b></tp> is completely lost!

# But wait - in the real code, text_block = shape_elem.find('.//Text/TextBlock/Text')
# So text_block is the <Text> element. Then findall('tp') looks for <tp> direct children of <Text>.
# If the structure is <Text><TextBlock><Text><tp>hello</tp></Text></TextBlock></Text>,
# then findall('tp') on <Text> would find nothing because <tp> is nested under <Text>, not <Text> itself.
# Wait, no. Let me re-read the code.

# In the real code:
# text_block = shape_elem.find('.//Text/TextBlock/Text')
# This finds the <Text> element deep in the tree.
# Then findall('tp') looks for <tp> direct children of that <Text> element.
# If the structure is <Text><tp>hello</tp></Text>, findall works.
# If the structure is <Text><TextBlock><Text><tp>hello</tp></Text></TextBlock></Text>...
# Wait, that doesn't make sense. Let me trace the actual structure.

# The find path is './/Text/TextBlock/Text' which means:
# Find any descendant <Text>, then its <TextBlock> child, then that element's <Text> child.
# So if the structure is: <Text><TextBlock><Text><tp>hello</tp></Text></TextBlock></Text>
# Then find('.//Text/TextBlock/Text') would:
# 1. Find <Text> (the outer one) at './/Text'
# 2. Check if it has a <TextBlock> child - yes
# 3. Check if <TextBlock> has a <Text> child - yes, the inner <Text>
# 4. Return the inner <Text>
# 5. findall('tp') on the inner <Text> finds <tp>hello</tp>
# This seems correct.

# BUT what if the structure is different, e.g.:
# <Text><TextBlock><Text>plain text</Text></TextBlock></Text>
# No <tp> elements, just plain text in <Text>.
# In this case, text_block.text would be 'plain text', but the code only looks for <tp> elements.
# The fallback methods would catch this.

# Let me check if text_block.text is ever used...
# Line 258: for tp in text_block.findall('tp'): if tp.text: texts.append(tp.text)
# Only tp.text is used. If there's no <tp> and text is in text_block.text directly,
# it falls through to method 2 or 3.

# Test 19: What if a MindMaster file uses Relationship instead of LevelData?
# Some MindMaster versions use <Relationship> elements to link nodes.
# The code doesn't look for Relationship at all.

print("\n=== SUMMARY OF DETERMINISTIC BUGS ===")
print("BUG 1: _get_node_text misses text inside tp elements that have child elements (not direct text)")
print("  tp.text is None when tp has child elements like <b>, so the text is lost")
print("BUG 2: _build_xmap_tree and _build_tree: depth limit early return skips parent.add_child")
print("  At depth limit, the leaf node is created and returned but never added to parent")
print("BUG 3: XMind format only looks for <title>, ignores <RichText> structure")
print("  Topics with rich text but no <title> return empty content")
print("BUG 4: Only LevelData/SubLevel is used for child relationships")
print("  Connection-based and Relationship-based child links are completely ignored")
print("BUG 5: _build_xmap_tree only looks for 'topics' container, not 'topics' as direct child or other XMind structures")
print("  Some XMind formats use different container elements")
