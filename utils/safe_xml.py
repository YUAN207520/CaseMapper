# -*- coding: utf-8 -*-
"""
安全的 XML 解析工具

提供 XXE 防护的 XML 解析函数，防止外部实体注入攻击。
优先使用 defusedxml（如果已安装），否则回退到拒绝实体声明的标准库解析。
"""
import re
import xml.etree.ElementTree as ET

try:
    from defusedxml.ElementTree import fromstring as _defused_fromstring
    _HAS_DEFUSEDXML = True
except ImportError:
    _HAS_DEFUSEDXML = False

# 实体声明检测（大小写不敏感），用于标准库回退路径
_ENTITY_DECL_RE = re.compile(r'<!\s*ENTITY', re.IGNORECASE)


def safe_xml_fromstring(xml_content):
    """
    安全地解析 XML 字符串，防止 XXE 攻击。

    如果 defusedxml 已安装则使用它；否则回退到标准库，
    并在解析前拒绝任何实体声明（防 XXE / 十亿笑弹）。

    Args:
        xml_content: XML 内容（str 或 bytes）

    Returns:
        XML 根元素

    Raises:
        ValueError: XML 解析失败或包含被禁用的实体声明
    """
    if _HAS_DEFUSEDXML:
        try:
            return _defused_fromstring(xml_content)
        except Exception as e:
            raise ValueError(f'XML 解析失败: {e}')

    # 标准库回退：ElementTree 默认不加载外部 DTD，但需显式拒绝实体声明
    probe = xml_content if isinstance(xml_content, str) else xml_content.decode('utf-8', errors='replace')
    if _ENTITY_DECL_RE.search(probe):
        raise ValueError('XML 包含实体声明，出于安全考虑已拒绝解析（建议安装 defusedxml）')

    try:
        return ET.fromstring(xml_content)
    except ET.ParseError as e:
        raise ValueError(f'XML 解析失败: {e}')
