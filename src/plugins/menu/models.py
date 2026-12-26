import pydantic
from nonebot.plugin import PluginMetadata


class MatcherData(pydantic.BaseModel):
    """Matcher state. Accept both rm_* and short keys; always dump rm_* fields."""

    model_config = pydantic.ConfigDict(
        validate_by_name=True,
        alias_generator=pydantic.AliasGenerator(
            validation_alias=lambda key: key.removeprefix("rm_")
        ),
    )

    rm_name: str = pydantic.Field(..., description="功能名称")
    rm_usage: str | None = pydantic.Field(default=None, description="功能用法")
    rm_desc: str = pydantic.Field(..., description="功能描述")
    rm_related: str | None = pydantic.Field(description="父级菜单", default=None)

    rm_command: str | None = None
    rm_category: str | None = None
    rm_permission: str | None = None
    rm_aliases: tuple[str, ...] = ()
    rm_examples: tuple[str, ...] = ()
    rm_hidden: bool = False
    rm_network: bool = False
    rm_image: bool = False
    rm_max_length: int | None = None
    rm_cooldown: float = 0
    rm_support_reply: bool = False

    @property
    def command(self) -> str:
        usage = (self.rm_usage or "").removeprefix("<REPLY>").strip()
        return (
            self.rm_command or (usage.split()[0] if usage else self.rm_name)
        ).lstrip("/")


class PluginData:
    """插件模型"""

    metadata: PluginMetadata | None
    matchers: list[MatcherData]
    matcher_grouping: dict[str, list[MatcherData]]

    def __init__(
        self, matchers: list[MatcherData], metadata: PluginMetadata | None = None
    ):
        self.metadata = metadata
        self.matchers = matchers
        self.matcher_grouping = {}

        # 先处理所有顶级菜单（没有rm_related的）
        for matcher in self.matchers:
            if matcher.rm_related is None:
                self.matcher_grouping[matcher.rm_name] = [matcher]

        # 然后处理子菜单（有rm_related的）
        for matcher in self.matchers:
            if matcher.rm_related is not None:
                # 确保父菜单存在
                if matcher.rm_related not in self.matcher_grouping:
                    # 如果父菜单不存在，先创建一个空列表
                    self.matcher_grouping[matcher.rm_related] = []

                found = any(
                    existing_matcher.rm_name == matcher.rm_name
                    for existing_matcher in self.matcher_grouping[matcher.rm_related]
                )
                if not found:
                    self.matcher_grouping[matcher.rm_related].append(matcher)
