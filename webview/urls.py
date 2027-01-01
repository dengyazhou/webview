"""URL 生成与路径安全工具(纯函数,便于测试)。

约定站点 URL 空间(均受 BASE_PATH 前缀影响):
- 首页:            <base>/
- 项目静态内容:    <base>/projects/<encoded 项目名>/<encoded 相对路径>
- 项目文件清单页:  <base>/files/<encoded 项目名>.html
- 静态资源:        <base>/static/...
"""

from __future__ import annotations

import posixpath
from pathlib import Path
from urllib.parse import quote

PROJECTS_PREFIX = "projects"
FILES_PREFIX = "files"


class PathTraversalError(ValueError):
    """路径非法或试图越出允许的根目录。"""


def normalize_base_path(base_path: str | None) -> str:
    """规范化部署前缀:空或 "/" 返回 "";其余返回形如 "/sub" 的无尾斜杠形式。"""
    if not base_path or base_path == "/":
        return ""
    if "\\" in base_path:
        raise PathTraversalError(f"BASE_PATH 不允许反斜杠: {base_path!r}")
    if not base_path.startswith("/"):
        base_path = "/" + base_path
    segments = [seg for seg in base_path.split("/") if seg and seg != "."]
    if any(seg == ".." for seg in segments):
        raise PathTraversalError(f"BASE_PATH 不允许包含 '..': {base_path!r}")
    normalized = "/" + "/".join(segments) if segments else ""
    return normalized


def quote_segment(segment: str) -> str:
    """对单个路径段做 percent-encoding:保留字母数字与 -._~,空格/中文/括号等全部编码。"""
    if (
        not segment
        or segment in {".", ".."}
        or "/" in segment
        or "\\" in segment
        or "\x00" in segment
    ):
        raise PathTraversalError(f"非法路径段: {segment!r}")
    return quote(segment, safe="")


def normalize_rel_path(rel_path: str) -> str:
    """校验并规范化相对路径(使用 '/' 分隔),拒绝绝对路径、'..'、反斜杠和空段。"""
    if not isinstance(rel_path, str) or not rel_path:
        raise PathTraversalError("相对路径不能为空")
    if "\\" in rel_path or "\x00" in rel_path:
        raise PathTraversalError(f"相对路径包含非法字符: {rel_path!r}")
    if rel_path.startswith("/"):
        raise PathTraversalError(f"不允许绝对路径: {rel_path!r}")
    raw_segments = rel_path.split("/")
    segments: list[str] = []
    for seg in raw_segments:
        if seg in {"", ".", ".."}:
            raise PathTraversalError(f"相对路径包含非法段: {rel_path!r}")
        segments.append(seg)
    normalized = posixpath.join(*segments)
    return normalized


def quote_rel_path(rel_path: str) -> str:
    """将相对路径逐段 percent-encoding,保留 '/' 分隔。"""
    normalized = normalize_rel_path(rel_path)
    return "/".join(quote_segment(seg) for seg in normalized.split("/"))


def join_url(base_path: str, *parts: str) -> str:
    """拼接部署前缀与已编码的 URL 片段,保证单个前导 '/' 且无重复斜杠。"""
    base = normalize_base_path(base_path)
    segments = [seg for seg in base.split("/") if seg]
    segments.extend(part.strip("/") for part in parts if part.strip("/"))
    return "/" + "/".join(segments)


def project_base_url(project_name: str, base_path: str = "") -> str:
    """项目静态内容根 URL,以 '/' 结尾(<base>/projects/<encoded>/ )。"""
    encoded = quote_segment(project_name)
    return join_url(base_path, PROJECTS_PREFIX, encoded) + "/"


def project_entry_url(project_name: str, has_index: bool, base_path: str = "") -> str:
    """项目入口 URL:有 index.html 指向项目根目录,否则指向生成的文件清单页。"""
    if has_index:
        return project_base_url(project_name, base_path)
    return project_files_url(project_name, base_path)


def project_files_url(project_name: str, base_path: str = "") -> str:
    """项目文件清单页 URL(<base>/files/<encoded 项目名>.html)。"""
    encoded = quote_segment(project_name) + ".html"
    return join_url(base_path, FILES_PREFIX, encoded)


def file_url(project_name: str, rel_path: str, base_path: str = "") -> str:
    """项目内某文件的静态 URL。"""
    base = project_base_url(project_name, base_path)
    return base + quote_rel_path(rel_path)


def resolve_under(root: Path, rel_path: str) -> Path:
    """把用户/扫描得到的相对路径安全解析到 root 下;越界(含符号链接逃逸)抛异常。"""
    normalized = normalize_rel_path(rel_path)
    root_resolved = root.resolve()
    candidate = (root_resolved / normalized).resolve(strict=False)
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise PathTraversalError(f"路径越出根目录: {rel_path!r}") from exc
    return candidate
