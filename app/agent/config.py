from typing import Dict, Any, List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.utils.datetime_utils import utc_now


class AgentConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",
    )

    index_collection_name: str = Field(
        default=utc_now().strftime("%Y%m%d%H%M%S"),
        description="The collection name used for indexing documents"
    )
    retrieve_collection_names: List[str] = Field(
        default_factory=list,
        description="The collection names used for retrieving documents"
    )

    max_tool_calls: int = Field(
        default=20,
        ge=1,
        description="Maximum number of tool calls per React Agent research session"
    )

    max_input_tokens: int = Field(
        default=200000,
        ge=1,
        description="Maximum tokens for LLM input"
    )

    max_step_num: int = Field(
        default=5,
        ge=1,
        description="Maximum number of steps for planner steps"
    )

    coordinator_model: str = Field(
        default="gpt-5.4",
        description="Unified model key for coordinator"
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
