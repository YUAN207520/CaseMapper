"""
生成器基类
所有格式生成器都应继承此类并实现 generate 方法
"""
import os
from abc import ABC, abstractmethod
from typing import List
from models.test_case import TestCase


class BaseGenerator(ABC):
    """
    生成器抽象基类
    
    定义了生成器的统一接口，所有格式的生成器都应该继承此类。
    """
    
    def __init__(self, **kwargs):
        """
        初始化生成器
        
        Args:
            **kwargs: 生成器特定的配置参数
        """
        self.test_cases: List[TestCase] = []
        self.config = kwargs
    
    @abstractmethod
    def generate(self, test_cases: List[TestCase], output_file: str) -> str:
        """
        生成文件
        
        Args:
            test_cases: 测试用例列表
            output_file: 输出文件路径
            
        Returns:
            实际输出的文件路径
            
        Raises:
            IOError: 文件写入失败
            NotImplementedError: 子类未实现此方法
        """
        pass
    
    def _validate_output_file(self, output_file: str, expected_extension: str) -> str:
        """
        验证并规范化输出文件路径
        
        Args:
            output_file: 输出文件路径
            expected_extension: 预期的扩展名（不包含点，如 'mm'）
            
        Returns:
            规范化后的文件路径（确保有正确的扩展名）
        """
        
        if not output_file:
            raise ValueError("输出文件路径不能为空")
        
        # 获取目录路径
        output_dir = os.path.dirname(output_file)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)
        
        # 确保文件扩展名正确
        ext = os.path.splitext(output_file)[1].lower().lstrip('.')
        if ext != expected_extension:
            output_file = output_file + '.' + expected_extension
        
        return output_file
