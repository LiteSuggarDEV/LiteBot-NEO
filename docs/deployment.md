# 部署与迁移

## 原生安装

按 [快速开始](../README.md) 准备配置。默认数据库为工作目录的 data.db；也可通过 SQLALCHEMY_DATABASE_URL 指定异步连接。生产环境请保护配置文件权限，勿将凭据粘贴到对话中。

## 从旧版升级

1. 停止所有实例。完整备份数据库（包括 SQLite WAL，推荐用 SQLite backup API）、.env、config.toml（若有）、config/、旧代码与依赖锁。先用备份副本验证升级。
2. 核对 config/LiteBot/config.yaml 的 admins、notify_group、public_group。只保留部署者控制的账号和群号。确认 .env 中有数据库地址、OneBot 令牌和 SUPERUSERS。
3. 在仓库根目录执行 uv sync --locked 和 uv run --locked python bot.py --upgrade。迁移将按群和用户去重协管记录，保留最小 id，添加唯一索引、策略表和审计表。重复执行不会重复写入。若旧库没有正确的 alembic_version，先手动核对结构，不要直接标记为最新版。
4. 启动后检查 /health、/cache stats、/safe status 和协管名单。回退时停机并一起恢复旧代码、依赖、数据库及配置，不能靠降级找回去重记录。

## Docker Compose

先复制两份样例并填写 .env 和 config.toml。执行 docker compose config --quiet，确认无误后 docker compose up -d --build。容器启动先运行迁移，成功后才启动服务；默认仅发布本机 14321。数据、旧 YAML 分别放在 data 和 config 命名卷，TOML 以只读方式挂载。备份卷后再升级，勿随意清除卷。日志用 docker compose logs -f 查看。非 root UID 10001 需要能读配置并写入数据目录。

- 容器内固定使用 `/app/data/data.db` 和 `/app/config/`，不会自动导入宿主机原生安装的数据。迁移时先停机，将备份恢复到对应命名卷并检查 UID 10001 的读写权限，再首次启动。不要执行 `docker compose down -v`，它会删除这两个卷。
- 修改宿主机环境文件后运行 `docker compose up -d --force-recreate`；仅重启进程不会刷新 Compose 注入的环境变量。不要公开分享完整的 Compose 展开结果。
- 同一 Compose 网络内的协议端使用 `ws://litebot:14321/onebot/v11/ws`。容器健康检查只验证 TCP 端口，不代表 OneBot 已连接。

## 字体与日志

Debian / Ubuntu 可执行 `sudo apt-get install fonts-noto-cjk`。容器已安装该字体，Pillow 直接读取字体文件，不需要浏览器。其他系统可将 `LITEBOT_FONT` 设置为进程可读的中文字体文件绝对路径。

控制台输出 INFO 及以上日志，工作目录的 `logs/` 按日轮转 WARNING 及以上日志，保留 14 天。默认 Compose 不持久化此目录；需要长期留存时，请单独设置访问控制、日志采集与清理周期。
