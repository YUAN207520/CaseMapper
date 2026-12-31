use std::collections::HashMap;
use std::path::Path;

use calamine::{open_workbook, Data, Reader, Xls, Xlsx};

use crate::error::{CaseMapperError, Result};
use crate::model::{TestCase, MAX_TEST_CASES};
use crate::security::MAX_FILE_SIZE;

const SIMPLE_HEADERS: &[&str] = &[
    "序号", "模块名称", "子模块", "用例标题", "预置条件", "测试步骤", "预期结果", "优先级",
];

const TEMPLATE_HEADER_KEYWORDS: &[&str] = &[
    "test case id", "testcase id", "测试caseid", "用例id", "case id", "case-id",
    "test steps", "test_steps", "测试步骤", "操作步骤",
    "expected result", "期望结果", "预期结果",
    "rd id", "rd_id", "需求id", "case_priority", "case priority", "优先级",
    "pre-condition", "precondition", "预置条件", "前置条件",
    "test goal", "测试目的", "customer reqid", "客户需求",
];

const MSG_INVALID_XLS: &str = "无法读取 Excel 文件，可能已损坏";

/// 导入 `.xlsx` / `.xls`（简单格式或标准模板格式）。
pub fn import_excel(path: &Path) -> Result<Vec<TestCase>> {
    let meta = std::fs::metadata(path).map_err(|_| {
        CaseMapperError::InvalidInput(format!("文件不存在: {}", path.display()))
    })?;
    if meta.len() > MAX_FILE_SIZE {
        return Err(CaseMapperError::Security(format!(
            "文件过大 ({:.1}MB)，最大支持 {}MB",
            meta.len() as f64 / 1024.0 / 1024.0,
            MAX_FILE_SIZE / 1024 / 1024
        )));
    }

    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e.to_ascii_lowercase())
        .unwrap_or_default();
    let rows: Vec<Vec<String>> = if ext == "xls" {
        let mut wb: Xls<_> = open_workbook(path)
            .map_err(|_| CaseMapperError::InvalidInput(MSG_INVALID_XLS.to_string()))?;
        read_first_sheet(&mut wb)?
    } else {
        let mut wb: Xlsx<_> = open_workbook(path)
            .map_err(|_| CaseMapperError::InvalidInput(MSG_INVALID_XLS.to_string()))?;
        read_first_sheet(&mut wb)?
    };

    let (format_type, header_row) = detect_format(&rows);
    if format_type == "simple" {
        process_simple(&rows)
    } else {
        process_template(&rows, header_row)
    }
}

fn read_first_sheet<RS, R>(wb: &mut R) -> Result<Vec<Vec<String>>>
where
    RS: std::io::Read + std::io::Seek,
    R: Reader<RS>,
{
    let names = wb.sheet_names().to_vec();
    let Some(first) = names.first() else {
        return Ok(Vec::new());
    };
    let range = wb
        .worksheet_range(first)
        .map_err(|_| CaseMapperError::InvalidInput(MSG_INVALID_XLS.to_string()))?;
    Ok(range
        .rows()
        .map(|row| row.iter().map(data_to_string).collect())
        .collect())
}

fn data_to_string(cell: &Data) -> String {
    match cell {
        Data::Empty => String::new(),
        Data::String(s) => s.clone(),
        Data::Int(v) => v.to_string(),
        Data::Float(v) => {
            if v.fract() == 0.0 {
                format!("{}", *v as i64)
            } else {
                format!("{v}")
            }
        }
        Data::Bool(v) => v.to_string(),
        Data::DateTime(dt) => format!("{dt}"),
        Data::DateTimeIso(s) | Data::DurationIso(s) => s.clone(),
        Data::Error(_) => String::new(),
    }
}

fn lower_clean(value: &str) -> String {
    value
        .to_lowercase()
        .replace('\n', " ")
        .replace('（', "(")
        .replace('）', ")")
        .replace('\u{3000}', " ")
        .replace('：', ":")
}

/// 检测格式：返回 ("simple", 1) 或 ("template", 表头行号1-based)。
fn detect_format(rows: &[Vec<String>]) -> (String, usize) {
    if rows.is_empty() {
        return ("simple".to_string(), 1);
    }
    let first_text = rows[0]
        .iter()
        .map(|s| s.to_lowercase().trim().to_string())
        .collect::<Vec<_>>()
        .join(" ");
    let simple_hits = SIMPLE_HEADERS
        .iter()
        .filter(|h| first_text.contains(&h.to_lowercase()))
        .count();
    if simple_hits >= 2 {
        return ("simple".to_string(), 1);
    }

    let mut best_row = 0usize;
    let mut best_score = 0usize;
    for (idx, row) in rows.iter().take(20).enumerate() {
        let row_text = row
            .iter()
            .map(|s| lower_clean(s))
            .collect::<Vec<_>>()
            .join(" ");
        let score = TEMPLATE_HEADER_KEYWORDS
            .iter()
            .filter(|kw| row_text.contains(*kw))
            .count();
        if score > best_score {
            best_score = score;
            best_row = idx + 1;
        }
    }
    if best_score >= 2 {
        ("template".to_string(), best_row)
    } else {
        ("simple".to_string(), 1)
    }
}

fn process_simple(rows: &[Vec<String>]) -> Result<Vec<TestCase>> {
    if rows.is_empty() {
        return Ok(Vec::new());
    }
    let headers: Vec<String> = rows[0].iter().map(|h| h.trim().to_string()).collect();
    for required in SIMPLE_HEADERS {
        if !headers.iter().any(|h| h == required) {
            return Err(CaseMapperError::InvalidInput(format!(
                "Excel 文件表头不正确，缺少以下列：{required}\n要求的表头：{SIMPLE_HEADERS:?}\n实际的表头：{headers:?}"
            )));
        }
    }
    let index: HashMap<&str, usize> = headers
        .iter()
        .enumerate()
        .map(|(i, h)| (h.as_str(), i))
        .collect();
    let get = |row: &[String], key: &str| -> String {
        index
            .get(key)
            .and_then(|i| row.get(*i))
            .map(|s| s.trim().to_string())
            .unwrap_or_default()
    };

    let mut cases = Vec::new();
    for row in rows.iter().skip(1) {
        let module = get(row, "模块名称");
        let submodule = get(row, "子模块");
        let title = get(row, "用例标题");
        let precondition = get(row, "预置条件");
        let steps_str = get(row, "测试步骤");
        let expected = get(row, "预期结果");
        let priority = get(row, "优先级");
        if module.is_empty() || title.is_empty() {
            continue;
        }
        let steps = parse_steps(&steps_str);
        let tc = TestCase {
            模块标题: module,
            所属模块: submodule,
            用例标题: title,
            前置条件: precondition,
            测试步骤: steps.join("\n"),
            预期结果: expected,
            优先级: if priority.is_empty() { "中".to_string() } else { priority },
            ..Default::default()
        };
        cases.push(tc);
        if cases.len() > MAX_TEST_CASES {
            return Err(CaseMapperError::InvalidInput(format!(
                "测试用例数量过多（超过 {MAX_TEST_CASES} 个），最大支持 {MAX_TEST_CASES} 个"
            )));
        }
    }
    Ok(cases)
}

fn process_template(rows: &[Vec<String>], header_row: usize) -> Result<Vec<TestCase>> {
    if header_row == 0 || header_row > rows.len() {
        return Ok(Vec::new());
    }
    let headers: Vec<String> = rows[header_row - 1].iter().map(|h| h.trim().to_string()).collect();
    let cleaned: Vec<String> = headers.iter().map(|h| lower_clean(h)).collect();
    let find_col = |keywords: &[&str], excludes: &[&str]| -> Option<usize> {
        for (i, col) in cleaned.iter().enumerate() {
            if excludes.iter().any(|ex| col.contains(*ex)) {
                continue;
            }
            if keywords.iter().any(|kw| col.contains(*kw)) {
                return Some(i);
            }
        }
        None
    };

    let rd_id_col = find_col(
        &["rd id", "rd_id", "需求id", "需求编号", "fsr", "tsr", "requirement id"],
        &["customer reqid", "customer_reqid", "客户需求", "cust reqid"],
    )
    .or_else(|| {
        find_col(
            &["test case id", "testcase id", "testcaseid", "case id", "case-id", "case no", "测试caseid", "用例id", "用例编号", "用例序号", "序号"],
            &["auto", "customer"],
        )
    });
    let priority_col = find_col(
        &["case_priority", "case priority", "priority", "优先级", "用例优先级", "重要级"],
        &[],
    );
    let precondition_col = find_col(
        &["pre-condition", "precondition", "前置条件", "前提条件", "预置条件", "prerequisite"],
        &[],
    );
    let steps_col = find_col(
        &["test steps", "test_steps", "测试步骤", "操作步骤", "执行步骤", "步骤", "test procedure"],
        &[],
    );
    let expected_col = find_col(
        &["expected result", "expected_result", "期望结果", "预期结果", "expected results", "预期输出"],
        &[],
    );
    let test_goal_col = find_col(
        &["test goal", "test_goal", "测试目的", "测试目标", "test objective", "test purpose"],
        &[],
    );

    let value = |row: &[String], col: Option<usize>| -> String {
        col.and_then(|i| row.get(i))
            .map(|s| s.trim().to_string())
            .unwrap_or_default()
    };

    let mut cases = Vec::new();
    for row in rows.iter().skip(header_row) {
        let rd_id = value(row, rd_id_col);
        let (module, submodule) = parse_rd_id(&rd_id);
        if module.is_empty() {
            continue;
        }
        let priority = value(row, priority_col);
        let precondition = value(row, precondition_col);
        let steps = value(row, steps_col);
        let expected = value(row, expected_col);
        let test_goal = value(row, test_goal_col);
        let title = if test_goal.is_empty() {
            format!("{module}-{submodule}")
        } else {
            test_goal
        };
        if title.is_empty() {
            continue;
        }
        cases.push(TestCase {
            模块标题: module,
            所属模块: submodule,
            用例标题: title,
            前置条件: precondition,
            测试步骤: steps,
            预期结果: expected,
            优先级: normalize_priority(&priority),
            ..Default::default()
        });
        if cases.len() > MAX_TEST_CASES {
            return Err(CaseMapperError::InvalidInput(format!(
                "测试用例数量过多（超过 {MAX_TEST_CASES} 个），最大支持 {MAX_TEST_CASES} 个"
            )));
        }
    }
    Ok(cases)
}

fn parse_rd_id(rd_id: &str) -> (String, String) {
    if rd_id.is_empty() {
        return (String::new(), String::new());
    }
    if let Some((left, right)) = rd_id.split_once('-') {
        (left.trim().to_string(), right.trim().to_string())
    } else {
        (rd_id.trim().to_string(), String::new())
    }
}

fn normalize_priority(priority: &str) -> String {
    if priority.is_empty() {
        return "中".to_string();
    }
    match priority.trim().to_lowercase().as_str() {
        "p0" | "critical" | "高" => "高".to_string(),
        "p1" | "high" | "中高" => "中高".to_string(),
        "p2" | "medium" | "中" => "中".to_string(),
        "p2l" | "中低" => "中低".to_string(),
        "p3" | "low" | "低" => "低".to_string(),
        _ => priority.to_string(),
    }
}

fn parse_steps(steps: &str) -> Vec<String> {
    let mut out = Vec::new();
    for line in steps.split('\n') {
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        out.push(remove_step_number(line));
    }
    out
}

fn remove_step_number(text: &str) -> String {
    // 1. / 1、 / 1)
    let mut result = text.to_string();
    if let Some(rest) = strip_numbered_prefix(&result) {
        result = rest;
    } else {
        // 步骤1：/ Step 1:
        for prefix in ["步骤", "Step", "step"] {
            if let Some(rest) = result.strip_prefix(prefix) {
                let trimmed = rest.trim_start();
                let digits: String = trimmed.chars().take_while(|c| c.is_ascii_digit()).collect();
                if !digits.is_empty() {
                    let after = trimmed[digits.len()..].trim_start();
                    if let Some(after) = after.strip_prefix('：').or_else(|| after.strip_prefix(':')) {
                        result = after.trim().to_string();
                        break;
                    }
                }
            }
        }
    }
    result.trim().to_string()
}

fn strip_numbered_prefix(text: &str) -> Option<String> {
    let trimmed = text.trim_start();
    let digits_len = trimmed.chars().take_while(|c| c.is_ascii_digit()).count();
    if digits_len == 0 {
        return None;
    }
    let rest = &trimmed[digits_len..];
    if let Some(after) = rest.strip_prefix('.').or_else(|| rest.strip_prefix(')')).or_else(|| rest.strip_prefix('、')) {
        Some(after.trim_start().to_string())
    } else {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_rd_id_into_module_and_submodule() {
        assert_eq!(parse_rd_id("座椅-基本功能点"), ("座椅".to_string(), "基本功能点".to_string()));
        assert_eq!(parse_rd_id("模块"), ("模块".to_string(), String::new()));
    }

    #[test]
    fn normalizes_priorities() {
        assert_eq!(normalize_priority("P0"), "高");
        assert_eq!(normalize_priority("P2"), "中");
        assert_eq!(normalize_priority("P3"), "低");
    }

    #[test]
    fn removes_step_numbers() {
        assert_eq!(remove_step_number("1. 打开车门"), "打开车门");
        assert_eq!(remove_step_number("步骤1：打开车门"), "打开车门");
    }
}