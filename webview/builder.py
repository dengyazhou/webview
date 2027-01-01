"""生成静态站点产物 dist/:首页项目卡片、项目文件清单页、404 页、公共样式与项目内容副本。

生成器只做文件读写与字符串拼接;所有链接通过 webview.urls 生成,所有用户可见文本
经过 html.escape,确保项目名/文件名含特殊字符(中文、空格、括号、<>&)时仍安全可用。
"""

from __future__ import annotations

import html
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

from webview.scanner import Project, ProjectScanError, TreeNode, scan_projects
from webview.urls import (
    PathTraversalError,
    file_url,
    join_url,
    normalize_base_path,
    project_base_url,
    project_files_url,
    resolve_under,
)

logger = logging.getLogger(__name__)

SITE_TITLE = "项目展示"
STYLE_REL_PATH = "static/webview.css"
STYLE_HREF = "static/webview.css"

KIND_LABELS = {
    "html": "HTML",
    "image": "图片",
    "text": "文本",
    "binary": "下载",
}

STYLE_CSS = """\
:root {
  color-scheme: light dark;
  --bg: #f5f7fb;
  --card: #ffffff;
  --text: #1c2430;
  --muted: #5b6778;
  --accent: #1f6feb;
  --accent-text: #ffffff;
  --border: #dce3ee;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0f141b;
    --card: #171e28;
    --text: #e6edf5;
    --muted: #94a3b3;
    --accent: #4c8dff;
    --accent-text: #0b1220;
    --border: #2a3543;
  }
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  padding: 16px;
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
    "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  line-height: 1.55;
  overflow-wrap: anywhere;
}
main { max-width: 860px; margin: 0 auto; }
a { color: var(--accent); }
header.page-head { margin-bottom: 16px; }
header.page-head h1 { font-size: 1.35rem; margin: 0 0 6px; }
h2 { font-size: 1.05rem; margin: 18px 0 8px; }
header.page-head p { margin: 0; color: var(--muted); }
.cards { display: grid; gap: 14px; }
.card {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 16px;
}
.card h2 { font-size: 1.08rem; margin: 0 0 6px; }
.card .meta { color: var(--muted); font-size: 0.9rem; margin: 0 0 12px; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; }
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 44px;
  padding: 0 16px;
  border-radius: 10px;
  border: 1px solid var(--accent);
  color: var(--accent);
  text-decoration: none;
  font-weight: 600;
}
.btn.primary { background: var(--accent); color: var(--accent-text); }
.empty {
  background: var(--card);
  border: 1px dashed var(--border);
  border-radius: 14px;
  padding: 28px 16px;
  text-align: center;
  color: var(--muted);
}
.back-link { display: inline-block; margin-bottom: 12px; min-height: 32px; }
ul.tree, ul.tree ul { list-style: none; margin: 0; padding-left: 16px; }
ul.tree { padding-left: 0; }
ul.tree li { padding: 4px 0; }
ul.tree details > summary {
  cursor: pointer;
  font-weight: 600;
  padding: 6px 0;
  min-height: 36px;
}
ul.tree a { min-height: 32px; display: inline-block; }
.badge {
  display: inline-block;
  margin-left: 6px;
  padding: 0 6px;
  border-radius: 6px;
  border: 1px solid var(--border);
  color: var(--muted);
  font-size: 0.78rem;
  white-space: nowrap;
}
.size { color: var(--muted); font-size: 0.82rem; margin-left: 6px; white-space: nowrap; }
"""


@dataclass(frozen=True)
class BuildResult:
    """一次构建的结果摘要。"""

    project_count: int
    copied_files: int
    skipped_files: int
    dist_dir: Path


def human_size(size: int) -> str:
    """把字节数格式化为人类可读字符串。"""
    if size < 1024:
        return f"{size} B"
    value = float(size)
    for unit in ("KB", "MB", "GB"):
        value /= 1024.0
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if value < 100 else f"{value:.0f} {unit}"
    return f"{size} B"  # pragma: no cover


def _escape(text: str) -> str:
    return html.escape(text, quote=True)


def _home_url(base_path: str) -> str:
    """站点首页 URL(带尾斜杠,如 '/' 或 '/webview/')。"""
    base = normalize_base_path(base_path)
    return f"{base}/" if base else "/"


def render_page(title: str, body: str, base_path: str = "") -> str:
    """包裹完整 HTML 页面(含 viewport、公共样式链接)。"""
    css_href = join_url(base_path, STYLE_HREF)
    return (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{_escape(title)}</title>\n"
        f'  <link rel="stylesheet" href="{_escape(css_href)}">\n'
        "</head>\n"
        "<body>\n"
        "<main>\n"
        f"{body}\n"
        "</main>\n"
        "</body>\n"
        "</html>\n"
    )


def render_index(projects: list[Project], base_path: str = "") -> str:
    """生成首页:每个项目一张卡片;无项目时显示空状态。"""
    if not projects:
        body = (
            '<header class="page-head"><h1>项目展示</h1>'
            "<p>暂无可展示项目</p></header>\n"
            '<div class="empty">暂无项目:请把项目文件夹放入 project/ 目录后重新构建。</div>'
        )
        return render_page(SITE_TITLE, body, base_path)

    cards: list[str] = []
    for project in projects:
        name = _escape(project.name)
        # 无 index.html 的项目在构建期会生成兼容入口页,因此统一指向项目根。
        entry_url = _escape(project_base_url(project.name, base_path))
        files_url = _escape(project_files_url(project.name, base_path))
        summary = (
            f"{project.file_count} 个文件 · {project.dir_count} 个目录 · "
            f"{human_size(project.total_bytes)}"
        )
        actions = (
            f'<a class="btn primary" href="{entry_url}">打开项目</a>'
            f'<a class="btn" href="{files_url}">文件清单</a>'
        )
        cards.append(
            '<article class="card">\n'
            f"  <h2>{name}</h2>\n"
            f'  <p class="meta">{_escape(summary)}</p>\n'
            f'  <div class="actions">{actions}</div>\n'
            "</article>"
        )

    body = (
        '<header class="page-head"><h1>项目展示</h1>'
        f"<p>共 {len(projects)} 个项目,点击卡片进入查看完整内容</p></header>\n"
        '<section class="cards">\n' + "\n".join(cards) + "\n</section>"
    )
    return render_page(SITE_TITLE, body, base_path)


def _render_tree_nodes(nodes: list[TreeNode], project_name: str, base_path: str) -> str:
    """递归渲染文件树为 <ul class="tree"> 内的 HTML 片段。"""
    items: list[str] = []
    for node in nodes:
        if node.is_dir:
            children_html = ""
            if node.children:
                children_html = _render_tree_nodes(node.children, project_name, base_path)
            items.append(
                '<li class="dir"><details open>'
                f"<summary>{_escape(node.name)}</summary>"
                f"{children_html}</details></li>"
            )
            continue

        url = _escape(file_url(project_name, node.rel_path, base_path))
        label = _escape(node.name)
        kind_label = KIND_LABELS.get(node.kind, "文件")
        link = f'<a href="{url}">{label}</a>'
        items.append(
            f'<li class="file">{link}'
            f'<span class="size">{_escape(human_size(node.size))}</span>'
            f'<span class="badge">{kind_label}</span></li>'
        )
    return '<ul class="tree">' + "".join(items) + "</ul>"


def _first_html(node: TreeNode) -> TreeNode | None:
    """返回目录树中第一个 HTML 文件节点(深度优先)。"""
    if not node.is_dir:
        return node if node.kind == "html" else None
    for child in node.children:
        found = _first_html(child)
        if found is not None:
            return found
    return None


def render_fallback_index(project: Project, base_path: str = "") -> str:
    """为缺少 index.html 的项目生成兼容入口页:快速章节入口 + 完整文件清单。

    生成的页面写入 dist/projects/<项目名>/index.html,不修改源 project/ 目录。
    """
    home_url = _escape(_home_url(base_path))
    files_url = _escape(project_files_url(project.name, base_path))
    name = _escape(project.name)

    quick_links: list[str] = []
    for node in project.tree:
        target = _first_html(node) if node.is_dir else (node if node.kind == "html" else None)
        if target is None:
            continue
        url = _escape(file_url(project.name, target.rel_path, base_path))
        label = _escape(node.name if node.is_dir else node.name.removesuffix(".html"))
        quick_links.append(f'<li><a href="{url}">{label}</a></li>')
        if len(quick_links) >= 40:
            break

    links_html = '<ul class="tree">' + "".join(quick_links) + "</ul>" if quick_links else ""
    body = (
        f'<a class="back-link" href="{home_url}">&larr; 返回项目列表</a>\n'
        f'<header class="page-head"><h1>{name}</h1>'
        f"<p>共 {project.file_count} 个文件 · {project.dir_count} 个目录 · "
        f"{_escape(human_size(project.total_bytes))}</p></header>\n"
        '<div class="actions" style="margin-bottom:14px">'
        f'<a class="btn primary" href="{files_url}">查看完整文件清单</a></div>\n'
        "<h2>快速开始</h2>\n"
        + (
            links_html
            or '<div class="empty">该项目暂无可直接打开的 HTML 页面,请查看文件清单。</div>'
        )
    )
    return render_page(f"{project.name} · 项目入口", body, base_path)


def render_files_page(project: Project, base_path: str = "") -> str:
    """生成单个项目的文件清单页(完整目录树 + 可点击文件链接)。"""
    home_url = _escape(_home_url(base_path))
    name = _escape(project.name)
    summary = (
        f"共 {project.file_count} 个文件 · {project.dir_count} 个目录 · "
        f"{human_size(project.total_bytes)}"
    )
    if project.tree:
        tree_html = _render_tree_nodes(project.tree, project.name, base_path)
    else:
        tree_html = '<div class="empty">该项目文件夹为空</div>'
    entry = _escape(project_base_url(project.name, base_path))
    actions = (
        '<div class="actions" style="margin-bottom:14px">'
        f'<a class="btn primary" href="{entry}">打开项目首页</a></div>\n'
    )
    body = (
        f'<a class="back-link" href="{home_url}">&larr; 返回项目列表</a>\n'
        f'<header class="page-head"><h1>{name}</h1><p>{_escape(summary)}</p></header>\n'
        f"{actions}"
        f"{tree_html}"
    )
    return render_page(f"{project.name} · 文件清单", body, base_path)


def render_404(base_path: str = "") -> str:
    """生成友好 404 页面。"""
    home_url = _escape(_home_url(base_path))
    body = (
        '<header class="page-head"><h1>404 · 页面不存在</h1>'
        "<p>你访问的页面不在站点中。</p></header>\n"
        f'<div class="actions"><a class="btn primary" href="{home_url}">返回项目列表</a></div>'
    )
    return render_page("404 · 页面未找到", body, base_path)


def _validate_dist_dir(project_root: Path, dist_dir: Path) -> None:
    """拒绝把输出目录指向项目素材目录本身或其内部,避免误删素材。"""
    root_resolved = project_root.resolve()
    dist_resolved = dist_dir.resolve()
    if dist_resolved == root_resolved or root_resolved in dist_resolved.parents:
        raise ValueError(f"DIST_DIR 不能位于 PROJECT_DIR 内部: {dist_dir}")
    if dist_resolved in root_resolved.parents:
        raise ValueError(f"DIST_DIR 不能是 PROJECT_DIR 的父目录: {dist_dir}")


def _copy_project(project: Project, dest_project_dir: Path) -> tuple[int, int]:
    """按扫描出的可见树把项目文件复制到 dist,返回 (成功数, 跳过数)。"""
    copied = 0
    skipped = 0
    dest_project_dir.mkdir(parents=True, exist_ok=True)

    stack: list[TreeNode] = list(project.tree)
    while stack:
        node = stack.pop()
        dest_path = dest_project_dir / node.rel_path
        if node.is_dir:
            dest_path.mkdir(parents=True, exist_ok=True)
            stack.extend(node.children)
            continue
        try:
            source = resolve_under(project.path, node.rel_path)
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest_path)
            copied += 1
        except (OSError, PathTraversalError) as exc:
            logger.warning("跳过无法复制的文件 %s: %s", node.rel_path, exc)
            skipped += 1
    return copied, skipped


def build_site(project_root: Path, dist_dir: Path, base_path: str = "") -> BuildResult:
    """构建静态站点:扫描项目 -> 清空并重建 dist -> 复制内容 -> 生成页面与样式。"""
    normalized_base = normalize_base_path(base_path)
    projects = scan_projects(project_root)
    _validate_dist_dir(project_root, dist_dir)

    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)

    copied_total = 0
    skipped_total = 0
    for project in projects:
        dest_project = resolve_under(dist_dir, f"projects/{project.name}")
        copied, skipped = _copy_project(project, dest_project)
        copied_total += copied
        skipped_total += skipped
        if not project.has_index:
            # 兼容缺少 index.html 的项目:生成入口页,使卡片链接和目录 URL 都可正常访问。
            (dest_project / "index.html").write_text(
                render_fallback_index(project, normalized_base), encoding="utf-8"
            )

    files_dir = resolve_under(dist_dir, "files")
    files_dir.mkdir(parents=True, exist_ok=True)
    for project in projects:
        page_path = resolve_under(dist_dir, f"files/{project.name}.html")
        page_path.write_text(render_files_page(project, normalized_base), encoding="utf-8")

    (dist_dir / "index.html").write_text(render_index(projects, normalized_base), encoding="utf-8")
    (dist_dir / "404.html").write_text(render_404(normalized_base), encoding="utf-8")
    style_path = resolve_under(dist_dir, STYLE_REL_PATH)
    style_path.parent.mkdir(parents=True, exist_ok=True)
    style_path.write_text(STYLE_CSS, encoding="utf-8")

    return BuildResult(
        project_count=len(projects),
        copied_files=copied_total,
        skipped_files=skipped_total,
        dist_dir=dist_dir,
    )


__all__ = [
    "BuildResult",
    "ProjectScanError",
    "STYLE_CSS",
    "build_site",
    "human_size",
    "render_404",
    "render_fallback_index",
    "render_files_page",
    "render_index",
    "render_page",
]
