use serde::{Deserialize, Serialize};

use crate::error::Result;

pub const MAX_TREE_DEPTH: usize = 100;
pub const MAX_TEST_CASES: usize = 9430;

/// 测试用例数据模型（字段名保持与 Python v1 JSON 完全一致）。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct TestCase {
    pub 用例编号: String,
    pub 模块标题: String,
    pub 所属模块: String,
    pub 用例标题: String,
    pub 前置条件: String,
    pub 测试步骤: String,
    pub 预期结果: String,
    pub 优先级: String,
    pub 用例性质: String,
    pub 测试阶段: String,
    pub 前置用例: String,
    pub 测试数据: String,
    pub 项目名称: String,
    pub 备注: String,
}

impl Default for TestCase {
    fn default() -> Self {
        Self {
            用例编号: String::new(),
            模块标题: String::new(),
            所属模块: String::new(),
            用例标题: String::new(),
            前置条件: String::new(),
            测试步骤: String::new(),
            预期结果: String::new(),
            优先级: "中".to_string(),
            用例性质: "功能性".to_string(),
            测试阶段: "系统测试".to_string(),
            前置用例: String::new(),
            测试数据: String::new(),
            项目名称: String::new(),
            备注: String::new(),
        }
    }
}

/// 思维导图树节点。
#[derive(Debug, Clone, Default)]
pub struct TreeNode {
    pub content: String,
    pub node_id: String,
    pub children: Vec<TreeNode>,
}

impl TreeNode {
    pub fn new(content: impl Into<String>, node_id: impl Into<String>) -> Self {
        Self {
            content: content.into(),
            node_id: node_id.into(),
            children: Vec::new(),
        }
    }

    pub fn add_child(&mut self, child: TreeNode) {
        self.children.push(child);
    }
}

/// 格式化节点文本：把行内编号列表拆成多行（保留小数点）。
///
/// 与 Python v1 的 `(?:(?<=\s)|^|(?<=[；;，,。）（)]))(?=\d+[\.、）)](?!\d))`
/// 语义一致；Rust 的 `regex` 不支持 look-around，因此改为手动扫描切分点。
pub fn format_content(content: &str) -> String {
    let content = content.trim();
    if content.is_empty() {
        return String::new();
    }
    let chars: Vec<char> = content.chars().collect();
    let mut parts: Vec<String> = Vec::new();
    let mut segment_start = 0usize;
    let mut i = 0usize;
    while i < chars.len() {
        let prev_ok = i == 0
            || chars[i - 1].is_whitespace()
            || matches!(
                chars[i - 1],
                '；' | ';' | '，' | ',' | '。' | '（' | '）' | '(' | ')'
            );
        if prev_ok && chars[i].is_ascii_digit() {
            let mut j = i;
            while j < chars.len() && chars[j].is_ascii_digit() {
                j += 1;
            }
            if j < chars.len() && matches!(chars[j], '.' | '、' | '）' | ')') {
                let after_is_digit = chars
                    .get(j + 1)
                    .map(|c| c.is_ascii_digit())
                    .unwrap_or(false);
                if !after_is_digit {
                    push_segment(&mut parts, &chars[segment_start..i]);
                    segment_start = i;
                }
            }
        }
        i += 1;
    }
    push_segment(&mut parts, &chars[segment_start..]);

    if parts.len() <= 1 {
        content.to_string()
    } else {
        parts.join("\n")
    }
}

fn push_segment(parts: &mut Vec<String>, slice: &[char]) {
    let text: String = slice.iter().collect();
    // 与 Python 一致：先 strip 再 rstrip 分隔符，之后不再 trim（保留行尾空格）。
    let cleaned = text
        .trim()
        .trim_end_matches(['；', ';', '，', ',', '。'])
        .to_string();
    if !cleaned.is_empty() {
        parts.push(cleaned);
    }
}

fn collect_paths(root: &TreeNode, max_paths: usize) -> std::result::Result<Vec<Vec<String>>, String> {
    let mut paths: Vec<Vec<String>> = Vec::new();
    let mut stack: Vec<(usize, usize)> = Vec::new(); // placeholder to keep API simple
    fn dfs(
        node: &TreeNode,
        path: &mut Vec<String>,
        depth: usize,
        max_paths: usize,
        paths: &mut Vec<Vec<String>>,
        truncated: &mut bool,
    ) -> std::result::Result<(), String> {
        if *truncated {
            return Ok(());
        }
        if depth > MAX_TREE_DEPTH {
            return Err(format!(
                "思维导图层级过深（超过 {MAX_TREE_DEPTH} 层），请简化结构"
            ));
        }
        path.push(node.content.clone());
        if node.children.is_empty() {
            paths.push(path.clone());
            if paths.len() >= max_paths {
                *truncated = true;
            }
        } else {
            for child in &node.children {
                dfs(child, path, depth + 1, max_paths, paths, truncated)?;
                if *truncated {
                    break;
                }
            }
        }
        path.pop();
        Ok(())
    }

    let mut path = Vec::new();
    let mut truncated = false;
    dfs(root, &mut path, 0, max_paths, &mut paths, &mut truncated)?;
    let _ = &mut stack;
    Ok(paths)
}

/// 从树中提取测试用例：路径末端三节点为前置条件、测试步骤、预期结果，
/// 倒数第四节点（存在时）为用例标题。
pub fn extract_test_cases_from_tree(root: &TreeNode) -> Result<Vec<TestCase>> {
    let paths = collect_paths(root, MAX_TEST_CASES * 2)
        .map_err(CaseMapperError::InvalidInput)?;
    if paths.len() > MAX_TEST_CASES {
        return Err(CaseMapperError::InvalidInput(format!(
            "测试用例数量过多（超过 {MAX_TEST_CASES} 个），最大支持 {MAX_TEST_CASES} 个"
        )));
    }
    let mut cases = Vec::new();
    for (idx, path) in paths.iter().enumerate() {
        if path.len() < 4 {
            continue;
        }
        let mut tc = TestCase::default();
        tc.用例编号 = format!("TC-{:04}", idx + 1);
        tc.模块标题 = path[0].trim().to_string();
        tc.预期结果 = path[path.len() - 1].trim().to_string();
        tc.测试步骤 = format_content(&path[path.len() - 2]);
        tc.前置条件 = format_content(&path[path.len() - 3]);
        if path.len() >= 5 {
            tc.用例标题 = path[path.len() - 4].trim().to_string();
            tc.所属模块 = path[1..path.len() - 4]
                .iter()
                .map(|s| s.trim())
                .collect::<Vec<_>>()
                .join("/");
        }
        cases.push(tc);
    }
    Ok(cases)
}

use crate::error::CaseMapperError;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn formats_list_numbers_but_keeps_decimals() {
        assert_eq!(format_content("1.KL30 ON；2.KL15 OFF"), "1.KL30 ON\n2.KL15 OFF");
        assert_eq!(format_content("13.5V 电源"), "13.5V 电源");
    }

    #[test]
    fn builds_case_from_five_level_path() {
        let mut root = TreeNode::new("座椅", "");
        let mut module = TreeNode::new("基本功能点", "");
        let mut title = TreeNode::new("主驾座椅迎宾开关", "");
        let mut pre = TreeNode::new("1.KL30 ON；2.KL15 OFF", "");
        let mut steps = TreeNode::new("1.点击开启；2.观察", "");
        let expected = TreeNode::new("1.功能正常开启", "");
        steps.add_child(expected);
        pre.add_child(steps);
        title.add_child(pre);
        module.add_child(title);
        root.add_child(module);
        let cases = extract_test_cases_from_tree(&root).unwrap();
        assert_eq!(cases.len(), 1);
        assert_eq!(cases[0].用例编号, "TC-0001");
        assert_eq!(cases[0].模块标题, "座椅");
        assert_eq!(cases[0].所属模块, "基本功能点");
        assert_eq!(cases[0].用例标题, "主驾座椅迎宾开关");
        assert_eq!(cases[0].前置条件, "1.KL30 ON\n2.KL15 OFF");
    }
}