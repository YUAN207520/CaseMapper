use std::fmt;

/// CaseMapper v2 统一错误类型。
#[derive(Debug)]
pub enum CaseMapperError {
    UnsupportedFormat(String),
    InvalidInput(String),
    Security(String),
    Io(std::io::Error),
    Excel(String),
    Xml(String),
    Json(String),
}

pub type Result<T> = std::result::Result<T, CaseMapperError>;

impl fmt::Display for CaseMapperError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            CaseMapperError::UnsupportedFormat(msg)
            | CaseMapperError::InvalidInput(msg)
            | CaseMapperError::Security(msg)
            | CaseMapperError::Excel(msg)
            | CaseMapperError::Xml(msg)
            | CaseMapperError::Json(msg) => write!(f, "{msg}"),
            CaseMapperError::Io(e) => write!(f, "IO 错误: {e}"),
        }
    }
}

impl std::error::Error for CaseMapperError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            CaseMapperError::Io(e) => Some(e),
            _ => None,
        }
    }
}

impl From<std::io::Error> for CaseMapperError {
    fn from(v: std::io::Error) -> Self {
        CaseMapperError::Io(v)
    }
}

impl From<zip::result::ZipError> for CaseMapperError {
    fn from(v: zip::result::ZipError) -> Self {
        CaseMapperError::InvalidInput(format!("ZIP 读取失败: {v}"))
    }
}

impl From<serde_json::Error> for CaseMapperError {
    fn from(v: serde_json::Error) -> Self {
        CaseMapperError::Json(format!("JSON 处理失败: {v}"))
    }
}