# -*- coding: utf-8 -*-

# 测试用例数据模型
# 递归提取从根节点到叶子节点的所有路径，并转换为测试用例
from dataclasses import asdict, dataclass
from typing import List, Optional
import re

# 设置递归深度限制（防止栈溢出）
MAX_TREE_DEPTH = 100

# 最大用例数量限制（与导出模板公式范围 $9:$9438 一致）
MAX_TEST_CASES = 9430

# 列表编号分隔正则（模块级预编译，避免重复编译开销）
# 条件：前面是行首/空白，或条目常用分隔符（中文分号、中英文逗号、句号、中英文右括号）；
#       后面是"数字+分隔符"，且分隔符后不是数字（排除小数）
_LIST_NUMBER_RE = re.compile(
    r'(?:(?<=\s)|(?<=^)|(?<=[；;，,。）（)]))(?=\d+[\.、）)](?!\d))'
)


@dataclass
class TestCase:
    用例编号: str = ''
    模块标题: str = ''          # 根节点
    所属模块: str = ''          # 从根节点到"用例标题"之前的所有中间节点，用"/"连接
    用例标题: str = ''          # 倒数第四个节点（可选）
    前置条件: str = ''          # 倒数第三个节点
    测试步骤: str = ''          # 倒数第二个节点
    预期结果: str = ''          # 倒数第一个节点
    优先级: str = '中'
    用例性质: str = '功能性'
    测试阶段: str = '系统测试'
    前置用例: str = ''
    测试数据: str = ''
    项目名称: str = ''
    备注: str = ''

    def to_dict(self) -> dict:
        """将测试用例转换为字典"""
        return asdict(self)


class TreeNode:
    def __init__(self, content: str = '', node_id: str = ''):
        self.content = content
        self.node_id = node_id
        self.children: List[TreeNode] = []
        self.parent: Optional[TreeNode] = None

    def add_child(self, child):
        child.parent = self
        self.children.append(child)

    def __repr__(self):
        return f'TreeNode(content={self.content!r}, children={len(self.children)})'


def _format_content(content: str) -> str:
    """格式化内容，处理编号列表等

    注意：只匹配列表编号格式（如 "1."、"2、"、"3）"），
    不匹配数字中的小数点（如 "13.5V"、"12.0V"）

    列表编号的特征：
    1. 数字后面跟 . 、或 ）
    2. 点号后面是空白或中文字符（不是数字）

    小数的特征：
    1. 数字后面跟 .
    2. 点号后面紧跟数字
    """
    if not content or not isinstance(content, str):
        return ''
    content = content.strip()
    
    # 使用更精确的正则：匹配列表分隔符位置
    # 条件：前面是行首/空白，或条目常用分隔符（中文分号、中英文逗号、句号、中英文右括号）；
    #       后面是"数字+分隔符"，且分隔符后不是数字（排除小数）
    # 正则说明：
    # (?:(?<=\s)|(?<=^)|(?<=[；;，,。）（)])) - 前面是空白/行首/条目分隔符
    # (?=\d+[\.、）)](?!\d)) - 后面是"数字+分隔符"，且分隔符后不是数字
    parts = _LIST_NUMBER_RE.split(content)
    # 剥离分隔后被留在上一行末尾的条目分隔符（分号/逗号/句号），使编号列表每行干净
    parts = [p.strip().rstrip('；;，,。') for p in parts]
    parts = [p for p in parts if p]
    if len(parts) <= 1:
        return content
    return '\n'.join(parts)


def _extract_all_paths(root: TreeNode) -> List[List[TreeNode]]:
    """
    递归提取从根节点到叶子节点的所有路径
    
    Args:
        root: 树的根节点
        
    Returns:
        包含所有路径的列表，每条路径是一个节点列表
        
    Raises:
        RecursionError: 如果树深度超过限制
    """
    all_paths = []
    # 提前剪枝上限：略高于用例上限，留出无效路径（层级不足）的余量，
    # 防止宽而深的导图在 DFS 阶段就耗尽内存
    max_paths = MAX_TEST_CASES * 2
    truncated = False
    
    def dfs(node: TreeNode, current_path: List[TreeNode], depth: int = 0):
        """
        深度优先遍历，收集所有从根到叶子的路径
        
        Args:
            node: 当前节点
            current_path: 从根到当前节点的路径
            depth: 当前深度
            
        Raises:
            RecursionError: 如果深度超过限制
        
        Returns:
            无
        """
        nonlocal truncated
        if truncated:
            return
        
        # 检查深度限制
        if depth > MAX_TREE_DEPTH:
            raise RecursionError(f'思维导图层级过深（超过 {MAX_TREE_DEPTH} 层），请简化结构')
        
        # 将当前节点加入路径
        current_path = current_path + [node]
        
        # 如果是叶子节点（没有子节点），则当前路径是一条完整路径
        if not node.children:
            all_paths.append(current_path)
            if len(all_paths) >= max_paths:
                truncated = True
        else:
            # 递归遍历所有子节点
            for child in node.children:
                dfs(child, current_path, depth + 1)
                if truncated:
                    return
    
    # 从根节点开始递归
    if root:
        dfs(root, [], 0)
    
    return all_paths


def _build_test_case_from_path(path: List[TreeNode], index: int) -> Optional[TestCase]:
    """
    根据路径构建测试用例
    
    路径处理规则：
    1. 路径最后两个节点：倒数第一个为"预期结果"，倒数第二个为"测试步骤"
    2. 倒数第三个节点：定为"前置条件"
    3. 倒数第四个节点（可选）：定为"用例标题"
    4. 根节点：定为"模块标题"
    5. 从根节点开始到"用例标题"之前的所有中间节点：用"/"符号连接成一个字符串，赋值给"所属模块"
    
    Args:
        path: 从根节点到叶子节点的节点列表
        index: 用例序号
        
    Returns:
        TestCase对象，如果路径长度不足则返回None
    """
    # 路径至少需要包含：根节点 + 前置条件 + 测试步骤 + 预期结果 = 4个节点
    if len(path) < 4:
        return None

    def _safe_content(node: TreeNode) -> str:
        """安全提取节点内容，处理 None 或非字符串情况"""
        c = node.content
        if not c or not isinstance(c, str):
            return ''
        return c.strip()

    tc = TestCase()
    tc.用例编号 = f'TC-{index+1:04d}'

    # 根节点：模块标题
    tc.模块标题 = _safe_content(path[0])

    # 倒数第一个节点：预期结果
    tc.预期结果 = _safe_content(path[-1])

    # 倒数第二个节点：测试步骤
    tc.测试步骤 = _format_content(_safe_content(path[-2]))

    # 倒数第三个节点：前置条件
    tc.前置条件 = _format_content(_safe_content(path[-3]))

    # 判断是否有倒数第四个节点（用例标题）
    # 路径结构：[根节点, ...中间节点..., 用例标题?, 前置条件, 测试步骤, 预期结果]
    # 最短路径长度为4：[根节点, 前置条件, 测试步骤, 预期结果]
    # 最短路径长度为5：[根节点, 用例标题, 前置条件, 测试步骤, 预期结果]

    if len(path) >= 5:
        # 有用例标题
        tc.用例标题 = _safe_content(path[-4])

        # 所属模块：从根节点（索引0）到用例标题之前的所有中间节点
        # 即索引 1 到 -5（不包括 -4）
        module_parts = [_safe_content(path[i]) for i in range(1, len(path) - 4)]
        tc.所属模块 = '/'.join(module_parts)
    else:
        # 没有用例标题（路径长度刚好为4）
        tc.用例标题 = ''
        
        # 所属模块：从根节点到前置条件之前的所有中间节点
        # 路径：[根节点, 前置条件, 测试步骤, 预期结果]
        # 中间节点为空
        tc.所属模块 = ''
    
    return tc


def extract_test_cases_from_tree(root: TreeNode, max_cases: int = MAX_TEST_CASES) -> List[TestCase]:
    """
    从树中提取所有测试用例
    
    处理流程：
    1. 递归提取从根节点到叶子节点的所有路径
    2. 对每条路径按照规则转换为测试用例
    
    Args:
        root: 树的根节点
        max_cases: 最大用例数量限制（防止内存溢出）
        
    Returns:
        测试用例列表
        
    Raises:
        ValueError: 如果用例数量超过限制
    """
    if not root:
        return []
    
    # 1. 提取所有路径（带深度限制）
    try:
        all_paths = _extract_all_paths(root)
    except RecursionError as e:
        raise ValueError(str(e))
    
    # 检查用例数量限制（提取阶段已提前剪枝，避免内存爆炸）
    if len(all_paths) > max_cases:
        raise ValueError(
            f'测试用例数量过多（超过 {max_cases} 个），最大支持 {max_cases} 个'
        )
    
    # 2. 将每条路径转换为测试用例
    test_cases = []
    for index, path in enumerate(all_paths):
        tc = _build_test_case_from_path(path, index)
        if tc is not None:
            test_cases.append(tc)
    
    return test_cases
