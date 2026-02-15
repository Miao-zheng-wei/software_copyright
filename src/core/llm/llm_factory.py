"""
LLM 工厂函数
LLM Factory Functions
"""

import os
from typing import Any, Callable, List, Optional
from pathlib import Path
import yaml
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI


# 配置文件路径
CONFIG_PATH = Path(__file__).parent.parent.parent.parent / "config" / "models.yaml"


def _load_model_config() -> dict:
    """
    加载模型配置

    Returns:
        配置字典
    """
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Model config not found at {CONFIG_PATH}")

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


# 全局配置缓存
_model_config: Optional[dict] = None


def get_model_config() -> dict:
    """
    获取模型配置（带缓存）

    Returns:
        配置字典
    """
    global _model_config
    if _model_config is None:
        _model_config = _load_model_config()
    return _model_config


def resolve_model_alias(model_key: str) -> str:
    """
    解析模型别名

    Args:
        model_key: 模型键名（可能是别名）

    Returns:
        实际的模型名称
    """
    config = get_model_config()
    aliases = config.get("aliases", {})

    # 如果是别名，返回对应的模型名
    if model_key in aliases:
        return aliases[model_key]

    # 如果本身就是模型名，直接返回
    return model_key


def get_llm(
    model_key: str,
    temperature: float = 0.7,
    **kwargs
) -> BaseChatModel:
    """
    获取 LLM 实例

    Args:
        model_key: 模型键名（可以是别名或模型名）
        temperature: 温度参数
        **kwargs: 额外的模型参数

    Returns:
        BaseChatModel 实例
    """
    config = get_model_config()

    # 解析模型别名
    model_name = resolve_model_alias(model_key)

    # 获取模型配置
    models = config.get("models", {})
    if model_name not in models:
        raise ValueError(f"Model '{model_name}' not found in config")

    model_config = models[model_name]
    provider_name = model_config["provider_name"]

    # 获取提供商配置
    providers = config.get("providers", {})
    if provider_name not in providers:
        raise ValueError(f"Provider '{provider_name}' not found in config")

    provider_config = providers[provider_name]

    # 构建 LLM 参数
    llm_params = {
        "model": model_config["model"],
        "temperature": temperature,
        **model_config.get("compatibility_options", {}),
        **kwargs
    }

    # 设置 base_url 和 api_key
    if "base_url" in provider_config:
        llm_params["base_url"] = provider_config["base_url"]
    if "api_key" in provider_config and provider_config["api_key"] != "your-api-key":
        llm_params["api_key"] = provider_config["api_key"]

    # 也可以从环境变量获取 api_key
    env_api_key = os.getenv(f"{provider_name.upper()}_API_KEY")
    if env_api_key:
        llm_params["api_key"] = env_api_key

    return ChatOpenAI(**llm_params)


def get_retryable_llm_with_parser(
    model_key: str,
    output_schema: type = None,
    parser_type: str = "structured_output",
    max_retries: int = 2,
    temperature: float = 0.7,
    **kwargs
):
    """
    获取带解析器的 LLM

    Args:
        model_key: 模型键名
        output_schema: 输出模型类
        parser_type: 解析器类型 ("structured_output" 或 "json_parser")
        max_retries: 最大重试次数
        temperature: 温度参数
        **kwargs: 额外的模型参数

    Returns:
        带 structured_output 的 LLM 实例
    """
    llm = get_llm(model_key, temperature, **kwargs)

    if output_schema:
        if parser_type == "structured_output":
            return llm.with_structured_output(output_schema)
        elif parser_type == "json_parser":
            from langchain.output_parsers import PydanticOutputParser
            parser = PydanticOutputParser(pydantic_object=output_schema)
            return llm | parser

    return llm


async def validate_and_retry_llm_output(
    llm_callable: Callable,
    invoke_messages: Any,
    validators: List[Callable] = None,
    max_retries: int = 3
) -> Any:
    """
    验证并重试 LLM 输出

    Args:
        llm_callable: LLM 调用函数
        invoke_messages: 调用消息
        validators: 验证器列表
        max_retries: 最大重试次数

    Returns:
        验证通过的输出
    """
    from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

    validators = validators or []

    @retry(
        stop=stop_after_attempt(max_retries),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((ValueError, KeyError, Exception)),
        reraise=True
    )
    async def _validate_and_retry():
        result = await llm_callable(invoke_messages)

        for validator in validators:
            validator(result)

        return result

    return await _validate_and_retry()


def create_pydantic_validator(model_class: type) -> Callable:
    """
    创建 Pydantic 验证器

    Args:
        model_class: Pydantic 模型类

    Returns:
        验证器函数
    """
    def validator(data: Any) -> None:
        if isinstance(data, model_class):
            model_class.model_validate(data.model_dump())
        else:
            model_class.model_validate(data)

    return validator