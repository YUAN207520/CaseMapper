"""
格式管理器模块
负责根据文件扩展名自动选择合适的解析器和生成器
"""
import os
from typing import Optional


class FormatManager:
    """
    格式管理器

    根据文件扩展名自动选择合适的解析器和生成器，
    实现各种格式之间的无缝转换。

    解析器/生成器均以 "扩展名 -> (模块路径, 类名)" 的注册表形式描述，
    新增格式只需在注册表中添加一项，无需修改分支逻辑。
    """

    # 扩展名 -> (模块路径, 类名, 可读名称)
    INPUT_FORMATS = {
        '.xmind': ('parsers.xmind_parser', 'XmindParser', 'XMind'),
        '.emmx': ('parsers.emmx_parser', 'EmmxParser', 'MindMaster'),
        '.mmap': ('parsers.mmap_parser', 'MmapParser', 'MindManager'),
        '.xlsx': ('utils.excel_importer', 'ExcelImporter', 'Excel'),
        '.xls': ('utils.excel_importer', 'ExcelImporter', 'Excel'),
    }

    # 支持的输出格式及其对应的生成器（仅支持 Excel 表格）
    OUTPUT_FORMATS = {
        '.xlsx': ('utils.excel_exporter', 'ExcelExporter', 'Excel'),
        '.xls': ('utils.excel_exporter', 'ExcelExporter', 'Excel'),
    }

    @staticmethod
    def _load_class(module_path: str, class_name: str):
        """按需导入并返回类对象（延迟导入，避免无谓依赖加载）。"""
        module = __import__(module_path, fromlist=[class_name])
        return getattr(module, class_name)

    @classmethod
    def _normalize_ext(cls, path_or_ext: str) -> str:
        """从文件路径或纯扩展名中提取标准化的小写扩展名。"""
        value = (path_or_ext or '').strip()
        if value.startswith('.') and '/' not in value and '\\' not in value:
            return value.lower()
        return os.path.splitext(value)[1].lower()

    @classmethod
    def get_parser(cls, file_path: str):
        """
        根据文件路径获取合适的解析器

        Args:
            file_path: 文件路径

        Returns:
            解析器实例

        Raises:
            ValueError: 不支持的文件格式
        """
        ext = cls._normalize_ext(file_path)

        if ext not in cls.INPUT_FORMATS:
            raise ValueError(
                f"不支持的输入格式: {ext}。"
                f"支持的格式: {', '.join(cls.INPUT_FORMATS.keys())}"
            )

        module_path, class_name, _ = cls.INPUT_FORMATS[ext]
        return cls._load_class(module_path, class_name)()

    @classmethod
    def get_generator(cls, output_file: str, **kwargs):
        """
        根据输出文件路径获取合适的生成器

        Args:
            output_file: 输出文件路径或扩展名（如 '.xlsx' 或 'output.xlsx'）
            **kwargs: 传递给生成器的额外参数

        Returns:
            生成器实例

        Raises:
            ValueError: 不支持的文件格式
        """
        ext = cls._normalize_ext(output_file)

        if ext not in cls.OUTPUT_FORMATS:
            raise ValueError(
                f"不支持的输出格式: {ext}。"
                f"支持的格式: {', '.join(cls.OUTPUT_FORMATS.keys())}"
            )

        module_path, class_name, _ = cls.OUTPUT_FORMATS[ext]
        generator_class = cls._load_class(module_path, class_name)
        # 过滤掉当前生成器不接受的参数（如 legacy 的 central_topic）
        if kwargs:
            import inspect
            try:
                params = inspect.signature(generator_class.__init__).parameters
                accepts_kwargs = any(
                    p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
                )
                if not accepts_kwargs:
                    kwargs = {k: v for k, v in kwargs.items() if k in params}
            except (ValueError, TypeError):
                kwargs = {}
        return generator_class(**kwargs)

    @classmethod
    def get_format_name(cls, ext: str) -> str:
        """
        获取格式的可读名称

        Args:
            ext: 文件扩展名（包含点，如 '.xmind'）

        Returns:
            格式名称
        """
        ext = ext.lower()
        for registry in (cls.INPUT_FORMATS, cls.OUTPUT_FORMATS):
            if ext in registry:
                return registry[ext][2]
        return ext.upper()

    @classmethod
    def is_supported_input(cls, file_path: str) -> bool:
        """
        检查文件格式是否支持输入

        Args:
            file_path: 文件路径

        Returns:
            是否支持
        """
        return cls._normalize_ext(file_path) in cls.INPUT_FORMATS

    @classmethod
    def is_supported_output(cls, file_path: str) -> bool:
        """
        检查文件格式是否支持输出

        Args:
            file_path: 文件路径

        Returns:
            是否支持
        """
        return cls._normalize_ext(file_path) in cls.OUTPUT_FORMATS

    @classmethod
    def parse_file(cls, file_path: str):
        """
        解析文件并返回测试用例列表

        Args:
            file_path: 文件路径

        Returns:
            测试用例列表

        Raises:
            ValueError: 文件不存在或格式不支持
        """
        if not file_path or not file_path.strip():
            raise ValueError("文件路径不能为空")
        if not os.path.exists(file_path):
            raise ValueError(f"文件不存在: {file_path}")
        parser = cls.get_parser(file_path)
        return parser.parse(file_path)

    @classmethod
    def generate_file(cls, test_cases: list, output_path: str,
                      output_format: Optional[str] = None, **kwargs):
        """
        生成输出文件

        Args:
            test_cases: 测试用例列表
            output_path: 输出文件路径
            output_format: 输出格式（可选，如果不指定则从输出路径推断）
            **kwargs: 额外的生成参数
        """
        if not output_path or not output_path.strip():
            raise ValueError("输出文件路径不能为空")

        # 验证输出路径扩展名
        ext = cls._normalize_ext(output_path)
        if ext not in cls.OUTPUT_FORMATS:
            raise ValueError(
                f"不支持的输出格式: {ext}。"
                f"支持的格式: {', '.join(cls.OUTPUT_FORMATS.keys())}"
            )

        if output_format:
            temp_ext = '.' + output_format.lstrip('.')
            if temp_ext not in cls.OUTPUT_FORMATS:
                raise ValueError(
                    f"不支持的输出格式: {output_format}。"
                    f"支持的格式: {', '.join(cls.OUTPUT_FORMATS.keys())}"
                )
            generator = cls.get_generator(temp_ext, **kwargs)
        else:
            generator = cls.get_generator(output_path, **kwargs)

        generator.generate(test_cases, output_path)

    @classmethod
    def list_supported_formats(cls) -> dict:
        """
        列出所有支持的格式

        Returns:
            格式字典 {'input': [...], 'output': [...]}
        """
        return {
            'input': list(cls.INPUT_FORMATS.keys()),
            'output': list(cls.OUTPUT_FORMATS.keys()),
        }
