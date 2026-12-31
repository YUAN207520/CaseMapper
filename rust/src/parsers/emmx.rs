use std::collections::{HashMap, HashSet};
use std::path::Path;

use roxmltree::Node;

use crate::error::{CaseMapperError, Result};
use crate::model::{extract_test_cases_from_tree, TestCase, TreeNode};
use crate::parsers::{attr_any, local_tag, parse_xml_document};
use crate::security::{decode_utf8_lossy, entry_names, find_entry, open_safe_zip, read_entry, MAX_CONTENT_SIZE};

/// 解析 MindMaster `.emmx`（ZIP 内的 `page/page.xml` 或 XMind 兼容 XML）。
pub fn parse(path: &Path) -> Result<Vec<TestCase>> {
    let mut archive = open_safe_zip(path, "EMMX")?;
    let names = entry_names(&mut archive);
    let xml = if names.iter().any(|n| n == "page/page.xml") {
        read_entry(&mut archive, "page/page.xml", MAX_CONTENT_SIZE, "EMMX")?
    } else if names.iter().any(|n| n == "content.xml") {
        read_entry(&mut archive, "content.xml", MAX_CONTENT_SIZE, "EMMX")?
    } else {
        let found = find_entry(&names, |n| {
            n.ends_with(".xml") && n.to_ascii_lowercase().contains("content")
        })
        .ok_or_else(|| {
            CaseMapperError::InvalidInput(
                "EMMX 文件中未找到有效的内容文件 (page/page.xml 或 content.xml)".to_string(),
            )
        })?;
        read_entry(&mut archive, &found, MAX_CONTENT_SIZE, "EMMX")?
    };

    let text = decode_utf8_lossy(&xml);
    let doc = parse_xml_document(&text)?;
    let root = doc.root_element();

    let tree = if root.tag_name().name().to_ascii_lowercase().contains("xmap")
        || root.tag_name().name() == "xmap-content"
    {
        parse_xmap(root)
    } else {
        parse_native(root)?
    };

    let root = tree.ok_or_else(|| {
        CaseMapperError::InvalidInput(
            "无法解析 EMMX 文件结构，可能为空文件或格式不正确".to_string(),
        )
    })?;
    extract_test_cases_from_tree(&root)
}

fn parse_xmap(root: Node<'_, '_>) -> Option<TreeNode> {
    // 兼容 XMind 兼容格式：找到第一个 sheet（若无则用根元素），再在其中找 topic。
    let sheet = root
        .descendants()
        .find(|n| n.is_element() && local_tag(*n) == "sheet")
        .unwrap_or(root);
    let topic = sheet
        .descendants()
        .find(|n| n.is_element() && local_tag(*n) == "topic")?;
    Some(build_xmap_topic(topic))
}

fn build_xmap_topic(topic: Node<'_, '_>) -> TreeNode {
    let mut node = TreeNode::new(get_xmap_topic_text(topic), attr_any(topic, &["id"]));
    for child in topic.children().filter(|n| n.is_element()) {
        if local_tag(child) == "topics" {
            for subject in child.children().filter(|n| n.is_element()) {
                if local_tag(subject) == "topic" {
                    node.add_child(build_xmap_topic(subject));
                }
            }
        }
    }
    node
}

fn get_xmap_topic_text(topic: Node<'_, '_>) -> String {
    // 直接子元素中的 title / text / label
    for child in topic.children().filter(|n| n.is_element()) {
        let tag = local_tag(child);
        if matches!(tag, "title" | "Title" | "text" | "Text" | "label" | "Label") {
            if let Some(t) = child_text_nonempty(child) {
                return t;
            }
        }
    }
    String::new()
}

fn child_text_nonempty(node: Node<'_, '_>) -> Option<String> {
    if let Some(t) = node.text() {
        let trimmed = t.trim();
        if !trimmed.is_empty() {
            return Some(trimmed.to_string());
        }
    }
    for child in node.children().filter(|n| n.is_element()) {
        if let Some(t) = child.text() {
            let trimmed = t.trim();
            if !trimmed.is_empty() {
                return Some(trimmed.to_string());
            }
        }
    }
    None
}

fn parse_native(root: Node<'_, '_>) -> Result<Option<TreeNode>> {
    // 收集所有 Shape 节点（按文档顺序，保持与 Python iter() 行为一致）
    let shapes: Vec<Node<'_, '_>> = root
        .descendants()
        .filter(|n| n.is_element() && local_tag(*n) == "Shape")
        .collect();
    if shapes.is_empty() {
        return Ok(None);
    }

    // ID -> Shape（重复 ID 保留第一个）
    let mut shape_map: HashMap<String, Node<'_, '_>> = HashMap::new();
    for shape in &shapes {
        let id = attr_any(*shape, &["ID"]);
        if !id.is_empty() {
            shape_map.entry(id).or_insert(*shape);
        }
    }

    // 根节点：MainIdea 优先，其次 MainTopic
    let mut root_shape = None;
    for shape in &shapes {
        if attr_any(*shape, &["Type"]) == "MainIdea" {
            root_shape = Some(*shape);
            break;
        }
    }
    if root_shape.is_none() {
        for shape in &shapes {
            if attr_any(*shape, &["Type"]) == "MainTopic" {
                root_shape = Some(*shape);
                break;
            }
        }
    }
    let root_shape = root_shape.ok_or_else(|| {
        CaseMapperError::InvalidInput("无法解析 EMMX 文件结构，可能为空文件或格式不正确".to_string())
    })?;

    let root_id = attr_any(root_shape, &["ID"]);
    let mut visited = HashSet::new();
    if !root_id.is_empty() {
        visited.insert(root_id);
    }
    Ok(Some(build_native_tree(
        root_shape,
        &shape_map,
        &mut visited,
    )))
}

fn build_native_tree(
    shape: Node<'_, '_>,
    shape_map: &HashMap<String, Node<'_, '_>>,
    visited: &mut HashSet<String>,
) -> TreeNode {
    let mut node = TreeNode::new(get_native_text(shape), attr_any(shape, &["ID"]));
    let mut child_ids = Vec::new();
    for child in shape.children().filter(|n| n.is_element()) {
        if local_tag(child) == "LevelData" {
            for sub in child.children().filter(|n| n.is_element()) {
                if local_tag(sub) == "SubLevel" {
                    let value = attr_any(sub, &["V"]);
                    for id in value.split(';').map(|s| s.trim()).filter(|s| !s.is_empty()) {
                        child_ids.push(id.to_string());
                    }
                }
            }
        }
    }
    for cid in child_ids {
        if let Some(child_shape) = shape_map.get(&cid) {
            if !visited.contains(&cid) {
                visited.insert(cid.clone());
                let child_tree = build_native_tree(*child_shape, shape_map, visited);
                node.add_child(child_tree);
                visited.remove(&cid);
            }
        }
    }
    node
}

fn get_native_text(shape: Node<'_, '_>) -> String {
    // 方法1：.//Text/TextBlock/Text 下的 tp 文本
    let text_blocks: Vec<Node<'_, '_>> = shape
        .descendants()
        .filter(|n| n.is_element() && local_tag(*n) == "Text")
        .filter(|n| {
            n.parent()
                .map(|p| local_tag(p) == "TextBlock")
                .unwrap_or(false)
                && n.parent()
                    .and_then(|p| p.parent())
                    .map(|p| local_tag(p) == "Text")
                    .unwrap_or(false)
        })
        .collect();
    for text_block in text_blocks {
        let mut texts = Vec::new();
        for tp in text_block
            .children()
            .filter(|n| n.is_element() && local_tag(*n) == "tp")
        {
            if let Some(t) = tp.text() {
                texts.push(t.to_string());
            }
        }
        if texts.is_empty() {
            for tp in text_block.descendants().filter(|n| n.is_element() && local_tag(*n) == "tp") {
                if let Some(t) = tp.text() {
                    texts.push(t.to_string());
                }
            }
        }
        if !texts.is_empty() {
            return texts.join("").trim().to_string();
        }
    }

    // 方法2：TEXT 属性
    let text_attr = attr_any(shape, &["TEXT"]);
    if !text_attr.is_empty() {
        return text_attr;
    }

    // 方法3：所有 tp（后代）
    let mut all_tp = Vec::new();
    for tp in shape.descendants().filter(|n| n.is_element() && local_tag(*n) == "tp") {
        if let Some(t) = tp.text() {
            let trimmed = t.trim();
            if !trimmed.is_empty() {
                all_tp.push(trimmed.to_string());
            }
        }
    }
    if !all_tp.is_empty() {
        return all_tp.join("");
    }

    // 方法4：直接子元素中非排除标签的文本
    const EXCLUDE: &[&str] = &["Shape", "LevelData", "Transform", "Geometries", "Properties", "Boundary"];
    for child in shape.children().filter(|n| n.is_element()) {
        if EXCLUDE.contains(&local_tag(child)) {
            continue;
        }
        if let Some(t) = child.text() {
            let trimmed = t.trim();
            if !trimmed.is_empty() {
                return trimmed.to_string();
            }
        }
    }
    String::new()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_native_emmx_shape_tree() {
        let xml = r#"<Page>
            <Shape ID="root" Type="MainIdea">
                <LevelData><SubLevel V="child1;child2"/></LevelData>
                <Text><TextBlock><Text><tp>座椅</tp></Text></TextBlock></Text>
            </Shape>
            <Shape ID="child1" Type="SubTopic">
                <LevelData><SubLevel V="child1a"/></LevelData>
                <Text><TextBlock><Text><tp>模块</tp></Text></TextBlock></Text>
            </Shape>
            <Shape ID="child2" Type="SubTopic">
                <Text><TextBlock><Text><tp>步骤</tp></Text></TextBlock></Text>
            </Shape>
            <Shape ID="child1a" Type="SubTopic">
                <Text><TextBlock><Text><tp>标题</tp></Text></TextBlock></Text>
            </Shape>
        </Page>"#;
        let doc = parse_xml_document(xml).unwrap();
        let root_shape = doc.root_element();
        let mut shapes: HashMap<String, _> = HashMap::new();
        for n in root_shape.descendants().filter(|n| n.is_element() && local_tag(*n) == "Shape") {
            shapes.insert(attr_any(n, &["ID"]), n);
        }
        let mut visited = HashSet::new();
        visited.insert("root".to_string());
        let tree = build_native_tree(shapes["root"], &shapes, &mut visited);
        assert_eq!(tree.content, "座椅");
        assert_eq!(tree.children.len(), 2);
        assert_eq!(tree.children[0].content, "模块");
        assert_eq!(tree.children[0].children[0].content, "标题");
    }
}