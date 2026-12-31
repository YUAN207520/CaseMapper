use std::collections::{HashMap, HashSet};
use std::path::Path;

use roxmltree::Node;

use crate::error::{CaseMapperError, Result};
use crate::model::{extract_test_cases_from_tree, TestCase, TreeNode};
use crate::parsers::{attr_any, local_tag, parse_xml_document};
use crate::security::{decode_utf8_lossy, entry_names, find_entry, open_safe_zip, read_entry, MAX_CONTENT_SIZE};

/// 解析 MindManager `.mmap` 文件（ZIP 内 `Document.xml`）。
pub fn parse(path: &Path) -> Result<Vec<TestCase>> {
    let mut archive = open_safe_zip(path, "MMAP")?;
    let names = entry_names(&mut archive);

    let target = names
        .iter()
        .find(|n| n.contains("Document.xml"))
        .cloned()
        .or_else(|| find_entry(&names, |n| n.ends_with(".xml") && !n.contains('/')))
        .or_else(|| find_entry(&names, |n| n.ends_with(".xml") && n.matches('/').count() == 1))
        .ok_or_else(|| {
            CaseMapperError::InvalidInput("mmap 文件中未找到有效的 XML 内容".to_string())
        })?;

    let xml = read_entry(&mut archive, &target, MAX_CONTENT_SIZE, "MMAP")?;
    let text = decode_utf8_lossy(&xml);
    let doc = parse_xml_document(&text)?;
    let root = doc.root_element();

    let topics: Vec<Node<'_, '_>> = root
        .descendants()
        .filter(|n| {
            n.is_element() && matches!(local_tag(*n), "Topic" | "topic")
        })
        .collect();
    if topics.is_empty() {
        return Ok(Vec::new());
    }

    let mut topic_map: HashMap<String, Node<'_, '_>> = HashMap::new();
    for topic in &topics {
        let id = attr_any(*topic, &["id", "Id", "ID"]);
        if !id.is_empty() {
            topic_map.entry(id).or_insert(*topic);
        }
    }

    // 根节点：优先 OneTopic 下的 Topic，否则第一个 Topic
    let mut root_topic = None;
    for elem in root.descendants() {
        if local_tag(elem) == "OneTopic" || local_tag(elem) == "oneTopic" {
            for child in elem.children().filter(|n| n.is_element()) {
                if matches!(local_tag(child), "Topic" | "topic") {
                    root_topic = Some(child);
                    break;
                }
            }
            if root_topic.is_some() {
                break;
            }
        }
    }
    let root_topic = root_topic.unwrap_or(topics[0]);
    let root_id = attr_any(root_topic, &["id", "Id", "ID"]);
    let mut visited = HashSet::new();
    if !root_id.is_empty() {
        visited.insert(root_id);
    }

    let tree = build_tree(root_topic, &topic_map, &mut visited);
    extract_test_cases_from_tree(&tree)
}

fn build_tree(
    topic: Node<'_, '_>,
    topic_map: &HashMap<String, Node<'_, '_>>,
    visited: &mut HashSet<String>,
) -> TreeNode {
    let mut node = TreeNode::new(get_topic_text(topic), attr_any(topic, &["id", "Id", "ID"]));

    for elem in topic.children().filter(|n| n.is_element()) {
        let tag = local_tag(elem);
        if matches!(tag, "Topics" | "SubTopics" | "subTopics" | "Subtopics") {
            for subject in elem.children().filter(|n| n.is_element()) {
                if !matches!(local_tag(subject), "Topic" | "topic") {
                    continue;
                }
                let subtopic_id = attr_any(subject, &["id", "Id"]);
                let ref_id = attr_any(subject, &["ref", "Ref"]);

                if !subtopic_id.is_empty() && topic_map.contains_key(&subtopic_id) {
                    if visited.contains(&subtopic_id) {
                        continue;
                    }
                    visited.insert(subtopic_id.clone());
                    let target = topic_map[&subtopic_id];
                    let child = build_tree(target, topic_map, visited);
                    visited.remove(&subtopic_id);
                    node.add_child(child);
                } else if !ref_id.is_empty() && topic_map.contains_key(&ref_id) {
                    if visited.contains(&ref_id) {
                        continue;
                    }
                    visited.insert(ref_id.clone());
                    let target = topic_map[&ref_id];
                    let child = build_tree(target, topic_map, visited);
                    visited.remove(&ref_id);
                    node.add_child(child);
                } else {
                    let child = build_tree(subject, topic_map, visited);
                    node.add_child(child);
                }
            }
        }
    }
    node
}

fn get_topic_text(topic: Node<'_, '_>) -> String {
    // 方法1：Text 子元素（PlainText 属性或子元素文本）
    for child in topic.children().filter(|n| n.is_element()) {
        let tag = local_tag(child);
        if matches!(tag, "Text" | "text") {
            let plain = attr_any(child, &["PlainText", "plaintext"]);
            if !plain.is_empty() {
                return plain;
            }
            for text_child in child.children().filter(|n| n.is_element()) {
                if let Some(t) = text_child.text() {
                    let trimmed = t.trim();
                    if !trimmed.is_empty() {
                        return trimmed.to_string();
                    }
                }
            }
        }
    }
    // 方法2：Title 子元素
    for child in topic.children().filter(|n| n.is_element()) {
        if matches!(local_tag(child), "Title" | "title") {
            for title_child in child.children().filter(|n| n.is_element()) {
                if let Some(t) = title_child.text() {
                    let trimmed = t.trim();
                    if !trimmed.is_empty() {
                        return trimmed.to_string();
                    }
                }
            }
        }
    }
    // 方法3：文本属性
    let attr = attr_any(topic, &["Text", "text", "PlainText"]);
    if !attr.is_empty() {
        return attr;
    }
    // 方法4：直接子元素文本（排除结构标签）
    const EXCLUDE: &[&str] = &[
        "Topic", "SubTopics", "Subtopic", "Attachments", "Notes",
        "Icons", "Hyperlink", "topic", "subtopics",
    ];
    for child in topic.children().filter(|n| n.is_element()) {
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