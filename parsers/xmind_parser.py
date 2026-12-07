# -*- coding: utf-8 -*-
"""
XMind 格式解析器
解析 .xmind 文件并提取测试用例信息

XMind 文件结构：
- xmind 文件本质上是一个 ZIP 压缩包
- 主要内容存储在 content.xml 或 content.json 文件中
- 新版本 XMind 8+ 使用 JSON 格式
- 旧版本 XMind 使用 XML 格式
"""
import json
import os
import sys
from typing import List, Optional
from base.base_parser import BaseParser
from models.test_case import TreeNode, TestCase, extract_test_cases_from_tree
from utils.safe_xml import safe_xml_fromstring
from utils.zip_archive import find_entry, open_safe_zip, read_entry


class XmindParser(BaseParser):
    """
    XMind 格式解析器
    
    解析 .xmind 文件，提取其中的思维导图结构，
    并将其转换为测试用例对象列表。
    """
    
    # 安全限制常量
    MAX_FILE_SIZE = 100 * 1024 * 1024  # 最大文件大小 100MB
    MAX_CONTENT_SIZE = 50 * 1024 * 1024  # 最大内容大小 50MB
    MAX_UNCOMPRESSED_SIZE = 200 * 1024 * 1024  # 最大解压大小 200MB
    
    def parse(self, file_path: str) -> List[TestCase]:
        """
        解析 xmind 文件并返回测试用例列表
        
        Args:
            file_path: xmind 文件路径
            
        Returns:
            测试用例对象列表
            
        Raises:
            ValueError: 文件格式无效
        """
        # 文件存在性检查
        if not os.path.exists(file_path):
            raise ValueError(f'文件不存在: {file_path}')
        
        try:
            # 提取内容
            content = self._extract_content(file_path)
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f'读取 XMind 文件失败: {e}')
        
        # 根据内容类型解析
        if isinstance(content, (dict, list)):
            # JSON 格式（XMind 8+）
            root = self._parse_json_to_tree(content)
        else:
            # XML 格式（旧版本）
            root = self._parse_xml_to_tree(content)
        
        if root:
            self.test_cases = extract_test_cases_from_tree(root)
        
        return self.test_cases
    
    def _extract_content(self, filepath: str):
        """
        从 xmind 文件中提取内容
        
        Args:
            filepath: xmind 文件路径
            
        Returns:
            JSON 字典或 XML 字符串
            
        Raises:
            ValueError: 文件格式无效
        """
        file_size = os.path.getsize(filepath)
        if file_size > self.MAX_FILE_SIZE:
            raise ValueError(f'文件过大 ({file_size / 1024 / 1024:.1f}MB)，最大支持 {self.MAX_FILE_SIZE // 1024 // 1024}MB')

        with open_safe_zip(
            filepath, 'XMind',
            max_file_size=self.MAX_FILE_SIZE,
            max_uncompressed_size=self.MAX_UNCOMPRESSED_SIZE,
        ) as z:
            namelist = z.namelist()

            # 优先尝试 JSON 格式（XMind 8+）
            if 'content.json' in namelist:
                content = read_entry(z, 'content.json', self.MAX_CONTENT_SIZE, 'XMind')
                return json.loads(content.decode('utf-8', errors='replace'))

            # 尝试 XML 格式（旧版本）
            if 'content.xml' in namelist:
                content = read_entry(z, 'content.xml', self.MAX_CONTENT_SIZE, 'XMind')
                return content.decode('utf-8', errors='replace')

            # 某些版本可能使用其他路径
            json_entry = find_entry(
                z, lambda name: name.endswith('.json') and 'content' in name.lower()
            )
            if json_entry:
                content = read_entry(z, json_entry, self.MAX_CONTENT_SIZE, 'XMind')
                return json.loads(content.decode('utf-8', errors='replace'))

            xml_entry = find_entry(
                z, lambda name: name.endswith('.xml') and 'content' in name.lower()
            )
            if xml_entry:
                content = read_entry(z, xml_entry, self.MAX_CONTENT_SIZE, 'XMind')
                return content.decode('utf-8', errors='replace')

            raise ValueError('XMind 文件中未找到有效的内容文件 (content.json 或 content.xml)')
    
    def _parse_json_to_tree(self, content) -> Optional[TreeNode]:
        """
        解析 JSON 格式的 XMind 内容
        
        Args:
            content: JSON 内容（字典或列表）
            
        Returns:
            树的根节点
        """
        # XMind JSON 结构: [{"id": "...", "title": "...", "children": {...}}]
        # 或者: {"rootTopic": {...}}
        if isinstance(content, dict):
            # 可能是单个对象
            root_topic = content.get('rootTopic')
            if root_topic is not None:
                return self._build_tree_from_json(root_topic, None, 0)
            root_val = content.get('root')
            if root_val is not None:
                return self._build_tree_from_json(root_val, None, 0)
            else:
                # 查找任何可能的根主题
                for key in ['topics', 'children']:
                    if key in content:
                        topics = content[key]
                        if isinstance(topics, list) and topics:
                            # 尝试从第一个 topic 提取标题作为根节点内容
                            first_topic = topics[0]
                            root_title = 'Root'
                            if isinstance(first_topic, dict):
                                root_title = first_topic.get('title', first_topic.get('text', 'Root'))
                            root = TreeNode(content=root_title)
                            for topic in topics:
                                self._build_tree_from_json(topic, root, 0)
                            return root
                return None
        
        if not isinstance(content, list) or not content:
            return None

        # 处理所有工作表，合并为统一的树结构
        # XMind content.json 是数组，每个元素是一张工作表
        if len(content) == 1:
            sheet = content[0]
            root_topic = sheet.get('rootTopic') if sheet.get('rootTopic') is not None else sheet.get('root', {})
            if not root_topic:
                return None
            return self._build_tree_from_json(root_topic, None, 0)

        # 多工作表：以第一个工作表的根为总根，其余工作表的根作为其子节点
        first_sheet = content[0]
        first_root = first_sheet.get('rootTopic') if first_sheet.get('rootTopic') is not None else first_sheet.get('root', {})
        if not first_root:
            return None
        main_root = self._build_tree_from_json(first_root, None, 0)

        for sheet in content[1:]:
            sheet_root = sheet.get('rootTopic') if sheet.get('rootTopic') is not None else sheet.get('root', {})
            if sheet_root:
                self._build_tree_from_json(sheet_root, main_root, 0)

        return main_root
    
    def _build_tree_from_json(self, topic: dict, parent_node: Optional[TreeNode], depth: int = 0) -> TreeNode:
        """
        从 JSON 对象构建树结构

        Args:
            topic: 主题字典
            parent_node: 父节点
            depth: 当前递归深度（防栈溢出）

        Returns:
            当前节点
        """
        # 类型保护：非 dict 元素跳过，防止 AttributeError
        if not isinstance(topic, dict):
            node = TreeNode(content=str(topic) if topic else '', node_id='')
            if parent_node:
                parent_node.add_child(node)
            return node
        if depth > sys.getrecursionlimit() - 50:
            node = TreeNode(content=topic.get('title', '') or topic.get('text', '') or '', node_id=topic.get('id', ''))
            if parent_node:
                parent_node.add_child(node)
            return node
        # 提取文本
        text = topic.get('title', '') or topic.get('text', '')
        topic_id = topic.get('id', '')
        
        # 创建树节点
        node = TreeNode(content=text, node_id=topic_id)
        
        if parent_node:
            parent_node.add_child(node)
        
        # 处理子节点
        children = topic.get('children', {})

        # children 可能是列表或字典
        if isinstance(children, list):
            for child in children:
                self._build_tree_from_json(child, node, depth + 1)
        elif isinstance(children, dict):
            # XMind 格式: {"attached": [...], "detached": [...]}
            attached = children.get('attached', [])
            for child in attached:
                self._build_tree_from_json(child, node, depth + 1)
            # detached 子节点（浮动主题）也纳入树结构
            detached = children.get('detached', [])
            for child in detached:
                self._build_tree_from_json(child, node, depth + 1)

        # 某些版本使用 topics 字段（仅在 children 无实际子节点时才使用，避免重复添加）
        has_children_content = False
        if isinstance(children, list):
            has_children_content = len(children) > 0
        elif isinstance(children, dict):
            has_children_content = bool(children.get('attached')) or bool(children.get('detached'))
        if not has_children_content and 'topics' in topic:
            topics = topic.get('topics', [])
            if isinstance(topics, list):
                for child in topics:
                    self._build_tree_from_json(child, node, depth + 1)
        
        return node
    
    def _parse_xml_to_tree(self, xml_content: str) -> Optional[TreeNode]:
        """
        解析 XML 格式的 XMind 内容
        
        Args:
            xml_content: XML 内容字符串
            
        Returns:
            树的根节点
        """
        try:
            root_elem = safe_xml_fromstring(xml_content)
        except ValueError as e:
            raise ValueError(f'XML 解析失败: {e}')
        
        # 查找 sheet 或 map 元素
        sheet = None
        for elem in root_elem.iter():
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag_name in ('sheet', 'Sheet', 'map', 'Map'):
                sheet = elem
                break
        
        if sheet is None:
            # 如果没有找到 sheet，直接使用根元素
            sheet = root_elem
        
        # 查找根主题
        root_topic = self._find_root_topic(sheet)
        
        if root_topic is None:
            return None
        
        return self._build_tree_from_xml(root_topic, None, 0)
    
    def _find_root_topic(self, sheet_elem):
        """
        查找根主题

        根主题是直接挂在 sheet 下的第一个 topic 元素，而非嵌套在 children 中的。

        Args:
            sheet_elem: sheet 元素

        Returns:
            根主题元素
        """
        # 先在 sheet 的直接子元素中找 topic（最常见的结构）
        for elem in sheet_elem:
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag_name in ('topic', 'Topic'):
                return elem

        # 回退：在所有后代中找第一个 topic（兼容不规范结构）
        for elem in sheet_elem.iter():
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag_name in ('topic', 'Topic'):
                return elem

        return None
    
    def _build_tree_from_xml(self, topic_elem, parent_node: Optional[TreeNode], depth: int = 0) -> TreeNode:
        """
        从 XML 元素构建树结构

        Args:
            topic_elem: 主题元素
            parent_node: 父节点
            depth: 当前递归深度（防栈溢出）

        Returns:
            当前节点
        """
        if depth > sys.getrecursionlimit() - 50:
            text = self._get_topic_text(topic_elem)
            return TreeNode(content=text, node_id=topic_elem.get('id', '') or topic_elem.get('ID', ''))
        # 提取文本
        text = self._get_topic_text(topic_elem)
        topic_id = topic_elem.get('id', '') or topic_elem.get('ID', '')
        
        # 创建树节点
        node = TreeNode(content=text, node_id=topic_id)
        
        if parent_node:
            parent_node.add_child(node)
        
        # 查找子主题（仅遍历直接子元素，避免 iter() 导致嵌套重复处理）
        for elem in topic_elem:
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag

            if tag_name in ('children', 'Children', 'topics', 'Topics'):
                # 遍历容器中的 topic 子元素
                for child in elem:
                    child_tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag
                    if child_tag in ('topic', 'Topic'):
                        self._build_tree_from_xml(child, node, depth + 1)
            elif tag_name in ('topic', 'Topic'):
                # 直接嵌套的 topic 子元素（非容器包裹）
                self._build_tree_from_xml(elem, node, depth + 1)
        
        return node
    
    def _get_topic_text(self, topic_elem) -> str:
        """
        提取主题节点的文本内容
        
        Args:
            topic_elem: 主题元素
            
        Returns:
            文本内容
        """
        # 方法1: 查找 title 元素
        for elem in topic_elem:
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag_name in ('title', 'Title', 'text', 'Text'):
                if elem.text and elem.text.strip():
                    return elem.text.strip()
                # 仅在直接子元素中查找文本（不递归到子 topic）
                for child in elem:
                    if child.text and child.text.strip():
                        return child.text.strip()
        
        # 方法2: 查找 label 元素（仅直接子元素，避免误读到子 topic 的 label）
        for elem in topic_elem:
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag_name in ('label', 'Label'):
                if elem.text and elem.text.strip():
                    return elem.text.strip()
        
        # 方法3: 直接获取 text 属性
        text_attr = topic_elem.get('text', '') or topic_elem.get('title', '')
        if text_attr and text_attr.strip():
            return text_attr.strip()
        
        # 方法4: 最后尝试，仅在直接子元素中查找文本（避免读到子 topic 内容）
        for elem in topic_elem:
            if elem.text and elem.text.strip():
                tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
                if tag_name not in ('topic', 'Topic', 'children', 'Children', 'topics', 'Topics', 'notes', 'Notes', 'markers', 'Markers'):
                    return elem.text.strip()
        
        return ''
