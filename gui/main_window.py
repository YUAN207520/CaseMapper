# -*- coding: utf-8 -*-
"""
主窗口类
CaseMapper 主界面
"""

import datetime
import os
import subprocess
from functools import partial
import json
from typing import Optional, List
from PySide6.QtCore import (
    Qt, Signal, Slot, QThread, QTimer, QSize, QSettings, QRect, QUrl
)
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QListWidget, QListWidgetItem,
    QFileDialog, QProgressBar, QStatusBar, QFrame,
    QComboBox, QMessageBox, QSplitter, QTextEdit, QApplication
)
from PySide6.QtGui import (
    QIcon, QDragEnterEvent, QDropEvent, QCursor, QScreen, QDesktopServices,
    QTextCursor
)
from openpyxl import load_workbook

from .hotkey_manager import HotkeyManager
from .clipboard_monitor import ClipboardMonitor
from .toast_manager import ToastManager, ToastWidget, show_file_detected_toast

# 导入格式管理器和数据模型
import sys

def _get_base_dir() -> str:
    """
    获取软件基础目录
    
    在打包环境中，返回 _internal 目录（sys._MEIPASS）
    在开发环境中，返回项目根目录
    """
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        # 打包环境：使用 _internal 目录（config、标准模板等资源已打包在此）
        return sys._MEIPASS
    else:
        # 开发环境：使用项目根目录
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 开发环境下添加项目根目录到 sys.path（避免重复添加）
_base_dir = _get_base_dir()
if not getattr(sys, 'frozen', False) and _base_dir not in sys.path:
    sys.path.insert(0, _base_dir)
from utils.format_manager import FormatManager
from utils.logging_config import get_logger
from utils.excel_exporter import set_temp_template, get_temp_template, clear_temp_template
from models.test_case import TestCase

logger = get_logger(__name__)


class ConversionWorker(QThread):
    """转换工作线程"""
    
    progress = Signal(int, str)  # 进度百分比, 状态消息
    finished = Signal(bool, str, str)  # 成功与否, 消息, 输出路径
    error = Signal(str)  # 错误消息
    
    def __init__(self, input_path: str, output_format: str, output_dir: str = None):
        super().__init__()
        self._input_path = input_path
        self._output_format = output_format
        self._output_dir = output_dir
        self._is_cancelled = False
        
    def run(self) -> None:
        """执行转换"""
        try:
            self.progress.emit(10, "正在解析源文件...")

            # 解析输入文件（使用类方法）
            test_cases = FormatManager.parse_file(self._input_path)
            if not test_cases:
                self.error.emit("解析失败：未找到有效的测试用例")
                return

            if self._is_cancelled:
                self.finished.emit(False, "转换已取消", "")
                return

            self.progress.emit(50, f"已解析 {len(test_cases)} 个测试用例")

            # 确定输出路径
            if not self._output_dir:
                self._output_dir = os.path.dirname(self._input_path)

            base_name = os.path.splitext(os.path.basename(self._input_path))[0]
            output_path = os.path.join(
                self._output_dir,
                f"{base_name}.{self._output_format}"
            )

            self.progress.emit(70, f"正在生成 {self._output_format.upper()} 文件...")

            # 在生成前再次检查取消状态
            if self._is_cancelled:
                self.finished.emit(False, "转换已取消", "")
                return

            # 生成输出文件（使用类方法）
            FormatManager.generate_file(test_cases, output_path, self._output_format)

            self.progress.emit(100, "转换完成！")
            self.finished.emit(True, f"成功转换 {len(test_cases)} 个测试用例", output_path)

        except ValueError as e:
            # 已知的业务错误，直接展示给用户
            self.error.emit(f"转换失败：{str(e)}")
        except Exception as e:
            # 未预期的异常，记录类型信息便于排查
            self.error.emit(f"转换失败（{type(e).__name__}）：{str(e)}")
            
    def cancel(self) -> None:
        """取消转换"""
        self._is_cancelled = True


class MainWindow(QMainWindow):
    """
    主窗口类
    
    提供文件拖放、格式选择、批量转换等功能，
    支持全局热键和剪贴板监控。
    """
    
    # 支持的输出格式（仅支持导出为 Excel 表格）
    OUTPUT_FORMATS = {
        'xlsx': 'Excel 表格',
    }
    
    def __init__(self):
        super().__init__()
        
        # 初始化管理器
        self._hotkey_manager: Optional[HotkeyManager] = None
        self._clipboard_monitor: Optional[ClipboardMonitor] = None
        self._toast_manager = ToastManager.instance()
        
        # 文件队列和转换状态
        self._file_queue: List[str] = []
        self._current_worker: Optional[ConversionWorker] = None
        self._last_output_path: str = ''  # 最近一次成功转换的输出文件路径
        self._is_closing: bool = False  # 窗口关闭中标志，阻止残留回调
        self._max_log_blocks: int = 2000  # 日志文本框最大行数，防止无限增长拖慢界面
        
        # 剪贴板监控状态
        self._clipboard_enabled: bool = True
        
        # 支持的输入格式
        self._supported_extensions = {'.xmind', '.emmx', '.mmap', '.xlsx', '.xls'}
        
        # 加载设置
        self._load_settings()
        
        # 设置窗口属性
        self._setup_window()
        self._setup_ui()
        self._setup_managers()
        
    def _setup_window(self) -> None:
        """设置窗口属性"""
        self.setWindowTitle("CaseMapper")
        self.setMinimumSize(800, 550)
        self.resize(800, 550)
        
        # 设置窗口位置：水平居中，顶部距离边框10像素
        self._center_window()
        
        # 启用拖放
        self.setAcceptDrops(True)
        
        # 设置窗口图标
        # 在打包环境中，图标已经在 spec 文件中设置为 exe 图标
        # 这里尝试从多个可能的位置加载窗口图标
        icon_path = None
        if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
            # 打包环境：从临时解压目录加载
            icon_path = os.path.join(sys._MEIPASS, 'gui', 'icon.ico')
        else:
            # 开发环境：从源码目录加载
            icon_path = os.path.join(os.path.dirname(__file__), 'icon.ico')
        
        if icon_path and os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
            
    def _center_window(self) -> None:
        """将窗口水平居中，顶部距离屏幕边框30像素"""
        # 获取主屏幕
        screen = QApplication.primaryScreen()
        if screen is None:
            return
            
        screen_geometry = screen.availableGeometry()
        window_width = self.width()
        window_height = self.height()
        
        # 计算水平居中位置
        x = (screen_geometry.width() - window_width) // 2
        # 顶部距离边框30像素
        y = 30
        
        self.move(x, y)
            
    def _setup_ui(self) -> None:
        """设置用户界面"""
        # 中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)
        
        # 顶部工具栏
        toolbar_layout = self._create_toolbar()
        main_layout.addLayout(toolbar_layout)
        
        # 分隔线
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        main_layout.addWidget(separator)
        
        # 内容区域
        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # 左侧：文件队列
        left_panel = self._create_file_queue_panel()
        content_splitter.addWidget(left_panel)
        
        # 右侧：日志区域
        right_panel = self._create_log_panel()
        content_splitter.addWidget(right_panel)
        
        content_splitter.setSizes([500, 300])
        main_layout.addWidget(content_splitter, 1)
        
        # 进度条
        self._progress_bar = QProgressBar()
        self._progress_bar.setVisible(False)
        self._progress_bar.setTextVisible(True)
        main_layout.addWidget(self._progress_bar)
        
        # 底部按钮区
        button_layout = self._create_bottom_buttons()
        main_layout.addLayout(button_layout)
        
        # 状态栏
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_bar.showMessage("就绪 - 按 Ctrl+Shift+T 呼出窗口")
        
    def _create_toolbar(self) -> QHBoxLayout:
        """创建工具栏"""
        layout = QHBoxLayout()
        
        # 添加文件按钮
        self._add_btn = QPushButton("  添加文件  ")
        self._add_btn.clicked.connect(self._on_add_files)
        self._add_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._add_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-size: 13px;
                font-weight: bold;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                min-width: 90px;
            }
            QPushButton:hover {
                background-color: #66BB6A;
                border: 2px solid #81C784;
            }
            QPushButton:pressed {
                background-color: #388E3C;
                border: 2px solid #2E7D32;
            }
            QPushButton:disabled {
                background-color: #A5D6A7;
                color: #E8F5E9;
            }
        """)
        layout.addWidget(self._add_btn)
        
        # 导入模板按钮
        self._import_template_btn = QPushButton("  导入模板  ")
        self._import_template_btn.clicked.connect(self._on_import_template)
        self._import_template_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._update_template_button_style()
        layout.addWidget(self._import_template_btn)
        
        # 清空队列按钮
        self._clear_btn = QPushButton("  清空队列  ")
        self._clear_btn.clicked.connect(self._on_clear_queue)
        self._clear_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._clear_btn.setEnabled(False)  # 初始禁用
        self._clear_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF5722;
                color: white;
                font-size: 13px;
                font-weight: bold;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                min-width: 90px;
            }
            QPushButton:hover {
                background-color: #FF7043;
                border: 2px solid #FF8A65;
            }
            QPushButton:pressed {
                background-color: #E64A19;
                border: 2px solid #D84315;
            }
            QPushButton:disabled {
                background-color: #FFAB91;
                color: #FBE9E7;
            }
        """)
        layout.addWidget(self._clear_btn)
        
        # 转换结果按钮（打开最近一次输出文件所在路径）
        self._open_result_btn = QPushButton("  转换结果  ")
        self._open_result_btn.clicked.connect(self._on_open_result)
        self._open_result_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._open_result_btn.setEnabled(False)  # 首次转换成功前禁用
        self._open_result_btn.setToolTip("打开最近一次转换结果所在的文件夹")
        self._open_result_btn.setStyleSheet("""
            QPushButton {
                background-color: #009688;
                color: white;
                font-size: 13px;
                font-weight: bold;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                min-width: 90px;
            }
            QPushButton:hover {
                background-color: #26A69A;
                border: 2px solid #4DB6AC;
            }
            QPushButton:pressed {
                background-color: #00796B;
                border: 2px solid #00695C;
            }
            QPushButton:disabled {
                background-color: #80CBC4;
                color: #E0F2F1;
            }
        """)
        layout.addWidget(self._open_result_btn)
        
        layout.addStretch()
        
        # 剪贴板监控开关按钮
        self._clipboard_btn = QPushButton("剪贴板监控：未启用")
        self._clipboard_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._clipboard_btn.clicked.connect(self._toggle_clipboard_monitor)
        self._update_clipboard_button_style()
        layout.addWidget(self._clipboard_btn)
        
        return layout
    
    def _update_clipboard_button_style(self) -> None:
        """更新剪贴板监控按钮样式"""
        if self._clipboard_enabled:
            self._clipboard_btn.setText("剪贴板监控：已启用")
            self._clipboard_btn.setStyleSheet("""
                QPushButton {
                    background-color: #2196F3;
                    color: white;
                    font-size: 12px;
                    border: none;
                    border-radius: 4px;
                    padding: 6px 12px;
                }
                QPushButton:hover {
                    background-color: #42A5F5;
                    border: 2px solid #64B5F6;
                }
                QPushButton:pressed {
                    background-color: #1976D2;
                    border: 2px solid #1565C0;
                }
            """)
        else:
            self._clipboard_btn.setText("剪贴板监控：已禁用")
            self._clipboard_btn.setStyleSheet("""
                QPushButton {
                    background-color: #9E9E9E;
                    color: white;
                    font-size: 12px;
                    border: none;
                    border-radius: 4px;
                    padding: 6px 12px;
                }
                QPushButton:hover {
                    background-color: #BDBDBD;
                    border: 2px solid #E0E0E0;
                }
                QPushButton:pressed {
                    background-color: #757575;
                    border: 2px solid #616161;
                }
            """)
    
    @Slot()
    def _toggle_clipboard_monitor(self) -> None:
        """切换剪贴板监控状态"""
        self._clipboard_enabled = not self._clipboard_enabled
        
        if self._clipboard_enabled:
            # 启用监控
            if self._clipboard_monitor and not self._clipboard_monitor.is_monitoring:
                self._clipboard_monitor.start()
            self._log("剪贴板监控已启用")
        else:
            # 禁用监控
            if self._clipboard_monitor and self._clipboard_monitor.is_monitoring:
                self._clipboard_monitor.stop()
            self._log("剪贴板监控已禁用")
        
        self._update_clipboard_button_style()
        self._save_settings()
        
    def _create_file_queue_panel(self) -> QWidget:
        """创建文件列表面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # 标题
        title_label = QLabel("文件队列")
        title_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(title_label)
        
        # 文件列表
        self._file_list = QListWidget()
        self._file_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self._file_list.setAlternatingRowColors(True)
        self._file_list.doubleClicked.connect(self._on_file_double_clicked)
        
        # 设置样式
        self._file_list.setStyleSheet("""
            QListWidget {
                border: 2px dashed #ccc;
                border-radius: 8px;
                background-color: #fafafa;
            }
            QListWidget::item {
                padding: 8px;
                border-bottom: 1px solid #eee;
            }
            QListWidget::item:selected {
                background-color: #e3f2fd;
                color: black;
            }
        """)
        layout.addWidget(self._file_list)
        
        # 提示标签
        hint_label = QLabel("拖放文件到此处，或复制文件路径自动添加")
        hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_label.setStyleSheet("color: #999; font-size: 12px;")
        layout.addWidget(hint_label)
        
        return panel
        
    def _create_log_panel(self) -> QWidget:
        """创建日志面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # 标题
        title_label = QLabel("转换日志")
        title_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(title_label)
        
        # 日志文本框
        self._log_text = QTextEdit()
        self._log_text.setReadOnly(True)
        self._log_text.setStyleSheet("""
            QTextEdit {
                background-color: #2d3436;
                color: #dfe6e9;
                font-family: Consolas, Monaco, monospace;
                font-size: 12px;
                border-radius: 8px;
                padding: 8px;
            }
        """)
        layout.addWidget(self._log_text)
        
        return panel
        
    def _create_bottom_buttons(self) -> QHBoxLayout:
        """创建底部按钮"""
        layout = QHBoxLayout()
        
        # 转换按钮
        self._convert_btn = QPushButton("开始转换")
        self._convert_btn.setMinimumHeight(40)
        self._convert_btn.setStyleSheet("""
            QPushButton {
                background-color: #0984e3;
                color: white;
                font-size: 14px;
                font-weight: bold;
                border-radius: 6px;
                padding: 8px 24px;
            }
            QPushButton:hover {
                background-color: #74b9ff;
            }
            QPushButton:pressed {
                background-color: #0652DD;
            }
            QPushButton:disabled {
                background-color: #b2bec3;
            }
        """)
        self._convert_btn.clicked.connect(self._on_convert)
        self._convert_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        layout.addWidget(self._convert_btn, 1)
        
        # 取消按钮
        self._cancel_btn = QPushButton("取消")
        self._cancel_btn.setMinimumHeight(40)
        self._cancel_btn.setVisible(False)
        self._cancel_btn.clicked.connect(self._on_cancel)
        layout.addWidget(self._cancel_btn)
        
        return layout
        
    def _setup_managers(self) -> None:
        """设置管理器"""
        # 设置 Toast 管理器位置
        self._toast_manager.set_position(ToastManager.TOP_RIGHT)
        
        # 设置全局热键
        self._hotkey_manager = HotkeyManager()
        self._hotkey_manager.set_hotkey("<ctrl>+<shift>+t")
        self._hotkey_manager.set_callback(self._on_hotkey_triggered)
        
        # 设置剪贴板监控
        self._clipboard_monitor = ClipboardMonitor()
        self._clipboard_monitor.set_callback(self._on_file_detected)
        
        # 延迟启动监控（等待窗口完全初始化）
        QTimer.singleShot(500, self._start_monitors)
        
    def _get_settings_file(self) -> str:
        """获取可写设置文件路径。

        打包为 onefile 后 _MEIPASS 是每次启动新建的只读临时目录，
        写入会失败且不持久。这里统一写到用户目录：
        - Windows: %APPDATA%/CaseMapper/config/settings.json
        - 其他: ~/.config/CaseMapper/config/settings.json
        """
        appdata = os.environ.get('APPDATA')
        if appdata:
            base = appdata
        else:
            base = os.path.join(os.path.expanduser('~'), '.config')
        config_dir = os.path.join(base, 'CaseMapper', 'config')
        try:
            os.makedirs(config_dir, exist_ok=True)
        except OSError as e:
            logger.warning(f"创建配置目录失败，设置将不会持久化: {e}")
            return ''
        return os.path.join(config_dir, 'settings.json')

    def _get_default_settings_file(self) -> str:
        """内置默认配置（随打包分发，只读）。"""
        return os.path.join(_get_base_dir(), 'config', 'settings.json')

    def _load_settings(self) -> None:
        """加载设置：优先用户配置，缺失时使用内置默认配置。"""
        self._clipboard_enabled = True
        candidates = [self._get_settings_file(), self._get_default_settings_file()]
        for settings_file in candidates:
            if not settings_file or not os.path.exists(settings_file):
                continue
            try:
                with open(settings_file, 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                if isinstance(settings, dict):
                    self._clipboard_enabled = settings.get('clipboard_enabled', True)
                return
            except (OSError, ValueError, json.JSONDecodeError) as e:
                logger.warning(f"加载设置失败({settings_file})，使用默认值: {e}")

    def _save_settings(self) -> None:
        """保存设置到用户目录。"""
        settings_file = self._get_settings_file()
        if not settings_file:
            return
        try:
            settings = {
                'clipboard_enabled': self._clipboard_enabled
            }
            with open(settings_file, 'w', encoding='utf-8') as f:
                json.dump(settings, f, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as e:
            logger.warning(f"保存设置失败: {e}")
    
    def _start_monitors(self) -> None:
        """启动监控器"""
        # 启动全局热键
        if self._hotkey_manager.start():
            self._log("全局热键已启用: Ctrl+Shift+T")
        else:
            self._log("警告: 全局热键启动失败，请确保已安装 pynput 库")
            
        # 根据设置决定是否启动剪贴板监控
        if self._clipboard_enabled:
            if self._clipboard_monitor.start():
                self._log("剪贴板监控已启用")
            else:
                self._log("警告: 剪贴板监控启动失败")
        else:
            self._log("剪贴板监控已禁用（上次设置）")
        
        self._update_clipboard_button_style()
            
    def _log(self, message: str) -> None:
        """添加日志（限制总行数，防止长时间运行后文本框卡顿）"""
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self._log_text.append(f"[{timestamp}] {message}")
        # 超出上限时丢弃最早的日志（QTextEdit 无 setMaximumBlockCount）
        doc = self._log_text.document()
        excess = doc.blockCount() - self._max_log_blocks
        if excess > 0:
            cursor = QTextCursor(doc)
            cursor.movePosition(QTextCursor.MoveOperation.Start)
            cursor.movePosition(
                QTextCursor.MoveOperation.Down,
                QTextCursor.MoveMode.KeepAnchor,
                excess,
            )
            cursor.removeSelectedText()
        # 滚动到底部
        scrollbar = self._log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        
    # ========== 事件处理 ==========
    
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """拖入事件"""
        if event.mimeData().hasUrls():
            # 检查是否有支持的文件
            urls = event.mimeData().urls()
            for url in urls:
                if url.isLocalFile():
                    ext = os.path.splitext(url.toLocalFile())[1].lower()
                    if ext in self._supported_extensions:
                        event.acceptProposedAction()
                        return
        event.ignore()
        
    def dropEvent(self, event: QDropEvent) -> None:
        """放下事件"""
        urls = event.mimeData().urls()
        for url in urls:
            if url.isLocalFile():
                file_path = url.toLocalFile()
                # 路径安全验证：规范化路径并检查路径遍历
                normalized = os.path.normpath(os.path.abspath(file_path))
                if '..' in normalized:
                    self._log(f"忽略可疑路径: {os.path.basename(file_path)}")
                    continue
                ext = os.path.splitext(normalized)[1].lower()
                if ext not in self._supported_extensions:
                    continue
                self._add_file_to_queue(normalized)
        event.acceptProposedAction()
        
    def closeEvent(self, event) -> None:
        """关闭事件"""
        # 标记正在关闭：阻止队列中残留的 QTimer 回调再次启动转换
        self._is_closing = True

        # 停止监控器
        if self._hotkey_manager:
            self._hotkey_manager.stop()
        if self._clipboard_monitor:
            self._clipboard_monitor.stop()

        # 取消正在进行的转换（添加超时防止无限等待）
        if self._current_worker:
            if self._current_worker.isRunning():
                self._current_worker.cancel()
                # 等待最多3秒；超时说明线程卡在不可中断的 IO 中
                if not self._current_worker.wait(3000):
                    logger.warning("转换线程未在 3 秒内退出，强制终止（可能残留未完成的输出文件）")
                    self._current_worker.terminate()
                    self._current_worker.wait(500)
            # 释放 QThread 对象，避免 "Destroyed while thread is still running"
            self._current_worker.deleteLater()
            self._current_worker = None

        # 关闭所有残留 Toast，避免单例持有已销毁窗口的回调
        try:
            self._toast_manager.clear_all()
        except Exception as e:
            logger.debug(f"清理 Toast 失败: {e}")

        # 清除临时模板（软件关闭后自动移除）
        clear_temp_template()
            
        event.accept()
        
    def changeEvent(self, event) -> None:
        """窗口状态变化事件"""
        if event.type() == event.Type.WindowStateChange:
            if self.windowState() & Qt.WindowState.WindowMinimized:
                # 窗口最小化时继续后台监控
                pass
        super().changeEvent(event)
        
    # ========== 槽函数 ==========
    
    @Slot()
    def _on_hotkey_triggered(self) -> None:
        """热键触发时的处理"""
        # 显示并激活窗口
        self.show()
        self.raise_()
        self.activateWindow()
        
        # 如果窗口最小化，恢复它
        if self.windowState() & Qt.WindowState.WindowMinimized:
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
            
        self._log("窗口已通过快捷键呼出")
        
    @Slot(str)
    def _on_file_detected(self, file_path: str) -> None:
        """检测到文件时的处理"""
        self._log(f"检测到文件: {os.path.basename(file_path)}")
        
        # 添加到队列
        self._add_file_to_queue(file_path)
        
        # 显示 Toast 提示
        show_file_detected_toast(
            file_path,
            on_convert=lambda: self._start_conversion_with_file(file_path)
        )
        
    @Slot()
    def _on_add_files(self) -> None:
        """添加文件按钮点击"""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "选择要转换的文件",
            "",
            "支持的文件 (*.xmind *.emmx *.mmap *.xlsx *.xls);;XMind 文件;;MindMaster 文件;;MindManager 文件;;Excel 文件;;所有文件")
        
        for file_path in files:
            self._add_file_to_queue(file_path)
            
    @Slot()
    def _on_clear_queue(self) -> None:
        """清空队列"""
        self._file_queue.clear()
        self._file_list.clear()
        self._clear_btn.setEnabled(False)  # 禁用清空按钮
        self._log("文件队列已清空")
    
    @Slot()
    def _on_import_template(self) -> None:
        """导入模板按钮点击"""
        # 如果已有临时模板，点击按钮清除它
        if get_temp_template():
            clear_temp_template()
            self._log("已移除临时模板，将使用默认模板")
            self._update_template_button_style()
            self._toast_manager.show_success("已移除临时模板")
            return
        
        # 打开文件选择对话框
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择用例模板",
            "",
            "Excel 文件 (*.xlsx *.xls);;所有文件")
        if file_path:
            # 验证文件是否为有效的 Excel 文件
            try:
                wb = load_workbook(file_path)
                try:
                    ws = wb.active
                    # 检查是否有内容
                    if ws.max_row < 1 or ws.max_column < 1:
                        raise ValueError("模板文件为空")
                finally:
                    wb.close()
            except ValueError as e:
                QMessageBox.warning(self, "模板无效", str(e))
                return
            except Exception as e:
                QMessageBox.warning(self, "模板无效", f"无法加载模板文件：\n{str(e)}")
                return
            
            # 设置临时模板
            set_temp_template(file_path)
            self._log(f"已导入临时模板: {os.path.basename(file_path)}")
            self._log("提示：临时模板仅在本次会话有效，关闭软件后自动移除")
            self._update_template_button_style()
            self._toast_manager.show_success(f"已导入模板: {os.path.basename(file_path)}")
    
    def _update_template_button_style(self) -> None:
        """更新导入模板按钮样式"""
        if get_temp_template():
            # 已导入模板：显示为移除按钮
            self._import_template_btn.setText("  移除模板  ")
            self._import_template_btn.setStyleSheet("""
                QPushButton {
                    background-color: #E91E63;
                    color: white;
                    font-size: 13px;
                    font-weight: bold;
                    border: none;
                    border-radius: 6px;
                    padding: 8px 16px;
                    min-width: 90px;
                }
                QPushButton:hover {
                    background-color: #F06292;
                    border: 2px solid #F48FB1;
                }
                QPushButton:pressed {
                    background-color: #C2185B;
                    border: 2px solid #AD1457;
                }
            """)
        else:
            # 未导入模板：显示为导入按钮
            self._import_template_btn.setText("  导入模板  ")
            self._import_template_btn.setStyleSheet("""
                QPushButton {
                    background-color: #9C27B0;
                    color: white;
                    font-size: 13px;
                    font-weight: bold;
                    border: none;
                    border-radius: 6px;
                    padding: 8px 16px;
                    min-width: 90px;
                }
                QPushButton:hover {
                    background-color: #BA68C8;
                    border: 2px solid #CE93D8;
                }
                QPushButton:pressed {
                    background-color: #7B1FA2;
                    border: 2px solid #6A1B9A;
                }
            """)
        
    @Slot()
    def _on_convert(self) -> None:
        """开始转换"""
        if not self._file_queue:
            QMessageBox.warning(self, "提示", "请先添加要转换的文件")
            return
            
        # 固定使用 xlsx 格式
        output_format = 'xlsx'
        
        # 开始转换第一个文件
        self._start_conversion(output_format)
        
    @Slot()
    def _on_cancel(self) -> None:
        """取消转换"""
        if self._current_worker:
            self._current_worker.cancel()
            self._log("正在取消转换...")
            
    @Slot()
    def _on_file_double_clicked(self) -> None:
        """文件双击"""
        current_item = self._file_list.currentItem()
        if current_item:
            file_path = current_item.data(Qt.ItemDataRole.UserRole)
            # 显示文件信息
            self._log(f"文件: {os.path.basename(file_path)}")
            
    # ========== 工作线程信号处理 ==========
    
    @Slot(int, str)
    def _on_progress(self, percent: int, message: str) -> None:
        """进度更新"""
        if self._is_closing:
            return
        self._progress_bar.setValue(percent)
        self._progress_bar.setFormat(message)
        self._status_bar.showMessage(message)
        
    @Slot(bool, str, str)
    def _on_conversion_finished(self, success: bool, message: str, output_path: str) -> None:
        """转换完成"""
        if self._is_closing:
            return

        self._progress_bar.setVisible(False)
        self._convert_btn.setVisible(True)
        self._cancel_btn.setVisible(False)

        if success:
            self._log(f"✓ {message}")
            self._log(f"  输出文件: {os.path.basename(output_path)}")
            self._toast_manager.show_success(message)

            # 记录输出路径，供「转换结果」按钮使用
            self._last_output_path = output_path or ''
            self._open_result_btn.setEnabled(bool(self._last_output_path))

            # 从队列移除已转换的文件（按实际路径匹配，而非固定移除第一个）
            if self._current_worker and hasattr(self._current_worker, '_input_path'):
                converted_path = self._current_worker._input_path
                if converted_path in self._file_queue:
                    idx = self._file_queue.index(converted_path)
                    self._file_queue.pop(idx)
                    self._file_list.takeItem(idx)

            # 更新清空按钮状态
            self._clear_btn.setEnabled(len(self._file_queue) > 0)
                
            # 继续转换下一个文件
            if self._file_queue:
                output_format = 'xlsx'
                # 使用 functools.partial 避免闭包问题
                QTimer.singleShot(500, partial(self._start_conversion, output_format))
        else:
            # 用户主动取消不算失败，不弹错误提示
            if message == '转换已取消':
                self._log("转换已取消")
                # 取消后保留队列，允许用户重新发起转换
            else:
                self._log(f"✗ {message}")
                self._toast_manager.show_error(message)
            
        self._current_worker = None
        
    @Slot(str)
    def _on_error(self, error_msg: str) -> None:
        if self._is_closing:
            return
        self._log(f"错误: {error_msg}")
        self._toast_manager.show_error(error_msg)
        self._progress_bar.setVisible(False)
        self._convert_btn.setVisible(True)
        self._cancel_btn.setVisible(False)
        # 清理 worker 引用，允许后续转换
        self._current_worker = None
        # 继续转换队列中的下一个文件
        if self._file_queue:
            output_format = 'xlsx'
            QTimer.singleShot(500, partial(self._start_conversion, output_format))

    @Slot()
    def _on_open_result(self) -> None:
        """打开最近一次转换结果的路径：在资源管理器中定位到该文件。"""
        path = self._last_output_path
        if not path:
            return

        # 槽函数内的未捕获异常会终止进程，这里统一兜底
        try:
            if not os.path.exists(path):
                self._log(f"输出文件已不存在: {path}")
                self._toast_manager.show_error("输出文件已被移动或删除，无法定位")
                self._open_result_btn.setEnabled(False)
                self._last_output_path = ''
                return

            # Windows：在资源管理器中选中该文件
            if sys.platform == 'win32':
                try:
                    subprocess.Popen(['explorer', '/select,', os.path.normpath(path)])
                    return
                except OSError as e:
                    logger.debug(f"explorer /select 失败: {e}")

            # 其他平台/回退：打开所在目录
            folder = os.path.dirname(path)
            if folder and QDesktopServices.openUrl(QUrl.fromLocalFile(folder)):
                return
            self._toast_manager.show_error("无法打开文件所在位置")
        except Exception as e:
            logger.warning(f"打开转换结果失败: {e}")
            self._toast_manager.show_error("无法打开文件所在位置")

    # ========== 辅助方法 ==========
    
    def _add_file_to_queue(self, file_path: str) -> None:
        """添加文件到队列"""
        if file_path in self._file_queue:
            self._log(f"文件已在队列中: {os.path.basename(file_path)}")
            return
            
        self._file_queue.append(file_path)
        
        # 添加到列表
        item = QListWidgetItem(os.path.basename(file_path))
        item.setData(Qt.ItemDataRole.UserRole, file_path)
        item.setToolTip(file_path)
        self._file_list.addItem(item)
        
        # 启用清空按钮
        self._clear_btn.setEnabled(True)
        
        self._log(f"已添加文件: {os.path.basename(file_path)}")
        
    def _start_conversion(self, output_format: str) -> None:
        """开始转换"""
        if self._is_closing or not self._file_queue:
            return
            
        input_path = self._file_queue[0]
        self._start_conversion_internal(input_path, output_format)
        
    def _start_conversion_with_file(self, file_path: str) -> None:
        """从指定文件开始转换"""
        # 如果已有转换在进行，忽略新请求
        if self._current_worker and self._current_worker.isRunning():
            self._log("已有转换正在进行，请等待完成后再试")
            return

        if file_path not in self._file_queue:
            self._add_file_to_queue(file_path)

        output_format = 'xlsx'
        self._start_conversion_internal(file_path, output_format)
        
    def _start_conversion_internal(self, input_path: str, output_format: str) -> None:
        """内部转换启动方法"""
        self._log(f"开始转换: {os.path.basename(input_path)} -> {output_format}")
        
        # 显示进度条
        self._progress_bar.setVisible(True)
        self._progress_bar.setValue(0)
        self._convert_btn.setVisible(False)
        self._cancel_btn.setVisible(True)
        
        # 创建工作线程
        self._current_worker = ConversionWorker(input_path, output_format)
        self._current_worker.progress.connect(self._on_progress)
        self._current_worker.finished.connect(self._on_conversion_finished)
        self._current_worker.error.connect(self._on_error)
        self._current_worker.start()
        
    def bring_to_front(self) -> None:
        """将窗口置顶显示"""
        self.show()
        self.raise_()
        self.activateWindow()
        
        if self.windowState() & Qt.WindowState.WindowMinimized:
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
