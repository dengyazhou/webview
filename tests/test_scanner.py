import os
from pathlib import Path

import pytest

from webview import scanner
from webview.scanner import (
    ProjectScanError,
    TreeNode,
    classify_file,
    scan_project,
    scan_projects,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_PROJECT_ROOT = REPO_ROOT / "project"


def _make_project(root: Path, name: str, files: dict[str, str]) -> Path:
    project = root / name
    project.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        target = project / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return project


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("index.html", "html"),
        ("PAGE.HTM", "html"),
        ("logo.png", "image"),
        ("photo.JPG", "image"),
        ("icon.svg", "image"),
        ("search_index.json", "text"),
        ("sitemap.xml", "text"),
        ("style.css", "text"),
        ("bundle.js", "text"),
        ("archive.gz", "text"),
        ("data.bin", "binary"),
        ("noext", "binary"),
    ],
)
def test_classify_file_by_extension(filename, expected):
    assert classify_file(filename) == expected


def test_scan_projects_returns_empty_list_for_empty_root(tmp_path):
    assert scan_projects(tmp_path) == []


def test_scan_projects_raises_when_root_missing(tmp_path):
    with pytest.raises(ProjectScanError, match="不存在"):
        scan_projects(tmp_path / "missing")


def test_scan_projects_raises_when_root_is_file(tmp_path):
    file_path = tmp_path / "project"
    file_path.write_text("x", encoding="utf-8")
    with pytest.raises(ProjectScanError, match="不是目录"):
        scan_projects(file_path)


def test_scan_projects_discovers_sorted_visible_directories_only(tmp_path):
    _make_project(tmp_path, "beta", {"index.html": "<h1>b</h1>"})
    _make_project(tmp_path, "alpha", {"index.html": "<h1>a</h1>"})
    _make_project(tmp_path, ".hidden", {"index.html": "<h1>h</h1>"})
    (tmp_path / "notes.txt").write_text("not a project", encoding="utf-8")

    projects = scan_projects(tmp_path)

    assert [p.name for p in projects] == ["alpha", "beta"]
    assert all(p.has_index for p in projects)


def test_scan_projects_handles_chinese_and_space_names(tmp_path):
    name = "第十三章 基于A2A智能助手（多智能体）"
    _make_project(tmp_path, name, {"index.html": "<h1>ok</h1>"})

    projects = scan_projects(tmp_path)

    assert len(projects) == 1
    assert projects[0].name == name
    assert projects[0].has_index is True


def test_scan_project_without_index_sets_flag_false(tmp_path):
    project_dir = _make_project(tmp_path, "noindex", {"readme.md": "hi"})
    project = scan_project(project_dir)
    assert project.has_index is False
    assert project.file_count == 1


def test_scan_project_builds_nested_tree_with_stats(tmp_path):
    project_dir = _make_project(
        tmp_path,
        "demo",
        {
            "index.html": "<html>" + "x" * 10 + "</html>",
            "assets/css/app.css": "body{}",
            "assets/img/logo.png": "PNGDATA",
            ".DS_Store": "hidden",
            "sub/.secret": "hidden",
        },
    )

    project = scan_project(project_dir)

    assert project.has_index is True
    assert project.file_count == 3
    assert project.dir_count == 4  # assets, assets/css, assets/img, sub
    assert project.total_bytes == sum(
        (project_dir / rel).stat().st_size
        for rel in ["index.html", "assets/css/app.css", "assets/img/logo.png"]
    )

    top_names = [node.name for node in project.tree]
    assert top_names == ["assets", "sub", "index.html"]

    assets = project.tree[0]
    assert assets.is_dir and assets.kind == "dir"
    assert [child.name for child in assets.children] == ["css", "img"]
    assert [child.name for child in assets.children[0].children] == ["app.css"]

    index_node = project.tree[2]
    assert index_node.is_dir is False
    assert index_node.kind == "html"
    assert index_node.rel_path == "index.html"
    assert all(len(node.rel_path) > 0 for node in project.tree)


def test_scan_project_dir_count_counts_only_non_hidden_dirs(tmp_path):
    project_dir = _make_project(
        tmp_path,
        "dircount",
        {"a/b/c/file.txt": "1", "empty_dir_placeholder/x": "2"},
    )
    project = scan_project(project_dir)
    # a, a/b, a/b/c, empty_dir_placeholder = 4 个可见目录
    assert project.dir_count == 4
    assert project.file_count == 2


def test_scan_project_skips_escaping_symlink_and_broken_symlink(tmp_path):
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("secret", encoding="utf-8")
    project_dir = _make_project(tmp_path / "root", "symlinks", {"index.html": "ok"})
    escaping = project_dir / "leak.txt"
    broken = project_dir / "broken.txt"
    os.symlink(outside, escaping)
    os.symlink(project_dir / "no-such-target.txt", broken)

    project = scan_project(project_dir)

    names = [node.name for node in project.tree]
    assert "leak.txt" not in names
    assert "broken.txt" not in names
    assert project.file_count == 1


def test_scan_project_skips_directory_symlink(tmp_path):
    project_dir = _make_project(tmp_path / "root", "dirlink", {"index.html": "ok"})
    target_dir = tmp_path / "target-dir"
    target_dir.mkdir()
    (target_dir / "inner.html").write_text("x", encoding="utf-8")
    os.symlink(target_dir, project_dir / "linked")

    project = scan_project(project_dir)

    assert [node.name for node in project.tree] == ["index.html"]
    assert project.file_count == 1


def test_scan_project_skips_unreadable_file(tmp_path, monkeypatch):
    project_dir = _make_project(tmp_path, "unreadable", {"index.html": "ok", "bad.txt": "x"})
    real_file_size = scanner._file_size

    def fake_file_size(path):
        if path.name == "bad.txt":
            raise PermissionError("denied")
        return real_file_size(path)

    monkeypatch.setattr(scanner, "_file_size", fake_file_size)

    project = scan_project(project_dir)

    assert [node.name for node in project.tree] == ["index.html"]
    assert project.file_count == 1


def test_scan_projects_skips_symlinked_project_dir(tmp_path):
    real_project = _make_project(tmp_path / "real", "linked-project", {"index.html": "ok"})
    root = tmp_path / "root"
    root.mkdir()
    os.symlink(real_project, root / "linked-project")

    assert scan_projects(root) == []


@pytest.mark.skipif(not REAL_PROJECT_ROOT.is_dir(), reason="真实 project/ 目录不存在")
def test_real_project_smoke():
    projects = scan_projects(REAL_PROJECT_ROOT)
    visible_dirs = sorted(
        p.name
        for p in REAL_PROJECT_ROOT.iterdir()
        if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")
    )

    # 动态发现:一级可见子目录有几个,就发现几个项目(新增项目无需改测试)
    assert [p.name for p in projects] == visible_dirs
    assert len(projects) >= 2

    for project in projects:
        src = REAL_PROJECT_ROOT / project.name
        entries = [
            p
            for p in src.rglob("*")
            if not p.is_symlink()
            and not any(part.startswith(".") for part in p.relative_to(src).parts)
        ]
        assert project.file_count == sum(1 for p in entries if p.is_file())
        assert project.dir_count == sum(1 for p in entries if p.is_dir())
        assert project.total_bytes > 0
        assert project.has_index == (src / "index.html").is_file()

    by_name = {p.name: p for p in projects}
    chapter = by_name.get("第十三章 基于A2A旅行智能助手（多智能体）")
    if chapter is not None:
        top = {node.name for node in chapter.tree}
        assert "index.html" in top
        assert "第一章：项目介绍" in top
        assert any(node.is_dir for node in chapter.tree)
    edurag = by_name.get("EduRAG")
    if edurag is not None:
        assert edurag.has_index is True


def test_tree_node_defaults_are_independent():
    first = TreeNode(name="a", rel_path="a", is_dir=True, kind="dir")
    second = TreeNode(name="b", rel_path="b", is_dir=True, kind="dir")
    first.children.append(TreeNode(name="c", rel_path="a/c", is_dir=False, kind="html"))
    assert second.children == []
