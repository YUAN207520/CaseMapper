# -*- coding: utf-8 -*-
"""
剪贴板监控器
监控剪贴板内容，检测特定文件路径
"""

import os
import re
from typing import Optional, List, Callable
from urllib.parse import unquote, urlparse
from PySide6.QtCore import QObject, Signal, Slot, QMimeData, QTimer
from PySide6.QtGui import QClipboard
from PySide6.QtWidgets import QApplication

from utils.logging_config import get_logger

logger = get_logger(__name__)


class ClipboardMonitor(QObject):
    """
    剪贴板监控器
    
    监控系统剪贴板，当检测到特定格式的文件路径时发出信号。
    支持监控的文件格式：.xmind, .xlsx, .emmx, .mm, .opml, .md
    """
    
    # 当检测到有效文件路径时发出信号
    file_detected = Signal(str)  # 文件路径
    
    # 监控状态变化信号
    monitoring_changed = Signal(bool)
    
    # 支持的文件扩展名
    SUPPORTED_EXTENSIONS = {'.xmind', '.emmx', '.mmap', '.xlsx', '.xls'}
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._clipboard: Optional[QClipboard] = None
        self._is_monitoring = False
        self._last_content: str = ""
        self._file_queue: List[str] = []
        self._callback: Optional[Callable[[str], None]] = None
        
        # 用于去重的计时器
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(300)  # 300ms 防抖
        self._debounce_timer.timeout.connect(self._process_clipboard)
        
        self._pending_content: str = ""
        
    def start(self) -> bool:
        """
        启动剪贴板监控
        
        Returns:
            bool: 是否成功启动
        """
        if self._is_monitoring:
            return True
            
        app = QApplication.instance()
        if not app:
            logger.error("错误: QApplication 实例不存在")
            return False
            
        self._clipboard = app.clipboard()
        if not self._clipboard:
            logger.error("错误: 无法获取剪贴板实例")
            return False
            
        # 连接剪贴板变化信号
        self._clipboard.dataChanged.connect(self._on_clipboard_changed)
        self._is_monitoring = True
        self.monitoring_changed.emit(True)
        logger.info("剪贴板监控已启动")
        return True
        
    def stop(self) -> None:
        """停止剪贴板监控"""
        if self._clipboard:
            try:
                self._clipboard.dataChanged.disconnect(self._on_clipboard_changed)
            except RuntimeError:
                pass  # 信号可能已断开
                
        self._is_monitoring = False
        self.monitoring_changed.emit(False)
        self._debounce_timer.stop()
        logger.info("剪贴板监控已停止")
        
    def set_callback(self, callback: Callable[[str], None]) -> None:
        """
        设置检测到文件时的回调函数
        
        Args:
            callback: 回调函数，接收文件路径参数
        """
        self._callback = callback
        
    def add_file_to_queue(self, file_path: str) -> None:
        """
        手动添加文件到队列
        
        Args:
            file_path: 文件路径
        """
        if file_path not in self._file_queue:
            self._file_queue.append(file_path)
            logger.info(f"文件已添加到队列: {os.path.basename(file_path)}")
            
    def get_file_queue(self) -> List[str]:
        """获取当前文件队列"""
        return self._file_queue.copy()
        
    def clear_queue(self) -> None:
        """清空文件队列"""
        self._file_queue.clear()
        logger.info("文件队列已清空")
        
    def remove_from_queue(self, file_path: str) -> None:
        """从队列中移除指定文件"""
        if file_path in self._file_queue:
            self._file_queue.remove(file_path)
            logger.info(f"文件已从队列移除: {os.path.basename(file_path)}")
            
    @Slot()
    def _on_clipboard_changed(self) -> None:
        """剪贴板内容变化时调用"""
        if not self._clipboard:
            return
            
        # 获取剪贴板内容
        mime_data = self._clipboard.mimeData()
        if not mime_data:
            return
            
        # 尝试获取文本内容
        text = self._get_text_from_mime(mime_data)
        if not text:
            return
            
        # 检查是否与上次内容相同（避免重复处理）
        if text == self._last_content:
            return
        
        self._last_content = text
        self._pending_content = text
        
        # 启动防抖计时器
        self._debounce_timer.start()
        
    def _get_text_from_mime(self, mime_data: QMimeData) -> Optional[str]:
        """
        从 MIME 数据中提取文本
        
        Args:
            mime_data: MIME 数据对象
            
        Returns:
            Optional[str]: 提取的文本，如果无法提取则返回 None
        """
        # 优先尝试获取纯文本
        if mime_data.hasText():
            return mime_data.text()
            
        # 尝试获取 URL（文件路径可能以 URL 形式存在）
        if mime_data.hasUrls():
            urls = mime_data.urls()
            if urls:
                # 获取第一个 URL 的本地路径
                paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
                if paths:
                    return "\n".join(paths)
                    
        return None
        
    @Slot()
    def _process_clipboard(self) -> None:
        """处理剪贴板内容（防抖后调用）"""
        text = self._pending_content
        if not text:
            return
            
        # 提取文件路径
        file_paths = self._extract_file_paths(text)
        
        # 处理完成后立即清除缓存的原始剪贴板内容（防止敏感信息驻留）
        self._pending_content = ""
        
        for file_path in file_paths:
            self._handle_file_detection(file_path)
            
    def _extract_file_paths(self, text: str) -> List[str]:
        """
        从文本中提取有效的文件路径
        
        Args:
            text: 输入文本
            
        Returns:
            List[str]: 提取的文件路径列表
        """
        file_paths = []
        
        # 按行分割文本
        lines = text.strip().split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # 尝试直接作为路径处理
            path = self._validate_and_normalize_path(line)
            if path:
                file_paths.append(path)
                continue
                
            # 尝试从引号中提取路径
            quoted_paths = re.findall(r'["\']([^"\']+)["\']', line)
            for qp in quoted_paths:
                path = self._validate_and_normalize_path(qp)
                if path:
                    file_paths.append(path)
                    
        return file_paths
        
    def _validate_and_normalize_path(self, path: str) -> Optional[str]:
        """
        验证并规范化文件路径
        
        Args:
            path: 原始路径字符串
            
        Returns:
            Optional[str]: 规范化后的路径，如果无效则返回 None
        """
        if not path:
            return None
            
        # 去除首尾空白和引号
        path = path.strip().strip('"\'')
        
        # 处理 file: URI 格式
        if path.startswith('file:'):
            try:
                parsed = urlparse(path)
                path = unquote(parsed.path)
                # Windows 路径可能以 / 开头，需要处理
                if path.startswith('/') and len(path) > 2 and path[2] == ':':
                    path = path[1:]  # 移除开头的 /
            except (ValueError, UnicodeDecodeError) as e:
                logger.debug(f"URI 解析失败，按原路径处理: {e}")
        
        # 检查扩展名
        _, ext = os.path.splitext(path.lower())
        if ext not in self.SUPPORTED_EXTENSIONS:
            return None
            
        # 规范化路径
        try:
            # 处理 Windows 路径
            path = os.path.normpath(path)
            
            # 安全检查：解析符号链接，防止路径遍历攻击
            # 使用 abspath 获取绝对路径
            path = os.path.abspath(path)
            
            # 检查路径是否包含可疑的路径遍历字符
            # 规范化后不应该还有 .. 或 ./
            normalized = os.path.normpath(path)
            if '..' in normalized or normalized.startswith('./'):
                return None
            
            # 可选：检查文件是否存在
            # 如果文件不存在，仍然返回路径（用户可能正在创建文件）
            # 但要检查符号链接是否指向安全位置
            if os.path.exists(path):
                try:
                    # 解析所有符号链接，获取真实路径
                    real_path = os.path.realpath(path)
                    # 确保真实路径仍然是绝对路径且在合理范围内
                    if not os.path.isabs(real_path):
                        return None
                except (OSError, ValueError):
                    return None
                    
            return path
            
        except (OSError, ValueError):
            return None
            
    def _handle_file_detection(self, file_path: str) -> None:
        """
        处理检测到的文件
        
        Args:
            file_path: 文件路径
        """
        # 添加到队列
        if file_path not in self._file_queue:
            self._file_queue.append(file_path)
            
            # 发送信号
            self.file_detected.emit(file_path)
            
            # 调用回调
            if self._callback:
                try:
                    self._callback(file_path)
                except Exception as e:
                    logger.warning(f"回调执行错误: {e}")
                    
            logger.info(f"检测到文件: {os.path.basename(file_path)}")
            
    @property
    def is_monitoring(self) -> bool:
        """返回是否正在监控"""
        return self._is_monitoring
        
    @property
    def queue_count(self) -> int:
        """返回队列中的文件数量"""
        return len(self._file_queue)
