"""动态冒烟校验:按磁盘上的 project/ 实际内容核对已部署站点。

新增或删除项目文件夹时无需修改本脚本或 CI 断言。
环境变量:SMOKE_BASE(默认 http://127.0.0.1:8005)、SMOKE_PROJECT_DIR(默认 project)。
"""

import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request


def fetch(url: str) -> tuple[int, str, str]:
    with urllib.request.urlopen(url, timeout=15) as resp:
        return resp.status, resp.headers.get("Content-Type", ""), resp.read().decode("utf-8")


def visible_entries(root: pathlib.Path) -> list[pathlib.Path]:
    return [
        p
        for p in root.rglob("*")
        if not p.is_symlink()
        and not any(part.startswith(".") for part in p.relative_to(root).parts)
    ]


def main() -> int:
    base = os.environ.get("SMOKE_BASE", "http://127.0.0.1:8005").rstrip("/")
    root = pathlib.Path(os.environ.get("SMOKE_PROJECT_DIR", "project"))

    projects = sorted(
        p
        for p in root.iterdir()
        if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")
    )
    print(f">> 逐项目页面与文件数校验({len(projects)} 个项目)")

    status, _, home = fetch(base + "/")
    cards = home.count('class="card"')
    if status != 200 or cards != len(projects):
        print(f"首页卡片数与项目目录数不符: {cards} / {len(projects)}")
        return 1

    for project in projects:
        entries = visible_entries(project)
        file_count = sum(1 for p in entries if p.is_file())
        enc = urllib.parse.quote(project.name, safe="")
        try:
            _, _, files_page = fetch(f"{base}/files/{enc}.html")
        except urllib.error.HTTPError as exc:
            print(f"文件清单页不可访问: {project.name} -> {exc}")
            return 1
        if f"共 {file_count} 个文件" not in files_page:
            print(f"文件清单页数量不符: {project.name} (期望 {file_count})")
            return 1
        if (project / "index.html").is_file():
            try:
                status, content_type, _ = fetch(f"{base}/projects/{enc}/")
            except urllib.error.HTTPError as exc:
                print(f"项目首页不可访问: {project.name} -> {exc}")
                return 1
            if status != 200 or "text/html" not in content_type:
                print(f"项目首页 MIME 异常: {project.name} -> {content_type}")
                return 1
        print(f"  {project.name}: {file_count} 个文件 OK")

    return 0


if __name__ == "__main__":
    sys.exit(main())
