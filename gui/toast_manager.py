# -*- coding: utf-8 -*-
"""
Toast 通知管理器
显示短暂的提示消息
"""

import os
import threading
from typing import Optional, List, Callable, Dict
from PySide6.QtCore import (
    QObject, Signal, Slot, QTimer, Qt, 
    QPropertyAnimation, QPoint, QSize, QEasingCurve
)
from PySide6.QtWidgets import (
    QWidget, QLabel, QPushButton, QHBoxLayout, 
    QVBoxLayout, QGraphicsDropShadowEffect, QApplication
)
from PySide6.QtGui import QColor, QCursor
from functools import partial


class ToastWidget(QWidget):
    """
    Toast 通知窗口
    
    显示在屏幕边缘的临时通知，支持自动消失和手动关闭。
    """
    
    # 点击信号
    clicked = Signal()
    action_clicked = Signal()
    
    # Toast 类型
    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    
    # 类型对应的颜色
    TYPE_COLORS = {
        INFO: QColor(52, 152, 219),      # 蓝色
        SUCCESS: QColor(46, 204, 113),   # 绿色
        WARNING: QColor(241, 196, 15),   # 黄色
        ERROR: QColor(231, 76, 60),      # 红色
    }
    
    def __init__(
        self, 
        message: str, 
        toast_type: str = "info",
        duration: int = 3000,
        show_action: bool = False,
        action_text: str = "确定",
        parent=None
    ):
        super().__init__(parent)
        
        self._message = message
        self._toast_type = toast_type
        self._duration = duration
        self._show_action = show_action
        self._action_text = action_text
        self._auto_close_timer: Optional[QTimer] = None

        self._setup_ui()
        self._setup_animations()
        self._setup_timer()
        
    def _setup_ui(self) -> None:
        """设置 UI"""
        # 窗口属性
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        
        # 主容器
        self._container = QWidget(self)
        self._container.setObjectName("toast_container")
        
        # 设置样式
        accent_color = self.TYPE_COLORS.get(self._toast_type, self.TYPE_COLORS[self.INFO])
        self._container.setStyleSheet(f"""
            #toast_container {{
                background-color: rgba(45, 52, 54, 0.95);
                border-radius: 8px;
                border-left: 4px solid {accent_color.name()};
            }}
            QLabel {{
                color: white;
                font-size: 14px;
            }}
            QPushButton {{
                background-color: {accent_color.name()};
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 16px;
                font-size: 13px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {accent_color.lighter(120).name()};
            }}
            QPushButton:pressed {{
                background-color: {accent_color.darker(120).name()};
            }}
            #close_button {{
                background-color: transparent;
                color: rgba(255, 255, 255, 0.6);
                padding: 4px;
                font-size: 16px;
            }}
            #close_button:hover {{
                color: white;
            }}
        """)
        
        # 主布局
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self._container)
        
        # 内容布局
        content_layout = QHBoxLayout(self._container)
        content_layout.setContentsMargins(16, 12, 12, 12)
        content_layout.setSpacing(12)
        
        # 消息标签
        self._message_label = QLabel(self._message)
        self._message_label.setWordWrap(True)
        self._message_label.setMaximumWidth(400)
        content_layout.addWidget(self._message_label, 1)
        
        # 操作按钮
        if self._show_action:
            self._action_button = QPushButton(self._action_text)
            self._action_button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self._action_button.clicked.connect(self._on_action_clicked)
            content_layout.addWidget(self._action_button)
            
        # 关闭按钮
        self._close_button = QPushButton("×")
        self._close_button.setObjectName("close_button")
        self._close_button.setFixedSize(24, 24)
        self._close_button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._close_button.clicked.connect(self._on_close_clicked)
        content_layout.addWidget(self._close_button)
        
        # 添加阴影效果
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 0, 0, 80))
        shadow.setOffset(0, 4)
        self._container.setGraphicsEffect(shadow)
        
        # 设置固定大小策略
        self.adjustSize()
        
    def _setup_animations(self) -> None:
        """设置动画"""
        # 滑入动画
        self._slide_animation = QPropertyAnimation(self, b"pos")
        self._slide_animation.setDuration(300)
        self._slide_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        
        # 透明度动画
        self._opacity_animation = QPropertyAnimation(self, b"windowOpacity")
        self._opacity_animation.setDuration(200)

        # 跟踪 finished -> _close_slot 的连接状态，避免重复 connect/错误 disconnect
        self._close_slot_connected = False
        
    def _setup_timer(self) -> None:
        """设置自动关闭计时器"""
        if self._duration > 0:
            self._auto_close_timer = QTimer(self)
            self._auto_close_timer.setSingleShot(True)
            self._auto_close_timer.timeout.connect(self.slide_out)
            self._auto_close_timer.start(self._duration)
            
    def slide_in(self, start_pos: QPoint, end_pos: QPoint) -> None:
        """
        滑入动画
        
        Args:
            start_pos: 起始位置
            end_pos: 结束位置
        """
        self.move(start_pos)
        self.show()
        
        self._slide_animation.setStartValue(start_pos)
        self._slide_animation.setEndValue(end_pos)
        
        self._opacity_animation.setStartValue(0.0)
        self._opacity_animation.setEndValue(1.0)
        
        self._slide_animation.start()
        self._opacity_animation.start()
        
    def slide_out(self) -> None:
        """滑出动画"""
        # 停止自动关闭计时器，避免与关闭动画产生竞态
        if self._auto_close_timer is not None and self._auto_close_timer.isActive():
            self._auto_close_timer.stop()

        # 只断开自己连接的 close 槽，避免误伤其他信号
        self._disconnect_close_slot()

        self._slide_animation.setDirection(QPropertyAnimation.Direction.Backward)
        self._opacity_animation.setStartValue(1.0)
        self._opacity_animation.setEndValue(0.0)

        self._slide_animation.finished.connect(self._close_slot)
        self._close_slot_connected = True
        self._slide_animation.start()
        self._opacity_animation.start()

    def _disconnect_close_slot(self) -> None:
        """断开 finished -> _close_slot，幂等。"""
        if not self._close_slot_connected:
            return
        self._slide_animation.finished.disconnect(self._close_slot)
        self._close_slot_connected = False

    def _close_slot(self) -> None:
        """滑出动画结束后的关闭处理。"""
        self._disconnect_close_slot()
        self.close()
        
    def _on_close_clicked(self) -> None:
        """关闭按钮点击"""
        if self._auto_close_timer:
            self._auto_close_timer.stop()
        self.slide_out()
        
    def _on_action_clicked(self) -> None:
        """操作按钮点击"""
        self.action_clicked.emit()
        self._on_close_clicked()
        
    def mousePressEvent(self, event) -> None:
        """鼠标点击事件"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class ToastManager(QObject):
    """
    Toast 通知管理器
    
    管理所有 Toast 通知的显示、布局和生命周期。
    使用线程安全的单例模式。
    """
    
    _instance: Optional['ToastManager'] = None
    _lock = threading.Lock()  # 单例线程锁（模块级创建，避免延迟初始化竞态）
    
    # Toast 显示位置
    TOP_RIGHT = "top_right"
    TOP_LEFT = "top_left"
    BOTTOM_RIGHT = "bottom_right"
    BOTTOM_LEFT = "bottom_left"
    TOP_CENTER = "top_center"
    BOTTOM_CENTER = "bottom_center"
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._toasts: List[ToastWidget] = []
        self._position = self.TOP_RIGHT
        self._margin = 20
        self._spacing = 10
        self._max_toasts = 5
        self._connections: Dict[ToastWidget, object] = {}  # 存储信号连接
        
    @classmethod
    def instance(cls) -> 'ToastManager':
        """获取单例实例（线程安全）"""
        if cls._instance is None:
            with cls._lock:
                # 双重检查锁定
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance
        
    def set_position(self, position: str) -> None:
        """设置 Toast 显示位置"""
        self._position = position
        
    def set_margin(self, margin: int) -> None:
        """设置边距"""
        self._margin = margin
        
    def set_spacing(self, spacing: int) -> None:
        """设置 Toast 间距"""
        self._spacing = spacing
        
    def show_toast(
        self,
        message: str,
        toast_type: str = ToastWidget.INFO,
        duration: int = 3000,
        show_action: bool = False,
        action_text: str = "确定",
        on_action: Optional[Callable] = None
    ) -> ToastWidget:
        """
        显示 Toast 通知
        
        Args:
            message: 消息内容
            toast_type: 通知类型 (info, success, warning, error)
            duration: 显示时长（毫秒），0 表示不自动关闭
            show_action: 是否显示操作按钮
            action_text: 操作按钮文本
            on_action: 操作按钮点击回调
            
        Returns:
            ToastWidget: Toast 实例
        """
        # 检查是否超过最大数量
        if len(self._toasts) >= self._max_toasts:
            oldest = self._toasts.pop(0)
            oldest.close()
            
        # 创建 Toast
        toast = ToastWidget(
            message=message,
            toast_type=toast_type,
            duration=duration,
            show_action=show_action,
            action_text=action_text
        )
        
        # 连接信号
        if on_action:
            toast.action_clicked.connect(on_action)
        
        # 使用 partial 代替 lambda，避免闭包问题
        connection = toast.destroyed.connect(partial(self._on_toast_destroyed, toast))
        self._connections[toast] = connection
        
        # 计算位置
        self._toasts.append(toast)
        start_pos, end_pos = self._calculate_position(toast)
        
        # 显示动画
        toast.slide_in(start_pos, end_pos)
        
        # 更新其他 Toast 位置
        self._update_toast_positions()
        
        return toast
        
    def show_info(self, message: str, duration: int = 3000) -> ToastWidget:
        """显示信息提示"""
        return self.show_toast(message, ToastWidget.INFO, duration)
        
    def show_success(self, message: str, duration: int = 3000) -> ToastWidget:
        """显示成功提示"""
        return self.show_toast(message, ToastWidget.SUCCESS, duration)
        
    def show_warning(self, message: str, duration: int = 3000) -> ToastWidget:
        """显示警告提示"""
        return self.show_toast(message, ToastWidget.WARNING, duration)
        
    def show_error(self, message: str, duration: int = 3000) -> ToastWidget:
        """显示错误提示"""
        return self.show_toast(message, ToastWidget.ERROR, duration)
        
    def show_confirm(
        self,
        message: str,
        action_text: str = "确定",
        on_action: Optional[Callable] = None,
        duration: int = 5000
    ) -> ToastWidget:
        """显示确认提示（带操作按钮）"""
        return self.show_toast(
            message=message,
            toast_type=ToastWidget.INFO,
            duration=duration,
            show_action=True,
            action_text=action_text,
            on_action=on_action
        )
        
    def _calculate_position(self, toast: ToastWidget) -> tuple:
        """
        计算 Toast 的起始和结束位置
        
        Args:
            toast: Toast 实例
            
        Returns:
            tuple: (起始位置, 结束位置)
        """
        # 获取屏幕尺寸
        screen = QApplication.primaryScreen()
        if not screen:
            return QPoint(0, 0), QPoint(0, 0)
            
        screen_geometry = screen.availableGeometry()
        toast_size = toast.size()
        
        # 计算索引偏移
        try:
            index = self._toasts.index(toast)
        except ValueError:
            index = 0
        offset_y = index * (toast_size.height() + self._spacing)
        
        # 根据位置计算坐标
        if self._position == self.TOP_RIGHT:
            end_x = screen_geometry.right() - toast_size.width() - self._margin
            end_y = screen_geometry.top() + self._margin + offset_y
            start_x = screen_geometry.right() + 10
            start_y = end_y
        elif self._position == self.TOP_LEFT:
            end_x = screen_geometry.left() + self._margin
            end_y = screen_geometry.top() + self._margin + offset_y
            start_x = screen_geometry.left() - toast_size.width() - 10
            start_y = end_y
        elif self._position == self.BOTTOM_RIGHT:
            end_x = screen_geometry.right() - toast_size.width() - self._margin
            end_y = screen_geometry.bottom() - toast_size.height() - self._margin - offset_y
            start_x = screen_geometry.right() + 10
            start_y = end_y
        elif self._position == self.BOTTOM_LEFT:
            end_x = screen_geometry.left() + self._margin
            end_y = screen_geometry.bottom() - toast_size.height() - self._margin - offset_y
            start_x = screen_geometry.left() - toast_size.width() - 10
            start_y = end_y
        elif self._position == self.TOP_CENTER:
            end_x = screen_geometry.center().x() - toast_size.width() // 2
            end_y = screen_geometry.top() + self._margin + offset_y
            start_x = end_x
            start_y = screen_geometry.top() - toast_size.height() - 10
        else:  # BOTTOM_CENTER
            end_x = screen_geometry.center().x() - toast_size.width() // 2
            end_y = screen_geometry.bottom() - toast_size.height() - self._margin - offset_y
            start_x = end_x
            start_y = screen_geometry.bottom() + 10
            
        return QPoint(int(start_x), int(start_y)), QPoint(int(end_x), int(end_y))
        
    def _update_toast_positions(self) -> None:
        """更新所有 Toast 的位置"""
        for i, toast in enumerate(self._toasts):
            if toast.isVisible():
                _, end_pos = self._calculate_position(toast)
                toast.move(end_pos)
                
    def _on_toast_destroyed(self, toast: ToastWidget) -> None:
        """Toast 销毁时的处理"""
        # 清理信号连接记录
        if toast in self._connections:
            del self._connections[toast]
        
        if toast in self._toasts:
            self._toasts.remove(toast)
            self._update_toast_positions()
            
    def clear_all(self) -> None:
        """清除所有 Toast"""
        for toast in self._toasts:
            toast.close()
        self._toasts.clear()


# 便捷函数
def show_toast(message: str, toast_type: str = ToastWidget.INFO, duration: int = 3000) -> ToastWidget:
    """显示 Toast 通知的便捷函数"""
    return ToastManager.instance().show_toast(message, toast_type, duration)


def show_file_detected_toast(file_path: str, on_convert: Optional[Callable] = None) -> ToastWidget:
    """
    显示文件检测到的 Toast
    
    Args:
        file_path: 检测到的文件路径
        on_convert: 点击转换按钮的回调
        
    Returns:
        ToastWidget: Toast 实例
    """
    filename = os.path.basename(file_path)
    message = f"已捕获文件：{filename}"
    
    return ToastManager.instance().show_toast(
        message=message,
        toast_type=ToastWidget.SUCCESS,
        duration=0,  # 不自动关闭，等待用户操作
        show_action=True,
        action_text="开始转换",
        on_action=on_convert
    )
