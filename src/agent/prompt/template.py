"""
Shared Prompt Template Engine for All Agent Systems.

This module provides a unified Jinja2-based template engine for loading and
rendering prompt templates across different agent systems (deepresearch,
workflow, react_agent).

Template Organization:
    - deepresearch/: Prompts for main deep research workflow
"""

import dataclasses
import os
from datetime import datetime

from jinja2 import Environment, FileSystemLoader, select_autoescape
from langchain_core.messages import SystemMessage, HumanMessage
from langchain.agents import AgentState
from pydantic import BaseModel
from src.utils.datetime_utils import get_today_str

# Initialize Jinja2 environment with prompts directory as base
env = Environment(
    loader=FileSystemLoader(os.path.dirname(__file__)),
    autoescape=select_autoescape(),
    trim_blocks=True,
    lstrip_blocks=True,
)


def get_prompt_template(prompt_name: str) -> str:
    """
    Load and return a prompt template using Jinja2.

    Args:
        prompt_name: Name of the prompt template file (without .md extension)
                    Can include subdirectory, e.g., "deepresearch/planner"

    Returns:
        The template string with proper variable substitution syntax

    Raises:
        ValueError: If template file cannot be loaded
    """
    try:
        template = env.get_template(f"{prompt_name}.md")
        return template.render()
    except Exception as e:
        raise ValueError(f"Error loading template {prompt_name}: {e}") from e


def apply_prompt_template(
    prompt_name: str, state: AgentState | dict, configurable=None
) -> list:
    """
    Apply template variables to a prompt template and return formatted messages.

    This function supports multiple configuration types and automatically
    converts them to template variables.

    Args:
        prompt_name: Name of the prompt template to use
                    Can include subdirectory, e.g., "react_agent/web/web_researcher"
        state: Current agent state containing variables to substitute
        configurable: Configuration object (dataclass, Pydantic model, or dict)
                     If None, no configuration variables are added

    Returns:
        List of messages with the system prompt as the first message

    Raises:
        ValueError: If template cannot be applied
    """
    state_vars = {}

    # Add configurable variables if provided
    if configurable is not None:
        if dataclasses.is_dataclass(configurable):
            state_vars.update(dataclasses.asdict(configurable))
        elif isinstance(configurable, BaseModel):
            state_vars.update(configurable.model_dump())
        elif isinstance(configurable, dict):
            state_vars.update(configurable)

    # Convert state to dict for template rendering
    state_vars.update(
        {
            "CURRENT_TIME": get_today_str(),  # 精确到天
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
