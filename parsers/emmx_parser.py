# -*- coding: utf-8 -*-

import os
import sys
from typing import List, Optional
from base.base_parser import BaseParser
from models.test_case import TreeNode, TestCase, extract_test_cases_from_tree
from utils.safe_xml import safe_xml_fromstring
from utils.zip_archive import find_entry, open_safe_zip, read_entry


class EmmxParser(BaseParser):
    """EMMX 格式解析器（MindMaster 思维导图）"""
    
    # 安全限制常量
    MAX_FILE_SIZE = 100 * 1024 * 1024  # 最大文件大小 100MB
    MAX_XML_SIZE = 50 * 1024 * 1024    # 最大 XML 内容大小 50MB
    MAX_UNCOMPRESSED_SIZE = 200 * 1024 * 1024  # 最大解压大小 200MB（防 ZIP 炸弹）
    
    def parse(self, file_path: str) -> List[TestCase]:
        if not os.path.exists(file_path):
            raise ValueError(f'文件不存在: {file_path}')
        try:
            xml_content = self._extract_xml(file_path)
            root = self._parse_xml_to_tree(xml_content)
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f'读取 EMMX 文件失败: {e}')
        if root is None:
            raise ValueError('无法解析 EMMX 文件结构，可能为空文件或格式不正确')
        self.test_cases = extract_test_cases_from_tree(root)
        return self.test_cases

    def _extract_xml(self, filepath: str) -> str:
        file_size = os.path.getsize(filepath)
        if file_size > self.MAX_FILE_SIZE:
            raise ValueError(f'文件过大 ({file_size / 1024 / 1024:.1f}MB)，最大支持 {self.MAX_FILE_SIZE // 1024 // 1024}MB')

        with open_safe_zip(
            filepath, 'EMMX',
            max_file_size=self.MAX_FILE_SIZE,
            max_uncompressed_size=self.MAX_UNCOMPRESSED_SIZE,
        ) as z:
            namelist = z.namelist()

            # 优先尝试 MindMaster 格式 (page/page.xml)
            if 'page/page.xml' in namelist:
                content = read_entry(z, 'page/page.xml', self.MAX_XML_SIZE, 'EMMX')
                return content.decode('utf-8', errors='replace')

            # 尝试 XMind 兼容格式 (content.xml)
            if 'content.xml' in namelist:
                content = read_entry(z, 'content.xml', self.MAX_XML_SIZE, 'EMMX')
                return content.decode('utf-8', errors='replace')

            # 查找其他可能的 XML 文件
            xml_entry = find_entry(
                z, lambda name: name.endswith('.xml') and 'content' in name.lower()
            )
            if xml_entry:
                content = read_entry(z, xml_entry, self.MAX_XML_SIZE, 'EMMX')
                return content.decode('utf-8', errors='replace')

            raise ValueError('EMMX 文件中未找到有效的内容文件 (page/page.xml 或 content.xml)')

    def _parse_xml_to_tree(self, xml_content: str) -> Optional[TreeNode]:
        root_elem = safe_xml_fromstring(xml_content)
        
        # 检查是否是 XMind 兼容格式 (xmap-content)
        if root_elem.tag == 'xmap-content' or 'xmap' in root_elem.tag.lower():
            return self._parse_xmap_format(root_elem)
        
        # MindMaster 原生格式 (Page/Shape)
        all_shapes = [elem for elem in root_elem.iter() if elem.tag == 'Shape']
        if not all_shapes:
            return None
        
        # 创建ID到Shape的映射（重复ID时保留第一个，避免子树丢失）
        shape_map = {}
        for shape in all_shapes:
            shape_id = shape.get('ID', '')
            if shape_id and shape_id not in shape_map:
                shape_map[shape_id] = shape
        
        # 查找根节点：MainIdea或MainTopic类型
        root_shape = None
        for shape in all_shapes:
            stype = shape.get('Type', '')
            if stype == 'MainIdea':
                root_shape = shape
                break
        
        if root_shape is None:
            for shape in all_shapes:
                stype = shape.get('Type', '')
                if stype == 'MainTopic':
                    root_shape = shape
                    break
        
        if root_shape is None:
            return None
        
        root_id = root_shape.get('ID', '')
        if root_id:
            visited_init = {root_id}
        else:
            # 根节点无 ID 时用对象 id 作为唯一标识，防止循环引用检测失效
            visited_init = {f'__root_{id(root_shape)}'}
        return self._build_tree(root_shape, shape_map, None, visited_init, 0)
    
    def _parse_xmap_format(self, root_elem) -> Optional[TreeNode]:
        """
        解析 XMind 兼容格式的 EMMX 文件
        
        Args:
            root_elem: XML 根元素
            
        Returns:
            树的根节点
        """
        # 提取命名空间
        ns = {}
        if root_elem.tag.startswith('{'):
            # 提取默认命名空间
            ns_uri = root_elem.tag[1:root_elem.tag.index('}')]
            ns['xmap'] = ns_uri
        
        # 查找 sheet 元素（考虑命名空间）
        sheet = None
        for elem in root_elem.iter():
            local_tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if local_tag == 'sheet':
                sheet = elem
                break
        
        if sheet is None:
            sheet = root_elem
        
        # 查找根主题（考虑命名空间）
        root_topic = None
        for elem in sheet.iter():
            local_tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if local_tag == 'topic':
                root_topic = elem
                break
        
        if root_topic is None:
            return None
        
        return self._build_xmap_tree(root_topic, None, 0)

    def _build_xmap_tree(self, topic_elem, parent_node: Optional[TreeNode], depth: int = 0) -> TreeNode:
        """
        从 XMind 格式的 topic 元素构建树结构

        Args:
            topic_elem: topic 元素
            parent_node: 父节点
            depth: 当前递归深度（防栈溢出）

        Returns:
            当前节点
        """
        if depth > sys.getrecursionlimit() - 50:
            text = self._get_xmap_topic_text(topic_elem)
            return TreeNode(content=text, node_id=topic_elem.get('id', ''))
        # 提取文本
        text = self._get_xmap_topic_text(topic_elem)
        topic_id = topic_elem.get('id', '')
        
        # 创建树节点
        node = TreeNode(content=text, node_id=topic_id)
        
        if parent_node:
            parent_node.add_child(node)
        
        # 查找子主题容器（考虑命名空间）
        topics_container = None
        for elem in topic_elem:
            local_tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if local_tag == 'topics':
                topics_container = elem
                break
        
        if topics_container is not None:
            # 遍历直接子元素，查找 topic 元素
            for child_elem in topics_container:
                local_tag = child_elem.tag.split('}')[-1] if '}' in child_elem.tag else child_elem.tag
                if local_tag == 'topic':
                    self._build_xmap_tree(child_elem, node, depth + 1)
        
        return node
    
    def _get_xmap_topic_text(self, topic_elem) -> str:
        """
        提取 XMind 格式主题节点的文本内容
        
        Args:
            topic_elem: topic 元素
            
        Returns:
            文本内容
        """
        # 查找 title 元素（考虑命名空间）
        for elem in topic_elem:
            local_tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if local_tag in ('title', 'Title'):
                if elem.text and elem.text.strip():
                    return elem.text.strip()
                # 仅在直接子元素中查找文本（不递归到子 topic）
                for child in elem:
                    if child.text and child.text.strip():
                        return child.text.strip()
        
        # 查找 text/label 元素作为回退
        for elem in topic_elem:
            local_tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if local_tag in ('text', 'Text', 'label', 'Label'):
                if elem.text and elem.text.strip():
                    return elem.text.strip()
        
        return ''

    def _build_tree(self, shape_elem, shape_map: dict, parent_node: Optional[TreeNode], visited: set, depth: int = 0) -> TreeNode:
        if depth > sys.getrecursionlimit() - 50:
            node = TreeNode(content=self._get_node_text(shape_elem), node_id=shape_elem.get('ID', ''))
            if parent_node:
                parent_node.add_child(node)
            return node

        text = self._get_node_text(shape_elem)
        node_id = shape_elem.get('ID', '')
        node = TreeNode(content=text, node_id=node_id)
        
        if parent_node:
            parent_node.add_child(node)
        
        # 查找LevelData
        level_data = shape_elem.find('LevelData')
        if level_data is not None:
            # 获取SubLevel子节点（注意：是子元素，不是属性）
            sub_level_elem = level_data.find('SubLevel')
            if sub_level_elem is not None:
                sub_level_str = sub_level_elem.get('V', '')
                if sub_level_str:
                    # EMMX使用分号分隔子节点ID
                    child_ids = [cid.strip() for cid in sub_level_str.split(';') if cid.strip()]
                    for cid in child_ids:
                        if cid in shape_map and cid not in visited:
                            # 传副本：只在当前路径上检测循环引用，不阻塞其他分支
                            self._build_tree(shape_map[cid], shape_map, node, visited | {cid}, depth + 1)
        
        return node

    def _get_node_text(self, shape_elem) -> str:
        """提取Shape节点的文本内容"""
        # 方法1: 查找Text/TextBlock/Text路径下的所有tp元素
        # 这是主要的文本存储位置，包括MainIdea、MainTopic和SubTopic
        text_block = shape_elem.find('.//Text/TextBlock/Text')
        if text_block is not None:
            texts = []
            # 优先查找直接子 tp
            for tp in text_block.findall('tp'):
                if tp.text:
                    texts.append(tp.text)
            # 如果直接子 tp 为空，尝试在后代中查找（兼容更多变体结构）
            if not texts:
                for tp in text_block.iter('tp'):
                    if tp.text:
                        texts.append(tp.text)
            if texts:
                return ''.join(texts).strip()
        
        # 方法2: 检查Shape元素是否有TEXT属性（作为备用方案）
        text_attr = shape_elem.get('TEXT', '')
        if text_attr and text_attr.strip():
            return text_attr.strip()
        
        # 方法3: 备用方案：查找所有tp元素并合并（处理文本分割到多个tp的情况）
        # 注意：iter('tp')会遍历所有层级的tp元素
        all_tp_texts = []
        for tp in shape_elem.iter('tp'):
            if tp.text and tp.text.strip():
                all_tp_texts.append(tp.text.strip())
        if all_tp_texts:
            return ''.join(all_tp_texts)
        
        # 方法4: 最后尝试：查找直接子元素中的文本（避免读到嵌套 Shape 的文本）
        _exclude_tags = {'Shape', 'LevelData', 'Transform', 'Geometries', 'Properties', 'Boundary'}
        for elem in shape_elem:
            if elem.text and elem.text.strip():
                local_tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
                if local_tag not in _exclude_tags:
                    return elem.text.strip()
        
        return ''
