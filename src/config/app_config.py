"""
Unified application configuration system.

This module provides a centralized configuration system using Pydantic BaseSettings
for type validation, environment variable loading, and computed properties.
"""

from pathlib import Path
from pydantic import Field
from pydantic_settings import SettingsConfigDict

from .extensions import ExtensionConfig


class AppConfig(ExtensionConfig):
    """
    Unified application configuration.

    This class consolidates all application configuration including database,
    Redis, Celery, external APIs, and logging settings. It uses Pydantic
    BaseSettings for automatic environment variable loading and validation.

    Usage:
        from src.config import app_config

        # Access database URI
        db_uri = app_config.DB_URI

    """

    model_config = SettingsConfigDict(
        # read from dotenv format config file
        env_file=".env",
        env_file_encoding="utf-8",
        # ignore extra attributes
        extra="ignore",
        # case insensitive for environment variables
        case_sensitive=False,
    )

    # === Project Configuration ===
    PROJECT_PATH: Path = Field(
        default=Path(__file__).parent.parent.parent,
        description="Project root directory"
    )

    # === React Agent Model Configuration ===
    AGENT_ALLOWED_MODELS: str = Field(
        default="deepseek-chat,deepseek-reasoner,glm-4.6",
        description="Comma-separated list of allowed models for Agent"
    )
    AGENT_DEFAULT_MODEL: str = Field(
        default="deepseek-chat",
        description="Default model for Agent"
    )