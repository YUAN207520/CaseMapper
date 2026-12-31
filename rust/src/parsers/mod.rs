pub mod emmx;
pub mod mmap;
pub mod xmind;

use roxmltree::Node;

/// 获取元素本地标签名（去除命名空间）。
pub fn local_tag<'a, 'input>(node: Node<'a, 'input>) -> &'a str {
    node.tag_name().name()
}

/// 遍历所有后代元素节点，收集匹配 `tag`（本地名）的节点。
pub fn find_descendants<'a, 'input>(
    root: Node<'a, 'input>,
    tags: &[&str],
) -> Vec<Node<'a, 'input>> {
    root.descendants()
        .filter(|n| n.is_element() && tags.iter().any(|t| local_tag(*n) == *t))
        .collect()
}

/// 查找第一个标签匹配的后代元素。
pub fn find_first<'a, 'input>(root: Node<'a, 'input>, tag: &str) -> Option<Node<'a, 'input>> {
    root.descendants()
        .find(|n| n.is_element() && local_tag(*n) == tag)
}

/// 节点的直接子元素文本（trim 后非空）。
pub fn direct_text(node: Node<'_, '_>) -> Option<String> {
    for child in node.children() {
        if child.is_text() {
            if let Some(text) = child.text() {
                let trimmed = text.trim();
                if !trimmed.is_empty() {
                    return Some(trimmed.to_string());
                }
            }
        }
    }
    None
}

/// 读取属性（按顺序尝试多个名称）；返回非空 trim 值。
pub fn attr_any(node: Node<'_, '_>, names: &[&str]) -> String {
    for name in names {
        if let Some(v) = node.attribute(*name) {
            let trimmed = v.trim();
            if !trimmed.is_empty() {
                return trimmed.to_string();
            }
        }
    }
    String::new()
}

/// 解析 XML 文档（带 XXE 防护）。
pub fn parse_xml_document(xml: &str) -> crate::Result<roxmltree::Document<'_>> {
    crate::security::reject_entity_declarations(xml)?;
    roxmltree::Document::parse(xml)
        .map_err(|e| crate::CaseMapperError::Xml(format!("XML 解析失败: {e}")))
}