# webview

把 `project/` 目录下的静态网站项目发布成一个对手机友好的浏览站:构建时自动扫描项目并生成入口页面与文件清单页,运行时由 nginx 直接托管原始 HTML(样式、图片、脚本与站内链接保持完整)。

## 功能

- **项目导航**:`project/` 下每个一级文件夹生成一张项目卡片,数量随文件夹动态变化。
- **完整 HTML 展示**:nginx 原生整页渲染,无 iframe;手机浏览器可缩放、可站内跳转。
- **文件清单**:每个项目生成完整目录树页面(含嵌套目录与文件大小),任意 HTML 可点开渲染,其他文件可按原始 URL 访问或下载。
- **健康检查**:`GET /healthz` 返回 `ok`,供 CI/CD 使用。

## 技术栈

| 层 | 选型 |
|---|---|
| 构建期 | Python 3.11(仅标准库) |
| 运行时 | `nginx:alpine`,容器内监听 `8005` |
| 测试/检查 | pytest、pytest-cov、ruff |
| CI/CD | GitHub Actions(PR 触发 CI;合并 main 触发 CD,SSH 部署到服务器) |

## 目录结构

```text
.
├── project/                 # 被展示的项目素材(每个一级子目录=一个项目)
├── webview/                 # 核心模块:scanner / urls / builder
├── build.py                 # 构建入口:生成 dist/
├── deploy/nginx.conf        # nginx 配置
├── tests/                   # pytest 测试
├── standards/               # 项目规范与进度记录
├── Dockerfile               # 多阶段构建:Python 生成 -> nginx 托管
└── .github/workflows/       # ci.yml / cd.yml
```

## 本地开发

```bash
# 1. 创建并激活环境(Python 3.11)
python3.11 -m venv .venv
source .venv/bin/activate

# 2. 安装开发依赖(国内可用清华源)
pip install -r requirements-dev.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 3. 本地检查
python build.py
ruff format --check .
ruff check .
pytest --cov --cov-fail-under=80

# 4. 本地预览生成结果
python -m http.server 8005 --directory dist
# 浏览器打开 http://localhost:8005/
```

### 可选环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `PROJECT_DIR` | `./project` | 待展示项目所在目录 |
| `DIST_DIR` | `./dist` | 构建输出目录 |
| `BASE_PATH` | 空(根路径) | 可选部署子路径前缀,如 `/webview` |

## Docker

```bash
docker build -t webview:latest .
docker run -d --name webview -p 8005:8005 webview:latest
curl -fsS http://localhost:8005/healthz
```

多阶段构建:`python:3.11-slim` 阶段执行 `build.py` 生成静态产物,`nginx:alpine` 阶段只拷贝 `dist/` 与 `deploy/nginx.conf`。构建期支持 `PIP_INDEX_URL` 镜像源参数(当前生成器无第三方依赖,保留该参数供后续扩展)。

## CI / CD

- **CI** (`.github/workflows/ci.yml`):PR / push 时运行 `ruff format --check`、`ruff check`、`pytest --cov --cov-fail-under=80`、`docker build` 并启动容器验证 `/`、`/healthz` 与中文路径页面。
- **CD** (`.github/workflows/cd.yml`):push 到 `main` 后通过 SSH 到服务器,在部署目录 `/opt/webview` 构建镜像,主机端口优先 `8005`,被占用时在 `8005-8010` 自动回退,幂等重建容器 `webview`,并做健康检查。

仓库需在 `Settings → Secrets and variables → Actions` 配置:`SSH_PRIVATE_KEY`、`SSH_HOST`、`SSH_USER`。密钥绝不写入代码或文档。

## 规范

项目上下文、需求与进度见 `standards/00-project-context.md`、`standards/01-requirements.md`、`standards/PROGRESS.md`。
