# CaseMapper

将思维导图（XMind / MindMaster / MindManager）中的测试用例转换为标准 Excel 测试用例表。

本仓库包含两个版本：

- **v1.0.0（Python）**：`main.py` 及同名目录，提供 GUI + CLI，发布包为 Windows onedir 可执行程序。
- **v2.0.0（Rust 重构）**：`rust/` 目录，纯命令行重构版（单文件 ~5MB，无 Python 运行时），
  与 v1 的解析/导出结果逐字段一致。构建与使用见 [`rust/README.md`](rust/README.md)。

## 功能特性

- **多格式输入**: XMind（`.xmind`）、MindMaster（`.emmx`）、MindManager（`.mmap`）、Excel（`.xlsx` / `.xls`）
- **统一输出**: 导出为标准 Excel 测试用例模板（或简单格式）
- **模板自适应**: 自动识别 Excel 模板的列结构与表头位置
- **GUI + CLI**: 图形界面（拖放、全局热键、剪贴板监控）与命令行
- **安全防护**: ZIP 炸弹检测、路径穿越校验、XXE 防护、公式注入转义

## 支持的格式

### 输入格式

| 格式 | 扩展名 | 说明 |
|------|--------|------|
| XMind | `.xmind` | XMind 8+（content.json）与旧版（content.xml） |
| MindMaster | `.emmx` | 亿图脑图 |
| MindManager | `.mmap` | MindManager（Document.xml） |
| Excel | `.xlsx`, `.xls` | 简单格式或标准模板格式 |

### 输出格式

| 格式 | 扩展名 | 说明 |
|------|--------|------|
| Excel | `.xlsx`, `.xls` | 标准测试用例表 |
| JSON | `.json` | 仅 CLI 模式（`main.py`） |

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 基本使用

```bash
# 启动图形界面
python main.py --gui

# MindMaster 转 Excel
python main.py test/座椅.emmx output.xlsx

# XMind 转 Excel
python main.py input.xmind output.xlsx

# Excel 重新格式化导出
python main.py input.xlsx output.xlsx

# 仅查看解析结果（不指定输出文件）
python main.py input.emmx

# 查看帮助
python main.py --help
```

### GUI 快捷键

- `Ctrl+Shift+T` - 呼出窗口并置顶（全局热键）
- 剪贴板监控 - 自动检测复制的 `.xmind` / `.emmx` / `.mmap` / `.xlsx` 文件路径

## 思维导图文件结构规范

工具按「从根到叶的路径」提取用例，路径末端三个节点分别对应预期结果、测试步骤、预置条件：

```
中心主题（忽略）
├── 一级节点 -> 模块
│   ├── 二级节点 -> 子模块
│   │   ├── 三级节点 -> 用例标题（可选，路径较长时生效）
│   │   │   ├── 前置条件
│   │   │   ├── 测试步骤
│   │   │   └── 预期结果
```

最短路经长度为 4：`[根节点, 前置条件, 测试步骤, 预期结果]`；路径达到 5 层及以上时，倒数第 4 个节点作为用例标题。

## Excel 文件格式规范

### 简单格式（第 1 行为表头）

| 序号 | 模块名称 | 子模块 | 用例标题 | 预置条件 | 测试步骤 | 预期结果 | 优先级 |
|------|----------|--------|----------|----------|----------|----------|--------|
| 1 | 用户管理 | 登录功能 | 用户登录 | 用户已注册 | 步骤内容 | 预期结果 | 中 |

### 标准模板格式

工具会自动扫描前 20 行定位表头，并按关键词匹配列（如 `Test Case ID`、`RD ID`、`Case_Priority`、`Test Steps`、`Expected Result` 等）。模板中未匹配到的列会被跳过并在日志中提示。

## 项目结构

```
CaseMapper/
├── base/                       # 解析器/生成器抽象基类
│   ├── base_parser.py
│   └── base_generator.py
├── models/
│   └── test_case.py            # TestCase 数据类与树提取逻辑
├── parsers/
│   ├── xmind_parser.py
│   ├── emmx_parser.py
│   └── mmap_parser.py
├── utils/
│   ├── format_manager.py       # 格式注册表与分发
│   ├── excel_exporter.py       # Excel 导出
│   ├── excel_importer.py       # Excel 导入
│   ├── safe_xml.py             # XXE 安全 XML 解析
│   ├── zip_archive.py          # ZIP 归档安全读取
│   └── logging_config.py       # 控制台编码与日志
├── gui/
│   ├── gui_main.py             # GUI 入口
│   ├── main_window.py          # 主窗口
│   ├── clipboard_monitor.py    # 剪贴板监控
│   ├── hotkey_manager.py       # 全局热键
│   └── toast_manager.py        # Toast 通知
├── scripts/                    # 开发期调试/分析脚本
├── 标准模板/                    # Excel 导出模板
├── main.py                     # CLI / GUI 入口
├── run_build.py                # 打包脚本
├── _pack_entry.py              # PyInstaller 图形界面打包入口
├── build_exe.bat               # Windows 打包入口
├── CaseMapper.spec             # PyInstaller 配置（onedir）
├── docs/                       # 使用教程与使用指导（HTML）
└── requirements.txt
```

## 扩展新格式

### 1. 创建解析器

继承 `BaseParser` 并实现 `parse`：

```python
from base.base_parser import BaseParser
from models.test_case import TestCase
from typing import List

class NewFormatParser(BaseParser):
    def parse(self, file_path: str) -> List[TestCase]:
        # 实现解析逻辑
        ...
```

### 2. 注册到格式管理器

在 `utils/format_manager.py` 的注册表中添加一项（模块路径, 类名, 可读名称）：

```python
INPUT_FORMATS = {
    # ...
    '.new': ('parsers.new_parser', 'NewFormatParser', 'NewFormat'),
}
```

## 数据模型

```python
@dataclass
class TestCase:
    用例编号: str = ''
    模块标题: str = ''   # 根节点
    所属模块: str = ''   # 根到用例标题之间的路径，用 "/" 连接
    用例标题: str = ''
    前置条件: str = ''
    测试步骤: str = ''
    预期结果: str = ''
    优先级: str = '中'
    # ... 其余可选字段
```

## 安全说明

- **ZIP 解析**: 限制文件与解压后总大小，拒绝绝对路径、盘符、`..` 等条目名（`utils/zip_archive.py`）
- **XML 解析**: 优先使用 `defusedxml`，回退路径会拒绝含实体声明的文档（`utils/safe_xml.py`）
- **Excel 导出**: 以 `=`、`+`、`-`、`@`、`|` 开头的文本会加单引号，防止公式注入
- **资源限制**: 单个文件 100MB、解压总量 200MB、用例数上限 9430

## 打包

```bash
# Windows 一键打包（调用 run_build.py + CaseMapper.spec，产物为 dist/CaseMapper/ 目录）
build_exe.bat
```

### Rust v2

```bash
cd rust
cargo build --release
# 产物：target/release/casemapper.exe（文件名 casemapper.exe）
```

## 依赖

- `defusedxml` - 安全 XML 解析
- `pandas` - Excel 读取
- `openpyxl` - Excel 读写与样式
- `PySide6` - 图形界面
- `pynput` - 全局热键
- Rust v2 依赖见 `rust/Cargo.toml`（calamine、umya-spreadsheet、zip、roxmltree、clap 等）

## 许可证

MIT License
