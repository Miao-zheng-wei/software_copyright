from typing import Dict, Any, List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.utils.datetime_utils import utc_now


class Configuration(BaseSettings):
    """
    Unified configuration class for DeepResearch Agent systems.

    Configuration Priority:
    1. Explicitly passed parameters (via from_runnable_config)
    2. Environment variables
    3. Default values defined in Field()
    """
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",  # Ignore undefined extra fields
    )

    # === Collection Configuration ===
    index_collection_name: str = Field(
        default=utc_now().strftime("%Y%m%d%H%M%S"),
        description="The collection name used for indexing documents (session_id)",
    )
    retrieve_collection_names: List[str] = Field(
        default_factory=list,
        description="The collection names used for retrieving documents",
    )

    # === React Agent Core Configuration ===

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

    # === Additional React Agent Configuration ===
    max_step_num: int = Field(
        default=5,
        ge=1,
        description="Maximum number of steps for planner steps"
    )

    # === Model Configuration for Different Phases ===
    coordinator_model: str = Field(
        default="fast",
        description="Unified model key for coordinator"
    )

    planner_model: str = Field(
        default="reasoning",
        description="Model key for planner phase"
    )

    prd_model: str = Field(
        default="fast",
        description="Model key for PRD generation"
    )


    @classmethod
    def from_runnable_config(cls, config: Dict[str, Any]) -> "Configuration":
        """
        Extract configuration from LangGraph RunnableConfig.

        Configuration Priority:
        1. Parameters in config["configurable"] (highest priority)
        2. Environment variables with REACT_ prefix
        3. Default values defined in Field()

        Args:
            config: RunnableConfig dict containing configurable parameters
                   Expected structure: {"configurable": {...}, ...}

        Returns:
            Configuration instance with settings extracted and validated

        Example:
            >>> config = {
            ...     "configurable": {
            ...         "max_tool_calls": 15,
            ...         "researcher_model": "fast",
            ...         "temperature": 0.2
            ...     }
            ... }
            >>> cfg = Configuration.from_runnable_config(config)
            >>> cfg.max_tool_calls
            15
        """
        configurable = config.get("configurable", {}) if config else {}
        return cls.model_validate(configurable)
