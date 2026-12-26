"""Validated process settings. Never publish a partly validated reload."""

import os
import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Security(Section):
    safe_mode: bool = False
    max_input_length: int = Field(default=4096, ge=32, le=16384)
    max_output_length: int = Field(default=4096, ge=128, le=16384)


class Network(Section):
    enabled: bool = True
    timeout: float = Field(default=10, gt=0, le=60)
    connect_timeout: float = Field(default=3, gt=0, le=30)
    max_concurrency: int = Field(default=20, ge=1, le=100)
    max_response_size: int = Field(default=2097152, ge=1024, le=8388608)


class Limits(Section):
    enabled: bool = True
    interval: int = Field(default=10, ge=1, le=3600)
    user_capacity: int = Field(default=10, ge=1, le=1000)
    group_capacity: int = Field(default=60, ge=1, le=10000)
    network_capacity: int = Field(default=3, ge=1, le=100)
    image_capacity: int = Field(default=2, ge=1, le=100)


class Misc(Section):
    enabled: bool = True
    max_file_size: int = Field(default=10485760, ge=1024, le=10485760)
    max_concurrency: int = Field(default=2, ge=1, le=4)
    task_timeout: float = Field(default=10, ge=1, le=30)
    session_ttl: int = Field(default=300, ge=10, le=900)
    max_files_per_user: int = Field(default=3, ge=1, le=10)
    max_total_storage: int = Field(default=104857600, ge=1024, le=209715200)


class Settings(Section):
    misc: Misc = Misc()
    network: Network = Network()
    security: Security = Security()
    rate_limit: Limits = Limits()


def read_settings(path: Path = Path("config.toml")) -> Settings:
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for key, value in os.environ.items():
        if key.startswith("LITEBOT_") and "__" in key:
            section, field = key[8:].lower().split("__", 1)
            if section in Settings.model_fields:
                data.setdefault(section, {})[field] = value
    return Settings.model_validate(data)


_current = read_settings()


def settings() -> Settings:
    return _current


def reload_settings(path: Path = Path("config.toml")) -> None:
    global _current
    _current = read_settings(path)
