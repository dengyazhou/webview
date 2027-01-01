# 基础镜像源前缀,可用 --build-arg REGISTRY=<镜像源> 覆盖(应对 Docker Hub 不可达)
ARG REGISTRY=docker.io

# 阶段 1:构建期,用 Python 3.11 扫描 project/ 并生成静态站点 dist/
FROM ${REGISTRY}/library/python:3.11-slim AS builder

ARG PIP_INDEX_URL=https://pypi.org/simple
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /src

# 无第三方运行依赖;保留 pip 安装步骤与镜像源参数,便于后续扩展
COPY requirements.txt ./
RUN pip install --no-cache-dir --timeout 120 -i "${PIP_INDEX_URL}" -r requirements.txt

COPY build.py ./
COPY webview ./webview
COPY project ./project

# 构建失败即失败(FROM 阶段 RUN 非 0 会中止镜像构建)
RUN python build.py

# 阶段 2:运行期,仅 nginx + 静态产物
FROM ${REGISTRY}/library/nginx:1.27-alpine AS runtime

COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /src/dist /usr/share/nginx/html

EXPOSE 8005

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8005/healthz || exit 1

# nginx 官方镜像默认入口以非交互方式启动 nginx
CMD ["nginx", "-g", "daemon off;"]
