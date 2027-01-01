# webview

项目内容 HTML 展示站:把 `project/` 下的静态项目生成项目入口页与文件清单页,由 nginx 托管,手机可直接浏览。

- 技术栈:Python 3.11(构建期生成)+ nginx:alpine(运行)+ pytest + ruff + Docker
- 端口:8005
- 规范与进度见 `standards/README.md`、`standards/PROGRESS.md`

> 当前为最小引导提交,业务代码与 CI/CD 配置将在 feature 分支开发后通过 PR 合入。
