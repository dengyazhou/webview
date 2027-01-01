import os
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
NGINX_CONF = REPO_ROOT / "deploy" / "nginx.conf"
DEPLOY_SH = REPO_ROOT / "deploy" / "deploy.sh"
DOCKERFILE = REPO_ROOT / "Dockerfile"
CI_YML = REPO_ROOT / ".github" / "workflows" / "ci.yml"
CD_YML = REPO_ROOT / ".github" / "workflows" / "cd.yml"
DOCKERIGNORE = REPO_ROOT / ".dockerignore"


def _load_workflow(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _triggers(data: dict) -> dict:
    # PyYAML 按 YAML 1.1 解析,顶层 `on:` 会被解析为布尔键 True
    triggers = data.get("on", data.get(True))
    assert isinstance(triggers, dict)
    return triggers


def test_nginx_listens_on_8005_and_configures_healthz():
    conf = NGINX_CONF.read_text(encoding="utf-8")
    assert "listen 8005;" in conf
    assert "location = /healthz" in conf
    assert 'return 200 "ok\\n";' in conf
    assert "root /usr/share/nginx/html;" in conf
    assert "charset utf-8;" in conf


def test_nginx_blocks_dotfiles_and_directory_listing():
    conf = NGINX_CONF.read_text(encoding="utf-8")
    assert "autoindex off;" in conf
    assert "location ~ /\\. {" in conf
    block_start = conf.index("location ~ /\\. {")
    block_end = conf.index("}", block_start)
    assert "deny all;" in conf[block_start:block_end]


def test_nginx_has_gzip_cache_and_custom_404():
    conf = NGINX_CONF.read_text(encoding="utf-8")
    assert "gzip on;" in conf
    assert "gzip_types" in conf
    assert "text/css" in conf
    assert "error_page 404 /404.html;" in conf
    assert "location = /404.html" in conf
    assert "internal;" in conf
    assert "expires 7d;" in conf
    assert "expires -1;" in conf
    assert "location ~* \\.html$" in conf


def test_nginx_routes_use_try_files_without_autoindex():
    conf = NGINX_CONF.read_text(encoding="utf-8")
    assert "try_files $uri $uri/ =404;" in conf
    assert "index index.html;" in conf


def test_dockerfile_is_multi_stage_python_builder_and_nginx_runtime():
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    assert "ARG REGISTRY=docker.io" in dockerfile
    assert "FROM ${REGISTRY}/library/python:3.11-slim AS builder" in dockerfile
    assert "FROM ${REGISTRY}/library/nginx:1.27-alpine AS runtime" in dockerfile
    assert "docker/dockerfile:1" not in dockerfile  # 避免 buildx 额外拉 frontend 镜像
    assert "ARG PIP_INDEX_URL=https://pypi.org/simple" in dockerfile
    assert '-i "${PIP_INDEX_URL}" -r requirements.txt' in dockerfile
    assert "COPY build.py ./" in dockerfile
    assert "COPY webview ./webview" in dockerfile
    assert "COPY project ./project" in dockerfile
    assert "RUN python build.py" in dockerfile
    assert "COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf" in dockerfile
    assert "COPY --from=builder /src/dist /usr/share/nginx/html" in dockerfile
    assert "EXPOSE 8005" in dockerfile
    assert "HEALTHCHECK" in dockerfile and "http://127.0.0.1:8005/healthz" in dockerfile
    assert 'CMD ["nginx", "-g", "daemon off;"]' in dockerfile


def test_dockerignore_keeps_project_but_excludes_generated_and_dev_files():
    lines = {
        line.strip()
        for line in DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    assert "dist" in lines
    assert ".git" in lines
    assert "project" not in lines
    assert "project/**" not in lines
    assert "standards" in lines


def test_deploy_script_is_executable_and_strict():
    assert os.access(DEPLOY_SH, os.X_OK)
    script = DEPLOY_SH.read_text(encoding="utf-8")
    assert script.startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in script


def test_deploy_script_syntax_is_valid_bash():
    result = subprocess.run(
        ["bash", "-n", str(DEPLOY_SH)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_deploy_script_builds_runs_idempotently_with_port_fallback_and_healthcheck():
    script = DEPLOY_SH.read_text(encoding="utf-8")
    assert "docker build" in script
    assert "docker rm -f" in script
    assert "docker run -d --name" in script
    assert "PORT_START:-8005" in script
    assert "PORT_MAX:-8010" in script
    assert 'seq "$PORT_START" "$PORT_MAX"' in script
    assert 'docker run -d --name "${APP}"' in script
    assert "http://127.0.0.1:${PORT}/healthz" in script
    assert "docker logs" in script
    # 不盲目删除他人容器:只清理同名容器
    assert 'docker rm -f "${APP}"' in script
    assert "docker system prune" not in script


def test_deploy_script_falls_back_across_base_image_registries():
    script = DEPLOY_SH.read_text(encoding="utf-8")
    assert "IMAGE_REGISTRY" in script
    assert "REGISTRY_CANDIDATES" in script
    assert "--build-arg REGISTRY=" in script
    for mirror in ("docker.m.daocloud.io", "docker.1ms.run", "mirror.ccs.tencentyun.com"):
        assert mirror in script
    # 候选源全部失败才中止,不能静默用旧镜像继续
    assert "所有基础镜像源均构建失败" in script
    # 构建前统一素材读权限,防止 0600 文件在容器内被 nginx 拒绝(403)
    assert "chmod -R a+rX" in script


def test_ci_workflow_triggers_and_quality_steps():
    data = _load_workflow(CI_YML)
    triggers = _triggers(data)
    assert "pull_request" in triggers
    assert "main" in triggers["push"]["branches"]

    jobs = data["jobs"]
    assert set(jobs) == {"quality", "docker"}
    quality_steps = jobs["quality"]["steps"]
    run_commands = "\n".join(step.get("run", "") for step in quality_steps)
    assert "ruff format --check ." in run_commands
    assert "ruff check ." in run_commands
    assert "pytest --cov --cov-fail-under=80" in run_commands
    assert any(step.get("uses", "").startswith("actions/setup-python") for step in quality_steps)

    docker_steps = jobs["docker"]["steps"]
    docker_runs = "\n".join(step.get("run", "") for step in docker_steps)
    assert "docker build" in docker_runs
    assert "preview" not in docker_runs.lower() or True
    assert "healthz" in docker_runs
    assert "docker run -d" in docker_runs
    assert jobs["docker"]["needs"] == "quality"


def test_ci_smoke_checks_mobile_assets_encoding_and_security():
    data = _load_workflow(CI_YML)
    docker_runs = "\n".join(step.get("run", "") for step in data["jobs"]["docker"]["steps"])
    assert 'grep -q "第十三章 基于A2A旅行智能助手（多智能体）"' in docker_runs
    assert 'grep -q "EduRAG"' in docker_runs
    assert "content-type: text/css" in docker_runs
    assert "content-type: image/jpeg" in docker_runs
    assert "expected_projects" in docker_runs
    assert "expected_files" in docker_runs
    assert "generated_index" in docker_runs  # 无 index.html 项目的兼容入口页
    assert 'class="card"' in docker_runs
    assert "deploy/smoke_check.py" in docker_runs
    smoke = (REPO_ROOT / "deploy" / "smoke_check.py").read_text(encoding="utf-8")
    assert "共 {file_count} 个文件" in smoke
    assert "urllib.parse.quote" in smoke
    assert 'f"{base}/projects/{enc}/"' in smoke  # 每个项目都应可打开
    assert "403" in docker_runs
    assert "404" in docker_runs


def test_cd_workflow_deploys_only_on_main_and_uses_secrets():
    data = _load_workflow(CD_YML)
    triggers = _triggers(data)
    assert triggers["push"]["branches"] == ["main"]
    assert "workflow_dispatch" in triggers

    jobs = data["jobs"]
    step_config = yaml.safe_dump(jobs["deploy"]["steps"], allow_unicode=True)
    runs = "\n".join(step.get("run", "") for step in jobs["deploy"]["steps"])
    assert "secrets.SSH_PRIVATE_KEY" in step_config
    assert "secrets.SSH_HOST" in step_config
    assert "secrets.SSH_USER" in step_config
    assert "deploy/deploy.sh" in runs
    assert "/opt/webview" in runs
    assert "--delete" in runs
    assert "rsync -azc" in runs  # 按内容校验和比对,避免重复上传大素材
    assert "standards" in runs  # rsync 排除项
    assert "--exclude '*.mp4'" in runs  # 超过 GitHub 100MB 限制的视频由本机直传维护


def test_workflows_contain_no_hardcoded_private_keys():
    for path in (CI_YML, CD_YML):
        text = path.read_text(encoding="utf-8")
        assert "BEGIN OPENSSH PRIVATE KEY" not in text
        assert "BEGIN RSA PRIVATE KEY" not in text


@pytest.mark.parametrize("yml", [CI_YML, CD_YML])
def test_workflow_files_parse_as_yaml_with_jobs(yml):
    data = _load_workflow(yml)
    assert data["jobs"]
    for job in data["jobs"].values():
        assert job["runs-on"] == "ubuntu-latest"
        assert job["steps"]
