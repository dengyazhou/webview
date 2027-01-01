# PROGRESS · webview 〔本项目活记忆 · 状态机〕

> **作用**:这是项目的“存档点”。任意 AI、任意重启会话,读它即可知道当前做到哪、下一步做什么、踩过什么坑。
> **更新时机**:每完成一个有意义步骤、每次会话结束前。
> **格式要求**:时间倒序,最新在上;短、准、可接力。

---

## 当前状态 (最后更新: 2027-01-01 · by AI)

- **阶段**:`第 ⑥ 步 CD 首次运行失败(服务器无法直连 Docker Hub 拉基础镜像),修复分支 fix/3-docker-registry-fallback 本地完成,待推 PR`
- **上一步完成**:PR #2 已合并(5238f4c);CD run 53106123780 中 Checkout/Prepare SSH/Sync code 成功,`Build and deploy on server` 在 `FROM python:3.11-slim` 处失败:`failed to resolve reference docker.io/library/python:3.11-slim ... connect: connection refused`。修复:Dockerfile 增加 `ARG REGISTRY=docker.io` 且两处 FROM 用 `${REGISTRY}/library/...`,去掉 `# syntax=`;`deploy.sh` 支持 `IMAGE_REGISTRY` 显式指定与 5 个候选镜像源回退(docker.io → docker.m.daocloud.io → docker.1ms.run → docker.xuanyuan.me → mirror.ccs.tencentyun.com);本地桩程序验证回退逻辑通过,测试 115 passed。
- **下一步 (TODO 第一条)**:push 修复分支并开 PR → 合并 → 观察 CD 再次运行,确认最终端口、访问地址与 `/healthz`。
- **阻塞项**:等待用户合并修复 PR。

## 待办清单 (TODO,按优先级)

### 第 0 批 · 需求与方案确认
- [x] 读取 `standards/README.md`、`00`~`06` 并复述理解
- [x] 勘察 `project/` 现状:1 个项目(`第十三章 基于A2A旅行智能助手（多智能体）`),86 文件 / 19 子目录 / 8.7 MB,MkDocs Material 静态站点
- [x] 初版方案(Streamlit + iframe)评估后**否决**,切换为「Python 生成索引 + nginx 静态托管」
- [x] 重写 `00-project-context.md`、`01-requirements.md`(US-1~US-5,含移动端验收)、`PROGRESS.md`
- [ ] **等用户确认**:GitHub 仓库归属/可见性、`SSH_HOST`、`SSH_USER`、`project/` 是否随仓库提交
- [ ] 确认后进入第 ① 步建仓

### 第 1 批 · 第 ① 步 建仓 + 配 Secrets
- [x] `git init` + 最小引导提交(`.gitignore`、占位 `README.md`、`standards/`、`project/` 视确认结果)
- [x] `gh repo create` 建仓并 push `main`(main 只放最小引导,不做真实开发)
- [x] 提示用户配置 GitHub Secrets:`SSH_PRIVATE_KEY` / `SSH_HOST` / `SSH_USER`,等待用户确认「已配置」
- [x] `gh secret list` 核对后进入第 ② 步

### 第 2 批 · 第 ② 步 开 feature 分支
- [x] 创建 Issue(US-1,后续 US-2~US-5 视情况拆 Issue)
- [x] `git switch -c feature/<issue>-<desc>`,报分支名待确认

### 第 3 批 · 第 ③ 步 模块化开发(逐模块汇报 + 确认门 3)
- [x] 模块 A:工程骨架(`pyproject.toml`、`requirements-dev.txt`、`requirements.txt`、`.gitignore`、`.dockerignore`、`README.md`)
- [x] 模块 B:`webview/scanner.py`(项目发现、文件树、文件分类、隐藏/异常/符号链接处理)+ 单测
- [x] 模块 C:`webview/urls.py`(percent-encoding URL 生成、路径规范化、路径穿越防护)+ 单测
- [x] 模块 D:`webview/builder.py` + `build.py`(生成响应式首页卡片、项目文件清单页、404 页;拷贝/输出到 `dist/`)+ 单测
- [x] 模块 E:`deploy/nginx.conf`(8005、`/healthz`、gzip、缓存、禁点文件/目录列举、正确 MIME、中文路径)+ `Dockerfile` 多阶段 + `.github/workflows/ci.yml` + `cd.yml`(端口回退 8005-8010)

### 第 4 批 · 第 ④ 步 本地 CI 自检(AI 执行)
- [x] `python build.py` 本地生成 `dist/`,检查产物与链接(本地沙箱跳过 2 个敏感读文件:84 复制 + 2 跳过 = 86)
- [x] `ruff format --check .` + `ruff check .` 全绿
- [x] `pytest --cov --cov-fail-under=80` 全绿:114 passed,总覆盖率 97%(builder/build/urls 100%,scanner 91%)
- [x] 本地 HTTP 冒烟(`python -m http.server` 同类验证):首页 200 卡片 1、清单页 200 含「共 86 个文件」、8/9 HTML 页 200(1 个因本机沙箱未复制而 404,仅本机)、css text/css、js text/javascript、jpg image/jpeg;本机 docker 守护进程未运行,`docker build` 与 nginx 容器冒烟交由 CI
- [x] 更新本文件并向用户汇报覆盖率与结果

### 第 5 批 · 第 ⑤ 步 触发 PR
- [x] push feature 分支,`gh pr create --base main`(PR 描述含 What/Why/Test + `closes #<issue>`)
- [x] `gh run watch` 盯 CI(含 `docker build` + 容器冒烟),报 PR 链接与 CI 状态后**硬停**,等人工 Review 与合并(不自行合并、不加 `--delete-branch`)

### 第 6 批 · 第 ⑥ 步 人工合并 → CD
- [ ] 合并后盯 CD:部署目录 `/opt/webview`,容器 `webview`,主机端口优先 8005(占用时 8005-8010 回退)
- [ ] 验收:`curl -fsS http://<host>:<port>/healthz` 返回 `ok`;手机/浏览器访问首页与项目页;汇报最终端口、访问地址、健康检查结果
- [ ] 会话结束前更新本文件(状态/TODO/ADR/GOTCHAS/里程碑)

---

## 关键决策记录 (ADR)

| 日期 | 决策 | 理由 |
|---|---|---|
| 2027-01-01 | 技术栈:Python 3.11(构建期生成器,标准库)+ `nginx:alpine` 运行时 + pytest + ruff + Docker 多阶段,端口 8005 | 用户目标是把内容放服务器、手机查看;nginx 原生托管最稳最快,运行镜像极小,无运行时 Python 进程 |
| 2027-01-01 | 放弃 Streamlit + iframe 方案(原 ADR 被本条取代) | 手机端 iframe 双层滚动/高度裁切、`enableStaticServing` 非公开能力、镜像大启动慢;与「完整展示静态 HTML」目标不匹配 |
| 2027-01-01 | 项目发现采用构建期**动态扫描** `project/` 一级子目录,生成静态首页卡片 | 需求「有几个项目就生成几个」,新增文件夹零改代码,仅需重新构建 |
| 2027-01-01 | 每个项目额外生成文件清单页(含嵌套目录/文件大小/链接),不依赖 nginx autoindex | 手机端可读、可控样式、能统计 86 文件/19 子目录并验收,同时支持无 index.html 的项目 |
| 2027-01-01 | 健康检查使用 nginx 独立 `/healthz` 返回 200 `ok` | 不依赖磁盘页面,CD 判断明确 |
| 2027-01-01 | `project/`(8.7 MB 公开教学素材)随仓库进 Git;`dist/` 生成物不入库 | 保证 CI/CD 构建时数据齐全、部署自包含(待用户最终确认) |

---

## 已知坑 (GOTCHAS)

- **中文/空格/全角括号路径**:项目目录名含中文、空格、全角括号,生成链接与 nginx 请求均需整体 percent-encoding;MkDocs 内部链接已是编码形式。验证:真实 nginx 下 curl 编码 URL 返回 200。
- **MkDocs 使用相对路径**:该站点资源链接为相对路径(如 `assets/stylesheets/...`、`img/AI.jpg`),必须保留目录层级与末尾斜杠/文件名语义,不能把页面拍平;直接以 `/projects/<encoded>/<encoded>.html` 访问时需确认所有相对资源正确解析。
- **`.gz` 文件与 gzip**:`sitemap.xml.gz` 等压缩文件不能与 nginx `gzip`/`gzip_static` 冲突导致响应被误解码;需要确认 MIME 与是否需要为 `.gz` 单独处理(下发给浏览器为 application/gzip 或允许下载)。
- **nginx 中文路径与 `try_files`**:location 规则避免把 `.assets/` 等目录或编码路径错误重写到 404;`location /` 下静态文件直出,`/healthz` 用精确匹配 `location = /healthz`。
- **点文件泄露**:nginx 默认会直接提供 `.git` 等点文件,必须显式 `location ~ /\. { deny all; }` 并拒绝目录列举(`autoindex off`)。
- **Docker 多阶段与构建上下文**:`Dockerfile` 中 build 阶段需 `COPY project/` 与 `webview/`、`build.py`;`.dockerignore` 必须排除 `dist/`(避免旧产物进镜像)但**不能排除 `project/`**。
- **CD 端口占用**:`docker run` 报 `port is already allocated`(exit 125)时按 `05` 第 4 节在 8005-8010 区间回退,不要删除他人容器;健康检查需短重试等待 nginx 就绪。
- **路径穿越**:生成器遇到 `..`、绝对路径、指向 `project/` 外的符号链接必须忽略/报错,禁止把根目录外文件写入清单或产物(单测覆盖)。
- **本机沙箱 pytest `tmp_path` 报 `FileExistsError`**:本机 WorkBuddy 沙箱拦截 `/var/folders/.../pytest-of-*` 目录创建导致 `tmp_path` fixture 在 setup 失败;解决:本地跑测试加 `--basetemp=.pytest-tmp`(已进 `.gitignore`/`.dockerignore`),CI Linux runner 不受影响;验证:26 passed。
- **目录统计口径**:`find . -type d | wc -l` 含根路径与 `.` 会多算 2(示例项目得 21,实际子目录 19);`file_count` 只算可见文件(隐藏文件不计)。验证:scanner 真实项目冒烟测试断言 86 文件 / 19 子目录。
- **本机沙箱拦截个别素材文件读取**:本机 WorkBuddy 沙箱对 `project/.../02-代码实现.html` 与 `search/search_index.json` 读操作有 broker 拦截(日志 `Broker 文件操作被敏感读裁决阻止`),导致本地全量 build 跳过 2 个文件(copied 84 + skipped 2 = 86);这是本机沙箱限制,CI/服务器干净环境应为 0 跳过。真实项目冒烟测试断言 `copied + skipped == 86` 且 `copied >= 80`;模块 E 的 CI 容器冒烟需重点核对这两个文件在容器内可访问(200)并观察日志。
- **站点首页/返回链接尾斜杠**:`join_url('/webview')` 得到 `/webview`(无尾斜杠),`/webview` 会被 nginx 301 再到 `/webview/`;builder 统一用 `_home_url()` 输出 `/webview/` 或 `/`。验证:测试断言 `href="/webview/"`。
- **本机重复构建到已有 `dist/` 可能被沙箱安全删除拦截**:本机 WorkBuddy 安全删除守卫在 `shutil.rmtree(dist)` 超过 50 文件时输出 `SAFE_DELETE_BULK_CONFIRM_REQUIRED`;本地验证请用全新输出目录(`DIST_DIR=$(mktemp -d)/dist`),CI/服务器不受影响。
- **构建产物与 Git**:`dist/`、`__pycache__/`、`.pytest_cache/`、`.ruff_cache/` 必须进 `.gitignore`。

---

## 里程碑 (DONE)

- [x] 方案确认:放弃 Streamlit,采用 Python 生成 + nginx 静态托管(等待用户确认剩余项后进入建仓)
- [ ] 第 ① 步:建仓 + Secrets 配置完成
- [ ] 第 ② 步:feature 分支就绪
- [ ] 第 ③ 步:模块 A~E 完成并逐模块确认
- [ ] 第 ④ 步:本地门禁全绿(记录命令/覆盖率)
- [ ] 第 ⑤ 步:PR 创建、CI 绿
- [ ] 第 ⑥ 步:人工合并、CD 部署成功、健康检查通过

> 反臃肿:里程碑超过 15 条时,把更早内容合并成一行摘要,保持本文件可快速阅读。
