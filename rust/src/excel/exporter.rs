use std::path::Path;

use regex::Regex;
use umya_spreadsheet::structs::{
    BorderStyleValues, Font, HorizontalAlignmentValues, VerticalAlignmentValues,
};

use crate::error::{CaseMapperError, Result};
use crate::model::{TestCase, MAX_TEST_CASES};

const TEMPLATE_XLSX: &[u8] = include_bytes!("../../assets/template.xlsx");
const MAX_CELL_CONTENT_LENGTH: usize = 32000;

const DESIGN_METHOD: &str = "Scenario Method/场景法";
const TEST_METHOD: &str = "Requirements-based test";
const TEST_ENVIRONMENT: &str = "Bench/台架";

/// 字段 -> 关键词（按优先级排序，与 Python v1 保持一致）。
fn column_keywords() -> Vec<(&'static str, Vec<&'static str>)> {
    vec![
        ("test_case_id", vec!["test case id", "testcase id", "testcaseid", "test_case_id", "case id", "case-id", "case no", "case_no", "测试caseid", "用例id", "用例编号", "用例序号", "序号", "编号", "tc id", "tc-id"]),
        ("customer_req_id", vec!["customer reqid", "customer req id", "customer_req_id", "客户需求id", "客户需求编号", "cust reqid", "cr id", "cr-id"]),
        ("rd_id", vec!["rd id/", "rd id（", "rd id", "rd_id", "需求id", "需求编号", "fsr/tsr", "fsr（", "tsr）", "fsr id", "tsr id", "requirement id", "需求id/"]),
        ("priority", vec!["case_priority", "case priority", "case-priority", "priority", "优先级", "用例优先级", "case priority level", "重要级"]),
        ("design_method", vec!["design method", "design_method", "设计方法", "设计方式", "用例设计方法", "design methodology"]),
        ("test_method", vec!["test method", "test_method", "测试方法", "测试方式", "测试类型", "test type", "test approach"]),
        ("test_environment", vec!["test environment", "test_environment", "测试环境", "环境", "测试环境类型", "test env"]),
        ("test_goal", vec!["test goal", "test_goal", "测试目的", "测试目标", "测试意图", "test objective", "test purpose", "objective"]),
        ("precondition", vec!["pre-condition", "precondition", "pre condition", "前置条件", "前提条件", "预置条件", "前提", "前置", "pre-conditions", "prerequisite"]),
        ("test_steps", vec!["test steps", "test_steps", "测试步骤", "操作步骤", "测试流程", "执行步骤", "步骤", "test procedure", "procedures", "step"]),
        ("expected_result", vec!["expected result", "expected_result", "期望结果", "预期结果", "期待结果", "expected results", "预期输出"]),
        ("post_condition", vec!["post condition", "post_condition", "后置条件", "结束后条件", "清理条件", "post-condition", "post-conditions"]),
        ("auto_test_id", vec!["auto_test id", "auto test id", "auto_test_id", "autotestid", "自动化id", "自动化用例id", "auto id", "automation id", "atp id"]),
        ("init_test_sequences", vec!["init test sequences", "init_test_sequences", "初始化序列", "初始序列", "init sequences", "初始化步骤"]),
        ("action_test_sequences", vec!["action test sequences", "action_test_sequences", "动作序列", "操作序列", "执行序列", "action sequences", "action steps"]),
        ("expected_test_sequences", vec!["expected test sequences", "expected_test_sequences", "期望序列", "预期序列", "expected sequences", "验证序列"]),
        ("auto_test_selected", vec!["auto_test selected", "auto test selected", "auto_test_selected", "autotest selected", "自动化选择", "自动化标记", "auto selected", "automation selected"]),
        ("selected", vec!["selected", "选择", "已选择", "是否选择", "is selected"]),
        ("test_result", vec!["test result", "test_result", "测试结果", "执行结果", "运行结果", "result", "results", "pass/fail"]),
        ("actual_result", vec!["actual result", "actual_result", "实际结果", "真实结果", "实测结果", "实际输出", "actual results"]),
        ("executions", vec!["executions", "execution count", "执行次数", "运行次数", "执行计数", "run count", "exec count"]),
        ("probability", vec!["probability", "probability of occurrence", "发生概率", "概率", "出现概率", "风险概率", "likelihood"]),
        ("pr_no", vec!["pr no", "pr no.", "pr_no", "pr编号", "bug编号", "bug no", "bug no.", "defect id", "缺陷编号", "缺陷id", "issue id", "问题编号"]),
        ("test_log", vec!["test log", "test_log", "测试日志", "执行日志", "test logs"]),
        ("sw_version", vec!["sw version", "sw_version", "软件版本", "software version", "soft version", "软件版本号", "sw ver"]),
        ("hw_version", vec!["hw version", "hw_version", "硬件版本", "hardware version", "hard version", "硬件版本号", "hw ver"]),
        ("tester", vec!["tester", "测试人员", "测试者", "执行人", "执行人员", "测试工程师", "tested by", "执行者", "qa engineer", "qa tester"]),
        ("test_date", vec!["test date", "test_date", "测试日期", "执行日期", "测试时间", "执行时间", "tested date", "test time"]),
        ("remark", vec!["remark", "remarks", "备注", "注释", "说明", "comment", "comments", "notes", "附加说明"]),
    ]
}


fn normalize_header(value: &str) -> String {
    value
        .to_lowercase()
        .replace('\n', " ")
        .replace('（', "(")
        .replace('）', ")")
        .replace('\u{3000}', " ")
        .replace('：', ":")
}

fn escape_formula(value: &str) -> String {
    if value.is_empty() {
        return String::new();
    }
    let stripped = value.trim_start();
    if let Some(first) = stripped.chars().next() {
        if matches!(first, '=' | '+' | '-' | '@' | '|') {
            return format!("'{value}");
        }
    }
    value.to_string()
}

fn truncate_content(content: &str, max_length: usize) -> String {
    if content.is_empty() {
        return String::new();
    }
    if content.chars().count() <= max_length {
        return content.to_string();
    }
    let keep: String = content.chars().take(max_length - 50).collect();
    format!("{keep}\n...(内容已截断)")
}

fn priority_to_p(priority: &str) -> String {
    match priority {
        "高" => "P0".to_string(),
        "中高" => "P1".to_string(),
        "中" => "P2".to_string(),
        "中低" => "P2L".to_string(),
        "低" => "P3".to_string(),
        "" => "P2".to_string(),
        other => other.to_string(),
    }
}

fn extract_test_goal(title: &str) -> String {
    if title.is_empty() {
        return String::new();
    }
    if let Some(part) = title.split('；').next() {
        if part.len() < title.len() {
            return part.to_string();
        }
    }
    if let Some(part) = title.split(';').next() {
        if part.len() < title.len() {
            return part.to_string();
        }
    }
    let chars: Vec<char> = title.chars().collect();
    if chars.len() > 20 {
        format!("{}...", chars[..20].iter().collect::<String>())
    } else {
        title.to_string()
    }
}

/// 用标准模板导出 Excel。
pub fn export_excel(
    cases: &[TestCase],
    output: &Path,
    template: Option<&Path>,
) -> Result<()> {
    if cases.len() > MAX_TEST_CASES {
        return Err(CaseMapperError::InvalidInput(format!(
            "测试用例数量过多（{} 个），最大支持 {} 个",
            cases.len(),
            MAX_TEST_CASES
        )));
    }
    let ext = output
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e.to_ascii_lowercase())
        .unwrap_or_default();
    if ext != "xlsx" && ext != "xls" {
        return Err(CaseMapperError::InvalidInput(format!(
            "输出文件必须是 Excel 格式（.xlsx 或 .xls），当前扩展名: .{ext}"
        )));
    }

    let mut book = load_template(template)?;
    let ws = book.get_sheet_mut(&0).ok_or_else(|| {
        CaseMapperError::Excel("模板文件中没有工作表".to_string())
    })?;

    let max_row = ws.get_highest_row();
    let max_col = ws.get_highest_column().min(200).max(1);

    // 1. 检测表头行（扫描前20行，取得分最高且 >=2 的行，平分取后者）
    let keywords = column_keywords();
    let mut best_row = 0u32;
    let mut best_score = 0usize;
    for row in 1..=max_row.min(20) {
        let mut score = 0usize;
        for col in 1..=max_col {
            let raw = ws.get_cell_value((col, row)).get_value().to_string();
            let header = normalize_header(&raw);
            if header.trim().is_empty() {
                continue;
            }
            if keywords
                .iter()
                .any(|(_, kws)| kws.iter().any(|kw| header.contains(kw)))
            {
                score += 1;
            }
        }
        if score >= 2 && score >= best_score {
            best_score = score;
            best_row = row;
        }
    }

    // 2. 解析列映射（优先字段优先，跳过已占用列并应用冲突规则）
    let mut columns: Vec<(&str, Option<usize>)> = Vec::new();
    if best_row == 0 {
        // 回退默认列定义（0-based 索引）
        let defaults = [
            ("test_case_id", 0),
            ("customer_req_id", 1),
            ("rd_id", 2),
            ("priority", 3),
            ("design_method", 4),
            ("test_method", 5),
            ("test_environment", 6),
            ("test_goal", 7),
            ("precondition", 8),
            ("test_steps", 9),
            ("expected_result", 10),
            ("post_condition", 11),
            ("auto_test_id", 12),
            ("init_test_sequences", 13),
            ("action_test_sequences", 14),
            ("expected_test_sequences", 15),
            ("auto_test_selected", 16),
            ("selected", 17),
            ("test_result", 18),
            ("actual_result", 19),
            ("executions", 20),
            ("probability", 21),
            ("pr_no", 22),
            ("test_log", 23),
            ("sw_version", 24),
            ("hw_version", 25),
            ("tester", 26),
            ("test_date", 27),
            ("remark", 28),
        ];
        columns = defaults.iter().map(|(f, c)| (*f, Some(*c))).collect();
    } else {
        let priority_fields = ["customer_req_id", "rd_id", "test_case_id", "priority"];
        let ordered: Vec<&str> = priority_fields
            .iter()
            .copied()
            .chain(
                keywords
                    .iter()
                    .map(|(f, _)| *f)
                    .filter(|f| !priority_fields.contains(f)),
            )
            .collect();
        let mut used: Vec<usize> = Vec::new();
        for field in ordered {
            let Some((_, kws)) = keywords.iter().find(|(f, _)| *f == field) else {
                continue;
            };
            let mut found: Option<usize> = None;
            'cols: for col in 1..=max_col {
                if used.contains(&(col as usize)) {
                    continue;
                }
                let raw = ws.get_cell_value((col, best_row)).get_value().to_string();
                let header = normalize_header(&raw);
                for kw in kws {
                    if header.contains(kw) {
                        let conflict = match field {
                            "rd_id" => ["customer reqid", "customer_reqid", "客户需求", "cust reqid"]
                                .iter()
                                .any(|x| header.contains(x)),
                            "test_case_id" => header.contains("auto")
                                || ["pr ", "pr no", "pr编号", "需求", "缺陷", "bug", "issue", "cr ", "cr-"]
                                    .iter()
                                    .any(|x| header.contains(x)),
                            "selected" => header.contains("auto"),
                            "test_result" => header.contains("actual") || header.contains("expected"),
                            "test_steps" => header.contains("action"),
                            _ => false,
                        };
                        if conflict {
                            continue;
                        }
                        found = Some((col - 1) as usize);
                        used.push(col as usize);
                        break 'cols;
                    }
                }
            }
            columns.push((field, found));
        }
    }

    let col_of = |name: &str| -> Option<usize> {
        columns.iter().find(|(f, _)| *f == name).and_then(|(_, c)| *c)
    };

    // 3. 清空数据起始行及其下方所有旧内容。
    // 不用 umya 的 remove_row：2.3.3 在调整批注 VML 锚点与条件格式范围时存在
    // 无符号下溢 panic。改为逐格清空，保留模板既有样式、批注、数据验证与条件格式。
    let start_row: u32 = if best_row > 0 { best_row + 1 } else { 9 };
    if max_row >= start_row {
        for row in start_row..=max_row {
            for col in 1..=max_col {
                let cell_value = ws.get_cell_value((col, row));
                if cell_value.is_formula()
                    || !cell_value.get_value().trim().is_empty()
                {
                    ws.get_cell_mut((col, row)).set_blank();
                }
            }
        }
    }

    // 4. 写入统计信息（前8行，关键词精确匹配或前缀匹配）
    let total_cases = cases.len() as f64;
    for row in 1..=7u32 {
        for col in 1..=19u32 {
            let value = ws.get_cell_value((col, row)).get_value().to_lowercase();
            let value = value.trim();
            let matched = value == "total case"
                || value == "total req"
                || value == "selected case"
                || value == "selected req";
            if matched {
                let target_col = (col + 1).min(20);
                let target_cell = ws.get_cell_value((target_col, row));
                let target_is_formula = target_cell.is_formula()
                    || target_cell.get_value().starts_with('=');
                if !target_is_formula {
                    ws.get_cell_mut((target_col, row)).set_value_number(total_cases);
                }
            }
            if value.contains("test rate") || value.contains("pass rate") {
                let target_col = (col + 1).min(20);
                let target_cell = ws.get_cell_value((target_col, row));
                let target_is_formula = target_cell.is_formula()
                    || target_cell.get_value().starts_with('=');
                if !target_is_formula {
                    ws.get_cell_mut((target_col, row)).set_value_number(100);
                }
            }
        }
    }

    // 5. 写入测试用例
    for (idx, case) in cases.iter().enumerate() {
        let row = start_row + idx as u32;
        write_field(ws, row, col_of("test_case_id"), (idx + 1) as f64);
        let rd_id = if !case.模块标题.is_empty() && !case.所属模块.is_empty() {
            format!("{}-{}", case.模块标题, case.所属模块)
        } else {
            case.模块标题.clone()
        };
        write_str(ws, row, col_of("rd_id"), &escape_formula(&rd_id));
        write_str(ws, row, col_of("priority"), &escape_formula(&priority_to_p(&case.优先级)));
        write_str(ws, row, col_of("design_method"), DESIGN_METHOD);
        write_str(ws, row, col_of("test_method"), TEST_METHOD);
        write_str(ws, row, col_of("test_environment"), TEST_ENVIRONMENT);
        let goal = if case.用例标题.is_empty() { &case.模块标题 } else { &case.用例标题 };
        write_str(ws, row, col_of("test_goal"), &escape_formula(&extract_test_goal(goal)));
        write_str(ws, row, col_of("precondition"), &escape_formula(&truncate_content(&case.前置条件, MAX_CELL_CONTENT_LENGTH)));
        write_str(ws, row, col_of("test_steps"), &escape_formula(&truncate_content(&case.测试步骤, MAX_CELL_CONTENT_LENGTH)));
        write_str(ws, row, col_of("expected_result"), &escape_formula(&truncate_content(&case.预期结果, MAX_CELL_CONTENT_LENGTH)));
        if !case.备注.is_empty() {
            write_str(ws, row, col_of("remark"), &escape_formula(&truncate_content(&case.备注, MAX_CELL_CONTENT_LENGTH)));
        }
        if let Some(col) = col_of("selected") {
            ws.get_cell_mut((col as u32 + 1, row)).set_value_number(1);
        }
    }

    // 6. 更新公式范围
    let end_row = if total_cases == 0.0 {
        start_row
    } else {
        start_row + cases.len() as u32 - 1
    };
    update_formula_ranges(ws, start_row, end_row);

    // 7. 样式应用到新增行
    let used_max_col = columns
        .iter()
        .filter_map(|(_, c)| *c)
        .max()
        .map(|v| v as u32 + 1)
        .unwrap_or(29)
        .max(max_col.min(29));
    apply_styles(ws, start_row, cases.len() as u32, used_max_col);

    // 8. 保存
    umya_spreadsheet::writer::xlsx::write(&book, output)
        .map_err(|e| CaseMapperError::Excel(format!("保存文件失败，请检查路径权限和磁盘空间: {e}")))?;
    Ok(())
}

fn load_template(template: Option<&Path>) -> Result<umya_spreadsheet::Spreadsheet> {
    if let Some(path) = template {
        return umya_spreadsheet::reader::xlsx::read(path)
            .map_err(|e| CaseMapperError::Excel(format!("无法加载模板文件，可能已损坏: {e}")));
    }
    let mut cursor = std::io::Cursor::new(TEMPLATE_XLSX);
    umya_spreadsheet::reader::xlsx::read_reader(&mut cursor, true)
        .map_err(|e| CaseMapperError::Excel(format!("无法加载模板文件，可能已损坏: {e}")))
}

fn write_str(ws: &mut umya_spreadsheet::Worksheet, row: u32, col: Option<usize>, value: &str) {
    if let Some(col) = col {
        if value.is_empty() {
            return;
        }
        ws.get_cell_mut((col as u32 + 1, row)).set_value(value);
    }
}

fn write_field(ws: &mut umya_spreadsheet::Worksheet, row: u32, col: Option<usize>, value: f64) {
    if let Some(col) = col {
        ws.get_cell_mut((col as u32 + 1, row)).set_value_number(value);
    }
}

fn update_formula_ranges(ws: &mut umya_spreadsheet::Worksheet, start_row: u32, end_row: u32) {
    let counta = Regex::new(r"COUNTA\((\$?[A-Z]+)\$?\d+:(\$?[A-Z]+)\$?\d+\)").unwrap();
    let countif = Regex::new(
        r#"COUNTIF\((\$?[A-Z]+)\$?\d+:(\$?[A-Z]+)\$?\d+(,\s*"[^"]*")\)"#,
    )
    .unwrap();
    let max_row = ws.get_highest_row().min(8);
    for row in 1..=max_row {
        for col in 1..=29u32 {
            let cell_value = ws.get_cell_value((col, row));
            if !cell_value.is_formula() {
                continue;
            }
            // umya-spreadsheet 的公式文本不带前导 '='（XML <f> 内即裸公式），
            // 写回时同样直接写公式文本，因此这里不做 starts_with('=') 过滤。
            let formula = cell_value.get_formula().to_string();
            let new_formula = counta
                .replace_all(&formula, |caps: &regex::Captures| {
                    format!("COUNTA({}${start_row}:{}${end_row})", &caps[1], &caps[2])
                })
                .into_owned();
            let new_formula = countif
                .replace_all(&new_formula, |caps: &regex::Captures| {
                    format!(
                        "COUNTIF({}${start_row}:{}${end_row}{})",
                        &caps[1], &caps[2], &caps[3]
                    )
                })
                .into_owned();
            if new_formula != formula {
                ws.get_cell_mut((col, row)).set_formula(new_formula);
            }
        }
    }
}

fn apply_styles(ws: &mut umya_spreadsheet::Worksheet, start_row: u32, count: u32, max_col: u32) {
    if count == 0 || max_col == 0 {
        return;
    }

    let mut cell_font = Font::default();
    cell_font.set_size(11.0);

    // 边框 / 对齐 / 字体（仅对有内容的单元格设置字体，与 Python 一致）
    for row in start_row..start_row + count {
        for col in 1..=max_col {
            let cell = ws.get_cell_mut((col, row));
            let has_content = !cell
                .get_cell_value()
                .get_value()
                .trim()
                .is_empty();
            {
                let style = cell.get_style_mut();
                style.get_alignment_mut().set_wrap_text(true);
                style
                    .get_alignment_mut()
                    .set_vertical(VerticalAlignmentValues::Top);
                style
                    .get_alignment_mut()
                    .set_horizontal(HorizontalAlignmentValues::Left);
                let borders = style.get_borders_mut();
                borders.get_left_mut().set_style(BorderStyleValues::Thin);
                borders.get_right_mut().set_style(BorderStyleValues::Thin);
                borders.get_top_mut().set_style(BorderStyleValues::Thin);
                borders.get_bottom_mut().set_style(BorderStyleValues::Thin);
            }
            if has_content {
                cell.get_style_mut().set_font(cell_font.clone());
            }
        }
    }

    // 行高：按列宽与字符宽度估算（与 Python _auto_adjust_row_height 一致）
    let col_widths: Vec<f64> = (1..=max_col)
        .map(|col| {
            ws.get_column_dimension_by_number(&col)
                .map(|c| *c.get_width())
                .filter(|w| *w > 0.0)
                .unwrap_or(15.0)
        })
        .collect();
    for row in start_row..start_row + count {
        let mut max_lines = 1.0_f64;
        for col in 1..=max_col {
            let text = ws.get_cell_value((col, row)).get_value().to_string();
            if text.is_empty() {
                continue;
            }
            let col_width = col_widths[(col - 1) as usize];
            let lines = display_lines(&text, col_width);
            if lines > max_lines {
                max_lines = lines;
            }
        }
        let height = (max_lines * 18.0 + 5.0).clamp(20.0, 500.0);
        ws.get_row_dimension_mut(&row).set_height(height);
    }
}

/// 计算内容在指定列宽下的显示行数（与 Python `_calculate_display_lines` 一致）。
fn display_lines(content: &str, col_width: f64) -> f64 {
    if content.is_empty() {
        return 1.0;
    }
    let mut total = 0.0_f64;
    for paragraph in content.split('\n') {
        if paragraph.trim().is_empty() {
            total += 1.0;
            continue;
        }
        total += paragraph_lines(paragraph, col_width);
    }
    total.max(1.0)
}

fn paragraph_lines(paragraph: &str, col_width: f64) -> f64 {
    if paragraph.is_empty() {
        return 1.0;
    }
    let max_line_width = (col_width * 0.9).max(5.0);
    let mut current_width = 0.0_f64;
    let mut line_count = 1.0_f64;
    for ch in paragraph.chars() {
        let char_width = if (ch as u32) > 127 { 2.0 } else { 1.0 };
        if current_width + char_width > max_line_width && current_width > 0.0 {
            line_count += 1.0;
            current_width = char_width;
        } else {
            current_width += char_width;
        }
    }
    line_count.max(1.0)
}

/// 导出 JSON（字段名与 Python v1 完全一致，UTF-8 不转义中文）。
pub fn export_json(cases: &[TestCase], output: &Path) -> Result<()> {
    let ext = output
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e.to_ascii_lowercase())
        .unwrap_or_default();
    if ext != "json" {
        return Err(CaseMapperError::InvalidInput(format!(
            "输出文件必须是 JSON 格式（.json），当前扩展名: .{ext}"
        )));
    }
    let data = serde_json::to_string_pretty(cases)
        .map_err(|e| CaseMapperError::Json(format!("JSON 序列化失败: {e}")))?;
    std::fs::write(output, data)?;
    Ok(())
}