"""
CaseMapper - 使用示例

本文件演示如何使用转换工具解析思维导图并导出为 Excel 表格。
"""
import sys
from pathlib import Path

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from models.test_case import TestCase
from parsers import EmmxParser
from utils import ExcelExporter, ExcelImporter
from utils.format_manager import FormatManager
from utils.logging_config import setup_console

setup_console()


def demo_basic_usage():
    """基本使用示例"""
    print("\n" + "="*80)
    print("基本使用示例")
    print("="*80)
    
    # 创建测试用例
    test_cases = [
        TestCase(
            模块标题="用户管理",
            所属模块="登录功能",
            用例标题="用户使用正确的用户名和密码登录",
            前置条件="用户已注册",
            测试步骤="打开登录页面\n输入用户名\n输入密码\n点击登录按钮",
            预期结果="登录成功，跳转到首页",
            优先级="P0"
        ),
        TestCase(
            模块标题="用户管理",
            所属模块="登录功能",
            用例标题="用户使用错误的密码登录",
            前置条件="用户已注册",
            测试步骤="打开登录页面\n输入用户名\n输入错误密码\n点击登录按钮",
            预期结果="显示密码错误提示",
            优先级="P1"
        ),
        TestCase(
            模块标题="订单管理",
            所属模块="创建订单",
            用例标题="用户创建新订单",
            测试步骤="选择商品\n填写收货地址\n确认订单",
            预期结果="订单创建成功",
            优先级="P0"
        )
    ]

    print(f"\n创建了 {len(test_cases)} 个测试用例:")
    for case in test_cases:
        print(f"  - {case.模块标题}/{case.所属模块}/{case.用例标题}")
    
    return test_cases


def demo_export_to_excel(test_cases):
    """导出为 Excel 表格"""
    print("\n" + "="*80)
    print("导出为 Excel 表格示例")
    print("="*80)
    
    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)
    
    # 生成 Excel
    excel_file = output_dir / "test_cases.xlsx"
    excel_exporter = ExcelExporter()
    excel_exporter.export(test_cases, str(excel_file))
    print(f"\n✅ Excel 文件已生成: {excel_file}")
    
    return output_dir


def demo_parse_excel(output_dir):
    """解析 Excel 文件"""
    print("\n" + "="*80)
    print("解析 Excel 文件示例")
    print("="*80)
    
    excel_file = output_dir / "test_cases.xlsx"
    if excel_file.exists():
        importer = ExcelImporter()
        cases = importer.import_from_excel(str(excel_file))
        print(f"\n✅ Excel 解析成功，共 {len(cases)} 个用例")
        for case in cases:
            print(f"  - {case.模块标题}/{case.所属模块}/{case.用例标题}")
        return cases
    return []


def demo_format_manager():
    """格式管理器示例"""
    print("\n" + "="*80)
    print("格式管理器示例")
    print("="*80)
    
    # 列出支持的格式
    formats = FormatManager.list_supported_formats()
    print(f"\n支持的输入格式: {', '.join(formats['input'])}")
    print(f"支持的输出格式: {', '.join(formats['output'])}")
    
    # 获取格式名称
    print(f"\n格式名称映射:")
    for ext in ['.emmx', '.mmap', '.xmind', '.xlsx']:
        print(f"  {ext} -> {FormatManager.get_format_name(ext)}")


def demo_parse_mindmap():
    """解析思维导图文件示例"""
    print("\n" + "="*80)
    print("解析思维导图文件示例")
    print("="*80)
    
    output_dir = Path(__file__).parent / "output"
    
    # 尝试解析 EMMX 文件（如果存在）
    test_dir = Path(__file__).parent.parent / "test"
    emmx_files = list(test_dir.glob("*.emmx"))
    
    if emmx_files:
        emmx_file = emmx_files[0]
        print(f"\n📥 解析 EMMX 文件: {emmx_file.name}")
        
        parser = EmmxParser()
        test_cases = parser.parse(str(emmx_file))
        
        print(f"✅ 解析成功，共 {len(test_cases)} 个测试用例")
        
        # 导出到 Excel
        excel_file = output_dir / f"test_{emmx_file.stem}.xlsx"
        exporter = ExcelExporter()
        exporter.export(test_cases, str(excel_file))
        print(f"✅ 已导出为 Excel: {excel_file}")
    else:
        print("\n未找到 EMMX 测试文件")


def main():
    """主函数"""
    print("="*80)
    print("  CaseMapper - 使用示例")
    print("="*80)
    
    # 基本使用示例
    test_cases = demo_basic_usage()
    
    # 导出为 Excel
    output_dir = demo_export_to_excel(test_cases)
    
    # 解析 Excel
    demo_parse_excel(output_dir)
    
    # 格式管理器示例
    demo_format_manager()
    
    # 解析思维导图示例
    demo_parse_mindmap()
    
    print("\n" + "="*80)
    print("✅ 所有示例执行完成！")
    print(f"生成的文件位于: {output_dir}")
    print("="*80)


if __name__ == "__main__":
    main()
