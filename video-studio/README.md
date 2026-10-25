# 映序 · Video Studio

中文社媒视频工作台：选题、脚本、制作阶段、发布记录与流量复盘。支持电脑和手机布局，使用 Flask、Gunicorn 和 SQLite。

## 当前功能

- 视频选题、受众、平台、计划发布日期、发布链接。
- 选题 → 脚本 → 拍摄 → 剪辑 → 已发布，支持修改阶段。
- 分镜模板、开场钩子、脚本历史及版本恢复、后期修改备注。
- 按日期录入累计播放、点赞、评论、分享和收藏，统计互动率。
- 同日快照可修改；汇总取每条视频最新日期的快照，避免累计值重复相加。
- 管理员登录、服务端会话、退出登录、登录限速、CSRF 校验。
- 首次启用密钥保护的网页建号流程；无默认账号或默认密码。

平台名称用于分类，暂不含平台账号授权、自动采集、自动发布、AI 生成、素材上传或实际视频剪辑。当前为一个管理员拥有的工作台，不是多租户服务。

## 打开网址使用

参见 [上线说明](DEPLOYMENT.md)。仓库根目录的 `render.yaml` 定义了 Render 网页服务和持久磁盘，Dockerfile 使用 Gunicorn 启动。Render 发布后提供 HTTPS 网址，可在网页中创建管理员、登录并开始使用。

**代码与配置准备完成不表示已经上线。** 需要托管账号、同步至 GitHub 的代码，以及由平台完成的实际部署。持久磁盘方案需要付费资源，创建前应确认价格。

## 云环境开发启动

以下命令在 Codex 云环境终端中运行，不是要求用户在自己电脑安装环境：

```bash
cd /workspace/market-spy/video-studio
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

开发服务仅监听本机。它不是可供外部访问的部署网址。端口被占用时可追加 `--port 8001`。

本机初始化管理员可另开终端运行 `.venv/bin/python manage.py create-admin`，安全输入用户名和两遍密码。重置管理员会立即注销所有会话。不得把真实密码写入代码、命令参数或聊天。

也可在可信环境安全注入至少 32 位的随机 `STUDIO_SETUP_TOKEN`，启动后在 `/setup` 完成首次建号；已有管理员后该接口不能再次创建或覆盖账号。不要设置简单启用密钥，不要把密钥加在网址查询参数中。

## 数据和备份

数据库默认为 `data/studio.sqlite3`，Git 和 Docker 镜像均不包含创作数据。生产数据库放在持久磁盘上，使用 `VIDEO_STUDIO_DB` 指定路径；重新部署不能改用临时目录。

```bash
.venv/bin/python manage.py backup --output backups/studio-2026-10-25.sqlite3
```

备份使用 SQLite 在线备份机制，运行服务时也可执行，不覆盖已有备份。备份包含创作内容、密码哈希和会话，须保密并另存到服务器之外。

恢复前停止服务、备份现有文件，再替换数据库。恢复后用 `manage.py create-admin` 重设管理员以注销备份中的旧会话。当前提供备份命令，尚未配置自动定时备份或异地备份。

## 验证

```bash
.venv/bin/python -m unittest discover -s tests -v
node --check static/app.js
node --check static/login.js
node --check static/setup.js
```

集成测试使用临时数据库与 HTTP 服务，覆盖原有业务流程、权限限制、登录限速、CSRF、会话失效、HTTPS Cookie、首次建号和数据持久化，不写入真实数据。

可选浏览器检查：使用安装了 Playwright 的 Python 执行 `python3 tests/browser_smoke.py`，需要 Chromium（可用 `CHROMIUM_PATH` 指定）和本项目 `.venv/bin/gunicorn`。该脚本使用随机临时凭据和临时数据库启动 Gunicorn，检查首次启用、登录、创作、复盘和退出流程。

## 运行配置

| 名称 | 用途 |
| --- | --- |
| `VIDEO_STUDIO_DB` | 持久化 SQLite 文件路径 |
| `PUBLIC_URL` | 正式网站 HTTPS 源地址，不能包含路径；Render 默认采用其 `RENDER_EXTERNAL_URL` |
| `STUDIO_SETUP_TOKEN` | 至少 32 位随机首次启用密钥，在托管设置中安全管理，不进入 Git |
| `TRUST_PROXY` | 仅在可信反向代理后设 `1`，应用端口不得绕过代理直接暴露 |
| `PORT` | 容器监听端口，默认 8000 |

登录有效期 12 小时；HTTPS 生产环境使用 Secure、HttpOnly、SameSite=Strict Cookie，服务端存储会话令牌哈希。每个来源地址在 15 分钟内最多允许 5 次失败尝试，无公开注册或邮件找回密码功能。

若增加自定义域名，请同步设置 `PUBLIC_URL` 为实际访问的 HTTPS 地址，并统一使用该域名。
