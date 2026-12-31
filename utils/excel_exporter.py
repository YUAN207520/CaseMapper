"""
Excel 导出工具模块
负责将测试用例数据结构导出为标准化的 Excel 表格
"""
import re
from typing import List
import os
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from models.test_case import MAX_TEST_CASES, TestCase
from utils.logging_config import get_logger

logger = get_logger(__name__)


# 安全限制常量
MAX_CELL_CONTENT_LENGTH = 32000  # Excel 单元格最大字符数限制

# 模板固定字段默认值（可通过 ExcelExporter(field_defaults={...}) 覆盖）
DEFAULT_FIELD_VALUES = {
    'design_method': 'Scenario Method/场景法',
    'test_method': 'Requirements-based test',
    'test_environment': 'Bench/台架',
}

# Excel 样式常量（统一定义，避免多处重复）
HEADER_FILL = PatternFill(start_color='D3D3D3', end_color='D3D3D3', fill_type='solid')
HEADER_FONT = Font(bold=True, size=11)
HEADER_ALIGNMENT = Alignment(wrap_text=True, vertical='center', horizontal='center')
CELL_ALIGNMENT = Alignment(wrap_text=True, vertical='top', horizontal='left')
CELL_FONT = Font(size=11)
THIN_BORDER = Border(
    left=Side(style='thin'),
    right=Side(style='thin'),
    top=Side(style='thin'),
    bottom=Side(style='thin'),
)


def _truncate_content(content: str, max_length: int = MAX_CELL_CONTENT_LENGTH) -> str:
    """
    截断内容以符合 Excel 单元格限制
    
    Args:
        content: 原始内容
        max_length: 最大长度
        
    Returns:
        截断后的内容
    """
    if not content:
        return ''
    if len(content) <= max_length:
        return content
    return content[:max_length - 50] + '\n...(内容已截断)'


def _escape_formula(value) -> str:
    """
    防止 Excel 公式注入（CSV/Formula Injection）

    如果字符串值以 =, +, -, @, | 开头，在前面加单引号使其不被 Excel 解释为公式。

    Args:
        value: 原始值

    Returns:
        转义后的安全值
    """
    if not isinstance(value, str) or not value:
        return value
    # 前导空白/换行/制表符也要检查：Excel 会忽略它们后按公式解析
    stripped = value.lstrip()
    if stripped and stripped[0] in ('=', '+', '-', '@', '|'):
        return "'" + value
    return value


def _validate_output_path(output_file: str) -> str:
    """
    验证输出文件路径的安全性

    确保输出路径具有合法的 Excel 扩展名，并解析为绝对路径。

    Args:
        output_file: 用户提供的输出路径

    Returns:
        规范化后的绝对路径

    Raises:
        ValueError: 路径不合法或扩展名不支持
    """
    if not output_file or not output_file.strip():
        raise ValueError("输出文件路径不能为空")

    real_path = os.path.realpath(output_file)
    ext = os.path.splitext(real_path)[1].lower()
    if ext not in ('.xlsx', '.xls'):
        raise ValueError(f"输出文件必须是 Excel 格式（.xlsx 或 .xls），当前扩展名: {ext}")

    return real_path


def _get_base_dir() -> str:
    """
    获取软件基础目录
    
    在打包环境中，返回 _internal 目录（sys._MEIPASS）
    在开发环境中，返回项目根目录
    
    Returns:
        基础目录路径
    """
    import sys
    # 检测是否在 PyInstaller 打包环境中运行
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        # 打包环境：使用 _internal 目录（资源已打包在此）
        return sys._MEIPASS
    else:
        # 开发环境：使用项目根目录
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _get_template_path() -> str:
    """
    获取模板文件的绝对路径
    
    模板路径为软件所在目录下的 标准模板/标准用例模板.xlsx
    如果目录不存在则自动创建，如果模板文件不存在则创建默认模板
    
    Returns:
        模板文件的绝对路径
    """
    # 获取软件所在目录
    base_dir = _get_base_dir()
    template_dir = os.path.join(base_dir, '标准模板')
    template_path = os.path.join(template_dir, '标准用例模板.xlsx')
    
    # 如果模板目录不存在，创建它
    if not os.path.exists(template_dir):
        os.makedirs(template_dir, exist_ok=True)
    
    # 如果模板文件不存在，创建默认模板
    if not os.path.exists(template_path):
        _create_default_template(template_path)
    
    return template_path


def _create_default_template(template_path: str) -> None:
    """
    创建默认的标准模板文件
    
    Args:
        template_path: 模板文件路径
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    
    # 使用模块级统一样式
    header_fill = HEADER_FILL
    header_font = HEADER_FONT
    header_alignment = HEADER_ALIGNMENT
    thin_border = THIN_BORDER
    
    # 第1行：Total REQ 信息
    ws.cell(row=1, column=3, value='Total REQ')
    ws.cell(row=1, column=5, value='Selected REQ')
    
    # 第2行：Total Case 信息
    ws.cell(row=2, column=3, value='Total Case')
    ws.cell(row=2, column=4, value='=COUNTA($A$9:$A9438)')
    ws.cell(row=2, column=5, value='Selected Case ')
    
    # 第3行：Pass 信息
    ws.cell(row=3, column=3, value='Pass')
    ws.cell(row=3, column=4, value='=COUNTIF($S9:$S9438, "Pass")')
    ws.cell(row=3, column=5, value='Pass Rate')
    
    # 第4行：Fail 信息
    ws.cell(row=4, column=3, value='Fail')
    ws.cell(row=4, column=4, value='=COUNTIF($S9:$S9438, "Fail")')
    ws.cell(row=4, column=5, value='Fail Rate')
    
    # 第5行：NT 信息
    ws.cell(row=5, column=3, value='NT')
    ws.cell(row=5, column=4, value='=COUNTIF($S9:$S9438, "NT")')
    ws.cell(row=5, column=5, value='NT Rate')
    
    # 第6行：标题行（合并单元格）
    ws.merge_cells('A6:G7')
    ws.cell(row=6, column=1, value='Test Case Situation测试用例情况')
    
    # 第8行：表头
    headers = [
        ('A8', 'Test Case ID\n测试caseID'),
        ('B8', 'Customer ReqID\n客户需求ID'),
        ('C8', 'RD ID/(FSR/TSR）\n需求ID'),
        ('D8', 'Case_Priority\n优先级'),
        ('E8', 'Design Method \n设计方法'),
        ('F8', 'Test Method\n测试方法'),
        ('G8', 'Test Environment\n测试环境'),
        ('H8', 'Test Goal\n测试目的'),
        ('I8', 'Pre-condition\n前提条件'),
        ('J8', 'Test Steps\n测试步骤'),
        ('K8', 'Expected Result\n期望结果'),
        ('L8', 'Post condition\n后置条件'),
        ('M8', 'Auto_test ID\n自动化ID'),
        ('N8', 'Init Test Sequences\n初始化序列'),
        ('O8', 'Action Test Sequences\n动作序列'),
        ('P8', 'Expected Test Sequences\n期望序列'),
        ('Q8', 'Auto_Test Selected\n自动化选择'),
        ('R8', 'Selected\n选择'),
        ('S8', 'Test Result\n测试结果'),
        ('T8', 'Actual Result\n实际结果'),
        ('U8', 'Executions\n执行次数'),
        ('V8', 'probability of occurrence\n发生概率'),
        ('W8', 'PR No.\nPR编号'),
        ('X8', 'Test Log\n测试日志'),
        ('Y8', 'SW Version\n软件版本'),
        ('Z8', 'HW Version\n硬件版本'),
        ('AA8', 'Tester\n测试人员'),
        ('AB8', 'Test Date\n测试日期'),
        ('AC8', 'Remark\n备注'),
    ]
    
    for cell_ref, header_text in headers:
        ws[cell_ref] = header_text
        ws[cell_ref].fill = header_fill
        ws[cell_ref].font = header_font
        ws[cell_ref].alignment = header_alignment
        ws[cell_ref].border = thin_border
    
    # 第9行：示例用例（会在导出时被删除）
    ws.cell(row=9, column=1, value=1)
    ws.cell(row=9, column=3, value='示例模块-示例子模块')
    ws.cell(row=9, column=4, value='P0')
    ws.cell(row=9, column=5, value='Scenario Method/场景法')
    
    # 设置列宽
    column_widths = {
        'A': 10, 'B': 12, 'C': 15, 'D': 10, 'E': 15, 'F': 15, 'G': 15,
        'H': 20, 'I': 20, 'J': 25, 'K': 20, 'L': 15, 'M': 12, 'N': 15,
        'O': 15, 'P': 15, 'Q': 12, 'R': 10, 'S': 12, 'T': 20, 'U': 10,
        'V': 12, 'W': 10, 'X': 15, 'Y': 12, 'Z': 12, 'AA': 10, 'AB': 12, 'AC': 15
    }
    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width
    
    # 保存模板
    try:
        wb.save(template_path)
    except Exception as e:
        raise ValueError(f'创建默认模板失败: {e}')


# 全局临时模板路径（仅在当前会话有效）
_temp_template_path: str = None


def set_temp_template(path: str) -> None:
    """
    设置临时模板路径
    
    临时模板仅在当前会话有效，软件关闭后自动失效。
    验证路径合法性和文件扩展名。
    
    Args:
        path: 临时模板文件路径
        
    Raises:
        ValueError: 路径不合法或扩展名不是 Excel 格式
    """
    global _temp_template_path
    if not path or not path.strip():
        raise ValueError("模板路径不能为空")
    real_path = os.path.realpath(path)
    ext = os.path.splitext(real_path)[1].lower()
    if ext not in ('.xlsx', '.xls'):
        raise ValueError(f"模板文件必须是 Excel 格式（.xlsx 或 .xls），当前: {ext}")
    _temp_template_path = real_path


def get_temp_template() -> str:
    """
    获取当前临时模板路径
    
    Returns:
        临时模板路径，如果未设置则返回 None
    """
    return _temp_template_path


def clear_temp_template() -> None:
    """
    清除临时模板
    """
    global _temp_template_path
    _temp_template_path = None


class ExcelExporter:
    """
    Excel 导出器
    
    将测试用例数据结构转换为标准化的 Excel 表格，
    支持样式处理和自动列宽调整。
    
    支持动态读取模板列结构，当模板被替换时自动适应新模板格式。
    支持临时模板功能，用户可导入自定义模板用于当前会话。
    """
    
    # 标准模板路径（动态获取，优先使用临时模板）
    @property
    def TEMPLATE_PATH(self) -> str:
        # 优先使用临时模板
        if _temp_template_path and os.path.exists(_temp_template_path):
            return _temp_template_path
        return _get_template_path()
    
    # 默认列定义（当无法从模板读取时使用）
    DEFAULT_COLUMNS = {
        'test_case_id': 0,           # Test Case ID
        'customer_req_id': 1,        # Customer ReqID
        'rd_id': 2,                  # RD ID
        'priority': 3,               # Case_Priority
        'design_method': 4,          # Design Method
        'test_method': 5,            # Test Method
        'test_environment': 6,       # Test Environment
        'test_goal': 7,              # Test Goal
        'precondition': 8,           # Pre-condition
        'test_steps': 9,             # Test Steps
        'expected_result': 10,       # Expected Result
        'post_condition': 11,        # Post condition
        'auto_test_id': 12,          # Auto_test ID
        'init_test_sequences': 13,   # Init Test Sequences
        'action_test_sequences': 14, # Action Test Sequences
        'expected_test_sequences': 15, # Expected Test Sequences
        'auto_test_selected': 16,    # Auto_Test Selected
        'selected': 17,              # Selected
        'test_result': 18,           # Test Result
        'actual_result': 19,         # Actual Result
        'executions': 20,            # Executions
        'probability': 21,           # probability of occurrence
        'pr_no': 22,                 # PR No.
        'test_log': 23,              # Test Log
        'sw_version': 24,            # SW Version
        'hw_version': 25,            # HW Version
        'tester': 26,                # Tester
        'test_date': 27,             # Test Date
        'remark': 28                 # Remark
    }
    
    # 列名映射（用于从模板表头识别列位置）
    # 注意：关键词按优先级排序，越精确的越靠前
    # 多场景适配：覆盖不同团队/公司的常见模板标题变体
    COLUMN_KEYWORDS = {
        'test_case_id': ['test case id', 'testcase id', 'testcaseid', 'test_case_id', 'case id', 'case-id', 'case no', 'case_no', '测试caseid', '用例id', '用例编号', '用例序号', '序号', '编号', 'tc id', 'tc-id'],
        'customer_req_id': ['customer reqid', 'customer req id', 'customer_req_id', '客户需求id', '客户需求编号', 'cust reqid', 'cr id', 'cr-id'],
        'rd_id': ['rd id/', 'rd id（', 'rd id', 'rd_id', '需求id', '需求编号', 'fsr/tsr', 'fsr（', 'tsr）', 'fsr id', 'tsr id', 'requirement id', '需求id/'],
        'priority': ['case_priority', 'case priority', 'case-priority', 'priority', '优先级', '用例优先级', 'case priority level', '重要级'],
        'design_method': ['design method', 'design_method', '设计方法', '设计方式', '用例设计方法', 'design methodology'],
        'test_method': ['test method', 'test_method', '测试方法', '测试方式', '测试类型', 'test type', 'test approach'],
        'test_environment': ['test environment', 'test_environment', '测试环境', '环境', '测试环境类型', 'test env'],
        'test_goal': ['test goal', 'test_goal', '测试目的', '测试目标', '测试意图', 'test objective', 'test purpose', 'objective'],
        'precondition': ['pre-condition', 'precondition', 'pre condition', '前置条件', '前提条件', '预置条件', '前提', '前置', 'pre-conditions', 'prerequisite'],
        'test_steps': ['test steps', 'test_steps', '测试步骤', '操作步骤', '测试流程', '执行步骤', '步骤', 'test procedure', 'procedures', 'step'],
        'expected_result': ['expected result', 'expected_result', '期望结果', '预期结果', '期待结果', 'expected results', '预期输出'],
        'post_condition': ['post condition', 'post_condition', '后置条件', '结束后条件', '清理条件', 'post-condition', 'post-conditions'],
        'auto_test_id': ['auto_test id', 'auto test id', 'auto_test_id', 'autotestid', '自动化id', '自动化用例id', 'auto id', 'automation id', 'atp id'],
        'init_test_sequences': ['init test sequences', 'init_test_sequences', '初始化序列', '初始序列', 'init sequences', '初始化步骤'],
        'action_test_sequences': ['action test sequences', 'action_test_sequences', '动作序列', '操作序列', '执行序列', 'action sequences', 'action steps'],
        'expected_test_sequences': ['expected test sequences', 'expected_test_sequences', '期望序列', '预期序列', 'expected sequences', '验证序列'],
        'auto_test_selected': ['auto_test selected', 'auto test selected', 'auto_test_selected', 'autotest selected', '自动化选择', '自动化标记', 'auto selected', 'automation selected'],
        'selected': ['selected', '选择', '已选择', '是否选择', 'is selected'],
        'test_result': ['test result', 'test_result', '测试结果', '执行结果', '运行结果', 'result', 'results', 'pass/fail'],
        'actual_result': ['actual result', 'actual_result', '实际结果', '真实结果', '实测结果', '实际输出', 'actual results'],
        'executions': ['executions', 'execution count', '执行次数', '运行次数', '执行计数', 'run count', 'exec count'],
        'probability': ['probability', 'probability of occurrence', '发生概率', '概率', '出现概率', '风险概率', 'likelihood'],
        'pr_no': ['pr no', 'pr no.', 'pr_no', 'pr编号', 'bug编号', 'bug no', 'bug no.', 'defect id', '缺陷编号', '缺陷id', 'issue id', '问题编号'],
        'test_log': ['test log', 'test_log', '测试日志', '执行日志', 'test logs'],
        'sw_version': ['sw version', 'sw_version', '软件版本', 'software version', 'soft version', '软件版本号', 'sw ver'],
        'hw_version': ['hw version', 'hw_version', '硬件版本', 'hardware version', 'hard version', '硬件版本号', 'hw ver'],
        'tester': ['tester', '测试人员', '测试者', '执行人', '执行人员', '测试工程师', 'tested by', '执行者', 'qa engineer', 'qa tester'],
        'test_date': ['test date', 'test_date', '测试日期', '执行日期', '测试时间', '执行时间', 'tested date', 'test time'],
        'remark': ['remark', 'remarks', '备注', '注释', '说明', 'comment', 'comments', 'notes', '附加说明']
    }
    
    def _detect_header_row(self, ws) -> int:
        """
        动态检测模板的表头行
        
        扫描前20行，找出含最多列关键词匹配的行作为表头行。
        不再固定检查第8/7/6/1行，而是用评分机制选择最佳行。
        
        Args:
            ws: 工作表对象
            
        Returns:
            表头行号（1-based），未找到则返回0
        """
        best_row = 0
        best_score = 0
        
        for row_num in range(1, min(21, ws.max_row + 1)):
            score = 0
            # 按模板实际列数扫描（上限 200 防止异常宽表拖慢）
            scan_cols = min(max(ws.max_column, 1), 200)
            for col_idx in range(1, scan_cols + 1):
                header_value = str(ws.cell(row=row_num, column=col_idx).value or '').lower()
                header_value = header_value.replace('\n', ' ').replace('（', '(').replace('）', ')').replace('\u3000', ' ').replace('：', ':')
                if not header_value.strip():
                    continue
                # 检查是否匹配任何关键词
                for field_keywords in self.COLUMN_KEYWORDS.values():
                    for kw in field_keywords:
                        if kw in header_value:
                            score += 1
                            break  # 每列最多计1分
                    else:
                        continue
                    break  # 匹配到一个字段后跳到下一列
            # 至少匹配2个字段才认为是表头行
            # 平分时优先选择行号更大的行（模板统计行一般在上方，表头行在下方）
            if score >= 2 and score >= best_score:
                best_score = score
                best_row = row_num
        
        return best_row
    
    def _parse_template_columns(self, ws) -> tuple:
        """
        从模板工作表中解析列定义
        
        会动态读取模板的表头行，根据关键词匹配识别各列的位置。
        这样当用户替换新模板时，导出功能会自动适应新模板的列结构。
        
        改进点：
        1. 动态扫描前20行找最佳表头行（不固定第8行）
        2. 未匹配的列不再回退DEFAULT_COLUMNS（避免写错位置），标记为None跳过
        3. 返回模板验证反馈（哪些列匹配成功/失败）
        
        Args:
            ws: 工作表对象
            
        Returns:
            (列定义字典, 模板验证信息)
            - 列定义字典: {字段名: 列索引（0-based）} 或 {字段名: None}（未找到）
            - 模板验证信息: {'matched': [字段名列表], 'unmatched': [字段名列表], 'header_row': 行号}
        """
        columns = {}
        validation = {'matched': [], 'unmatched': [], 'header_row': 0}
        
        # 动态检测表头行
        header_row = self._detect_header_row(ws)
        validation['header_row'] = header_row
        
        if header_row == 0:
            logger.warning(f"警告：未找到模板表头行，将使用默认列定义导出。"
                  "数据将从第9行开始写入，如模板结构不同请检查输出结果。")
            return self.DEFAULT_COLUMNS.copy(), validation
        
        # 按优先级顺序处理字段（更具体的关键词优先匹配）
        # 先处理 customer_req_id 和 rd_id，避免它们被其他字段错误匹配
        priority_fields = ['customer_req_id', 'rd_id', 'test_case_id', 'priority']
        other_fields = [f for f in self.COLUMN_KEYWORDS.keys() if f not in priority_fields]
        
        # 先处理优先字段
        used_columns = set()  # 已被占用的列索引

        for field_name in priority_fields + other_fields:
            if field_name in columns:
                continue  # 已经找到该字段

            keywords = self.COLUMN_KEYWORDS.get(field_name, [])
            found = False

            # 遍历每一列，查找匹配（按模板实际列数，上限 200）
            scan_cols = min(max(ws.max_column, 1), 200)
            for col_idx in range(1, scan_cols + 1):
                # 跳过已被其他字段占用的列
                if col_idx in used_columns:
                    continue

                header_value = str(ws.cell(row=header_row, column=col_idx).value or '')
                header_value_clean = header_value.lower().replace('\n', ' ').replace('（', '(').replace('）', ')').replace('\u3000', ' ').replace('：', ':')
                
                for keyword in keywords:
                    # 精确匹配：关键词必须在表头中完整出现
                    if keyword in header_value_clean:
                        # 特殊检查：确保 rd_id 不会匹配到 customer_reqid（中英文均检查）
                        if field_name == 'rd_id' and any(x in header_value_clean for x in ('customer reqid', 'customer_reqid', '客户需求', 'cust reqid')):
                            continue
                        # 确保 test_case_id 不会匹配到 auto_test_id
                        if field_name == 'test_case_id' and 'auto' in header_value_clean:
                            continue
                        # 确保 test_case_id 不会匹配到 PR编号/需求编号/缺陷编号/bug编号
                        # 'pr ' 带尾空格避免匹配 "proper" 等；'cr ' 同理
                        if field_name == 'test_case_id' and any(x in header_value_clean for x in ('pr ', 'pr no', 'pr编号', '需求', '缺陷', 'bug', 'issue', 'cr ', 'cr-')):
                            continue
                        # 确保 selected 不会匹配到 auto_test_selected
                        if field_name == 'selected' and 'auto' in header_value_clean:
                            continue
                        # 确保 test_result 不会匹配到 actual result / expected result
                        if field_name == 'test_result' and any(x in header_value_clean for x in ('actual', 'expected')):
                            continue
                        # 确保 test_steps 不会匹配到 action test sequences
                        if field_name == 'test_steps' and 'action' in header_value_clean:
                            continue
                        columns[field_name] = col_idx - 1  # 转换为0-based索引
                        used_columns.add(col_idx)  # 标记此列已占用
                        found = True
                        break
                
                if found:
                    break  # 已找到，跳出列循环
            
            if found:
                validation['matched'].append(field_name)
            else:
                columns[field_name] = None  # 标记为未找到
                validation['unmatched'].append(field_name)
        
        return columns, validation
    
    def __init__(self, field_defaults: dict = None):
        """
        初始化 Excel 导出器

        Args:
            field_defaults: 覆盖模板固定字段默认值的映射，
                            支持 design_method / test_method / test_environment
        """
        self.test_cases: List[TestCase] = []
        self._field_defaults = dict(DEFAULT_FIELD_VALUES)
        if field_defaults:
            self._field_defaults.update(
                {k: v for k, v in field_defaults.items() if k in DEFAULT_FIELD_VALUES}
            )
    
    def export(self, test_cases: List[TestCase], output_file: str) -> str:
        """
        将测试用例导出为 Excel 文件
        
        Args:
            test_cases: 测试用例列表
            output_file: 输出文件路径
            
        Returns:
            输出文件路径
            
        Raises:
            ValueError: 如果测试用例数量超过限制
        """
        # 检查用例数量限制
        if len(test_cases) > MAX_TEST_CASES:
            raise ValueError(f'测试用例数量过多（{len(test_cases)} 个），最大支持 {MAX_TEST_CASES} 个')
        
        self.test_cases = test_cases
        
        # 验证输出路径安全性
        output_file = _validate_output_path(output_file)
        
        # 检查是否存在标准模板
        if os.path.exists(self.TEMPLATE_PATH):
            return self._export_with_template(output_file)
        else:
            return self._export_simple(output_file)
    
    def generate(self, test_cases: List[TestCase], output_file: str) -> str:
        """
        生成 Excel 文件（与其他生成器接口保持一致）
        
        Args:
            test_cases: 测试用例列表
            output_file: 输出文件路径
            
        Returns:
            输出文件路径
        """
        return self.export(test_cases, output_file)
    
    def _export_with_template(self, output_file: str) -> str:
        """
        使用标准模板导出
        
        会动态读取模板的列结构，以适应被替换的新模板格式。
        
        多场景适配改进：
        1. 动态检测表头行和数据起始行（不固定第8行/第9行）
        2. 未匹配的列跳过写入（不回退默认位置，避免写错列）
        3. 统计公式范围根据实际数据行数动态调整
        4. 样式应用列数根据模板实际列数调整
        5. 输出模板验证信息
        
        Args:
            output_file: 输出文件路径
            
        Returns:
            输出文件路径
        """
        # 加载模板
        try:
            wb = load_workbook(self.TEMPLATE_PATH)
        except Exception as e:
            raise ValueError(f'无法加载模板文件，可能已损坏: {e}')

        try:
            return self._fill_template(wb, output_file)
        finally:
            wb.close()

    def _fill_template(self, wb, output_file: str) -> str:
        """将测试用例写入已加载的模板工作簿并保存。"""
        ws = wb.active
        if ws is None:
            raise ValueError('模板文件中没有工作表')
        
        # 动态解析模板列定义（适应新模板）
        template_columns, validation = self._parse_template_columns(ws)
        header_row = validation['header_row']
        
        # 动态检测数据起始行：表头行 + 1
        # 如果表头行检测失败（header_row=0），回退到默认第9行
        if header_row > 0:
            start_row = header_row + 1
        else:
            start_row = 9  # 默认值
        
        # 删除表头行与起始行之间的所有示例数据行
        # 删除从 start_row 开始的所有行（示例数据），然后重新写入
        if ws.max_row >= start_row:
            ws.delete_rows(start_row, ws.max_row - start_row + 1)
        
        # 更新统计信息——根据模板结构尝试更新，但不强制固定位置
        # 尝试在第2行区域写入统计信息（如果模板有这些位置）
        total_cases = len(self.test_cases)
        # 零用例时 end_row = start_row，避免出现 start_row > end_row 的无效范围
        end_row = max(start_row, start_row + total_cases - 1)
        
        # 查找统计行中可能的位置（扫描前8行找"total"等关键词）
        self._update_template_stats(ws, total_cases, start_row, end_row, template_columns)
        
        # 写入测试用例数据
        # 辅助函数：安全写入——如果列未匹配(None)则跳过
        def safe_write(row, field_name, value):
            col_idx = template_columns.get(field_name)
            if col_idx is not None:
                ws.cell(row=row, column=col_idx + 1, value=value)
        
        for idx, case in enumerate(self.test_cases, 1):
            row = start_row + idx - 1
            
            # Test Case ID
            safe_write(row, 'test_case_id', idx)
            
            # RD ID - 使用模块标题-所属模块格式
            rd_id = f"{case.模块标题}-{case.所属模块}" if case.模块标题 and case.所属模块 else case.模块标题 or ''
            safe_write(row, 'rd_id', _escape_formula(rd_id))
            
            # Case_Priority - 优先级（将中文映射为 P0/P1/P2/P3 格式）
            # '中低' 映射为 'P2L' 以区别于 '中'→'P2'，保证 round-trip 可逆
            priority_map = {'高': 'P0', '中高': 'P1', '中': 'P2', '中低': 'P2L', '低': 'P3'}
            priority_val = priority_map.get(case.优先级, case.优先级 or 'P2')
            safe_write(row, 'priority', _escape_formula(priority_val))
            
            # Design Method - 设计方法
            safe_write(row, 'design_method', self._field_defaults['design_method'])

            # Test Method - 测试方法
            safe_write(row, 'test_method', self._field_defaults['test_method'])

            # Test Environment - 测试环境
            safe_write(row, 'test_environment', self._field_defaults['test_environment'])
            
            # Test Goal - 测试目的（从标题提取关键词）
            test_goal = self._extract_test_goal(case.用例标题 or case.模块标题)
            safe_write(row, 'test_goal', _escape_formula(test_goal))
            
            # Pre-condition - 前提条件
            safe_write(row, 'precondition', _escape_formula(_truncate_content(case.前置条件)))
            
            # Test Steps - 测试步骤
            safe_write(row, 'test_steps', _escape_formula(_truncate_content(case.测试步骤)))
            
            # Expected Result - 期望结果
            safe_write(row, 'expected_result', _escape_formula(_truncate_content(case.预期结果)))
            
            # Remark - 备注
            if hasattr(case, '备注') and case.备注:
                safe_write(row, 'remark', _escape_formula(_truncate_content(case.备注)))
            
            # Selected (默认选择)
            safe_write(row, 'selected', 1)
        
        # 计算模板实际使用的最大列数（用于样式应用）
        max_col = max(
            (v for v in template_columns.values() if v is not None),
            default=28
        ) + 1
        
        # 应用样式到新增的行
        self._apply_template_styles(ws, start_row, len(self.test_cases), max_col)
        
        # 更新模板中的公式范围（如COUNTA、COUNTIF等）
        self._update_formula_ranges(ws, start_row, end_row, template_columns)
        
        # 保存文件
        try:
            wb.save(output_file)
        except Exception as e:
            raise ValueError(f'保存文件失败，请检查路径权限和磁盘空间: {e}')

        # 输出模板验证信息
        if validation['unmatched']:
            logger.info(f"[模板适配] 以下列未在模板中找到，已跳过: {', '.join(validation['unmatched'])}")
        if validation['matched']:
            logger.info(f"[模板适配] 成功匹配 {len(validation['matched'])} 个字段")

        return output_file

    def _update_template_stats(self, ws, total_cases: int, start_row: int, end_row: int, template_columns: dict) -> None:
        """
        更新模板中的统计信息
        
        动态扫描模板前8行，查找包含"total"、"pass"、"fail"、"nt"等关键词的单元格，
        并根据实际数据行数更新对应的统计公式。
        
        不固定第2行/第3行，而是根据关键词动态查找。
        
        Args:
            ws: 工作表对象
            total_cases: 测试用例总数
            start_row: 数据起始行
            end_row: 数据结束行
            template_columns: 列定义字典
        """
        # 查找统计行中 "total case" 等对应的值单元格并更新
        # 使用精确匹配（单元格值等于关键词或以关键词+空格开头），避免子串误匹配
        stat_keywords = {
            'total case': total_cases,
            'total req': total_cases,
            'selected case': total_cases,
            'selected req': total_cases,
        }
        
        # 扫描前8行找统计关键词
        for row_num in range(1, min(9, ws.max_row + 1)):
            for col_num in range(1, 20):
                cell_value = str(ws.cell(row=row_num, column=col_num).value or '').lower().strip()
                for keyword, new_value in stat_keywords.items():
                    # 精确匹配或以关键词开头+空格（如 "Total Case " 带尾空格）
                    if cell_value == keyword or cell_value.startswith(keyword + ' '):
                        # 在同一行中找相邻的空单元格或值单元格写入数字
                        # 确保不覆盖已有公式
                        target_col = min(col_num + 1, 20)
                        target_cell = ws.cell(row=row_num, column=target_col)
                        if not (isinstance(target_cell.value, str) and target_cell.value.startswith('=')):
                            ws.cell(row=row_num, column=target_col, value=new_value)
                        break
        
        # 尝试更新 Test Rate 为 100
        for row_num in range(1, min(9, ws.max_row + 1)):
            for col_num in range(1, 20):
                cell_value = str(ws.cell(row=row_num, column=col_num).value or '').lower()
                if 'test rate' in cell_value or 'pass rate' in cell_value:
                    target_col = min(col_num + 1, 20)
                    target_cell = ws.cell(row=row_num, column=target_col)
                    # 不覆盖已有公式
                    if not (isinstance(target_cell.value, str) and target_cell.value.startswith('=')):
                        ws.cell(row=row_num, column=target_col, value=100)
                    break

    def _update_formula_ranges(self, ws, start_row: int, end_row: int, template_columns: dict) -> None:
        """
        更新模板中的公式范围
        
        扫描模板中所有包含 COUNTA/COUNTIF 等公式的单元格，
        将公式中的行范围动态更新为实际数据行范围。
        
        只替换行号部分，保留原始列字母，避免破坏不同列的统计公式。
        
        Args:
            ws: 工作表对象
            start_row: 数据起始行
            end_row: 数据结束行
            template_columns: 列定义字典
        """
        
        # 扫描前8行中的公式
        for row_num in range(1, min(9, ws.max_row + 1)):
            for col_num in range(1, 30):
                cell = ws.cell(row=row_num, column=col_num)
                if cell.value and isinstance(cell.value, str) and cell.value.startswith('='):
                    formula = cell.value
                    # 替换 COUNTA 范围：只替换行号，保留列字母
                    # 匹配 $<col>$<row>:$<col>$<row> 格式（$ 可选）
                    formula = re.sub(
                        r'COUNTA\((\$?[A-Z]+)\$?\d+:(\$?[A-Z]+)\$?\d+\)',
                        lambda m: f'COUNTA({m.group(1)}${start_row}:{m.group(2)}${end_row})',
                        formula
                    )
                    # 替换 COUNTIF 范围：只替换行号，保留原始列字母
                    # 不强制替换为 test_result 列——不同 COUNTIF 可能统计不同列
                    formula = re.sub(
                        r'COUNTIF\((\$?[A-Z]+)\$?\d+:(\$?[A-Z]+)\$?\d+(,\s*"[^"]*")\)',
                        lambda m: (
                            f'COUNTIF({m.group(1)}${start_row}:'
                            f'{m.group(2)}${end_row}{m.group(3)})'
                        ),
                        formula
                    )
                    cell.value = formula

    def _extract_test_goal(self, title: str) -> str:
        """
        从标题提取测试目的关键词
        
        Args:
            title: 用例标题
            
        Returns:
            测试目的
        """
        if not title:
            return ''
        
        # 简单提取：取标题的前20个字符或第一个分号前的内容
        if '；' in title:
            return title.split('；')[0]
        elif ';' in title:
            return title.split(';')[0]
        elif len(title) > 20:
            return title[:20] + '...'
        else:
            return title
    
    def _apply_template_styles(self, ws, start_row: int, count: int, max_col: int = 29) -> None:
        """
        应用模板样式到新增的行
        
        Args:
            ws: 工作表对象
            start_row: 起始行
            count: 新增行数
            max_col: 最大列数（根据模板实际列数动态调整）
        """
        # 边框/对齐/字体使用模块级统一样式
        thin_border = THIN_BORDER
        cell_alignment = CELL_ALIGNMENT
        cell_font = CELL_FONT

        # 已写数据的列（跳过 None 的模板列可减少约一半的样式计算）
        # openpyxl 每次设置样式都要对样式对象做哈希/去重，这是大用例量下的主要开销
        for row in range(start_row, start_row + count):
            for col in range(1, max_col + 1):
                cell = ws.cell(row=row, column=col)
                # 空单元格也带上对齐/边框以保持表格外观，但字体开销最大，
                # 仅在已有内容时设置字体
                cell.border = thin_border
                cell.alignment = cell_alignment
                if cell.value is not None:
                    cell.font = cell_font
        
        # 自动调整行高以适应多行内容
        self._auto_adjust_row_height(ws, start_row, count, max_col)
    
    def _export_simple(self, output_file: str) -> str:
        """
        简单导出（无模板时使用）
        
        Args:
            output_file: 输出文件路径
            
        Returns:
            输出文件路径
        """
        from openpyxl import Workbook
        
        # 准备数据
        data = self._prepare_data()
        
        # 创建工作簿
        wb = Workbook()
        try:
            return self._fill_simple(wb, output_file, data)
        finally:
            wb.close()

    def _fill_simple(self, wb, output_file: str, data: List[dict]) -> str:
        """将数据写入空白工作簿并保存。"""
        ws = wb.active
        ws.title = "测试用例"
        
        # 写入表头
        headers = ['序号', '模块名称', '子模块', '用例标题', '预置条件', '测试步骤', '预期结果', '优先级']
        for col, header in enumerate(headers, 1):
            ws.cell(row=1, column=col, value=header)
        
        # 写入数据
        for row_idx, row_data in enumerate(data, 2):
            ws.cell(row=row_idx, column=1, value=row_data.get('序号', ''))
            ws.cell(row=row_idx, column=2, value=_escape_formula(row_data.get('模块名称', '')))
            ws.cell(row=row_idx, column=3, value=_escape_formula(row_data.get('子模块', '')))
            ws.cell(row=row_idx, column=4, value=_escape_formula(row_data.get('用例标题', '')))
            ws.cell(row=row_idx, column=5, value=_escape_formula(row_data.get('预置条件', '')))
            ws.cell(row=row_idx, column=6, value=_escape_formula(row_data.get('测试步骤', '')))
            ws.cell(row=row_idx, column=7, value=_escape_formula(row_data.get('预期结果', '')))
            ws.cell(row=row_idx, column=8, value=_escape_formula(row_data.get('优先级', '')))
        
        # 应用样式
        self._apply_simple_styles(ws)

        try:
            wb.save(output_file)
        except Exception as e:
            raise ValueError(f'保存文件失败，请检查路径权限和磁盘空间: {e}')
        return output_file
    
    def _apply_simple_styles(self, ws) -> None:
        """
        应用简单样式
        
        Args:
            ws: 工作表对象
        """
        # 使用模块级统一样式
        thin_border = THIN_BORDER
        header_alignment = HEADER_ALIGNMENT
        cell_alignment = CELL_ALIGNMENT
        header_fill = HEADER_FILL
        header_font = HEADER_FONT
        cell_font = CELL_FONT
        
        # 应用表头样式
        for col in range(1, 9):
            cell = ws.cell(row=1, column=col)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_alignment
            cell.border = thin_border
        
        # 应用数据单元格样式
        for row in range(2, ws.max_row + 1):
            for col in range(1, 9):
                cell = ws.cell(row=row, column=col)
                cell.alignment = cell_alignment
                cell.border = thin_border
                cell.font = cell_font
    
    def _prepare_data(self) -> List[dict]:
        """
        准备导出数据
        
        将测试用例列表转换为适合 Excel 导出的字典列表。
        所有文本内容都会被截断以符合 Excel 限制。
        
        Returns:
            包含所有测试用例数据的字典列表
        """
        data = []
        
        for idx, case in enumerate(self.test_cases, 1):
            # 用例标题为空时回退到模块名，确保导出后仍可被导入
            title = _truncate_content(case.用例标题, 1000)
            if not title:
                title = _truncate_content(case.模块标题, 1000) or f'用例{idx}'
            row = {
                '序号': idx,
                '模块名称': _truncate_content(case.模块标题, 1000),
                '子模块': _truncate_content(case.所属模块, 1000),
                '用例标题': title,
                '预置条件': _truncate_content(case.前置条件),
                '测试步骤': _truncate_content(case.测试步骤),
                '预期结果': _truncate_content(case.预期结果),
                '优先级': case.优先级 or ''
            }
            data.append(row)
        
        return data

    def _auto_adjust_row_height(self, ws, start_row: int, count: int, max_col: int = 29) -> None:
        """
        自动调整行高以适应多行内容
        
        根据单元格内容中的换行符数量以及列宽导致的自动换行，
        计算所需的行高，确保多行内容能够完整显示。
        
        Args:
            ws: 工作表对象
            start_row: 起始行
            count: 行数
            max_col: 最大列数
        """
        # 每行文字的默认高度（点），Excel 默认字体大小 11pt 对应约 14.5 点行高
        LINE_HEIGHT = 18.0
        # 最小行高（单行内容）
        MIN_ROW_HEIGHT = 20.0
        # 最大行高限制（避免行太高）
        MAX_ROW_HEIGHT = 500.0

        # 列宽与列字母只取一次，避免在内层循环中重复计算（大用例量时显著提速）
        col_widths = {}
        for col_num in range(1, max_col + 1):
            col_letter = get_column_letter(col_num)
            col_widths[col_num] = ws.column_dimensions[col_letter].width or 15

        for row_num in range(start_row, start_row + count):
            max_lines = 1

            # 检查该行所有单元格，找出最多的行数
            for col_num in range(1, max_col + 1):
                cell = ws.cell(row=row_num, column=col_num)
                cell_value = str(cell.value) if cell.value else ''

                if cell_value:
                    # 计算该单元格实际需要的行数
                    line_count = self._calculate_display_lines(
                        cell_value, col_widths[col_num]
                    )

                    if line_count > max_lines:
                        max_lines = line_count
            
            # 计算并设置行高，添加额外余量确保内容完整显示
            calculated_height = max(MIN_ROW_HEIGHT, min((max_lines * LINE_HEIGHT) + 5, MAX_ROW_HEIGHT))
            ws.row_dimensions[row_num].height = calculated_height
    
    def _calculate_display_lines(self, content: str, col_width: float) -> int:
        """
        计算内容在指定列宽下实际显示的行数
        
        考虑换行符和自动换行两种情况。
        使用更精确的算法来计算显示行数。
        
        Args:
            content: 单元格内容
            col_width: 列宽（字符数）
            
        Returns:
            显示行数
        """
        if not content:
            return 1
        
        # 按换行符分割成段落
        paragraphs = content.split('\n')
        total_lines = 0
        
        for paragraph in paragraphs:
            if not paragraph.strip():
                # 空行也算一行
                total_lines += 1
                continue
            
            # 计算该段落需要的行数
            paragraph_lines = self._calculate_paragraph_lines(paragraph, col_width)
            total_lines += paragraph_lines
        
        return max(total_lines, 1)
    
    def _calculate_paragraph_lines(self, paragraph: str, col_width: float) -> int:
        """
        计算单个段落需要的行数
        
        模拟 Excel 的自动换行行为，逐字符计算实际显示行数。
        
        Args:
            paragraph: 段落文本（不含换行符）
            col_width: 列宽（字符数）
            
        Returns:
            该段落需要的行数
        """
        if not paragraph:
            return 1
        
        # 列宽转换为实际可容纳的字符宽度
        # Excel 列宽单位是基于默认字体的，中文字符约占用 2 个单位宽度
        # 需要考虑一定的边距和误差，使用 0.9 的系数
        # 确保最小列宽，避免极端值导致每字符换行
        max_line_width = max(col_width * 0.9, 5.0)
        
        current_line_width = 0.0
        line_count = 1
        
        for char in paragraph:
            # 计算字符宽度：中文字符宽度为 2，英文/数字为 1
            char_width = 2.0 if ord(char) > 127 else 1.0
            
            # 如果当前行加上这个字符会超出列宽，则换行
            if current_line_width + char_width > max_line_width and current_line_width > 0:
                line_count += 1
                current_line_width = char_width
            else:
                current_line_width += char_width
        
        return max(line_count, 1)
