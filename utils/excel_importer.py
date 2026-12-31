"""
Excel 导入工具模块
负责从 Excel 文件读取测试用例数据并转换为标准数据结构
"""
from typing import List, Optional, Tuple
import os
import re

import pandas as pd
from models.test_case import TestCase
from utils.logging_config import get_logger

logger = get_logger(__name__)


class ExcelImporter:
    """
    Excel 导入器
    
    从 Excel 文件读取测试用例数据并转换为标准化的 TestCase 对象列表。
    处理空值、换行符分隔的步骤等复杂情况。
    支持两种格式：
    1. 简单格式：第1行是表头（序号, 模块名称, 子模块, 用例标题...）
    2. 标准模板格式：第8行是表头（Test Case ID, RD ID, Case_Priority...）
    """
    
    # 安全限制常量
    MAX_FILE_SIZE = 100 * 1024 * 1024  # 最大文件大小 100MB
    
    # 简单格式表头定义
    SIMPLE_HEADERS = ['序号', '模块名称', '子模块', '用例标题', '预置条件', '测试步骤', '预期结果', '优先级']

    # 模板表头识别关键词（用于 _detect_format 打分）
    TEMPLATE_HEADER_KEYWORDS = [
        'test case id', 'testcase id', '测试caseid', '用例id', 'case id', 'case-id',
        'test steps', 'test_steps', '测试步骤', '操作步骤',
        'expected result', '期望结果', '预期结果',
        'rd id', 'rd_id', '需求id', 'case_priority', 'case priority', '优先级',
        'pre-condition', 'precondition', '预置条件', '前置条件',
        'test goal', '测试目的', 'customer reqid', '客户需求',
    ]
    
    # 标准模板格式表头关键词映射（与 excel_exporter.py 的 COLUMN_KEYWORDS 保持一致）
    TEMPLATE_COLUMN_KEYWORDS = {
        'test_case_id': ['test case id', 'testcase id', 'testcaseid', 'case id', 'case-id', 'case no', '测试caseid', '用例id', '用例编号', '用例序号', '序号'],
        'rd_id': ['rd id', 'rd_id', '需求id', '需求编号', 'fsr', 'tsr', 'requirement id'],
        'priority': ['case_priority', 'case priority', 'priority', '优先级', '用例优先级', '重要级'],
        'precondition': ['pre-condition', 'precondition', '前置条件', '前提条件', '预置条件', 'prerequisite'],
        'test_steps': ['test steps', 'test_steps', '测试步骤', '操作步骤', '执行步骤', '步骤', 'test procedure'],
        'expected_result': ['expected result', 'expected_result', '期望结果', '预期结果', 'expected results', '预期输出'],
        'test_goal': ['test goal', 'test_goal', '测试目的', '测试目标', 'test objective', 'test purpose'],
    }
    
    def __init__(self):
        """初始化 Excel 导入器"""
        self.test_cases: List[TestCase] = []
    
    def parse(self, excel_file: str) -> List[TestCase]:
        """
        解析 Excel 文件（接口方法）
        
        Args:
            excel_file: Excel 文件路径
            
        Returns:
            测试用例对象列表
        """
        return self.import_from_excel(excel_file)
    
    def import_from_excel(self, excel_file: str) -> List[TestCase]:
        """
        从 Excel 文件导入测试用例
        
        自动检测 Excel 文件格式（简单格式或标准模板格式），
        并使用对应的解析方法。
        
        Args:
            excel_file: Excel 文件路径
            
        Returns:
            测试用例对象列表
        """
        # 检查文件是否存在
        if not os.path.exists(excel_file):
            raise ValueError(f'文件不存在: {excel_file}')

        # 检查文件大小，防止内存耗尽
        file_size = os.path.getsize(excel_file)
        if file_size > self.MAX_FILE_SIZE:
            raise ValueError(f'文件过大 ({file_size / 1024 / 1024:.1f}MB)，最大支持 {self.MAX_FILE_SIZE // 1024 // 1024}MB')
        
        # 首先尝试检测文件格式
        try:
            format_type, header_row = self._detect_format(excel_file)
        except Exception as e:
            raise ValueError(f'无法读取 Excel 文件，可能已损坏: {e}')

        if format_type == 'simple':
            # 简单格式：第1行是表头
            try:
                df = pd.read_excel(excel_file, engine='openpyxl', header=0)
            except Exception as e:
                raise ValueError(f'无法读取 Excel 文件，可能已损坏: {e}')
            self._validate_simple_headers(df)
            self._process_simple_data(df)
        else:
            # 标准模板格式：header_row 是表头行
            try:
                df = pd.read_excel(excel_file, engine='openpyxl', header=header_row - 1)
            except Exception as e:
                raise ValueError(f'无法读取 Excel 文件，可能已损坏: {e}')
            self._process_template_data(df)
        
        return self.test_cases
    
    def _detect_format(self, excel_file: str) -> Tuple[str, int]:
        """
        检测 Excel 文件格式
        
        Args:
            excel_file: Excel 文件路径
            
        Returns:
            (格式类型, 表头行号)
            格式类型: 'simple' 或 'template'
        """
        # 读取前20行来检测格式（覆盖表头可能在第11行及以后的情况）
        df = pd.read_excel(excel_file, engine='openpyxl', header=None, nrows=20)

        # 空 Excel 文件保护
        if df.empty or len(df) == 0:
            return ('simple', 1)

        # 检查第1行是否包含简单格式的表头（需同时命中的列名不少于2个）
        first_row_text = ' '.join(df.iloc[0].astype(str).str.lower().str.strip().tolist())
        simple_hits = sum(1 for h in self.SIMPLE_HEADERS if h.lower() in first_row_text)
        if simple_hits >= 2:
            return ('simple', 1)

        # 检查是否有标准模板格式的表头（通常在第8行，也可能更靠后）
        # 按命中关键词数量评分，取最高分且不少于2个的行，避免统计行/说明行被误判
        best_row = 0
        best_score = 0
        for row_idx in range(min(20, len(df))):
            row_values = df.iloc[row_idx].astype(str).str.lower().str.strip().tolist()
            row_text = ' '.join(row_values)
            score = sum(
                1 for kw in self.TEMPLATE_HEADER_KEYWORDS if kw in row_text
            )
            if score > best_score:
                best_score = score
                best_row = row_idx + 1
        if best_score >= 2:
            return ('template', best_row)  # 返回1-based行号

        # 默认假设为简单格式
        return ('simple', 1)
    
    def _validate_simple_headers(self, df: pd.DataFrame) -> None:
        """
        验证简单格式 Excel 表头是否正确
        
        Args:
            df: pandas DataFrame
            
        Raises:
            ValueError: 如果表头不符合要求
        """
        actual_headers = [str(h).strip() for h in df.columns]
        
        # 检查是否所有必需的表头都存在
        missing_headers = set(self.SIMPLE_HEADERS) - set(actual_headers)
        if missing_headers:
            raise ValueError(
                f"Excel 文件表头不正确，缺少以下列：{missing_headers}\n"
                f"要求的表头：{self.SIMPLE_HEADERS}\n"
                f"实际的表头：{actual_headers}"
            )
    
    def _find_column_by_keywords(self, df: pd.DataFrame, keywords: List[str], exclude_keywords: List[str] = None) -> Optional[str]:
        """
        通过关键词查找列名
        
        Args:
            df: pandas DataFrame
            keywords: 关键词列表
            exclude_keywords: 要排除的关键词列表
            
        Returns:
            匹配的列名，如果未找到返回 None
        """
        for col in df.columns:
            col_lower = str(col).lower().replace('\n', ' ').replace('（', '(').replace('）', ')').replace('\u3000', ' ').replace('：', ':')
            
            # 检查是否包含排除关键词
            if exclude_keywords:
                if any(ex.lower() in col_lower for ex in exclude_keywords):
                    continue
            
            for keyword in keywords:
                if keyword.lower() in col_lower:
                    return col
        return None
    
    def _process_simple_data(self, df: pd.DataFrame) -> None:
        """
        处理简单格式数据并转换为 TestCase 对象
        
        Args:
            df: pandas DataFrame
        """
        self.test_cases = []
        
        # 遍历每一行
        for idx, row in df.iterrows():
            try:
                # 获取并清洗数据
                module = self._clean_string(row.get('模块名称', ''))
                submodule = self._clean_string(row.get('子模块', ''))
                title = self._clean_string(row.get('用例标题', ''))
                precondition = self._clean_string(row.get('预置条件', ''))
                steps_str = self._clean_string(row.get('测试步骤', ''))
                expected_result = self._clean_string(row.get('预期结果', ''))
                priority = self._clean_string(row.get('优先级', ''))
                
                # 验证必需字段（子模块允许为空：思维导图中部分用例没有中间层级）
                if not module:
                    logger.warning(f"警告：第 {idx + 2} 行缺少模块名称，已跳过")
                    continue
                if not title:
                    logger.warning(f"警告：第 {idx + 2} 行缺少用例标题，已跳过")
                    continue
                
                # 解析步骤字符串（支持换行符分隔）
                steps = self._parse_steps(steps_str)
                
                # 创建 TestCase 对象
                test_case = TestCase(
                    模块标题=module,
                    所属模块=submodule,
                    用例标题=title,
                    前置条件=precondition if precondition else '',
                    测试步骤='\n'.join(steps) if steps else '',
                    预期结果=expected_result if expected_result else '',
                    优先级=priority if priority else '中'
                )
                
                self.test_cases.append(test_case)
                
            except Exception as e:
                logger.warning(f"警告：第 {idx + 2} 行数据处理失败：{str(e)}，已跳过")
                continue
    
    def _process_template_data(self, df: pd.DataFrame) -> None:
        """
        处理标准模板格式数据并转换为 TestCase 对象
        
        Args:
            df: pandas DataFrame（表头已被正确识别）
        """
        self.test_cases = []
        
        # 查找各列的位置
        # RD ID 列需要排除 Customer ReqID
        rd_id_col = self._find_column_by_keywords(df, self.TEMPLATE_COLUMN_KEYWORDS['rd_id'], 
                                                   exclude_keywords=['customer reqid', '客户需求', 'cust reqid'])
        # 如果未找到 RD ID 列，回退到 test_case_id 列作为模块来源
        if rd_id_col is None:
            rd_id_col = self._find_column_by_keywords(df, self.TEMPLATE_COLUMN_KEYWORDS['test_case_id'],
                                                       exclude_keywords=['auto', 'customer'])
            if rd_id_col is not None:
                logger.warning(
                    f"警告：未找到 RD ID 列，已回退使用列 {rd_id_col!r} 提取模块信息，"
                    "模块/子模块划分可能不准确"
                )
        if rd_id_col is None:
            logger.warning("警告：未找到 RD ID 列，无法提取模块信息，所有用例可能被跳过")
        priority_col = self._find_column_by_keywords(df, self.TEMPLATE_COLUMN_KEYWORDS['priority'])
        precondition_col = self._find_column_by_keywords(df, self.TEMPLATE_COLUMN_KEYWORDS['precondition'])
        steps_col = self._find_column_by_keywords(df, self.TEMPLATE_COLUMN_KEYWORDS['test_steps'])
        expected_col = self._find_column_by_keywords(df, self.TEMPLATE_COLUMN_KEYWORDS['expected_result'])
        test_goal_col = self._find_column_by_keywords(df, self.TEMPLATE_COLUMN_KEYWORDS['test_goal'])
        
        # 未匹配列警告
        missing_cols = []
        if priority_col is None: missing_cols.append('优先级')
        if precondition_col is None: missing_cols.append('前置条件')
        if steps_col is None: missing_cols.append('测试步骤')
        if expected_col is None: missing_cols.append('预期结果')
        if test_goal_col is None: missing_cols.append('测试目的')
        if missing_cols:
            logger.warning(f"警告：以下列未在模板中找到，对应字段将为空: {', '.join(missing_cols)}")
        
        # 遍历每一行
        for idx, row in df.iterrows():
            try:
                # 从 RD ID 列解析模块和子模块
                rd_id = self._clean_string(row[rd_id_col] if rd_id_col is not None else '')
                module, submodule = self._parse_rd_id(rd_id)

                # 获取其他字段
                priority = self._clean_string(row[priority_col] if priority_col is not None else '')
                precondition = self._clean_string(row[precondition_col] if precondition_col is not None else '')
                steps_str = self._clean_string(row[steps_col] if steps_col is not None else '')
                expected_result = self._clean_string(row[expected_col] if expected_col is not None else '')

                # 用例标题：优先使用测试目的，如果没有则使用模块名
                test_goal = self._clean_string(row[test_goal_col] if test_goal_col is not None else '')
                title = test_goal if test_goal else f"{module}-{submodule}"
                
                # 验证必需字段
                if not module:
                    logger.warning(f"警告：模板格式第 {idx + 2} 行模块名称为空，已跳过")
                    continue
                if not title:
                    logger.warning(f"警告：模板格式第 {idx + 2} 行用例标题为空，已跳过")
                    continue
                
                # 创建 TestCase 对象
                test_case = TestCase(
                    模块标题=module,
                    所属模块=submodule if submodule else '',
                    用例标题=title,
                    前置条件=precondition,
                    测试步骤=steps_str,
                    预期结果=expected_result,
                    优先级=self._normalize_priority(priority)
                )
                
                self.test_cases.append(test_case)
                
            except Exception as e:
                # 跳过空行或错误行，记录警告
                logger.warning(f"警告：模板格式第 {idx + 2} 行处理失败：{str(e)}，已跳过")
                continue
    
    def _parse_rd_id(self, rd_id: str) -> Tuple[str, str]:
        """
        从 RD ID 解析模块和子模块
        
        格式：模块-子模块
        
        Args:
            rd_id: RD ID 字符串
            
        Returns:
            (模块, 子模块) 元组
        """
        if not rd_id:
            return ('', '')
        
        # 尝试按 "-" 分割
        if '-' in rd_id:
            parts = rd_id.split('-', 1)
            return (parts[0].strip(), parts[1].strip() if len(parts) > 1 else '')
        
        # 如果没有 "-"，整体作为模块名
        return (rd_id.strip(), '')
    
    def _normalize_priority(self, priority: str) -> str:
        """
        标准化优先级字段
        
        Args:
            priority: 原始优先级字符串
            
        Returns:
            标准化的优先级（高、中、低）
        """
        if not priority:
            return '中'
        
        priority_lower = priority.lower().strip()
        
        # P0, P1 等格式
        if priority_lower in ['p0', 'critical', '高']:
            return '高'
        elif priority_lower in ['p1', 'high', '中高']:
            return '中高'
        elif priority_lower in ['p2', 'medium', '中']:
            return '中'
        elif priority_lower in ['p2l', '中低']:
            return '中低'
        elif priority_lower in ['p3', 'low', '低']:
            return '低'
        
        # 直接返回原值
        return priority
    
    def _clean_string(self, value) -> str:
        """
        清洗字符串数据

        Args:
            value: 待清洗的值

        Returns:
            清洗后的字符串
        """
        if value is None:
            return ''

        # pd.isna 对 list/dict 会抛异常，先做类型检查
        if isinstance(value, (list, dict)):
            return str(value)

        try:
            if pd.isna(value):
                return ''
        except (TypeError, ValueError):
            pass
        
        # 转换为字符串并去除首尾空白
        result = str(value).strip()
        
        # 处理 NaN 字符串
        if result == 'nan' or result == 'NaN':
            return ''
        
        return result
    
    def _parse_steps(self, steps_str: str) -> List[str]:
        """
        解析步骤字符串
        
        支持以下格式：
        1. 换行符分隔的步骤
        2. 带编号的步骤（如 "1. 步骤一"）
        
        Args:
            steps_str: 步骤字符串
            
        Returns:
            步骤列表
        """
        if not steps_str:
            return []
        
        # 按换行符分割
        lines = steps_str.split('\n')
        
        steps = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # 尝试去除步骤编号（如 "1. "、"1、" "步骤1："等）
            cleaned_step = self._remove_step_number(line)
            steps.append(cleaned_step)
        
        return steps
    
    def _remove_step_number(self, text: str) -> str:
        """
        去除步骤编号
        
        Args:
            text: 带编号的文本
            
        Returns:
            去除编号后的文本
        """
        
        # 匹配以下模式：
        # 1. "1. 步骤" -> "步骤"
        # 2. "1、步骤" -> "步骤"
        # 3. "1) 步骤" -> "步骤"
        # 4. "步骤1：" -> "步骤"
        # 5. "Step 1:" -> "Step 1:"
        patterns = [
            r'^\d+[\.\)、]\s*',  # 1. / 1、 / 1)
            r'^步骤\d+[:：]\s*',  # 步骤1：/ 步骤1:
            r'^Step\s*\d+[:：]\s*',  # Step 1: / Step 1：
        ]
        
        for pattern in patterns:
            text = re.sub(pattern, '', text)
        
        return text.strip()
