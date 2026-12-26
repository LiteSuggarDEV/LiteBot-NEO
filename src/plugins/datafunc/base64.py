from .register import register

base64_runner = register(
    "base64", "Base64 编解码", "encode|decode <文本>", "encode 你好", "b64", "BASE64"
)
