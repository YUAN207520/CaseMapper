# -*- coding: utf-8 -*-
"""
日志与控制台输出工具

Windows 中文环境下控制台默认使用 GBK 编码，直接 print emoji 或特殊字符会抛
UnicodeEncodeError 并中断业务逻辑（曾导致 Excel 导入静默丢行）。
本模块提供：

- setup_console(): 把 stdout/stderr 的编码错误策略改为 backslashreplace，
  保证任何字符都不会让程序崩溃
- get_logger(): 统一 logger 获取入口
"""
import logging
import sys


def setup_console() -> None:
    """让控制台输出对任意字符都安全（不抛 UnicodeEncodeError）。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, 'reconfigure', None)
        if reconfigure is None:
            continue
        try:
            reconfigure(errors='backslashreplace')
        except (ValueError, OSError):
            # 流已被替换或不可配置时忽略
            pass


def get_logger(name: str) -> logging.Logger:
    """
    获取统一配置的 logger。

    Args:
        name: logger 名称，通常传 __name__

    Returns:
        logging.Logger 实例
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter('%(message)s'))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger