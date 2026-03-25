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

from app.core.config import app_config
from app.core.logger import get_logger
from app.utils.retryable_runnable import RetryableRunnable, retryable_runnable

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


def _normalize_text_value(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        return value
    return str(value)


def _normalize_provider_config(provider_name: str, provider_config: dict[str, Any]) -> dict[str, Any]:
    normalized_config = dict(provider_config)
    normalized_config.setdefault("provider_name", provider_name)

    for field_name in ("provider_name", "chat_model", "base_url", "api_key"):
        if field_name in normalized_config:
            normalized_config[field_name] = _normalize_text_value(normalized_config[field_name])

    normalized_config.setdefault("base_url", "")
    normalized_config.setdefault("api_key", "")
    return normalized_config


def _normalize_model_config(
    model_name: str,
    model_config: dict[str, Any],
    providers: Dict[str, LLMProviderConfig],
) -> dict[str, Any]:
    normalized_config = dict(model_config)
    normalized_config.setdefault("model", model_name)

    for field_name in ("provider_name", "model", "model_provider", "base_url", "api_key"):
        if field_name in normalized_config:
            normalized_config[field_name] = _normalize_text_value(normalized_config[field_name])

    model_provider_name = normalized_config.get("provider_name")
    if not normalized_config.get("base_url") and model_provider_name in providers:
        normalized_config["base_url"] = providers[model_provider_name].base_url

    if not normalized_config.get("api_key"):
        if model_provider_name and model_provider_name in providers:
            normalized_config["api_key"] = providers[model_provider_name].api_key
        else:
            raise ValueError(
                f"Model {normalized_config.get('model', model_name)} has no API key and provider "
                f"{model_provider_name} is not found or has no API key"
            )

    return normalized_config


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
        providers[provider_name] = LLMProviderConfig(
            **_normalize_provider_config(provider_name, provider_config)
        )

    models = {}
    for model_name, model_config in config_data.get("models", {}).items():
        normalized_model_config = _normalize_model_config(model_name, model_config, providers)
        models[model_name] = LLMConfig(**normalized_model_config)
        logger.debug(f"model name: {model_name}")
        logger.debug(f"model_config: {normalized_model_config}")
    logger.info(f"Loading {len(models)} models")

    aliases = config_data.get("aliases", {})

    return models, aliases, providers


def _register_model_providers(providers: Dict[str, LLMProviderConfig]) -> None:
    providers_list = []

    for provider_name, config in providers.items():
        if not config.base_url:
            logger.warning(
                f"Skipping provider {provider_name} registration because base_url is empty"
            )
            continue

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
_model_name_to_key = {config.model: model_key for model_key, config in _models.items()}


def _resolve_model(model_or_key: str) -> str:
    if model_or_key in _models:
        return model_or_key
    if model_or_key in _model_name_to_key:
        return _model_name_to_key[model_or_key]
    if model_or_key in _model_aliases:
        alias_target = _model_aliases[model_or_key]
        if alias_target in _models:
            return alias_target
        if alias_target in _model_name_to_key:
            return _model_name_to_key[alias_target]
    raise KeyError(f"Unknown model key, alias, or model name: {model_or_key}")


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
    return [model_name for model_name in agent_allowed_models if validate_agent_model_available(model_name)]


def validate_agent_model_available(model: str) -> bool:
    try:
        resolved_model = _resolve_model(model)
    except KeyError:
        return False

    if model in agent_allowed_models:
        return True

    return resolved_model in agent_allowed_models or _models[resolved_model].model in agent_allowed_models


get_llm(agent_default_model)
