from .register import register

sha256_runner = register(
    "sha256", "SHA256 摘要", "<文本>", "abc", "sha256加密", "SHA256"
)
