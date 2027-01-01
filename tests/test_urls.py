import os
from pathlib import Path

import pytest

from webview.urls import (
    PathTraversalError,
    file_url,
    join_url,
    normalize_base_path,
    normalize_rel_path,
    project_base_url,
    project_entry_url,
    project_files_url,
    quote_rel_path,
    quote_segment,
    resolve_under,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("/", ""),
        ("sub", "/sub"),
        ("/sub", "/sub"),
        ("/sub/", "/sub"),
        ("/a/b/", "/a/b"),
        ("/a/./b", "/a/b"),
    ],
)
def test_normalize_base_path(raw, expected):
    assert normalize_base_path(raw) == expected


@pytest.mark.parametrize("bad", ["/../etc", "a/../b", "\\windows"])
def test_normalize_base_path_rejects_traversal(bad):
    with pytest.raises(PathTraversalError):
        normalize_base_path(bad)


def test_quote_segment_encodes_chinese_space_and_fullwidth_parentheses():
    segment = "第十三章 基于A2A智能助手（多智能体）"
    encoded = quote_segment(segment)
    assert "%E7%AC%AC%E5%8D%81%E4%B8%89%E7%AB%A0" in encoded
    assert " " not in encoded
    assert "%20" in encoded
    assert "%EF%BC%88" in encoded and "%EF%BC%89" in encoded
    assert "/" not in encoded


def test_quote_segment_keeps_unreserved_characters():
    assert quote_segment("01-Function_Call.v1.html") == "01-Function_Call.v1.html"


@pytest.mark.parametrize("bad", ["", ".", "..", "a/b", "a\\b", "a\x00b"])
def test_quote_segment_rejects_invalid_segments(bad):
    with pytest.raises(PathTraversalError):
        quote_segment(bad)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("index.html", "index.html"),
        ("第一章：项目介绍/01-项目介绍.html", "第一章：项目介绍/01-项目介绍.html"),
        ("assets/css/main.abc.css", "assets/css/main.abc.css"),
    ],
)
def test_normalize_rel_path_accepts_relative_paths(raw, expected):
    assert normalize_rel_path(raw) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "/etc/passwd",
        "../secret.txt",
        "a/../../secret.txt",
        "a//b.html",
        "a/./b.html",
        "a\\b.html",
        "a\x00b.html",
    ],
)
def test_normalize_rel_path_rejects_unsafe_paths(bad):
    with pytest.raises(PathTraversalError):
        normalize_rel_path(bad)


def test_quote_rel_path_encodes_each_segment_but_keeps_slash():
    encoded = quote_rel_path("第一章：项目介绍/01-项目介绍.html")
    assert "/" in encoded
    assert encoded.count("/") == 1
    assert "%E7%AC%AC%E4%B8%80%E7%AB%A0" in encoded
    assert "%EF%BC%9A" in encoded
    assert " " not in encoded


@pytest.mark.parametrize(
    ("base", "parts", "expected"),
    [
        ("", ("projects", "a"), "/projects/a"),
        ("/", ("projects", "a"), "/projects/a"),
        ("/webview", ("projects", "a"), "/webview/projects/a"),
        ("/webview/", ("projects/", "/a/"), "/webview/projects/a"),
        ("", ("",), "/"),
    ],
)
def test_join_url(base, parts, expected):
    assert join_url(base, *parts) == expected


def test_project_base_url_has_trailing_slash_and_encoded_name():
    url = project_base_url("第十三章 基于A2A智能助手（多智能体）")
    assert url.startswith("/projects/")
    assert url.endswith("/")
    assert " " not in url
    assert "%20" in url


def test_project_urls_respect_base_path():
    name = "演示 项目"
    assert (
        project_base_url(name, "/webview")
        == "/webview/projects/%E6%BC%94%E7%A4%BA%20%E9%A1%B9%E7%9B%AE/"
    )
    assert (
        project_files_url(name, "/webview")
        == "/webview/files/%E6%BC%94%E7%A4%BA%20%E9%A1%B9%E7%9B%AE.html"
    )


@pytest.mark.parametrize(
    ("has_index", "expected_prefix"),
    [(True, "/projects/"), (False, "/files/")],
)
def test_project_entry_url_points_to_index_or_files_page(has_index, expected_prefix):
    url = project_entry_url("demo", has_index)
    assert url.startswith(expected_prefix)
    if not has_index:
        assert url.endswith(".html")


def test_file_url_appends_encoded_relative_path():
    url = file_url("示例 项目", "第一章：介绍/01-入场.html")
    assert url.startswith("/projects/%E7%A4%BA%E4%BE%8B%20%E9%A1%B9%E7%9B%AE/")
    assert url.endswith(
        "/%E7%AC%AC%E4%B8%80%E7%AB%A0%EF%BC%9A%E4%BB%8B%E7%BB%8D/01-%E5%85%A5%E5%9C%BA.html"
    )


def test_file_url_rejects_traversal():
    with pytest.raises(PathTraversalError):
        file_url("demo", "../secret.txt")


def test_resolve_under_returns_path_inside_root(tmp_path):
    root = tmp_path / "root"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "a.html").write_text("x", encoding="utf-8")

    resolved = resolve_under(root, "sub/a.html")

    assert resolved == (root / "sub" / "a.html").resolve()
    assert resolved.is_file()


def test_resolve_under_rejects_symlink_escape(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    link = root / "link.txt"
    os.symlink(outside, link)

    with pytest.raises(PathTraversalError):
        resolve_under(root, "link.txt")


def test_resolve_under_rejects_dotdot_even_if_target_inside(tmp_path):
    (tmp_path / "a").mkdir()
    with pytest.raises(PathTraversalError):
        resolve_under(tmp_path / "a", "../a/file.txt")


def test_resolve_under_accepts_internal_symlink(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    real = root / "real.txt"
    real.write_text("x", encoding="utf-8")
    os.symlink(real, root / "alias.txt")

    assert resolve_under(root, "alias.txt") == real.resolve()


def test_resolve_under_type_path_root(tmp_path):
    with pytest.raises(PathTraversalError):
        resolve_under(Path(tmp_path), "")
