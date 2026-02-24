import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from langchain.chat_models.base import BaseChatModel
from langchain_core.output_parsers import JsonOutputParser
from langchain_dev_utils.chat_models import (
    batch_register_model_provider,
    load_chat_model,
)
# from langchain_dev_utils.chat_models.types import ChatModelProvider, CompatibilityOptions
from pydantic import BaseModel, Field

from src.config import app_config
from src.extensions.logger import get_logger
from src.utils.retryable_runnable import RetryableRunnable, retryable_runnable

logger = get_logger(__name__)

MAX_RETRIES = 3
RETRY_DELAY = 1.0

class LLMProviderConfig(BaseModel):
    # https://tbice123123.github.io/langchain-dev-utils/zh/getting-started-guide/chat/#langchain-openai-api
    provider_name: str = Field(description="Provider name for model registration")
    chat_model: str = Field(default="openai-compatible", description="Chat model name")
    base_url: str = Field(description="The base URL for the LLM")
    api_key: str = Field(default="", description="The API key for the LLM")
    model_profiles: Optional[Dict[str, dict[str, Any]]] = Field(
        default=None, description="Model profiles, include max_input_tokens, tool_calling, structured_output fields"
    )
    compatibility_options: Optional[Dict[str, Any]] = Field(
        default=None, description="Model compatibility options, include supported_tool_choice, supported_response_format, reasoning_keep_policy, include_usage"
    )

    class Config:
        extra = "allow"

class LLMConfig(BaseModel):
    # chat openai
    provider_name: str = Field(description="Provider name for model registration")
    model: str = Field(description="The model to use for the LLM")
    model_provider: Optional[str] = Field(default=None, description="The model provider for the LLM")
    base_url: Optional[str] = Field(default="", description="The base URL for the LLM")
    api_key: Optional[str] = Field(default=None, description="The API key for the LLM (if not provided, uses provider's API key)")
    max_tokens: Optional[int] = Field(
        default=32000, description="Maximum tokens for the model"
    )
    timeout: Optional[int] = Field(default=180, description="Request timeout in seconds")
    temperature: Optional[float] = Field(default=None, description="Model temperature")

    class Config:
        extra = "allow"  # Allow additional fields for BaseChatModel parameters

    @property
    def model_kwargs(self) -> Dict[str, Any]:
        return {
            "model": self.model,
            "model_provider": self.model_provider or self.provider_name,
            "base_url": self.base_url,
            # "api_key": self.api_key,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "timeout": self.timeout,
        }

def _load_model_config() -> tuple[Dict[str, LLMConfig], Dict[str, str], Dict[str, LLMProviderConfig]]:
    """Load model configurations from YAML file.

    Returns:
        Tuple of (models_dict, aliases_dict, providers_dict)
    """
    # model_config.yaml at project root
    config_path = Path(app_config.MODEL_CONFIG_YAML_PATH)

    if not config_path.is_absolute():
        config_path = app_config.PROJECT_PATH / config_path

    logger.debug(f" app_config.PROJECT_PATH: { app_config.PROJECT_PATH}")
    logger.debug(f"Loading model config from {config_path}")

    if not config_path.exists():
        raise FileNotFoundError(
            f"Model configuration file not found: {config_path}\n"
            "Please create model_config.yaml in project root directory."
        )

    with open(config_path, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f)

    # Load providers
    providers = {}
    for provider_name, provider_config in config_data.get("providers", {}).items():
        providers[provider_name] = LLMProviderConfig(**provider_config)

    # Load models
    models = {}
    for model_name, model_config in config_data.get("models", {}).items():
        # If model doesn't have API key, use provider's API key
        model_provider_name = model_config.get("provider_name")
        if not model_config.get("api_key"):
            if model_provider_name and model_provider_name in providers:
                model_config["api_key"] = providers[model_provider_name].api_key
            else:
                raise ValueError(f"Model {model_config.get('model', model_name)} has no API key and provider {model_provider_name} is not found or has no API key")
        models[model_name] = LLMConfig(**model_config)
        logger.debug(f"model name: {model_name}")
        logger.debug(f"model_config: {model_config}")
    logger.info(f"Loading {len(models)} models")

    # Load aliases
    aliases = config_data.get("aliases", {})

    return models, aliases, providers


def _register_model_providers(providers: Dict[str, LLMProviderConfig]) -> None:
    """Register all model providers using langchain-dev-utils.

    This function is called once at module import time to register all providers
    with langchain-dev-utils. This allows us to support more model providers
    through OpenAI-compatible APIs.

    Benefits of using langchain-dev-utils:
    1. Support for more model providers through OpenAI-compatible APIs
    2. Better handling of reasoning_content from various providers
    3. Optimized structured output with function_calling by default
    4. Configurable tool_choice support for better compatibility

    Args:
        providers: Dictionary of provider configurations
    """
    # Convert provider configs to langchain-dev-utils format
    providers_list = []

    for provider_name, config in providers.items():
        provider_env_key = f"{config.provider_name.upper()}_API_KEY"
        os.environ[provider_env_key] = config.api_key

        provider_config = {
            "provider_name": config.provider_name,
            "chat_model": config.chat_model,
            "base_url": config.base_url,
        }

        # Add model profiles if specified
        if config.model_profiles:
            provider_config["model_profiles"] = config.model_profiles

        # Add compatibility options if specified
        if config.compatibility_options:
            provider_config.update(config.compatibility_options)

        providers_list.append(provider_config)

    # Batch register all providers
    if providers_list:
        logger.info(f"Registering {len(providers_list)} model providers")
        batch_register_model_provider(providers=providers_list)
    else:
        logger.warning("No providers found to register")


# Load model configurations from YAML and register providers
_models, _model_aliases, _providers = _load_model_config()
_register_model_providers(_providers)

def _resolve_model(model_or_key: str) -> str:
    """Return concrete model name.

    If *model_or_key* is a key in ``model_aliases`` mapping, resolve it to the
    actual model name; otherwise treat it as concrete model name directly.
    Raises KeyError when the key cannot be resolved.
    """

    if model_or_key in _models:
        return model_or_key
    if model_or_key in _model_aliases:
        return _model_aliases[model_or_key]
    raise KeyError(f"Unknown model key or name: {model_or_key}")


def get_llm(model: str, **kwargs) -> BaseChatModel:
    """
    获取基础LLM实例（无重试机制）

    Args:
        model: 模型名称或别名
        **kwargs: 其他参数（会覆盖配置文件中的参数）

    Returns:
        基础ChatModel实例
    """
    resolved_model = _resolve_model(model)
    config = _models[resolved_model]
    # Format: "provider:model_name" as specified in the documentation
    kwargs.update(config.model_kwargs)
    logger.debug(f"get llm kwargs: {kwargs}")

    return load_chat_model(**kwargs)


def get_retryable_llm(model: str, **kwargs) -> RetryableRunnable:
    """
    获取带重试机制的基础LLM

    Args:
        model: 模型名称
        **kwargs: 其他参数
    """
    llm = get_llm(model, **kwargs)
    return retryable_runnable(
        llm, max_retries=MAX_RETRIES, retry_delay=RETRY_DELAY, **kwargs
    )


def get_retryable_llm_with_parser(
    model: str, pydantic_object: Any, parser_type: str = "structured_output", **kwargs
) -> RetryableRunnable:
    """
    获取带解析器的可重试LLM

    Args:
        model: 模型名称
        pydantic_object: Pydantic模型类
        parser_type: 解析器类型 ("structured_output" 或 "json_parser")
        **kwargs: 其他参数

    Returns:
        RetryableRunnable实例
    """

    # 获取基础LLM
    llm = get_llm(model, **kwargs)

    if parser_type == "structured_output":

        # 使用with_structured_output
        runnable = llm.with_structured_output(pydantic_object)

        return retryable_runnable(
            runnable,
            max_retries=MAX_RETRIES,
            retry_delay=RETRY_DELAY,
            **kwargs,
        )
    elif parser_type == "json_parser":
        # 使用JsonOutputParser管道
        parser = JsonOutputParser(pydantic_object=pydantic_object)
        runnable = llm | parser
        if kwargs.get("name"):
            runnable.name = kwargs.get("name")

        return retryable_runnable(
            runnable, max_retries=MAX_RETRIES, retry_delay=RETRY_DELAY, **kwargs
        )
    else:
        raise ValueError(
            f"Unknown parser_type: {parser_type}. Available: 'structured_output', 'json_parser'"
        )


# 获取允许的模型列表
agent_allowed_models = [m.strip() for m in app_config.AGENT_ALLOWED_MODELS.split(",") if m.strip()]
agent_default_model = app_config.AGENT_DEFAULT_MODEL


def get_agent_available_models() -> list[str]:
    """
    获取Agent可用的模型列表

    返回配置中允许使用的模型名称和别名
    """
    # 从配置中获取允许的模型列表

    model_list = set()

    for model_name in agent_allowed_models:
        # 检查是否为别名
        if model_name in _model_aliases:
            actual_model = _model_aliases[model_name]
            model_list.add(actual_model)
        elif model_name in _models:
            model_list.add(model_name)
    model_list = list(model_list)
    return model_list


def validate_agent_model_available(model: str) -> bool:
    # 检查模型是否在允许列表中
    if model not in agent_allowed_models:
        return False

    # 验证模型是否存在于配置中
    if model not in _models and model not in _model_aliases:
        return False

    return True

# test load model
get_llm("fast")