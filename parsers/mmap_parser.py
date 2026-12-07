# -*- coding: utf-8 -*-
"""
MindManager (mmap) 格式解析器
解析 .mmap 文件并提取测试用例信息

mmap 文件结构：
- mmap 文件本质上是一个 ZIP 压缩包
- 主要内容存储在 Document.xml 文件中
- 使用 XML 格式存储思维导图的节点结构
"""
import os
import sys
from typing import List, Optional
from base.base_parser import BaseParser
from models.test_case import TreeNode, TestCase, extract_test_cases_from_tree
from utils.safe_xml import safe_xml_fromstring
from utils.zip_archive import find_entry, open_safe_zip, read_entry


class MmapParser(BaseParser):
    """
    MindManager (mmap) 格式解析器
    
    解析 .mmap 文件，提取其中的思维导图结构，
    并将其转换为测试用例对象列表。
    """
    
    # 安全限制常量
    MAX_FILE_SIZE = 100 * 1024 * 1024  # 最大文件大小 100MB
    MAX_XML_SIZE = 50 * 1024 * 1024    # 最大 XML 内容大小 50MB
    MAX_UNCOMPRESSED_SIZE = 200 * 1024 * 1024  # 最大解压大小 200MB
    
    def parse(self, file_path: str) -> List[TestCase]:
        """
        解析 mmap 文件并返回测试用例列表
        
        Args:
            file_path: mmap 文件路径
            
        Returns:
            测试用例对象列表
            
        Raises:
            ValueError: 文件格式无效
        """
        if not os.path.exists(file_path):
            raise ValueError(f'文件不存在: {file_path}')
        try:
            xml_content = self._extract_xml(file_path)
            root = self._parse_xml_to_tree(xml_content)
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f'读取 MMAP 文件失败: {e}')
        if root:
            self.test_cases = extract_test_cases_from_tree(root)
        return self.test_cases
    
    def _extract_xml(self, filepath: str) -> str:
        """
        从 mmap 文件中提取 XML 内容
        
        Args:
            filepath: mmap 文件路径
            
        Returns:
            XML 内容字符串
            
        Raises:
            ValueError: 文件格式无效
        """
        file_size = os.path.getsize(filepath)
        if file_size > self.MAX_FILE_SIZE:
            raise ValueError(f'文件过大 ({file_size / 1024 / 1024:.1f}MB)，最大支持 {self.MAX_FILE_SIZE // 1024 // 1024}MB')

        with open_safe_zip(
            filepath, 'MMAP',
            max_file_size=self.MAX_FILE_SIZE,
            max_uncompressed_size=self.MAX_UNCOMPRESSED_SIZE,
        ) as z:
            # mmap 文件的主要内容在 Document.xml
            xml_files = [f for f in z.namelist() if f.endswith('.xml')]

            # 优先查找 Document.xml
            target_file = ''
            for xml_file in xml_files:
                if 'Document.xml' in xml_file:
                    target_file = xml_file
                    break

            # 如果没有找到 Document.xml，尝试根目录下的 xml 文件
            if not target_file:
                target_file = find_entry(z, lambda name: name.endswith('.xml') and '/' not in name)
            if not target_file:
                target_file = find_entry(
                    z, lambda name: name.endswith('.xml') and name.count('/') == 1
                )

            if not target_file:
                raise ValueError('mmap 文件中未找到有效的 XML 内容')

            content = read_entry(z, target_file, self.MAX_XML_SIZE, 'MMAP')
            return content.decode('utf-8', errors='replace')
    
    def _parse_xml_to_tree(self, xml_content: str) -> Optional[TreeNode]:
        """
        将 XML 内容解析为树结构
        
        Args:
            xml_content: XML 内容字符串
            
        Returns:
            树的根节点
        """
        try:
            root_elem = safe_xml_fromstring(xml_content)
        except ValueError as e:
            raise ValueError(f'XML 解析失败: {e}')
        
        # 查找所有节点元素
        # MindManager 使用 <ap:Topic> 或 <Topic> 标签表示节点
        all_topics = self._find_all_topics(root_elem)
        
        if not all_topics:
            return None
        
        # 创建 ID 到 Topic 的映射
        topic_map = {}
        for topic in all_topics:
            topic_id = topic.get('id', '') or topic.get('Id', '') or topic.get('ID', '')
            if topic_id:
                topic_map[topic_id] = topic
        
        # 查找根节点（通常是第一个 Topic 或没有父节点的 Topic）
        root_topic = self._find_root_topic(root_elem, all_topics, topic_map)
        
        if root_topic is None:
            return None
        
        # 构建树结构
        root_tid = root_topic.get('id', '') or root_topic.get('Id', '') or root_topic.get('ID', '')
        if root_tid:
            visited_init = {root_tid}
        else:
            # 根节点无 ID 时用对象 id 作为唯一标识，防止循环引用检测失效
            visited_init = {f'__root_{id(root_topic)}'}
        return self._build_tree(root_topic, topic_map, None, visited_init, 0)
    
    def _find_all_topics(self, root_elem) -> list:
        """
        查找所有 Topic 节点
        
        Args:
            root_elem: XML 根元素
            
        Returns:
            Topic 元素列表
        """
        topics = []
        
        # 遍历所有元素，查找 Topic 标签
        for elem in root_elem.iter():
            # MindManager 可能使用带命名空间的标签
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag_name in ('Topic', 'topic'):
                topics.append(elem)
        
        return topics
    
    def _find_root_topic(self, root_elem, all_topics: list, topic_map: dict) -> Optional[object]:
        """
        查找根节点
        
        Args:
            root_elem: XML 根元素
            all_topics: 所有 Topic 列表
            topic_map: ID 到 Topic 的映射
            
        Returns:
            根节点元素
        """
        # 方法1: 查找 OneTopic 或根级别的 Topic
        for elem in root_elem.iter():
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag_name in ('OneTopic', 'oneTopic'):
                # OneTopic 通常包含根节点
                for child in elem:
                    child_tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag
                    if child_tag in ('Topic', 'topic'):
                        return child
        
        # 方法2: 返回第一个 Topic
        if all_topics:
            return all_topics[0]
        
        return None
    
    def _build_tree(self, topic_elem, topic_map: dict, parent_node: Optional[TreeNode], visited: set, depth: int = 0) -> TreeNode:
        """
        递归构建树结构

        Args:
            topic_elem: 当前 Topic 元素
            topic_map: ID 到 Topic 的映射
            parent_node: 父节点
            visited: 已访问的节点 ID 集合（防止循环引用）
            depth: 当前递归深度（防栈溢出）

        Returns:
            当前节点
        """
        if depth > sys.getrecursionlimit() - 50:
            text = self._get_topic_text(topic_elem)
            topic_id = topic_elem.get('id', '') or topic_elem.get('Id', '') or topic_elem.get('ID', '')
            node = TreeNode(content=text, node_id=topic_id)
            if parent_node:
                parent_node.add_child(node)
            return node

        # 提取节点文本
        text = self._get_topic_text(topic_elem)
        topic_id = topic_elem.get('id', '') or topic_elem.get('Id', '') or topic_elem.get('ID', '')
        
        # 创建树节点
        node = TreeNode(content=text, node_id=topic_id)
        
        if parent_node:
            parent_node.add_child(node)
        
        # 查找子节点
        subtopics = self._find_subtopics(topic_elem)
        
        for subtopic in subtopics:
            # 优先用 id 查找内联定义的 topic
            subtopic_id = subtopic.get('id', '') or subtopic.get('Id', '')
            # ref 属性是引用指针，指向另一个 Topic 的 ID
            ref_id = subtopic.get('ref', '') or subtopic.get('Ref', '')

            if subtopic_id and subtopic_id in topic_map and subtopic_id not in visited:
                # 通过 ID 引用 — 传副本检测路径循环，不阻塞其他分支
                self._build_tree(topic_map[subtopic_id], topic_map, node, visited | {subtopic_id}, depth + 1)
            elif ref_id and ref_id in topic_map and ref_id not in visited:
                # 通过 ref 属性引用目标 Topic
                self._build_tree(topic_map[ref_id], topic_map, node, visited | {ref_id}, depth + 1)
            elif subtopic_id and subtopic_id in topic_map and subtopic_id in visited:
                # 已访问过的引用节点，跳过避免循环
                continue
            elif ref_id and ref_id in topic_map and ref_id in visited:
                # ref 引用的节点已访问，跳过
                continue
            else:
                # 内联定义或引用目标不在 map 中，尝试将 subtopic 本身作为内联节点处理
                self._build_tree(subtopic, topic_map, node, visited.copy(), depth + 1)
        
        return node
    
    def _find_subtopics(self, topic_elem) -> list:
        """
        查找子节点列表
        
        Args:
            topic_elem: Topic 元素
            
        Returns:
            子 Topic 列表
        """
        subtopics = []
        
        # 遍历直接子元素
        for elem in topic_elem:
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            
            # 查找 Topics 或 SubTopics 元素
            if tag_name in ('Topics', 'SubTopics', 'subTopics', 'Subtopics'):
                # 遍历 Topics/SubTopics 下的 Topic 元素
                for child in elem:
                    child_tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag
                    if child_tag in ('Topic', 'topic'):
                        subtopics.append(child)
        
        return subtopics
    
    def _get_topic_text(self, topic_elem) -> str:
        """
        提取 Topic 节点的文本内容
        
        Args:
            topic_elem: Topic 元素
            
        Returns:
            文本内容
        """
        # 方法1: 查找 Text 子元素
        for elem in topic_elem:
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag_name in ('Text', 'text'):
                # Text 元素可能包含 PlainText 属性或子元素
                plain_text = elem.get('PlainText', '') or elem.get('plaintext', '')
                if plain_text:
                    return plain_text.strip()
                
                # 仅在直接子元素中查找文本（不递归到子 Topic）
                for text_child in elem:
                    if text_child.text and text_child.text.strip():
                        return text_child.text.strip()
        
        # 方法2: 查找 Title 元素
        for elem in topic_elem:
            tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag_name in ('Title', 'title'):
                # 仅在直接子元素中查找文本（不递归到子 Topic）
                for title_child in elem:
                    if title_child.text and title_child.text.strip():
                        return title_child.text.strip()
        
        # 方法3: 直接查找文本属性
        text_attr = topic_elem.get('Text', '') or topic_elem.get('text', '') or topic_elem.get('PlainText', '')
        if text_attr and text_attr.strip():
            return text_attr.strip()
        
        # 方法4: 查找任何文本内容（仅直接子元素，避免读到子 topic 内容）
        for elem in topic_elem:
            if elem.text and elem.text.strip():
                tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
                if tag_name not in ('Topic', 'SubTopics', 'Subtopic', 'Attachments', 'Notes', 'Icons', 'Hyperlink', 'topic', 'subtopics'):
                    return elem.text.strip()
        
        return ''
