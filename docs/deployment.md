# 部署与迁移

## 原生安装

按 [快速开始](../README.md) 准备配置。默认数据库为工作目录的 data.db；也可通过 SQLALCHEMY_DATABASE_URL 指定异步连接。生产环境请保护配置文件权限，勿将凭据粘贴到对话中。

## 从旧版升级

1. 停止所有实例。完整备份数据库（包括 SQLite WAL，推荐用 SQLite backup API）、.env、config/、旧代码与依赖锁。先用备份副本验证升级。
2. 核对 config/LiteBot/config.yaml 的 admins、notify_group、public_group。只保留部署者控制的账号和群号。确认 .env 中有数据库地址、OneBot 令牌和 SUPERUSERS。
3. 在仓库根目录执行 uv sync --locked 和 uv run --locked python bot.py --upgrade。迁移将按群和用户去重协管记录，保留最小 id，添加唯一索引、策略表和审计表。重复执行不会重复写入。若旧库没有正确的 alembic_version，先手动核对结构，不要直接标记为最新版。
4. 启动后检查 /health、/cache stats、/safe status 和协管名单。回退时停机并一起恢复旧代码、依赖、数据库及配置，不能靠降级找回去重记录。

## Docker Compose

先复制两份样例并填写 .env 和 config.toml。执行 docker compose config --quiet，确认无误后 docker compose up -d --build。容器启动先运行迁移，成功后才启动服务；默认仅发布本机 14321。数据、旧 YAML 分别放在 data 和 config 命名卷，TOML 以只读方式挂载。备份卷后再升级，勿随意清除卷。日志用 docker compose logs -f 查看。非 root UID 10001 需要能读配置并写入数据目录。
