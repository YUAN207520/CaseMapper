# -*- coding: utf-8 -*-
"""
ZIP 归档安全读取工具

xmind / emmx / mmap 等思维导图格式本质都是 ZIP 压缩包。
本模块统一提供：
- 文件大小与解压总量限制（防 ZIP 炸弹）
- 条目名校验（拒绝绝对路径、盘符、`..` 等可能造成 ZIP Slip 的名称）
- 受大小限制的单条目读取
"""
import os
import zipfile
from contextlib import contextmanager

# 默认安全限制
DEFAULT_MAX_FILE_SIZE = 100 * 1024 * 1024        # 单个文件 100MB
DEFAULT_MAX_UNCOMPRESSED_SIZE = 200 * 1024 * 1024  # 解压总量 200MB


def is_safe_entry_name(name: str) -> bool:
    """判断 ZIP 条目名是否安全（不含绝对路径、盘符、父目录跳转）。"""
    if not name or '\x00' in name:
        return False
    normalized = name.replace('\\', '/')
    if normalized.startswith('/'):
        return False
    # Windows 盘符路径，如 C:/foo
    if len(normalized) >= 2 and normalized[1] == ':':
        return False
    if any(part == '..' for part in normalized.split('/')):
        return False
    return True


@contextmanager
def open_safe_zip(filepath: str, format_name: str = '压缩文件',
                  max_file_size: int = DEFAULT_MAX_FILE_SIZE,
                  max_uncompressed_size: int = DEFAULT_MAX_UNCOMPRESSED_SIZE):
    """
    以只读方式打开 ZIP 归档，并在打开前完成安全校验。

    Args:
        filepath: 归档文件路径
        format_name: 用于错误提示的格式名称
        max_file_size: 归档文件大小上限
        max_uncompressed_size: 解压后总大小上限

    Yields:
        zipfile.ZipFile 实例

    Raises:
        ValueError: 文件过大、非 ZIP、含不安全条目或解压总量超限
    """
    file_size = os.path.getsize(filepath)
    if file_size > max_file_size:
        raise ValueError(
            f'文件过大 ({file_size / 1024 / 1024:.1f}MB)，'
            f'最大支持 {max_file_size // 1024 // 1024}MB'
        )

    if not zipfile.is_zipfile(filepath):
        raise ValueError(f'不是有效的 {format_name} 文件: {filepath}')

    with zipfile.ZipFile(filepath, 'r') as archive:
        total_uncompressed = 0
        for info in archive.infolist():
            if not is_safe_entry_name(info.filename):
                raise ValueError(
                    f'{format_name} 包含不安全的条目路径: {info.filename!r}'
                )
            total_uncompressed += info.file_size
            if total_uncompressed > max_uncompressed_size:
                raise ValueError('解压后内容过大，可能为恶意文件')
        yield archive


def read_entry(archive: zipfile.ZipFile, entry_name: str, max_size: int,
               format_name: str = '压缩文件') -> bytes:
    """
    读取归档中的单个条目，带条目名与大小校验。

    Args:
        archive: 已打开的 ZipFile
        entry_name: 条目名
        max_size: 允许的最大解压大小
        format_name: 用于错误提示的格式名称

    Returns:
        条目原始字节内容

    Raises:
        ValueError: 条目名不安全、不存在或内容过大
    """
    if not is_safe_entry_name(entry_name):
        raise ValueError(f'{format_name} 包含不安全的条目路径: {entry_name!r}')

    try:
        info = archive.getinfo(entry_name)
    except KeyError:
        raise ValueError(f'{format_name} 中不存在条目: {entry_name}')

    if info.file_size > max_size:
        raise ValueError('内容过大，可能为恶意文件')

    data = archive.read(entry_name)
    if len(data) > max_size:
        raise ValueError('内容过大，可能为恶意文件')
    return data


def find_entry(archive: zipfile.ZipFile, predicate) -> str:
    """
    在归档中查找第一个满足条件的条目名（跳过不安全的条目）。

    Args:
        archive: 已打开的 ZipFile
        predicate: 接收条目名、返回 bool 的判定函数

    Returns:
        匹配的条目名；未找到时返回空字符串
    """
    for name in archive.namelist():
        if is_safe_entry_name(name) and predicate(name):
            return name
    return ''