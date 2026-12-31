use std::fs;
use std::io::Read;
use std::path::Path;

use regex::Regex;
use zip::ZipArchive;

use crate::error::{CaseMapperError, Result};

pub const MAX_FILE_SIZE: u64 = 100 * 1024 * 1024;
pub const MAX_CONTENT_SIZE: u64 = 50 * 1024 * 1024;
pub const MAX_UNCOMPRESSED_SIZE: u64 = 200 * 1024 * 1024;

/// 校验 ZIP 条目名：拒绝空名、NUL、绝对路径、盘符与 `..` 跳转。
pub fn is_safe_entry_name(name: &str) -> bool {
    if name.is_empty() || name.contains('\0') {
        return false;
    }
    let normalized = name.replace('\\', "/");
    if normalized.starts_with('/') {
        return false;
    }
    let bytes = normalized.as_bytes();
    if bytes.len() >= 2 && bytes[1] == b':' {
        return false;
    }
    if normalized.split('/').any(|p| p == "..") {
        return false;
    }
    true
}

/// 校验归档文件大小、ZIP 合法性、条目路径及解压总量。
pub fn open_safe_zip(path: &Path, format_name: &str) -> Result<ZipArchive<fs::File>> {
    let meta = fs::metadata(path)
        .map_err(|e| CaseMapperError::InvalidInput(format!("文件不存在或无法读取: {}: {e}", path.display())))?;
    if meta.len() > MAX_FILE_SIZE {
        return Err(CaseMapperError::Security(format!(
            "文件过大 ({:.1}MB)，最大支持 {}MB",
            meta.len() as f64 / 1024.0 / 1024.0,
            MAX_FILE_SIZE / 1024 / 1024
        )));
    }

    let file = fs::File::open(path)?;
    let mut archive = ZipArchive::new(file).map_err(|e| {
        CaseMapperError::InvalidInput(format!("不是有效的 {format_name} 文件: {}: {e}", path.display()))
    })?;

    let mut total_uncompressed: u64 = 0;
    for i in 0..archive.len() {
        let entry = archive.by_index(i)?;
        let name = entry.name()?.to_string();
        if !is_safe_entry_name(&name) {
            return Err(CaseMapperError::Security(format!(
                "{format_name} 包含不安全的条目路径: {name:?}"
            )));
        }
        total_uncompressed = total_uncompressed.saturating_add(entry.size());
        if total_uncompressed > MAX_UNCOMPRESSED_SIZE {
            return Err(CaseMapperError::Security(
                "解压后内容过大，可能为恶意文件".to_string(),
            ));
        }
    }
    Ok(archive)
}

/// 读取归档中的单个条目，限制条目大小并返回字节内容。
pub fn read_entry(
    archive: &mut ZipArchive<fs::File>,
    entry_name: &str,
    max_size: u64,
    format_name: &str,
) -> Result<Vec<u8>> {
    if !is_safe_entry_name(entry_name) {
        return Err(CaseMapperError::Security(format!(
            "{format_name} 包含不安全的条目路径: {entry_name:?}"
        )));
    }
    let entry = archive.by_name(entry_name).map_err(|_| {
        CaseMapperError::InvalidInput(format!("{format_name} 中不存在条目: {entry_name}"))
    })?;
    if entry.size() > max_size {
        return Err(CaseMapperError::Security(
            "内容过大，可能为恶意文件".to_string(),
        ));
    }
    let mut data = Vec::new();
    entry.take(max_size + 1).read_to_end(&mut data)?;
    if data.len() as u64 > max_size {
        return Err(CaseMapperError::Security(
            "内容过大，可能为恶意文件".to_string(),
        ));
    }
    Ok(data)
}

/// 归档条目名列表。
pub fn entry_names(archive: &mut ZipArchive<fs::File>) -> Vec<String> {
    (0..archive.len())
        .filter_map(|i| {
            archive
                .by_index(i)
                .ok()
                .and_then(|e| e.name().ok().map(|n| n.to_string()))
        })
        .collect()
}

/// 查找第一个满足条件且路径安全的条目名。
pub fn find_entry<F>(names: &[String], predicate: F) -> Option<String>
where
    F: Fn(&str) -> bool,
{
    names
        .iter()
        .find(|n| is_safe_entry_name(n) && predicate(n))
        .cloned()
}

/// 解码 UTF-8 文本（非法字节按替换字符处理，与 Python errors='replace' 一致）。
pub fn decode_utf8_lossy(bytes: &[u8]) -> String {
    String::from_utf8_lossy(bytes).into_owned()
}

/// XXE 防护：拒绝任何实体声明。
pub fn reject_entity_declarations(xml: &str) -> Result<()> {
    let re = Regex::new(r"(?i)<!\s*ENTITY").expect("valid regex");
    if re.is_match(xml) {
        return Err(CaseMapperError::Security(
            "XML 包含实体声明，出于安全考虑已拒绝解析".to_string(),
        ));
    }
    Ok(())
}