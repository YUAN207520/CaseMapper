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

# 文件日志 handler 是否已创建（全局只创建一次）
_file_handler_ready = False
_file_handler = None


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
        # 所有模块共享同一个文件 handler，保证每个 logger 都能写入文件
        file_handler = _get_file_handler()
        if file_handler is not None:
            logger.addHandler(file_handler)
    return logger


def _get_file_handler() -> logging.Handler:
    """创建（或复用）文件日志 handler。

    打包为 windowed 时 stdout/stderr 不可见，文件日志是唯一的排查手段。
    """
    global _file_handler, _file_handler_ready
    if _file_handler_ready:
        return _file_handler
    _file_handler_ready = True
    try:
        import os
        import tempfile

        base = os.environ.get('LOCALAPPDATA') or tempfile.gettempdir()
        log_dir = os.path.join(base, 'CaseMapper')
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, 'app.log')
        handler = logging.FileHandler(path, encoding='utf-8')
        handler.setFormatter(logging.Formatter(
            '%(asctime)s [%(levelname)s] %(name)s: %(message)s'
        ))
        _file_handler = handler
    except OSError:
        # 无法写文件时安静降级为仅控制台
        _file_handler = None
    return _file_handler