#!/usr/bin/env bash
# 远程部署脚本(在服务器 /opt/webview 下执行,幂等可重跑,失败即停)。
# 环境变量可覆盖:APP / DEPLOY_DIR / PORT_START / PORT_MAX / PIP_INDEX_URL / APP_HOST / IMAGE_REGISTRY
set -euo pipefail

APP="${APP:-webview}"
DEPLOY_DIR="${DEPLOY_DIR:-/opt/webview}"
PORT_START="${PORT_START:-8005}"
PORT_MAX="${PORT_MAX:-8010}"
CONTAINER_PORT=8005
PIP_INDEX_URL="${PIP_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple}"
APP_HOST="${APP_HOST:-localhost}"
IMAGE_REGISTRY="${IMAGE_REGISTRY:-}"

cd "$DEPLOY_DIR"

# 统一静态素材读权限:避免 0600 文件复制进镜像后 nginx 进程无权读取(返回 403)。
if [ -d "$DEPLOY_DIR/project" ]; then
  chmod -R a+rX "$DEPLOY_DIR/project"
fi

# 基础镜像源:显式指定 IMAGE_REGISTRY 时只用它;否则按候选顺序回退(Docker Hub 不可达时走国内镜像)。
if [ -n "$IMAGE_REGISTRY" ]; then
  REGISTRY_CANDIDATES=("$IMAGE_REGISTRY")
else
  REGISTRY_CANDIDATES=(
    "docker.io"
    "docker.m.daocloud.io"
    "docker.1ms.run"
    "docker.xuanyuan.me"
    "mirror.ccs.tencentyun.com"
  )
fi

build_ok=0
for reg in "${REGISTRY_CANDIDATES[@]}"; do
  echo ">> 构建镜像 ${APP}:latest (镜像源=${reg}, PIP_INDEX_URL=${PIP_INDEX_URL})"
  if docker build \
      --build-arg REGISTRY="${reg}" \
      --build-arg PIP_INDEX_URL="${PIP_INDEX_URL}" \
      -t "${APP}:latest" .; then
    build_ok=1
    echo ">> 镜像构建成功(基础镜像源: ${reg})"
    break
  fi
  echo "!! 基础镜像源 ${reg} 构建失败,尝试下一个" >&2
done
[ "$build_ok" = "1" ] || { echo "所有基础镜像源均构建失败,部署中止" >&2; exit 1; }

# 先移除自身旧容器,再挑端口:重复部署时优先保持原端口,不误删他人容器。
docker rm -f "${APP}" >/dev/null 2>&1 || true

port_in_use() {
  ss -ltnH 2>/dev/null | grep -q ":$1 " && return 0
  docker ps --format "{{.Ports}}" 2>/dev/null | grep -q ":$1->" && return 0
  return 1
}

PORT=""
for p in $(seq "$PORT_START" "$PORT_MAX"); do
  if ! port_in_use "$p"; then
    PORT="$p"
    break
  fi
done
[ -z "$PORT" ] && { echo "预留端口区间 ${PORT_START}-${PORT_MAX} 已全部占用,部署中止" >&2; exit 1; }

echo ">> 启动容器 ${APP},主机端口 ${PORT} -> 容器端口 ${CONTAINER_PORT}"
docker run -d --name "${APP}" --restart unless-stopped -p "${PORT}:${CONTAINER_PORT}" "${APP}:latest"

for _ in $(seq 1 20); do
  if curl -fsS "http://127.0.0.1:${PORT}/healthz" >/dev/null 2>&1; then
    echo ">> 部署成功: http://${APP_HOST}:${PORT}/healthz"
    exit 0
  fi
  sleep 1
done

echo "健康检查失败,容器日志如下:" >&2
docker logs "${APP}" >&2 || true
exit 1
