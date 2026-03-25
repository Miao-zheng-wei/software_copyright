from pathlib import Path
from typing import Dict, Any, List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ExtensionConfig(BaseSettings):
    MODEL_CONFIG_YAML_PATH: str = Field(
        default="models.yaml",
        description="YAML file path, default models.yaml in project folder"
    )
    MCP_CONFIG_JSON_PATH: str = Field(
        default="mcp.json",
        description="JSON file path, default mcp.json in project folder"
    )
    MCP_INIT_TIMEOUT: int = Field(
        default=10,
        description="Timeout in seconds for MCP server initialization"
    )
    WKHTMLTOPDF_PATH: str = Field(
        default="wkhtmltopdf",
        description="Wkhtmltopdf abs path or command name"
    )
    WKHTMLTOPDF_OUTPUT_FOLDER: str = Field(
        default="./output/pdf",
        description="Output pdf folder"
    )
    MATHJAX_PATH: str = Field(
        default="",
        description="Mathjax abs path"
    )


class AppConfig(ExtensionConfig):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    PROJECT_PATH: Path = Field(
        default=Path(__file__).parent.parent.parent,
        description="Project root directory"
    )

    SERVER_HOST: str = Field(
        default="127.0.0.1",
        description="Host for the local web server"
    )
    SERVER_PORT: int = Field(
        default=28127,
        description="Port for the local web server"
    )

    AGENT_ALLOWED_MODELS: str = Field(
        default="gpt-5.4",
        description="Comma-separated list of allowed models for Agent"
    )
    AGENT_DEFAULT_MODEL: str = Field(
        default="gpt-5.4",
        description="Default model for Agent"
    )


class AgentConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",
    )

    coordinator_model: str = Field(
        default="gpt-5.4",
        description="Model key for coordinator"
    )
    planner_model: str = Field(
        default="gpt-5.4",
        description="Model key for planner phase"
    )
    prd_model: str = Field(
        default="gpt-5.4",
        description="Model key for PRD generation"
    )
    manual_model: str = Field(
        default="gpt-5.4",
        description="Model key for manual generation"
    )
    code_model: str = Field(
        default="gpt-5.4",
        description="Model key for code generation"
    )
    archive_model: str = Field(
        default="gpt-5.4",
        description="Model key for archive generation"
    )
    output_base_dir: str = Field(
        default="./output",
        description="Base directory for all output files"
    )
    template_dir: str = Field(
        default="./templates",
        description="Directory for Word templates"
    )
    asset_dir: str = Field(
        default="./assets",
        description="Directory for images and other assets"
    )

    @classmethod
    def from_runnable_config(cls, config: Dict[str, Any]) -> "AgentConfig":
        configurable = config.get("configurable", {}) if config else {}
        return cls.model_validate(configurable)


app_config = AppConfig()
