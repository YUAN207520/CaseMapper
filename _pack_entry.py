# -*- coding: utf-8 -*-
"""PyInstaller 打包入口：初始化控制台编码后启动 GUI，并兜底记录启动异常。

打包为 windowed（console=False）后，任何未捕获异常都会让程序静默退出，
用户只会看到"双击没反应"。这里把启动异常写入崩溃日志并弹窗提示。
"""
import sys
import os
import tempfile
import traceback


def _crash_log_path() -> str:
    """崩溃日志位置：优先 %LOCALAPPDATA%，回退临时目录。"""
    base = os.environ.get('LOCALAPPDATA') or tempfile.gettempdir()
    folder = os.path.join(base, 'CaseMapper')
    try:
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, 'crash.log')
    except OSError:
        return os.path.join(tempfile.gettempdir(), 'CaseMapper_crash.log')


def _report_crash(exc: BaseException) -> None:
    """写入崩溃日志，并尽力弹出提示框。"""
    detail = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    log_path = _crash_log_path()
    try:
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(detail)
    except OSError:
        log_path = '(无法写入日志文件)'

    message = (
        'CaseMapper 启动失败。\n\n'
        f'{type(exc).__name__}: {exc}\n\n'
        f'详细信息已写入:\n{log_path}'
    )
    # 先尝试写 stderr（开发者模式可见）
    try:
        sys.stderr.write(detail)
    except (AttributeError, OSError, ValueError):
        pass
    # 再尝试用原生消息框提示（不依赖 Qt，避免二次崩溃）
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, 'CaseMapper', 0x10)
    except Exception:
        pass


def run() -> int:
    from utils.logging_config import setup_console
    setup_console()

    from gui.gui_main import main
    main()
    return 0


if __name__ == '__main__':
    try:
        sys.exit(run())
    except SystemExit:
        raise
    except BaseException as e:  # 含 ImportError / 任意启动期异常
        _report_crash(e)
        sys.exit(1)
