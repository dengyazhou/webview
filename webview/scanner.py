"""扫描 project/ 目录:发现项目、构建文件树、分类文件并做安全过滤。

所有函数只读文件系统,不写文件;异常情况(不可读文件、越界符号链接、隐藏文件)
统一跳过并记录日志,保证单个坏文件不会让整个构建失败。项目根目录缺失/非目录
会抛出 ProjectScanError,由调用方给出明确报错并以非 0 退出码结束。
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

HTML_EXTENSIONS = {".html", ".htm"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".bmp"}
TEXT_EXTENSIONS = {
    ".json",
    ".xml",
    ".txt",
    ".md",
    ".css",
    ".js",
    ".map",
    ".yaml",
    ".yml",
    ".csv",
    ".gz",  # 压缩文本索引,按文本列出但由浏览器下载
}


class ProjectScanError(Exception):
    """项目目录无法扫描(不存在、不是目录等)。"""


@dataclass(frozen=True)
class Project:
    """一个可展示的项目(project/ 下的一级子目录)。"""

    name: str
    path: Path
    has_index: bool
    file_count: int
    dir_count: int
    total_bytes: int
    tree: list[TreeNode] = field(default_factory=list)


@dataclass
class TreeNode:
    """项目内的一级文件/目录节点,children 递归构成完整目录树。"""

    name: str
    rel_path: str
    is_dir: bool
    kind: str
    size: int = 0
    children: list[TreeNode] = field(default_factory=list)


def classify_file(name: str) -> str:
    """按扩展名分类文件:html / image / text / binary。"""
    suffix = Path(name).suffix.lower()
    if suffix in HTML_EXTENSIONS:
        return "html"
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in TEXT_EXTENSIONS:
        return "text"
    return "binary"


def _is_hidden(name: str) -> bool:
    return name.startswith(".")


def _file_size(path: Path) -> int:
    """读取文件大小(独立函数便于单测模拟不可读文件)。"""
    return path.stat().st_size


def _is_escaping_symlink(path: Path, root: Path) -> bool:
    """判断符号链接是否指向 root 之外(或为无法解析的链接)。"""
    if not path.is_symlink():
        return False
    try:
        target = path.resolve(strict=True)
    except OSError:
        return True
    try:
        target.relative_to(root.resolve())
    except ValueError:
        return True
    return False


def _scan_dir(
    directory: Path,
    root: Path,
    rel_prefix: str,
) -> tuple[list[TreeNode], int, int, int]:
    """递归扫描目录,返回 (节点列表, 文件数, 目录数, 总字节数)。

    跳过隐藏项、逃逸 root 的符号链接和目录符号链接(防循环);不可读文件记录日志后跳过。
    """
    try:
        entries = sorted(os.scandir(directory), key=lambda e: (not e.is_dir(), e.name))
    except OSError as exc:
        logger.warning("跳过不可读目录 %s: %s", directory, exc)
        return [], 0, 0, 0

    nodes: list[TreeNode] = []
    file_count = 0
    dir_count = 0
    total_bytes = 0

    for entry in entries:
        name = entry.name
        if _is_hidden(name):
            continue
        path = Path(entry.path)
        rel_path = f"{rel_prefix}/{name}" if rel_prefix else name

        if path.is_symlink():
            if _is_escaping_symlink(path, root):
                logger.warning("跳过指向项目外的符号链接 %s", path)
                continue
            if path.is_dir():
                logger.warning("跳过目录符号链接 %s(防循环)", path)
                continue

        if path.is_dir():
            children, child_files, child_dirs, child_bytes = _scan_dir(path, root, rel_path)
            nodes.append(
                TreeNode(
                    name=name,
                    rel_path=rel_path,
                    is_dir=True,
                    kind="dir",
                    children=children,
                    size=child_bytes,
                )
            )
            file_count += child_files
            dir_count += 1 + child_dirs
            total_bytes += child_bytes
            continue

        try:
            size = _file_size(path)
        except OSError as exc:
            logger.warning("跳过不可读文件 %s: %s", path, exc)
            continue
        nodes.append(
            TreeNode(
                name=name,
                rel_path=rel_path,
                is_dir=False,
                kind=classify_file(name),
                size=size,
            )
        )
        file_count += 1
        total_bytes += size

    return nodes, file_count, dir_count, total_bytes


def scan_project(project_dir: Path) -> Project:
    """扫描单个项目目录(必须已存在且为目录)。"""
    root = project_dir.resolve()
    if not root.is_dir():
        raise ProjectScanError(f"项目目录不存在或不是目录: {project_dir}")
    tree, file_count, dir_count, total_bytes = _scan_dir(root, root, "")
    return Project(
        name=project_dir.name,
        path=project_dir,
        has_index=(project_dir / "index.html").is_file(),
        file_count=file_count,
        dir_count=dir_count,
        total_bytes=total_bytes,
        tree=tree,
    )


def scan_projects(project_root: Path) -> list[Project]:
    """扫描 project_root 下的一级非隐藏子目录,按名称排序返回项目列表。

    - project_root 不存在或不是目录:抛 ProjectScanError。
    - 空目录:返回空列表。
    - 隐藏目录(以 . 开头)、文件、目录符号链接:忽略。
    """
    if not project_root.exists():
        raise ProjectScanError(f"项目根目录不存在: {project_root}")
    if not project_root.is_dir():
        raise ProjectScanError(f"项目根路径不是目录: {project_root}")

    projects: list[Project] = []
    for entry in sorted(os.scandir(project_root), key=lambda e: e.name):
        if _is_hidden(entry.name):
            continue
        entry_path = Path(entry.path)
        if entry_path.is_symlink():
            logger.warning("跳过项目根下的符号链接 %s", entry_path)
            continue
        if not entry_path.is_dir():
            continue
        projects.append(scan_project(entry_path))
    return projects
