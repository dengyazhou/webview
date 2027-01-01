import os
from pathlib import Path

import pytest

import build
from webview import builder
from webview.builder import (
    STYLE_CSS,
    build_site,
    human_size,
    render_404,
    render_files_page,
    render_index,
    render_page,
)
from webview.scanner import Project, TreeNode

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_PROJECT_ROOT = REPO_ROOT / "project"


def _fake_project(name="演示 项目", has_index=True, tree=None):
    return Project(
        name=name,
        path=Path("/tmp") / name,
        has_index=has_index,
        file_count=3,
        dir_count=1,
        total_bytes=2048,
        tree=tree
        if tree is not None
        else [
            TreeNode(name="assets", rel_path="assets", is_dir=True, kind="dir", size=100),
            TreeNode(
                name="index.html", rel_path="index.html", is_dir=False, kind="html", size=1948
            ),
        ],
    )


def _make_project(root: Path, name: str, files: dict[str, str]) -> Path:
    project = root / name
    project.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        target = project / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return project


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0 B"),
        (1023, "1023 B"),
        (1024, "1.0 KB"),
        (1536, "1.5 KB"),
        (100 * 1024, "100 KB"),
        (1024 * 1024, "1.0 MB"),
        (5 * 1024 * 1024 + 512 * 1024, "5.5 MB"),
        (2 * 1024**3, "2.0 GB"),
        (300 * 1024**3, "300 GB"),
    ],
)
def test_human_size_formats_bytes(size, expected):
    assert human_size(size) == expected


def test_render_page_has_viewport_and_inline_safe_stylesheet_link():
    page = render_page("标题 <x>", "<p>hi</p>", "/webview")
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in page
    assert '<link rel="stylesheet" href="/webview/static/webview.css">' in page
    assert "<title>标题 &lt;x&gt;</title>" in page
    assert "<p>hi</p>" in page


def test_style_css_is_mobile_friendly_and_self_contained():
    assert "max-width" in STYLE_CSS
    assert "min-height: 44px" in STYLE_CSS
    assert "prefers-color-scheme" in STYLE_CSS
    assert "http://" not in STYLE_CSS and "https://" not in STYLE_CSS


def test_render_index_empty_state():
    page = render_index([], "")
    assert "暂无项目" in page
    assert 'class="card"' not in page
    assert "http" not in page.replace("http-equiv", "")


def test_render_index_escapes_names_and_links_to_project_and_files():
    project = _fake_project(name="A <b>& 演示")
    page = render_index([project], "")

    assert "A &lt;b&gt;&amp; 演示" in page
    assert "A <b>&" not in page
    assert "3 个文件 · 1 个目录 · 2.0 KB" in page
    assert "/projects/A%20%3Cb%3E%26%20%E6%BC%94%E7%A4%BA/" in page
    assert "/files/A%20%3Cb%3E%26%20%E6%BC%94%E7%A4%BA.html" in page
    assert "打开项目" in page
    assert "文件清单" in page


def test_render_index_without_index_still_has_open_project_entry():
    project = _fake_project(name="plain", has_index=False)
    page = render_index([project], "")
    assert "无 index.html" not in page
    assert "打开项目" in page
    assert "文件清单" in page
    assert 'href="/projects/plain/"' in page


def test_render_index_respects_base_path():
    page = render_index([_fake_project(name="demo")], "/webview")
    assert 'href="/webview/static/webview.css"' in page
    assert 'href="/webview/projects/demo/"' in page
    assert 'href="/webview/files/demo.html"' in page


def test_render_files_page_renders_nested_tree_and_links():
    tree = [
        TreeNode(
            name="第一章",
            rel_path="第一章",
            is_dir=True,
            kind="dir",
            children=[
                TreeNode(
                    name="01-入场 介绍.html",
                    rel_path="第一章/01-入场 介绍.html",
                    is_dir=False,
                    kind="html",
                    size=2048,
                ),
                TreeNode(
                    name="图片.png",
                    rel_path="第一章/图片.png",
                    is_dir=False,
                    kind="image",
                    size=10,
                ),
            ],
        ),
        TreeNode(name="data.json", rel_path="data.json", is_dir=False, kind="text", size=15),
        TreeNode(name="a.bin", rel_path="a.bin", is_dir=False, kind="binary", size=5),
    ]
    project = _fake_project(name="项目 A", tree=tree)
    page = render_files_page(project, "/webview")

    assert "项目 A · 文件清单" in page
    assert "共 3 个文件 · 1 个目录 · 2.0 KB" in page
    assert 'href="/webview/"' in page
    assert 'href="/webview/projects/%E9%A1%B9%E7%9B%AE%20A/"' in page
    assert "第一章" in page
    assert 'class="file"' in page
    assert "01-%E5%85%A5%E5%9C%BA%20%E4%BB%8B%E7%BB%8D.html" in page
    assert "01-入场 介绍.html" in page
    assert "2.0 KB" in page
    assert ">HTML<" in page
    assert ">图片<" in page
    assert ">文本<" in page
    assert ">下载<" in page
    assert "打开项目首页" in page


def test_render_files_page_without_index_still_links_open_home():
    page = render_files_page(_fake_project(name="plain", has_index=False, tree=[]), "")
    assert "打开项目首页" in page
    assert 'href="/projects/plain/"' in page
    assert "该项目文件夹为空" in page


def test_render_fallback_index_generates_quick_start_links():
    tree = [
        TreeNode(
            name="第一章",
            rel_path="第一章",
            is_dir=True,
            kind="dir",
            children=[
                TreeNode(
                    name="01-介绍.html",
                    rel_path="第一章/01-介绍.html",
                    is_dir=False,
                    kind="html",
                    size=10,
                ),
                TreeNode(
                    name="pic.png",
                    rel_path="第一章/pic.png",
                    is_dir=False,
                    kind="image",
                    size=10,
                ),
            ],
        ),
        TreeNode(
            name="各章反馈.html",
            rel_path="各章反馈.html",
            is_dir=False,
            kind="html",
            size=10,
        ),
        TreeNode(name="notes.md", rel_path="notes.md", is_dir=False, kind="text", size=10),
    ]
    page = builder.render_fallback_index(
        _fake_project(name="plain", has_index=False, tree=tree), "/base"
    )

    assert "快速开始" in page
    assert "查看完整文件清单" in page
    assert 'href="/base/files/plain.html"' in page
    assert (
        'href="/base/projects/plain/%E7%AC%AC%E4%B8%80%E7%AB%A0/01-%E4%BB%8B%E7%BB%8D.html"' in page
    )
    assert 'href="/base/projects/plain/%E5%90%84%E7%AB%A0%E5%8F%8D%E9%A6%88.html"' in page
    assert "notes.md" not in page


def test_render_404_links_home():
    page = render_404("/webview")
    assert "404" in page
    assert 'href="/webview/"' in page


def test_build_site_generates_pages_and_copies_visible_files(tmp_path):
    project_root = tmp_path / "project"
    _make_project(
        project_root,
        "站点 A",
        {
            "index.html": "<h1>A</h1>",
            "assets/app.css": "body{}",
            ".hidden": "secret",
            "sub/.DS_Store": "x",
        },
    )
    _make_project(project_root, "无首页 B", {"readme.md": "hello"})
    outside = tmp_path / "outside.txt"
    outside.write_text("leak", encoding="utf-8")
    os.symlink(outside, project_root / "站点 A" / "leak.txt")
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "stale.txt").write_text("old", encoding="utf-8")

    result = build_site(project_root, dist, "/base")

    assert result.project_count == 2
    assert result.copied_files == 3
    assert result.skipped_files == 0
    assert (dist / "index.html").is_file()
    assert (dist / "404.html").is_file()
    assert (dist / "static" / "webview.css").is_file()
    assert (dist / "projects" / "站点 A" / "index.html").is_file()
    assert (dist / "projects" / "站点 A" / "assets" / "app.css").is_file()
    assert not (dist / "projects" / "站点 A" / ".hidden").exists()
    assert not (dist / "projects" / "站点 A" / "leak.txt").exists()
    assert not (dist / "stale.txt").exists()
    assert (dist / "files" / "站点 A.html").is_file()
    assert (dist / "files" / "无首页 B.html").is_file()
    fallback = (dist / "projects" / "无首页 B" / "index.html").read_text(encoding="utf-8")
    assert (
        "快速开始" in fallback
        and 'href="/base/files/%E6%97%A0%E9%A6%96%E9%A1%B5%20B.html"' in fallback
    )
    assert not (project_root / "无首页 B" / "index.html").exists()
    index_html = (dist / "index.html").read_text(encoding="utf-8")
    assert "站点 A" in index_html and "无首页 B" in index_html
    assert "无 index.html" not in index_html
    assert 'href="/base/projects/%E6%97%A0%E9%A6%96%E9%A1%B5%20B/"' in index_html
    files_html = (dist / "files" / "无首页 B.html").read_text(encoding="utf-8")
    assert "readme.md" in files_html
    assert 'href="/base/projects/%E6%97%A0%E9%A6%96%E9%A1%B5%20B/readme.md"' in files_html


def test_build_site_empty_project_root(tmp_path):
    project_root = tmp_path / "empty_project"
    project_root.mkdir()
    dist = tmp_path / "dist"

    result = build_site(project_root, dist)

    assert result.project_count == 0
    assert result.copied_files == 0
    assert "暂无项目" in (dist / "index.html").read_text(encoding="utf-8")
    assert (dist / "404.html").is_file()


def test_build_site_counts_skipped_files_on_copy_error(tmp_path, monkeypatch):
    project_root = tmp_path / "project"
    _make_project(project_root, "demo", {"index.html": "ok", "bad.txt": "x", "good.txt": "y"})
    real_copy2 = builder.shutil.copy2

    def flaky_copy2(src, dst, *args, **kwargs):
        if Path(src).name == "bad.txt":
            raise PermissionError("denied")
        return real_copy2(src, dst, *args, **kwargs)

    monkeypatch.setattr(builder.shutil, "copy2", flaky_copy2)

    result = build_site(project_root, tmp_path / "dist")

    assert result.copied_files == 2
    assert result.skipped_files == 1


@pytest.mark.parametrize("dist_case", ["inside_project", "equals_project", "parent_of_project"])
def test_build_site_rejects_unsafe_dist_dir(tmp_path, dist_case):
    project_root = tmp_path / "project"
    _make_project(project_root, "demo", {"index.html": "ok"})
    if dist_case == "inside_project":
        dist = project_root / "dist"
    elif dist_case == "equals_project":
        dist = project_root
    else:
        dist = tmp_path

    with pytest.raises(ValueError, match="DIST_DIR"):
        build_site(project_root, dist)
    assert project_root.is_dir()


@pytest.mark.skipif(not REAL_PROJECT_ROOT.is_dir(), reason="真实 project/ 目录不存在")
def test_build_site_real_project_smoke(tmp_path):
    dist = tmp_path / "dist"
    visible_dirs = sorted(
        p.name
        for p in REAL_PROJECT_ROOT.iterdir()
        if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")
    )
    total_files = sum(
        1
        for p in REAL_PROJECT_ROOT.rglob("*")
        if p.is_file()
        and not p.is_symlink()
        and not any(part.startswith(".") for part in p.relative_to(REAL_PROJECT_ROOT).parts)
    )

    result = build_site(REAL_PROJECT_ROOT, dist)

    assert result.project_count == len(visible_dirs)
    assert result.project_count >= 2
    # 本机沙箱可能拦截个别敏感文件读取(计入 skipped);CI 干净环境应全部复制。
    assert result.copied_files + result.skipped_files == total_files
    assert result.copied_files >= total_files - 50
    assert result.skipped_files <= 50

    index_html = (dist / "index.html").read_text(encoding="utf-8")
    assert index_html.count('class="card"') == len(visible_dirs)
    for name in visible_dirs:
        assert name in index_html
        assert (dist / "files" / f"{name}.html").is_file()
        src = REAL_PROJECT_ROOT / name
        entries = [
            p
            for p in src.rglob("*")
            if not p.is_symlink()
            and not any(part.startswith(".") for part in p.relative_to(src).parts)
        ]
        files_count = sum(1 for p in entries if p.is_file())
        dirs_count = sum(1 for p in entries if p.is_dir())
        files_page = (dist / "files" / f"{name}.html").read_text(encoding="utf-8")
        assert f"共 {files_count} 个文件 · {dirs_count} 个目录" in files_page
        assert (dist / "projects" / name / "index.html").is_file()
        if not (src / "index.html").is_file():
            assert "快速开始" in (dist / "projects" / name / "index.html").read_text(
                encoding="utf-8"
            )

    assert "第二章：项目技术" in (
        dist / "files" / "第十三章 基于A2A旅行智能助手（多智能体）.html"
    ).read_text(encoding="utf-8")
    assert (
        dist
        / "projects"
        / "第十三章 基于A2A旅行智能助手（多智能体）"
        / "第一章：项目介绍"
        / "01-项目介绍.html"
    ).is_file()


def test_build_main_success_and_failure(tmp_path, monkeypatch, capsys):
    project_root = tmp_path / "project"
    _make_project(project_root, "demo", {"index.html": "<h1>hi</h1>"})
    dist = tmp_path / "dist"

    code = build.main({"PROJECT_DIR": str(project_root), "DIST_DIR": str(dist), "BASE_PATH": ""})
    captured = capsys.readouterr()
    assert code == 0
    assert "构建完成" in captured.out
    assert "1 个项目" in captured.out

    code_missing = build.main(
        {"PROJECT_DIR": str(tmp_path / "missing"), "DIST_DIR": str(dist), "BASE_PATH": ""}
    )
    captured = capsys.readouterr()
    assert code_missing == 1
    assert "构建失败" in captured.err
    assert "不存在" in captured.err


def test_build_main_uses_default_env_when_env_none(tmp_path, monkeypatch, capsys):
    project_root = tmp_path / "project"
    _make_project(project_root, "demo", {"index.html": "<h1>hi</h1>"})
    monkeypatch.chdir(tmp_path)

    code = build.main()

    assert code == 0
    assert (tmp_path / "dist" / "index.html").is_file()
    assert "构建完成" in capsys.readouterr().out
