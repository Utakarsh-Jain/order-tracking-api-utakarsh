"""
Milestone: M4 - Configuration and Security
Author: Utakarsh Jain

Purpose:
Load application configuration from environment variables.
"""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Manage application configuration using environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    api_keys: list[str] = Field(default_factory=list)
    courier_timeout_seconds: float = Field(default=2.0, gt=0)
    webhook_secret: str = Field(default="", min_length=1)


def get_settings() -> Settings:
    """Create and return application settings."""
    return Settings()


settings = get_settings()
