use std::path::Path;

use roxmltree::Node;

use crate::error::{CaseMapperError, Result};
use crate::model::{extract_test_cases_from_tree, TestCase, TreeNode};
use crate::parsers::{attr_any, local_tag, parse_xml_document};
use crate::security::{decode_utf8_lossy, entry_names, find_entry, open_safe_zip, read_entry, MAX_CONTENT_SIZE};

/// 解析 `.xmind` 文件：优先 content.json（XMind 8+），其次 content.xml（旧版）。
pub fn parse(path: &Path) -> Result<Vec<TestCase>> {
    let mut archive = open_safe_zip(path, "XMind")?;
    let names = entry_names(&mut archive);

    let content_bytes = if names.iter().any(|n| n == "content.json") {
        read_entry(&mut archive, "content.json", MAX_CONTENT_SIZE, "XMind")?
    } else if names.iter().any(|n| n == "content.xml") {
        read_entry(&mut archive, "content.xml", MAX_CONTENT_SIZE, "XMind")?
    } else if let Some(found) = find_entry(&names, |n| {
        n.ends_with(".json") && n.to_ascii_lowercase().contains("content")
    }) {
        read_entry(&mut archive, &found, MAX_CONTENT_SIZE, "XMind")?
    } else if let Some(found) = find_entry(&names, |n| {
        n.ends_with(".xml") && n.to_ascii_lowercase().contains("content")
    }) {
        read_entry(&mut archive, &found, MAX_CONTENT_SIZE, "XMind")?
    } else {
        return Err(CaseMapperError::InvalidInput(
            "XMind 文件中未找到有效的内容文件 (content.json 或 content.xml)".to_string(),
        ));
    };

    let text = decode_utf8_lossy(&content_bytes);
    let root = if text.trim_start().starts_with('[') || text.trim_start().starts_with('{') {
        parse_json(&text)?
    } else {
        parse_xml(&text)?
    };

    match root {
        Some(tree) => extract_test_cases_from_tree(&tree),
        None => Ok(Vec::new()),
    }
}

fn parse_json(content: &str) -> Result<Option<TreeNode>> {
    let value: serde_json::Value = serde_json::from_str(content).map_err(|e| {
        CaseMapperError::Json(format!("读取 XMind 文件失败: {e}"))
    })?;
    Ok(tree_from_json_value(&value))
}

fn tree_from_json_value(value: &serde_json::Value) -> Option<TreeNode> {
    if let Some(map) = value.as_object() {
        if let Some(root_topic) = map.get("rootTopic") {
            return Some(build_topic_from_json(root_topic));
        }
        if let Some(root_val) = map.get("root") {
            return Some(build_topic_from_json(root_val));
        }
        for key in ["topics", "children"] {
            if let Some(serde_json::Value::Array(topics)) = map.get(key) {
                if let Some(first) = topics.first() {
                    let title = first
                        .get("title")
                        .and_then(|v| v.as_str())
                        .or_else(|| first.get("text").and_then(|v| v.as_str()))
                        .unwrap_or("Root")
                        .to_string();
                    let mut root = TreeNode::new(title, "");
                    for topic in topics {
                        root.add_child(build_topic_from_json(topic));
                    }
                    return Some(root);
                }
            }
        }
        return None;
    }

    let Some(sheets) = value.as_array() else {
        return None;
    };
    if sheets.is_empty() {
        return None;
    }
    if sheets.len() == 1 {
        let sheet = &sheets[0];
        let root_topic = sheet
            .get("rootTopic")
            .or_else(|| sheet.get("root"))
            .unwrap_or(&serde_json::Value::Null);
        if root_topic.is_null() {
            return None;
        }
        return Some(build_topic_from_json(root_topic));
    }

    let first = &sheets[0];
    let first_root = first
        .get("rootTopic")
        .or_else(|| first.get("root"))
        .unwrap_or(&serde_json::Value::Null);
    if first_root.is_null() {
        return None;
    }
    let mut main = build_topic_from_json(first_root);
    for sheet in &sheets[1..] {
        let root_topic = sheet
            .get("rootTopic")
            .or_else(|| sheet.get("root"))
            .unwrap_or(&serde_json::Value::Null);
        if !root_topic.is_null() {
            // 多工作表：其余工作表根并入总根（Python 中作为 main_root 的子节点）
            let tree = build_topic_from_json(root_topic);
            main.add_child(tree);
        }
    }
    Some(main)
}

fn build_topic_from_json(topic: &serde_json::Value) -> TreeNode {
    let Some(map) = topic.as_object() else {
        let content = match topic {
            serde_json::Value::String(s) => s.clone(),
            serde_json::Value::Null => String::new(),
            other => other.to_string(),
        };
        return TreeNode::new(content, "");
    };

    let title = map
        .get("title")
        .and_then(|v| v.as_str())
        .filter(|s| !s.is_empty())
        .or_else(|| map.get("text").and_then(|v| v.as_str()))
        .unwrap_or("")
        .to_string();
    let id = map.get("id").and_then(|v| v.as_str()).unwrap_or("");
    let mut node = TreeNode::new(title, id);

    let mut added = false;
    if let Some(children) = map.get("children") {
        if let Some(arr) = children.as_array() {
            for child in arr {
                node.add_child(build_topic_from_json(child));
                added = true;
            }
        } else if let Some(obj) = children.as_object() {
            for key in ["attached", "detached"] {
                if let Some(serde_json::Value::Array(arr)) = obj.get(key) {
                    for child in arr {
                        node.add_child(build_topic_from_json(child));
                        added = true;
                    }
                }
            }
        }
    }
    if !added {
        if let Some(serde_json::Value::Array(topics)) = map.get("topics") {
            for child in topics {
                node.add_child(build_topic_from_json(child));
            }
        }
    }
    node
}

fn parse_xml(xml_content: &str) -> Result<Option<TreeNode>> {
    let doc = parse_xml_document(xml_content).map_err(|e| {
        CaseMapperError::Xml(format!("XML 解析失败: {e}"))
    })?;
    let root = doc.root_element();
    let sheet = root
        .descendants()
        .find(|n| {
            n.is_element() && matches!(local_tag(*n), "sheet" | "Sheet" | "map" | "Map")
        })
        .unwrap_or(root);

    // 根主题：sheet 的直接子 topic 优先，回退到任意后代 topic
    let root_topic = sheet
        .children()
        .find(|n| n.is_element() && matches!(local_tag(*n), "topic" | "Topic"))
        .or_else(|| {
            sheet
                .descendants()
                .find(|n| n.is_element() && matches!(local_tag(*n), "topic" | "Topic"))
        });
    Ok(root_topic.map(build_topic_from_xml))
}

fn build_topic_from_xml(topic: Node<'_, '_>) -> TreeNode {
    let text = get_topic_text(topic);
    let id = attr_any(topic, &["id", "ID"]);
    let mut node = TreeNode::new(text, id);

    for child in topic.children().filter(|n| n.is_element()) {
        let tag = local_tag(child);
        if matches!(tag, "children" | "Children" | "topics" | "Topics") {
            for subject in child.children().filter(|n| n.is_element()) {
                if matches!(local_tag(subject), "topic" | "Topic") {
                    node.add_child(build_topic_from_xml(subject));
                }
            }
        } else if matches!(tag, "topic" | "Topic") {
            node.add_child(build_topic_from_xml(child));
        }
    }
    node
}

fn get_topic_text(topic: Node<'_, '_>) -> String {
    // 方法1：title / text 直接子元素
    for child in topic.children().filter(|n| n.is_element()) {
        let tag = local_tag(child);
        if matches!(tag, "title" | "Title" | "text" | "Text") {
            if let Some(t) = text_from_container(child) {
                return t;
            }
        }
    }
    // 方法2：label 直接子元素
    for child in topic.children().filter(|n| n.is_element()) {
        let tag = local_tag(child);
        if matches!(tag, "label" | "Label") {
            if let Some(t) = child.text() {
                let trimmed = t.trim();
                if !trimmed.is_empty() {
                    return trimmed.to_string();
                }
            }
        }
    }
    // 方法3：属性
    let attr = attr_any(topic, &["text", "title"]);
    if !attr.is_empty() {
        return attr;
    }
    // 方法4：直接子元素文本（排除结构标签）
    const EXCLUDE: &[&str] = &[
        "topic", "Topic", "children", "Children", "topics", "Topics",
        "notes", "Notes", "markers", "Markers",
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

fn text_from_container(node: Node<'_, '_>) -> Option<String> {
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