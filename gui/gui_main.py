# -*- coding: utf-8 -*-
"""
CaseMapper GUI 入口
"""

import sys
import os

# 添加项目根目录到 Python 路径（仅在开发环境中需要）
# 打包环境中 PyInstaller 会自动处理模块路径，无需修改 sys.path
if not getattr(sys, 'frozen', False):
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from gui.main_window import MainWindow
from utils.logging_config import get_logger

logger = get_logger(__name__)


def _install_exception_hook() -> None:
    """确保未捕获异常被记录，而不是静默终止进程。"""
    original_hook = sys.excepthook

    def _hook(exc_type, exc_value, exc_tb):
        try:
            logger.error(
                '未捕获异常: %s: %s',
                exc_type.__name__, exc_value,
                exc_info=(exc_type, exc_value, exc_tb),
            )
        except Exception:
            pass
        original_hook(exc_type, exc_value, exc_tb)

    sys.excepthook = _hook


def main():
    """主函数"""
    _install_exception_hook()

    # 创建应用程序
    app = QApplication(sys.argv)
    
    # 设置应用程序属性
    app.setApplicationName("CaseMapper")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("TestCaseConverter")
    
    # 设置默认字体
    font = QFont("Microsoft YaHei", 9)
    app.setFont(font)
    
    # 设置全局样式
    app.setStyleSheet("""
        QWidget {
            font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
        }
        QPushButton {
            padding: 6px 16px;
            border-radius: 4px;
        }
        QComboBox {
            padding: 6px 12px;
            border-radius: 4px;
        }
        QStatusBar {
            font-size: 12px;
        }
    """)
    
    # 创建主窗口
    window = MainWindow()
    window.show()
    
    # 运行应用程序
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
