# CaseMapper v2（Rust 重构版）

将思维导图（XMind / MindMaster EMMX / MindManager MMAP）或 Excel 中的测试用例转换为标准 Excel 测试用例模板或 JSON 的命令行工具。功能契约与 Python v1（`main.py`）保持一致，使用 Rust 重写并生成单文件可执行程序。

## 特性

- **多格式输入**：`.xmind`、`.emmx`、`.mmap`、`.xlsx`、`.xls`
- **输出**：标准 Excel 模板 `.xlsx`（自带内置模板，可用 `--template` 覆盖）或 `.json`
- **模板自适应**：自动扫描前 20 行定位表头、按关键词匹配 29 个字段列并保留模板批注/数据验证/条件格式
- **安全防护**：ZIP 炸弹与解压体积上限、路径穿越校验、XXE 实体声明拒绝、公式注入转义
- **单一可执行文件**：release 版约 5 MB，无需 Python 运行时

## 构建

```bash
cd rust
cargo build --release
# 产物：target/release/casemapper.exe
```

> 在 GNU 工具链（`x86_64-pc-windows-gnu`）下建议使用纯 ASCII 的 `CARGO_TARGET_DIR`，
> 避免链接器在中文路径下无法找到中间产物。

## 使用

```bash
# MindMaster EMMX → 标准 Excel 模板
casemapper test/座椅.emmx output.xlsx

# 任意输入 → JSON
casemapper test/座椅.emmx output.json

# 仅解析并打印摘要（不写文件）
casemapper test/座椅.emmx

# 指定自定义模板
casemapper test/座椅.emmx output.xlsx --template 标准模板/标准用例模板.xlsx

# 查看版本与帮助
casemapper --version
casemapper --help
```

## 命令行参数

| 参数 | 说明 |
|------|------|
| `<INPUT>` | 输入文件（`.xmind` / `.emmx` / `.mmap` / `.xlsx` / `.xls`） |
| `[OUTPUT]` | 输出文件（`.xlsx` 或 `.json`）；省略时仅解析并打印摘要 |
| `-t, --template <TEMPLATE>` | 自定义 Excel 模板（仅导出 `.xlsx` 时生效） |
| `--dry-run` | 仅解析，不写文件 |
| `-V, --version` | 显示版本 |
| `-h, --help` | 显示帮助 |

## 与 Python v1 的兼容性

已使用样例逐字段比对验证（差异为 0）：

| 场景 | Python v1 | Rust v2 |
|------|-----------|---------|
| `test/座椅.emmx` → JSON | 87 条 | 87 条，逐字段一致 |
| `test/座椅.emmx` → XLSX → JSON | 87 条 | 87 条，逐字段一致 |
| `test/座椅.xlsx` → JSON | 87 条 | 87 条，逐字段一致 |
| `test/电源管理-T1N - 副本.emmx` → JSON | 703 条 | 703 条，逐字段一致 |

说明：

- JSON 字段名与文本格式（编号、`\n` 分隔、保留小数、行尾空格处理）与 v1 完全一致。
- 导出 Excel 的统计公式范围（`COUNTA` / `COUNTIF`）、列映射、样式（细边框、自动换行、行高估算）与 v1 一致。
- **差异**：v2 为纯命令行程序，不包含 Python v1 的 PySide6 图形界面、全局热键与剪贴板监控；
  GUI 功能请使用 v1 的可执行文件。

## 测试

```bash
cd rust
cargo test
```

覆盖：模型树提取与编号格式化、EMMX 解析、Excel 导入（简单/模板格式、优先级与步骤编号归一化）、
EMMX→JSON/XLSX 端到端转换与往返导入、错误路径。

## 项目结构

```
rust/
├── Cargo.toml
├── Cargo.lock
├── assets/
│   └── template.xlsx          # 内置标准用例模板
├── src/
│   ├── main.rs                # CLI 入口（clap）
│   ├── lib.rs                 # 公共 API（parse_file / convert_file）
│   ├── error.rs               # 统一错误类型
│   ├── model.rs               # TestCase / TreeNode / 路径提取
│   ├── security.rs            # ZIP 安全读取、XXE 拒绝
│   ├── parsers/
│   │   ├── mod.rs             # XML 辅助函数
│   │   ├── emmx.rs            # MindMaster EMMX
│   │   ├── xmind.rs           # XMind 8+ / 旧版
│   │   └── mmap.rs            # MindManager MMAP
│   └── excel/
│       ├── importer.rs        # Excel 导入（calamine）
│       └── exporter.rs        # 模板填充导出（umya-spreadsheet）
└── tests/
    └── integration.rs         # 端到端集成测试
```

## 许可

MIT（与仓库根目录 `LICENSE` 一致）