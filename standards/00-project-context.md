# 00 · 项目上下文 〔本项目活记忆 · AI 维护〕

> **作用**:这是项目的“身份档案”。AI 接管项目时先读这里,了解项目目标、技术栈、目录、部署取值。
> **更新时机**:架构、技术栈、目录结构、端口、部署目录、重要约束变化时更新。
> **填写方式**:把 `<...>` 替换成真实内容;用不到的行删掉。

---

## 1. 项目是什么

- **项目名称**:`webview`(项目内容 HTML 展示站)
- **一句话目标**:把 `project/` 目录下的多个静态网站项目集中发布成一个**移动端友好的网站**:手机浏览器打开即可看到项目列表并完整阅读每个项目的 HTML 内容。
- **使用者/受益者**:主要使用者是项目维护者本人(在手机/服务器上随时查看课程/项目 HTML 内容),以及被分享链接的浏览者。
- **核心功能**:
  - **项目导航**:构建时自动扫描 `project/` 下一级子目录,有几个项目就生成几个可点击的项目卡片入口。
  - **完整 HTML 展示**:nginx 直接托管每个项目的全部静态文件(HTML/CSS/JS/图片/内部链接),原站点样式与脚本 100% 生效,手机端原生全屏阅读、支持缩放与站内跳转。
  - **目录与文件清单**:为每个项目生成文件清单页(含嵌套子目录),任意 HTML 文件可点开渲染,非 HTML 文件可按原始 URL 查看/下载。
- **输入/数据**:
  - 数据源:仓库内 `project/<项目名>/` 下的静态文件。当前 2 个项目,共 523 个文件:
    - `第十三章 基于A2A旅行智能助手（多智能体）`:86 个文件 / 19 个子目录 / 约 8.7 MB(MkDocs Material 9.6 生成:9 html + 36 js + 30 png + 2 jpg + 2 css + 4 map + json/xml/gz)。
    - `EduRAG`:437 个文件 / 21 个子目录 / 约 50 MB(MkDocs Material 9.6 生成:29 html + 36 js + 273 png + 81 jpg + 6 webp + 3 css + 4 map + xml/svg/json/gz/gif;目录与文件名含圈号、空格、大括号等特殊字符)。
  - 非敏感公开教学资料,体积可控(约 58.7 MB),**随仓库进 Git**;若后续单个项目超过 100 MB 再改用构建时挂载卷(需同步更新本节)。
  - 新增项目只需在 `project/` 下放入新文件夹,重新构建即可自动识别,无需改代码。
  - 注意:目录/文件名包含中文、空格、全角括号(`第十三章 基于A2A旅行智能助手（多智能体）`),静态 URL 必须整体 percent-encoding,nginx 与生成的链接均需验证。

## 2. 技术栈

| 层 | 选型 | 理由 |
|---|---|---|
| 语言/运行时 | Python 3.11(仅构建期,标准库,无第三方运行依赖) | 需求指定;用于扫描目录并生成站点索引/清单页 |
| 服务/托管 | `nginx:alpine`(容器内监听 8005) | 纯静态托管最快最稳;原生完整呈现 HTML 与相对资源;镜像小、启动快 |
| 测试 | pytest(+ pytest-cov) | 需求指定;测生成器纯函数与产物 HTML;CI 额外用真实 nginx 或 `python -m http.server` 做冒烟 |
| 格式/静态检查 | ruff(format + check) | 需求指定;快、配置简单 |
| 打包/运行 | Docker 多阶段:build 阶段 `python:3.11-slim` 跑生成器 → 运行阶段 `nginx:alpine` 只含静态产物 | 运行镜像极小;构建可复现;CD 可直接构建运行 |
| CI/CD | GitHub Actions(ci.yml + cd.yml) | 通用、可视化、适合教学与团队协作 |

> 架构说明:曾评估 **Streamlit + iframe** 方案,因手机端 iframe 滚动/高度问题、静态服务非公开能力、镜像大且启动慢,**已放弃**;改为「构建期生成索引 + nginx 静态托管」,单端口 8005 对外,无运行时 Python 进程。

## 3. 目录地图

```text
webview/
├── standards/                 # AI 项目记忆与通用规范
├── project/                   # 被展示的项目素材(每个一级子目录=一个项目,原样保留)
├── webview/                   # Python 核心模块(仅构建期使用,纯逻辑便于测试)
│   ├── __init__.py
│   ├── scanner.py             # 扫描 project/:项目列表、文件树、文件分类、隐藏/异常处理
│   ├── urls.py                # 静态 URL 生成与 percent-encoding、路径穿越防护纯函数
│   └── builder.py             # 生成站点入口 index.html、项目文件清单页与 404 页到 dist/
├── build.py                   # 构建入口:扫描 + 生成 dist/(同时拷贝 project/ 内容到 dist/projects/)
├── tests/                     # pytest 单元测试 + 生成产物断言
├── deploy/
│   └── nginx.conf             # nginx 站点配置(监听 8005、gzip、缓存、/healthz、中文路径)
├── dist/                      # 构建产物(生成物,不进 Git)
├── requirements.txt           # 空/仅注释(静态托管无运行时依赖)
├── requirements-dev.txt       # pytest、pytest-cov、ruff
├── Dockerfile                 # 多阶段构建:python:3.11-slim 生成 → nginx:alpine 托管
├── pyproject.toml             # ruff / pytest 配置(行宽 100 等)
├── .github/workflows/
│   ├── ci.yml
│   └── cd.yml
└── README.md
```

> 新增目录前先更新本节,避免项目越做越散。

## 4. 质量门槛

| 类型 | 本项目标准 |
|---|---|
| 格式检查 | `ruff format --check .` |
| 静态检查 | `ruff check .` |
| 单元测试 | `pytest`(覆盖 `webview/scanner.py`、`urls.py`、`builder.py`、`build.py`) |
| 覆盖率 | `pytest --cov --cov-fail-under=80`(核心模块 `webview/` ≥ 80%) |
| 构建 | CI 中 `docker build` 成功,并启动容器验证(本地不强制 docker,可用 `python build.py` 验证) |
| 业务/模型指标 | 项目特有门禁:①生成的入口页项目卡片数 == `project/` 一级非隐藏目录数(当前 1);②真实 nginx(CI Docker 步骤)下 `GET /healthz` 返回 200;③`GET /` 返回 200 且含全部项目名;④对当前项目 `index.html` 及中文子路径页面、css/png 资源请求返回 200 且 MIME 正确 |

## 5. 不变约束

- 密钥、密码、私钥、Token **绝不写进代码或文档**,只进 GitHub Secrets / 环境变量。
- 大文件、数据集是否进 Git:`project/` 下公开教学素材(当前 8.7 MB)进 Git;`dist/` 为构建产物,不进 Git。单个项目 > 50 MB 时改为外部卷并更新本节。
- `main` 分支受保护,日常开发必须走 feature 分支 + PR。
- CI 红灯不合并;AI 绝不自行合并 PR,默认保留分支。
- 合并 `main` 自动触发 CD,部署后必须健康检查。
- 手机优先:所有自生成页面必须有 `<meta name="viewport">`,不得禁用缩放,不使用固定宽度布局。

## 6. 部署/CI 占位符取值

> `guides/` 和 workflow 里的通用占位符,在本项目里的真实值只写这里。

| 占位符 | 本项目取值 | 说明 |
|---|---|---|
| `<APP>` | `webview` | 应用名/镜像名/容器名 |
| `<DEPLOY_DIR>` | `/opt/webview` | 服务器部署目录(挂载或复制代码用于构建) |
| `<PORT>` | `8005` | 服务端口(容器内固定 8005;主机端口优先 8005,预留回退区间 8005-8010) |
| `<PORT_MAX>` | `8010` | 主机端口回退上限 |
| `<PYVER>` | `3.11` | Python 版本(仅构建阶段) |
| `<HEALTHCHECK>` | `/healthz` | nginx `return 200 "ok"` 专用健康检查地址 |
| `<SSH_USER>` | `root`(待用户确认) | 部署用户 |
| `<SSH_HOST>` | `<待用户提供服务器公网 IP 或域名>` | 用户确认有公网 IP,具体地址待提供 |

> **待确认项(影响第 ① 步建仓与 CD)**:GitHub 仓库归属/可见性(`gh` 当前登录账号)、`SSH_HOST` 具体地址、`SSH_USER` 是否为 `root`、`project/` 是否随仓库提交。服务器已确认:Docker 可用、可开放 8005。
