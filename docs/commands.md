# 命令速查

默认前缀为 /。/menu 1 或 /menu dev 查看分类，/help 命令名 查看用法，/search 关键词 搜索，长列表末尾加 --page 2。大部分本地工具支持引用文本，显式参数优先。/page list 和 /page 名称 只读取 config/LiteBot/pages 下的 UTF-8 纯文本 .md 文件（最大 32 KiB）。

|分类|示例|
|---|---|
|编解码|/base64 encode 你好、/base32、/base64url、/hex、/unicode、/punycode 均用 encode 或 decode；/urlencode、/urldecode、/htmlencode、/htmldecode|
|摘要|/hash abc、/md5、/sha1、/sha256、/sha512、/crc32；只用于一般校验，不是加密或密码存储|
|JSON|/json format、/json minify、/json check、/json get a[0] {"a":[42]}；最多 32 层|
|文本与时间|/text count、/text sort、/text unique、/uuid、/time 1700000000、/timediff 2025-01-01 2025-02-01、/duration 1h30m|
|图像|/color #3388ff、/qr hello|
|本地网络计算|/cidr 192.168.1.0/24、/ipinfo 127.0.0.1、/ipv6 ::1|
|换算|/base 16 10 FF、/size 1GiB、/bandwidth 100Mbps、/downloadtime 1GB 100Mbps、/temperature 32F|
|联网|/dns example.com A、/whois example.com、/mc_java、/mc_be、/mc_uuid、/mc_skin、/mc_avatar、/mc_body；查询对象会发送至相应上游|
|群管理|/功能列表、/禁用 dns、/启用 dns、/禁用分类 network、/启用分类 network、/重置功能。分类关闭时单独启用其中一项不会覆盖分类设置|
|运行管理|/status、/status detail、/health、/safe on 或 off 或 status、/config check 或 reload 或 status、/cache stats 或 list 或 clear 名称、/audit 10、/errors recent、/stats 7d|

统计为当前进程的 UTC 日期，延迟仅计命令处理。审计记录调用者、群、操作和处理器异常状态，不保存聊天正文；处理器正常退出不代表外部操作必定成功。审计保留约 30 天。
