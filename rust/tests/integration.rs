//! 端到端集成测试：使用仓库自带样例验证 EMMX / Excel 解析与导出。

use std::path::PathBuf;

use casemapper::{convert_file, import_excel, parse_file, CaseMapperError};

fn repo_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("rust/ 应有父目录")
        .to_path_buf()
}

#[test]
fn emmx_sample_parses_87_cases_matching_v1_contract() {
    let path = repo_root().join("test").join("座椅.emmx");
    if !path.exists() {
        eprintln!("跳过：样例文件不存在 {}", path.display());
        return;
    }
    let cases = parse_file(&path).expect("解析 座椅.emmx 失败");
    assert_eq!(cases.len(), 87);

    let first = &cases[0];
    assert_eq!(first.用例编号, "TC-0001");
    assert_eq!(first.模块标题, "座椅");
    assert_eq!(first.所属模块, "基本功能点");
    assert_eq!(first.用例标题, "工作电源模式");
    assert_eq!(
        first.前置条件,
        "1.KL30 ON\n2.KL15 OFF\n2.电源电压=13.5V"
    );
    assert_eq!(
        first.测试步骤,
        "1.P档&打开主驾门，整车电源变为Comfortable\n2.调节座椅位置"
    );
    assert_eq!(first.预期结果, "2.座椅正常响应调节动作");
    assert_eq!(first.优先级, "中");
}

#[test]
fn xlsx_sample_imports_87_cases() {
    let path = repo_root().join("test").join("座椅.xlsx");
    if !path.exists() {
        eprintln!("跳过：样例文件不存在 {}", path.display());
        return;
    }
    let cases = import_excel(&path).expect("导入 座椅.xlsx 失败");
    assert_eq!(cases.len(), 87);
    assert_eq!(cases[0].模块标题, "座椅");
    assert_eq!(cases[0].所属模块, "基本功能点");
    assert_eq!(cases[0].用例标题, "工作电源模式");
}

#[test]
fn convert_emmx_to_json_and_xlsx() {
    let input = repo_root().join("test").join("座椅.emmx");
    if !input.exists() {
        eprintln!("跳过：样例文件不存在 {}", input.display());
        return;
    }
    let tmp = tempfile::tempdir().expect("创建临时目录失败");

    let json_out = tmp.path().join("out.json");
    let cases = convert_file(&input, Some(&json_out), None).expect("导出 JSON 失败");
    assert_eq!(cases.len(), 87);
    let text = std::fs::read_to_string(&json_out).unwrap();
    let parsed: Vec<serde_json::Value> = serde_json::from_str(&text).unwrap();
    assert_eq!(parsed.len(), 87);
    assert!(parsed[0].get("用例编号").is_some());
    assert!(text.contains("座椅"));

    let xlsx_out = tmp.path().join("out.xlsx");
    convert_file(&input, Some(&xlsx_out), None).expect("导出 Excel 失败");
    let meta = std::fs::metadata(&xlsx_out).expect("未生成 Excel 文件");
    assert!(meta.len() > 10_000, "导出文件过小: {}", meta.len());

    // 往返：导出后的 Excel 可被再次导入
    let roundtrip = import_excel(&xlsx_out).expect("往返导入失败");
    assert_eq!(roundtrip.len(), 87);
}

#[test]
fn rejects_unsupported_input_format() {
    let result = parse_file(std::path::Path::new("foo.txt"));
    assert!(matches!(result, Err(CaseMapperError::UnsupportedFormat(_))));
}

#[test]
fn rejects_nonexistent_file() {
    let result = parse_file(std::path::Path::new("definitely_not_exists.emmx"));
    assert!(result.is_err());
}