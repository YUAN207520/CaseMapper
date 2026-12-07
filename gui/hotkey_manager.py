# -*- coding: utf-8 -*-
"""
全局热键管理器
使用 pynput 实现全局快捷键功能
"""

import threading
import time
from typing import Callable, Optional
from PySide6.QtCore import QObject, Signal

from utils.logging_config import get_logger

logger = get_logger(__name__)

try:
    from pynput import keyboard
    PYNPUT_AVAILABLE = True
except ImportError:
    PYNPUT_AVAILABLE = False
    keyboard = None


class HotkeyManager(QObject):
    """
    全局热键管理器
    
    使用 pynput 库实现全局快捷键监听，
    无论应用是否在后台都能响应快捷键。
    """
    
    # 当热键触发时发出信号
    hotkey_triggered = Signal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._listener: Optional[keyboard.Listener] = None
        self._hotkey: str = "<ctrl>+<shift>+t"
        self._callback: Optional[Callable] = None
        self._current_keys: set = set()
        self._is_running = False
        self._lock = threading.Lock()  # 线程锁
        self._target_keys: set = set()  # 初始化目标键集合
        self._last_trigger_time: float = 0.0  # 上次触发时间（防重复触发）
        
    def set_hotkey(self, hotkey: str) -> None:
        """
        设置热键组合
        
        Args:
            hotkey: 热键字符串，如 "<ctrl>+<shift>+t"
                   支持的修饰键: <ctrl>, <alt>, <shift>, <cmd>, <win>
        """
        self._hotkey = hotkey
        
    def set_callback(self, callback: Callable) -> None:
        """
        设置热键触发时的回调函数
        
        Args:
            callback: 回调函数
        """
        self._callback = callback
        
    def start(self) -> bool:
        """
        启动全局热键监听
        
        Returns:
            bool: 是否成功启动
        """
        if not PYNPUT_AVAILABLE:
            logger.warning("警告: pynput 库未安装，全局热键功能不可用")
            logger.warning("请运行: pip install pynput")
            return False
            
        if self._is_running:
            return True
            
        try:
            # 解析热键组合
            self._target_keys = self._parse_hotkey(self._hotkey)
            
            # 创建监听器
            self._listener = keyboard.Listener(
                on_press=self._on_press,
                on_release=self._on_release
            )
            self._listener.start()
            self._is_running = True
            logger.info(f"全局热键监听已启动: {self._hotkey}")
            return True
            
        except Exception as e:
            logger.warning(f"启动全局热键监听失败: {e}")
            return False
            
    def stop(self) -> None:
        """停止全局热键监听"""
        with self._lock:
            if self._listener:
                try:
                    self._listener.stop()
                except Exception as e:
                    logger.warning(f"停止热键监听时出错: {e}")
                self._listener = None
            self._is_running = False
            self._current_keys.clear()
        logger.info("全局热键监听已停止")
        
    def _parse_hotkey(self, hotkey: str) -> set:
        """
        解析热键字符串为键集合

        Args:
            hotkey: 热键字符串，如 "<ctrl>+<shift>+t"

        Returns:
            set: 键集合
        """
        if not hotkey or not hotkey.strip():
            return set()

        keys = set()
        parts = hotkey.lower().split("+")
        
        for part in parts:
            part = part.strip()
            # 映射修饰键
            key_mapping = {
                "<ctrl>": keyboard.Key.ctrl_l,
                "<ctrl_l>": keyboard.Key.ctrl_l,
                "<ctrl_r>": keyboard.Key.ctrl_r,
                "<alt>": keyboard.Key.alt_l,
                "<alt_l>": keyboard.Key.alt_l,
                "<alt_r>": keyboard.Key.alt_r,
                "<shift>": keyboard.Key.shift_l,
                "<shift_l>": keyboard.Key.shift_l,
                "<shift_r>": keyboard.Key.shift_r,
                "<cmd>": keyboard.Key.cmd,
                "<win>": keyboard.Key.cmd,
                "<caps_lock>": keyboard.Key.caps_lock,
            }
            
            if part in key_mapping:
                keys.add(key_mapping[part])
            else:
                # 普通字符键
                if part.startswith("<") and part.endswith(">"):
                    # 特殊键如 <tab>, <enter> 等
                    key_name = part[1:-1]
                    if hasattr(keyboard.Key, key_name):
                        keys.add(getattr(keyboard.Key, key_name))
                elif len(part) == 1:
                    # 普通单字符
                    keys.add(keyboard.KeyCode.from_char(part))
                    
        return keys
        
    def _on_press(self, key) -> None:
        """按键按下事件处理"""
        try:
            should_trigger = False
            with self._lock:
                self._current_keys.add(key)
                
                # 检查是否匹配目标热键
                if self._match_hotkey():
                    # 防重复触发：500ms 内只触发一次
                    now = time.monotonic()
                    if now - self._last_trigger_time > 0.5:
                        self._last_trigger_time = now
                        should_trigger = True
            
            # 在锁外触发信号，避免死锁
            if should_trigger:
                self._trigger()
        except Exception as e:
            logger.warning(f"处理按键按下事件时出错: {e}")
            
    def _on_release(self, key) -> None:
        """按键释放事件处理"""
        try:
            with self._lock:
                # 移除释放的键
                self._current_keys.discard(key)
                # 也尝试移除对应的左右键
                if keyboard and key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
                    self._current_keys.discard(keyboard.Key.ctrl_l)
                    self._current_keys.discard(keyboard.Key.ctrl_r)
                elif keyboard and key in (keyboard.Key.alt_l, keyboard.Key.alt_r):
                    self._current_keys.discard(keyboard.Key.alt_l)
                    self._current_keys.discard(keyboard.Key.alt_r)
                elif keyboard and key in (keyboard.Key.shift_l, keyboard.Key.shift_r):
                    self._current_keys.discard(keyboard.Key.shift_l)
                    self._current_keys.discard(keyboard.Key.shift_r)
        except Exception as e:
            logger.warning(f"处理按键释放事件时出错: {e}")
            
    def _match_hotkey(self) -> bool:
        """检查当前按键是否匹配目标热键"""
        if not keyboard:
            return False
            
        # 检查是否所有目标键都被按下
        for target_key in self._target_keys:
            # 检查精确匹配
            if target_key in self._current_keys:
                continue
            # 检查左右键匹配
            try:
                if isinstance(target_key, keyboard.Key):
                    if target_key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
                        if keyboard.Key.ctrl_l in self._current_keys or keyboard.Key.ctrl_r in self._current_keys:
                            continue
                    elif target_key in (keyboard.Key.alt_l, keyboard.Key.alt_r):
                        if keyboard.Key.alt_l in self._current_keys or keyboard.Key.alt_r in self._current_keys:
                            continue
                    elif target_key in (keyboard.Key.shift_l, keyboard.Key.shift_r):
                        if keyboard.Key.shift_l in self._current_keys or keyboard.Key.shift_r in self._current_keys:
                            continue
            except (AttributeError, TypeError) as e:
                logger.debug(f"热键匹配时跳过无效键: {e}")
            return False
        return True
        
    def _trigger(self) -> None:
        """触发热键回调"""
        # 只发送信号，让 Qt 在主线程中处理回调
        # 避免在监听线程中直接调用回调函数
        self.hotkey_triggered.emit()
                
    @property
    def is_running(self) -> bool:
        """返回监听器是否正在运行"""
        return self._is_running
        
    @property
    def is_available(self) -> bool:
        """返回 pynput 是否可用"""
        return PYNPUT_AVAILABLE
