# 配置与权限

- .env：NoneBot、OneBot 凭据、数据库和 SUPERUSERS。修改后重启。部署在可信网络，勿将无认证服务暴露给公网。
- config.toml：参考 [样例](../config.example.toml)。LITEBOT_NETWORK__ENABLED=false 等环境变量优先；/config check 验证，/config reload 原子替换进程配置，失败保留原值。网络超时单位为秒；限流按用户、群、网络和图片分别计数。配置强制 safe_mode=true 时，/safe off 不能覆盖它。
- config/LiteBot/config.yaml：兼容旧管理员列表和通知群，启动后监听文件变更。示例：

    admins: []
    notify_group: []
    grants:
      123456:
        987654: [group.mute, group.config]

示例只在群 123456 给用户 987654 授予全体禁言、解禁和欢迎语/欢迎开关权限。单人 /mute（/禁言）严格按 QQ 群主 > 管理员 > 群员判断，发令者和 Bot 必须都高于目标；协管、管理员配置和 group.mute 不能越过 QQ 身份。group.kick 另行授予。授予是补充，不能撤销用户已有的管理员权限。协管可以使用多数群管操作，但不能自行增删协管。群管理员可按群开关工具；全局管理员可操作安全模式、缓存和审计，SUPERUSERS 同时具有全局权限。

安全模式暂停网络和图片工具，菜单与状态回退文本，本地文本工具仍可用。数据库开关持久化，缓存按进程独立；策略最多 10 秒、群配置和权限最多 30 秒跨进程延迟。单实例推荐。不在聊天中传输令牌、密码或私密文本。
