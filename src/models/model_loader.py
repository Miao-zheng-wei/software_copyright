import os
import yaml
from pathlib import Path
from typing import Any, Callable, Optional

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

# 导入文件路径
CONFIG_PATH = Path(__file__).parent.parent / "config"/ "models.yaml"
# 全局配置缓存
_model_config : Optional[dict] = None


def load_model_config() -> dict:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Model config file not found: {CONFIG_PATH}")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_model_config() -> dict:
    """
    获取 model.yaml 中的全部模型配置
    保存模型配置到全局缓存

    Returns:
        配置字典
    """
    global _model_config
    if _model_config is None:
        _model_config = load_model_config()
    return _model_config


def resolve_model_alias(model_key: str) -> str:
    config = get_model_config()
    aliaes = config["aliases"]

    if model_key in aliaes:
        return aliaes[model_key]

    return model_key

def call_llm(
        model_key: str,
        temperature: float = 0.7,
        **kwargs
)-> BaseChatModel:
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
    model_name = resolve_model_alias(model_key)

    models = config.get("models", {})
    if model_name not in models:
        raise ValueError(f"Unknown model: {model_name}. Model is not found in config.")

    model_config = models[model_name]
    provider_name = model_config.get("provider_name", {})

    providers = config.get("providers", {})
    if provider_name not in providers:
        raise ValueError(f"Unknown provider: {provider_name}. Provider is not found in config.")

    provider_config = providers[provider_name]

    llm_params = {
        "model": model_config["model"],
        "temperature": temperature,
        **model_config.get("compatibility_options", {}),
        **kwargs
    }

    # 设置 base_url 和 api_key
    if "base_url" in provider_config:
        llm_params["base_url"] = provider_config["base_url"]

    # API Key 优先从环境变量获取
    env_api_key = os.getenv(f"{provider_name.upper()}_API_KEY")
    if env_api_key:
        llm_params["api_key"] = env_api_key
    elif "api_key" in provider_config and provider_config["api_key"] != "your-api-key":
        llm_params["api_key"] = provider_config["api_key"]

    return ChatOpenAI(**llm_params)



if __name__ == "__main__":
    print(CONFIG_PATH)
    print(call_llm("fast"))