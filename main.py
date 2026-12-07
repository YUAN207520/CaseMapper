"""
CaseMapper - 主程序入口
支持多种思维导图格式之间的互相转换
"""
import sys
import os
import json
import argparse
from pathlib import Path
from utils.format_manager import FormatManager
from utils.logging_config import setup_console


def _parse_and_convert(input_file, output_file):
    """执行转换并统一处理错误，返回进程退出码。"""
    try:
        convert_file(input_file, output_file)
        return 0
    except (FileNotFoundError, ValueError) as e:
        print(f"\n❌ 错误: {str(e)}")
        return 1
    except Exception as e:
        print(f"\n❌ 转换失败（{type(e).__name__}）: {str(e)}")
        return 1


def print_test_cases(test_cases):
    """
    格式化打印测试用例信息
    
    Args:
        test_cases: 测试用例列表
    """
    print(f"\n{'='*80}")
    print(f"共解析到 {len(test_cases)} 个测试用例")
    print(f"{'='*80}\n")
    
    for idx, case in enumerate(test_cases, 1):
        print(f"【用例 {idx}】")
        print(f"  模块: {case.模块标题}")
        print(f"  子模块: {case.所属模块}")
        print(f"  标题: {case.用例标题}")
        if case.优先级:
            print(f"  优先级: {case.优先级}")
        if case.前置条件:
            print(f"  预置条件: {case.前置条件}")
        if case.测试步骤:
            print(f"  测试步骤:")
            steps = case.测试步骤.split('\n\t')
            for step_idx, step in enumerate(steps, 1):
                print(f"    {step_idx}. {step}")
        if case.预期结果:
            print(f"  预期结果: {case.预期结果}")
        print()


def save_to_json(test_cases, output_file=None, central_topic='测试用例集'):
    """
    将测试用例保存为 JSON 文件
    
    Args:
        test_cases: 测试用例列表
        output_file: 输出文件路径
    """
    if not output_file or not output_file.strip():
        raise ValueError("输出文件路径不能为空")
    
    real_path = os.path.realpath(output_file)
    ext = os.path.splitext(real_path)[1].lower()
    if ext != '.json':
        raise ValueError(f"输出文件必须是 JSON 格式（.json），当前扩展名: {ext}")
    
    data = [case.to_dict() for case in test_cases]
    
    with open(real_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"\n✅ 测试用例已保存到: {os.path.basename(real_path)}")


def convert_file(input_file, output_file=None, central_topic='测试用例集'):
    """
    通用文件转换函数
    
    根据输入输出文件扩展名自动选择解析器和生成器，
    实现各种格式之间的无缝转换。
    
    Args:
        input_file: 输入文件路径
        output_file: 输出文件路径（可选）
        central_topic: 中心主题名称
    """
    # 检查输入文件是否存在
    if not Path(input_file).exists():
        raise FileNotFoundError(f"文件不存在: {input_file}")
    
    # 获取输入格式
    input_ext = Path(input_file).suffix.lower()
    input_format_name = FormatManager.get_format_name(input_ext)
    
    print(f"\n📥 正在解析 {input_format_name} 文件: {os.path.basename(input_file)}")
    
    # 特殊处理 Excel 输入
    if input_ext in ['.xlsx', '.xls']:
        from utils.excel_importer import ExcelImporter
        importer = ExcelImporter()
        test_cases = importer.import_from_excel(input_file)
    else:
        # 使用通用解析器
        parser = FormatManager.get_parser(input_file)
        test_cases = parser.parse(input_file)
    
    print(f"✅ 成功解析 {len(test_cases)} 个测试用例")
    
    # 如果没有指定输出文件，打印测试用例
    if not output_file:
        print_test_cases(test_cases)
        print("💡 提示: 可以指定输出文件路径将结果保存为其他格式")
        print("   示例: python main.py input.xmind output.mm")
        return
    
    # 获取输出格式
    output_ext = Path(output_file).suffix.lower()
    output_format_name = FormatManager.get_format_name(output_ext)
    
    print(f"\n📤 正在生成 {output_format_name} 文件: {os.path.basename(output_file)}")
    
    # 特殊处理 Excel 输出
    if output_ext in ['.xlsx', '.xls']:
        from utils.excel_exporter import ExcelExporter
        exporter = ExcelExporter()
        exporter.export(test_cases, output_file)
    elif output_ext == '.json':
        save_to_json(test_cases, output_file)
    else:
        # 使用通用生成器
        generator = FormatManager.get_generator(output_file, central_topic=central_topic)
        generator.generate(test_cases, output_file)
    
    print(f"✅ 文件已保存: {os.path.basename(output_file)}")
    
    # 打印测试用例摘要
    if test_cases:
        print(f"\n📊 测试用例摘要:")
        modules = {}
        for case in test_cases:
            if case.模块标题 not in modules:
                modules[case.模块标题] = {}
            if case.所属模块 not in modules[case.模块标题]:
                modules[case.模块标题][case.所属模块] = 0
            modules[case.模块标题][case.所属模块] += 1
        
        for module, submodules in modules.items():
            print(f"  - {module}")
            for submodule, count in submodules.items():
                print(f"    - {submodule}: {count} 个用例")


def print_help():
    """打印帮助信息"""
    print("="*80)
    print("  CaseMapper")
    print("  将思维导图测试用例转换为 Excel 表格")
    print("="*80)
    
    supported = FormatManager.list_supported_formats()
    
    print("\n📋 支持的格式:")
    print(f"  输入格式: {', '.join(supported['input'])}")
    print(f"  输出格式: {', '.join(supported['output'])}（另支持 .json 仅 CLI 模式）")
    
    print("\n📖 使用方法:")
    
    print("\n【GUI 模式】启动图形界面:")
    print("  python main.py --gui")
    print("  python main.py -g")
    
    print("\n【转换】思维导图/Excel → Excel:")
    print("  python main.py <输入文件> <输出文件>")
    
    print("\n【示例】:")
    print("  # XMind → Excel")
    print("  python main.py test_cases.xmind output.xlsx")
    print("  # MindMaster → Excel")
    print("  python main.py test_cases.emmx output.xlsx")
    print("  # MindManager → Excel")
    print("  python main.py test_cases.mmap output.xlsx")
    print("  # Excel → Excel (重新格式化)")
    print("  python main.py test_cases.xlsx output_new.xlsx")

    print("\n【仅查看】不指定输出文件:")
    print("  python main.py test_cases.xmind")

    print("\n【Excel 重新导出】:")
    print("  python main.py --excel-to-xmind <excel文件> [输出文件]")
    print("  python main.py --excel-to-xmind test_cases.xlsx output.xlsx")
    
    print("\n📐 XMind/思维导图文件结构规范:")
    print("  中心主题（忽略）")
    print("  ├── 一级节点 -> 模块")
    print("  │   ├── 二级节点 -> 子模块")
    print("  │   │   ├── 三级节点 -> 用例标题")
    print("  │   │   │   ├── 四级节点（包含\"步骤\"或\"step\"）-> 测试步骤")
    print("  │   │   │   ├── 四级节点（包含\"预期\"或\"result\"）-> 预期结果")
    print("  │   │   │   ├── 四级节点（包含\"预置\"或\"precondition\"）-> 预置条件")
    print("  │   │   │   └── 四级节点（包含\"P0\"/\"P1\"/\"P2\"/\"P3\"）-> 优先级")
    
    print("\n⌨️ GUI 快捷键:")
    print("  Ctrl+Shift+T - 呼出窗口并置顶（全局热键）")
    print("  剪贴板监控 - 自动检测 .xmind/.xlsx 文件路径")


def launch_gui():
    """启动 GUI 模式"""
    try:
        from gui.gui_main import main as gui_main
        gui_main()
    except ImportError as e:
        print(f"\n❌ 无法启动 GUI: {str(e)}")
        print("请确保已安装 GUI 依赖: pip install PySide6 pynput")
        sys.exit(1)


def main():
    """主函数"""
    setup_console()

    # 创建参数解析器
    parser = argparse.ArgumentParser(
        description='CaseMapper',
        add_help=False
    )
    parser.add_argument('files', nargs='*', help='输入文件和输出文件')
    parser.add_argument('-h', '--help', action='store_true', help='显示帮助信息')
    parser.add_argument('-g', '--gui', action='store_true', help='启动 GUI 模式')
    parser.add_argument('--excel-to-xmind', action='store_true', help='Excel 转换模式')

    args = parser.parse_args()

    # 显示帮助
    if args.help:
        print_help()
        sys.exit(0)

    # 启动 GUI 模式
    if args.gui:
        launch_gui()
        return

    # 没有参数时显示帮助
    if not args.files and not args.excel_to_xmind:
        print_help()
        sys.exit(1)

    if args.excel_to_xmind and len(args.files) < 1:
        print("\n❌ 错误: 请指定 Excel 文件路径")
        print("使用方法: python main.py --excel-to-xmind <excel文件> [输出文件]")
        sys.exit(1)

    input_file = args.files[0]
    output_file = args.files[1] if len(args.files) > 1 else None
    sys.exit(_parse_and_convert(input_file, output_file))


if __name__ == "__main__":
    main()
