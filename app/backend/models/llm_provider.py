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
from pydantic import BaseModel, Field

from app.backend.core.config import app_config
from app.backend.core.logger import get_logger
from app.backend.utils.retryable_runnable import RetryableRunnable, retryable_runnable

logger = get_logger(__name__)

MAX_RETRIES = 3
RETRY_DELAY = 1.0


class LLMProviderConfig(BaseModel):
    provider_name: str = Field(description="Provider name for model registration")
    chat_model: str = Field(default="openai-compatible", description="Chat model name")
    base_url: str = Field(description="The base URL for the LLM")
    api_key: str = Field(default="", description="The API key for the LLM")
    model_profiles: Optional[Dict[str, dict[str, Any]]] = Field(
        default=None, description="Model profiles"
    )
    compatibility_options: Optional[Dict[str, Any]] = Field(
        default=None, description="Model compatibility options"
    )

    class Config:
        extra = "allow"


class LLMConfig(BaseModel):
    provider_name: str = Field(description="Provider name for model registration")
    model: str = Field(description="The model to use for the LLM")
    model_provider: Optional[str] = Field(default=None, description="The model provider for the LLM")
    base_url: Optional[str] = Field(default="", description="The base URL for the LLM")
    api_key: Optional[str] = Field(default=None, description="The API key for the LLM")
    max_tokens: Optional[int] = Field(
        default=32000, description="Maximum tokens for the model"
    )
    timeout: Optional[int] = Field(default=180, description="Request timeout in seconds")
    temperature: Optional[float] = Field(default=None, description="Model temperature")

    class Config:
        extra = "allow"

    @property
    def model_kwargs(self) -> Dict[str, Any]:
        return {
            "model": self.model,
            "model_provider": self.model_provider or self.provider_name,
            "base_url": self.base_url,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "timeout": self.timeout,
        }


def _load_model_config() -> tuple[Dict[str, LLMConfig], Dict[str, str], Dict[str, LLMProviderConfig]]:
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

    providers = {}
    for provider_name, provider_config in config_data.get("providers", {}).items():
        providers[provider_name] = LLMProviderConfig(**provider_config)

    models = {}
    for model_name, model_config in config_data.get("models", {}).items():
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

    aliases = config_data.get("aliases", {})

    return models, aliases, providers


def _register_model_providers(providers: Dict[str, LLMProviderConfig]) -> None:
    providers_list = []

    for provider_name, config in providers.items():
        provider_env_key = f"{config.provider_name.upper()}_API_KEY"
        os.environ[provider_env_key] = config.api_key

        provider_config = {
            "provider_name": config.provider_name,
            "chat_model": config.chat_model,
            "base_url": config.base_url,
        }

        if config.model_profiles:
            provider_config["model_profiles"] = config.model_profiles

        if config.compatibility_options:
            provider_config.update(config.compatibility_options)

        providers_list.append(provider_config)

    if providers_list:
        logger.info(f"Registering {len(providers_list)} model providers")
        batch_register_model_provider(providers=providers_list)
    else:
        logger.warning("No providers found to register")


_models, _model_aliases, _providers = _load_model_config()
_register_model_providers(_providers)


def _resolve_model(model_or_key: str) -> str:
    if model_or_key in _models:
        return model_or_key
    if model_or_key in _model_aliases:
        return _model_aliases[model_or_key]
    raise KeyError(f"Unknown model key or name: {model_or_key}")


def get_llm(model: str, **kwargs) -> BaseChatModel:
    resolved_model = _resolve_model(model)
    config = _models[resolved_model]
    kwargs.update(config.model_kwargs)
    logger.debug(f"get llm kwargs: {kwargs}")

    return load_chat_model(**kwargs)


def get_retryable_llm(model: str, **kwargs) -> RetryableRunnable:
    llm = get_llm(model, **kwargs)
    return retryable_runnable(
        llm, max_retries=MAX_RETRIES, retry_delay=RETRY_DELAY, **kwargs
    )


def get_retryable_llm_with_parser(
    model: str, pydantic_object: Any, parser_type: str = "structured_output", **kwargs
) -> RetryableRunnable:
    llm = get_llm(model, **kwargs)

    if parser_type == "structured_output":
        runnable = llm.with_structured_output(pydantic_object)

        return retryable_runnable(
            runnable,
            max_retries=MAX_RETRIES,
            retry_delay=RETRY_DELAY,
            **kwargs,
        )
    elif parser_type == "json_parser":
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


agent_allowed_models = [m.strip() for m in app_config.AGENT_ALLOWED_MODELS.split(",") if m.strip()]
agent_default_model = app_config.AGENT_DEFAULT_MODEL


def get_agent_available_models() -> list[str]:
    model_list = set()

    for model_name in agent_allowed_models:
        if model_name in _model_aliases:
            actual_model = _model_aliases[model_name]
            model_list.add(actual_model)
        elif model_name in _models:
            model_list.add(model_name)
    model_list = list(model_list)
    return model_list


def validate_agent_model_available(model: str) -> bool:
    if model not in agent_allowed_models:
        return False

    if model not in _models and model not in _model_aliases:
        return False

    return True


get_llm("fast")
