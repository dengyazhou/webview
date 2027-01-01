#!/usr/bin/env bash
# 远程部署脚本(在服务器 /opt/webview 下执行,幂等可重跑,失败即停)。
# 环境变量可覆盖:APP / DEPLOY_DIR / PORT_START / PORT_MAX / PIP_INDEX_URL / APP_HOST
set -euo pipefail

APP="${APP:-webview}"
DEPLOY_DIR="${DEPLOY_DIR:-/opt/webview}"
PORT_START="${PORT_START:-8005}"
PORT_MAX="${PORT_MAX:-8010}"
CONTAINER_PORT=8005
PIP_INDEX_URL="${PIP_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple}"
APP_HOST="${APP_HOST:-localhost}"

cd "$DEPLOY_DIR"

echo ">> 构建镜像 ${APP}:latest (PIP_INDEX_URL=${PIP_INDEX_URL})"
docker build --build-arg PIP_INDEX_URL="${PIP_INDEX_URL}" -t "${APP}:latest" .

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
