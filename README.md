# LiteBot-NEO 0.3.0

基于 NoneBot 2 与 OneBot v11 的 QQ 工具机器人。提供本地数据处理、开发与网络工具、Minecraft 查询和群管理。菜单和状态图由 Pillow 绘制，无需 Chromium。

**0.3.0 Prism**：[古典密码教学、文件结构、图层与音频分析](docs/prism.md)。从 0.2.0 升级需运行 `uv sync --locked` 安装 NumPy 与 ZXing；没有新增数据库迁移。单人禁言现同时验证发令者与机器人的 QQ 群身份。

## 新安装

安装 uv 和 Python 3.11～3.13。在仓库根目录执行（Windows PowerShell 也可使用 cp）：

```sh
cp .env.example .env
cp config.example.toml config.toml
uv sync --locked
```

编辑 .env，设置 SUPERUSERS='["你的QQ号"]' 和 ONEBOT_ACCESS_TOKEN，确保协议端使用相同令牌。默认只监听 127.0.0.1:14321。随后执行：

```sh
uv run --locked python bot.py --upgrade
uv run --locked python bot.py
```

OneBot v11 反向 WebSocket 地址：ws://127.0.0.1:14321/onebot/v11/ws 。用 /menu、/help base64、/json format {"ok":true} 验证。无中文字体时会回退纯文本，可安装 Noto Sans CJK 或配置 LITEBOT_FONT。

**从 0.1 升级前请停机备份数据库和配置，检查旧 YAML 中的默认管理员和通知群。** 新版不会自动删除已存的授权。详见 [部署与迁移](docs/deployment.md)。

- [命令指南](docs/commands.md) · [配置与权限](docs/configuration.md)
- [版本变更](CHANGELOG.md) · [安全报告](SECURITY.md) · [开发与测试](CONTRIBUTING.md)
- [项目站点](https://docs.suggar.top/project/LiteBot/readme.html)
