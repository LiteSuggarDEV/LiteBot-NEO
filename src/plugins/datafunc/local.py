from .register import register

for name in ("base32", "base64url", "hex", "unicode", "punycode"):
    sample = "例子.测试" if name == "punycode" else "你好"
    register(
        name, f"{name} 编解码", "encode|decode <文本>", f"encode {sample}", name.upper()
    )

register("url encode", "URL 编码", "<文本>", "你好", "urlencode")
register("url decode", "URL 解码", "<文本>", "%20", "urldecode")
register("html encode", "HTML 实体编码", "<文本>", "<p>", "htmlencode")
register("html decode", "HTML 实体解码", "<文本>", "&amp;", "htmldecode")
register("sha512", "SHA512 摘要", "<文本>", "abc", "SHA512")
register("crc32", "CRC32 校验值", "<文本>", "abc", "CRC32")
register("hash", "单项或全部摘要", "[md5|sha1|sha256|sha512|crc32] <文本>", "abc")

for action, desc in (("format", "格式化"), ("minify", "压缩"), ("check", "校验")):
    register("json " + action, f"JSON {desc}", "<JSON>", '{"a": 1}', "json" + action)
register("json get", "JSON 路径取值", "<路径> <JSON>", 'a[0] {"a":[1]}', "jsonget")
register("uuid", "生成随机 UUID v4", "", "")
register(
    "time", "上海时间和 Unix 时间戳互换", "[秒|13位毫秒|ISO 日期时间]", "1700000000"
)
register("timediff", "计算时间差", "<时间1> <时间2>", "2025-01-01 2025-02-01")
register("duration", "秒数与时长互换", "<秒数或时长>", "1h30m")
register("color", "生成色卡", "<#RGB|#RRGGBB|R G B>", "#3388FF")
for action, desc in (
    ("count", "文本统计"),
    ("unique", "逐行去重"),
    ("sort", "逐行排序"),
):
    register("text " + action, desc, "<多行文本>", "b\na\nb", "text" + action)

register("cidr", "网段掩码与范围", "<网段>", "192.168.1.1/24")
register("ipinfo", "本地 IP 属性", "<IP>", "127.0.0.1")
register("ipv6", "IPv6 压缩和展开", "<IPv6>", "::1")
register("base", "2 至 36 进制转换", "<原进制> <目标进制> <数值>", "16 10 FF")
register("size", "存储容量换算", "<容量及单位>", "1GiB")
register("bandwidth", "带宽换算", "<速率及单位>", "100Mbps")
register("downloadtime", "理论下载时间", "<文件大小> <带宽>", "1GB 100Mbps")
register("temperature", "摄氏、华氏与开尔文换算", "<温度及 C/F/K>", "32F")
