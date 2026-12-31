//! CaseMapper v2 — Rust 重构版核心库。
//!
//! 保持与 Python v1 的功能契约：从 XMind / MindMaster EMMX / MindManager MMAP
//! 或 Excel 读取测试用例，沿"根到叶路径"提取用例并导出标准 Excel 模板或 JSON。

pub mod error;
pub mod excel;
pub mod model;
pub mod parsers;
pub mod security;

pub use error::{CaseMapperError, Result};
pub use excel::{export_excel, export_json, import_excel};
pub use model::{extract_test_cases_from_tree, TestCase, TreeNode};

/// 返回 v2 支持的输入扩展名。
pub fn supported_input_formats() -> &'static [&'static str] {
    &[".xmind", ".emmx", ".mmap", ".xlsx", ".xls"]
}

/// 返回 v2 支持的输出扩展名。
pub fn supported_output_formats() -> &'static [&'static str] {
    &[".xlsx", ".json"]
}

/// 按扩展名解析文件为测试用例列表。
pub fn parse_file(path: &std::path::Path) -> Result<Vec<TestCase>> {
    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| format!(".{}", e.to_ascii_lowercase()))
        .unwrap_or_default();

    match ext.as_str() {
        ".emmx" => parsers::emmx::parse(path),
        ".xmind" => parsers::xmind::parse(path),
        ".mmap" => parsers::mmap::parse(path),
        ".xlsx" | ".xls" => import_excel(path),
        _ => Err(CaseMapperError::UnsupportedFormat(format!(
            "不支持的输入格式: {ext}。支持的格式: {}",
            supported_input_formats().join(", ")
        ))),
    }
}

/// 根据输出扩展名写文件（Excel 模板或 JSON）。
pub fn convert_file(
    input: &std::path::Path,
    output: Option<&std::path::Path>,
    template: Option<&std::path::Path>,
) -> Result<Vec<TestCase>> {
    let cases = parse_file(input)?;
    if let Some(out) = output {
        let ext = out
            .extension()
            .and_then(|e| e.to_str())
            .map(|e| e.to_ascii_lowercase())
            .unwrap_or_default();
        match ext.as_str() {
            "xlsx" => export_excel(&cases, out, template)?,
            "json" => export_json(&cases, out)?,
            other => {
                return Err(CaseMapperError::UnsupportedFormat(format!(
                    "不支持的输出格式: .{other}。支持的格式: {}",
                    supported_output_formats().join(", ")
                )))
            }
        }
    }
    Ok(cases)
}