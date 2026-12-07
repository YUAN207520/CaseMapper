"""
Utils 包
包含工具函数和辅助类

注意：这里不在包级导入 ExcelExporter / ExcelImporter，
避免仅使用 safe_xml、zip_archive 等轻量工具时被迫加载 pandas/openpyxl。
"""

__all__ = ['ExcelExporter', 'ExcelImporter']


def __getattr__(name):
    """按需惰性导入重量级导出/导入器。"""
    if name == 'ExcelExporter':
        from .excel_exporter import ExcelExporter
        return ExcelExporter
    if name == 'ExcelImporter':
        from .excel_importer import ExcelImporter
        return ExcelImporter
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
