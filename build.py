"""构建入口:读取环境变量,扫描 project/ 生成 dist/ 静态站点。

用法:
    python build.py

环境变量:
    PROJECT_DIR  项目素材目录,默认 ./project
    DIST_DIR     构建输出目录,默认 ./dist
    BASE_PATH    部署子路径前缀,默认空(根路径)
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from webview.builder import build_site
from webview.scanner import ProjectScanError

DEFAULT_PROJECT_DIR = "project"
DEFAULT_DIST_DIR = "dist"
DEFAULT_BASE_PATH = ""

logger = logging.getLogger("webview.build")


def main(env: dict[str, str] | None = None) -> int:
    """执行构建,成功返回 0,配置/扫描错误返回 1。"""
    values = os.environ if env is None else env
    project_dir = Path(values.get("PROJECT_DIR", DEFAULT_PROJECT_DIR))
    dist_dir = Path(values.get("DIST_DIR", DEFAULT_DIST_DIR))
    base_path = values.get("BASE_PATH", DEFAULT_BASE_PATH)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        result = build_site(project_dir, dist_dir, base_path)
    except (ProjectScanError, ValueError) as exc:
        print(f"构建失败: {exc}", file=sys.stderr)
        return 1

    print(
        f"构建完成: {result.project_count} 个项目, 复制 {result.copied_files} 个文件"
        f"(跳过 {result.skipped_files}), 输出目录 {result.dist_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
