//! CaseMapper v2 — Rust 重构版命令行入口。

use std::path::PathBuf;
use std::process::ExitCode;

use clap::Parser;
use casemapper::{convert_file, supported_input_formats, supported_output_formats};

#[derive(Parser, Debug)]
#[command(
    name = "casemapper",
    version,
    about = "CaseMapper v2 (Rust) - 将思维导图/Excel 测试用例转换为标准 Excel 模板或 JSON",
    long_about = None,
)]
struct Cli {
    /// 输入文件（.xmind / .emmx / .mmap / .xlsx / .xls）
    input: PathBuf,

    /// 输出文件（.xlsx 或 .json）；省略时仅解析并打印摘要
    output: Option<PathBuf>,

    /// 自定义 Excel 模板（仅导出 .xlsx 时有效）
    #[arg(long, short = 't', value_name = "TEMPLATE")]
    template: Option<PathBuf>,

    /// 仅显示解析结果，不写文件
    #[arg(long)]
    dry_run: bool,
}

fn print_summary(cases: &[casemapper::TestCase]) {
    println!("共解析到 {} 个测试用例", cases.len());
    let mut modules: Vec<(String, Vec<(String, usize)>)> = Vec::new();
    for case in cases {
        let module_idx = modules
            .iter()
            .position(|(m, _)| *m == case.模块标题)
            .unwrap_or_else(|| {
                modules.push((case.模块标题.clone(), Vec::new()));
                modules.len() - 1
            });
        let submodules = &mut modules[module_idx].1;
        match submodules.iter_mut().find(|(s, _)| *s == case.所属模块) {
            Some((_, count)) => *count += 1,
            None => submodules.push((case.所属模块.clone(), 1)),
        }
    }
    for (module, submodules) in modules {
        println!("  - {}", if module.is_empty() { "(无模块)" } else { &module });
        for (submodule, count) in submodules {
            println!("    - {}: {} 个用例", submodule, count);
        }
    }
}

fn run(cli: Cli) -> casemapper::Result<()> {
    if !cli.input.exists() {
        return Err(casemapper::CaseMapperError::InvalidInput(format!(
            "文件不存在: {}",
            cli.input.display()
        )));
    }
    let output = if cli.dry_run { None } else { cli.output.as_deref() };
    let cases = convert_file(&cli.input, output, cli.template.as_deref())?;
    println!("成功解析 {} 个测试用例", cases.len());
    print_summary(&cases);
    if let Some(out) = output {
        println!("文件已保存: {}", out.display());
    } else if cli.output.is_some() {
        println!("（--dry-run 已启用，未写入输出文件）");
    }
    Ok(())
}

fn main() -> ExitCode {
    let cli = Cli::parse();
    if let Err(err) = run(cli) {
        eprintln!("错误: {err}");
        return ExitCode::FAILURE;
    }
    let _ = (supported_input_formats(), supported_output_formats());
    ExitCode::SUCCESS
}