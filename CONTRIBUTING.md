# 开发与测试

执行 uv sync --locked。用 uv run --locked python -m unittest discover -s tests 跑单元测试，再单独运行 uv run --locked python -m tests.smoke。后者用临时 SQLite 文件执行真实迁移、加载 NoneBot 并模拟消息发送，无须连接 QQ。请使用独立开发配置。

执行 uv run --locked ruff check bot.py litebot_utils src migrations tests 和同路径的 uv run --locked ruff format --check。CI 覆盖 Python 3.11 至 3.13 并对基础配置和令牌桶运行 Pyright。

本地工具在 litebot_utils/tool_runner.py 分发，src/plugins/datafunc/local.py 注册。优先编写纯函数和边界测试。网络工具通过 litebot_utils/network 访问固定服务，必须标记 rm_network，禁止执行用户代码或访问任意 URL。数据库写入成功后清理相关查询缓存；变更模型请同时提交迁移及升级测试。
