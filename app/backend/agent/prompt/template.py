import dataclasses
import os
from datetime import datetime

from jinja2 import Environment, FileSystemLoader, select_autoescape
from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel

from app.backend.utils.datetime_utils import get_today_str

env = Environment(
    loader=FileSystemLoader(os.path.dirname(__file__)),
    autoescape=select_autoescape(),
    trim_blocks=True,
    lstrip_blocks=True,
)


def get_prompt_template(prompt_name: str) -> str:
    try:
        template = env.get_template(f"{prompt_name}.md")
        return template.render()
    except Exception as e:
        raise ValueError(f"Error loading template {prompt_name}: {e}") from e


def apply_prompt_template(
    prompt_name: str, state: dict, configurable=None
) -> list:
    state_vars = {}

    if configurable is not None:
        if dataclasses.is_dataclass(configurable):
            state_vars.update(dataclasses.asdict(configurable))
        elif isinstance(configurable, BaseModel):
            state_vars.update(configurable.model_dump())
        elif isinstance(configurable, dict):
            state_vars.update(configurable)

    state_vars.update(
        {
            "CURRENT_TIME": get_today_str(),
            **state,
        }
    )

    try:
        template = env.get_template(f"{prompt_name}.md")
        system_prompt = template.render(**state_vars)
        messages = state.get("messages", [])
        if len(messages) == 0:
            return [HumanMessage(content=system_prompt)]
        return [SystemMessage(content=system_prompt)] + messages
    except Exception as e:
        raise ValueError(f"Error applying template {prompt_name}: {e}") from e
