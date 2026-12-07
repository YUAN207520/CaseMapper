"""
解析器基类
所有格式解析器都应继承此类并实现 parse 方法
"""
import os
from abc import ABC, abstractmethod
from typing import List
from models.test_case import TestCase


class BaseParser(ABC):
    """
    解析器抽象基类
    
    定义了解析器的统一接口，所有格式的解析器都应该继承此类。
    """
    
    def __init__(self):
        """初始化解析器"""
        self.test_cases: List[TestCase] = []
    
    @abstractmethod
    def parse(self, file_path: str) -> List[TestCase]:
        """
        解析文件并返回测试用例列表
        
        Args:
            file_path: 要解析的文件路径
            
        Returns:
            测试用例对象列表
            
        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 文件格式错误
            NotImplementedError: 子类未实现此方法
        """
        pass
    
    def _validate_file(self, file_path: str, expected_extensions: List[str]) -> None:
        """
        验证文件是否存在且扩展名符合预期
        
        Args:
            file_path: 文件路径
            expected_extensions: 预期的扩展名列表（不包含点，如 ['xmind', 'mm']）
            
        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 文件扩展名不符合预期
        """
        
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")
        
        ext = os.path.splitext(file_path)[1].lower().lstrip('.')
        if ext not in expected_extensions:
            raise ValueError(
                f"文件扩展名应为: {', '.join(expected_extensions)}，"
                f"但得到: {ext}"
            )
    
    def get_test_cases(self) -> List[TestCase]:
        """
        获取解析后的测试用例列表
        
        Returns:
            测试用例列表
        """
        return self.test_cases
