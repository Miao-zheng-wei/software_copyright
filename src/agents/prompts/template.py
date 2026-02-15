"""
提示词模板加载器
Prompt Template Loader
"""

from pathlib import Path
from typing import Any, Optional
from jinja2 import Template, Environment, FileSystemLoader


# 提示词模板根目录
PROMPTS_ROOT = Path(__file__).parent / "prompts"


def apply_prompt_template(
    template_name: str,
    context: dict[str, Any],
    configuration: Any = None
) -> list:
    """
    应用提示词模板

    Args:
        template_name: 模板名称（相对于 prompts 根目录）
        context: 模板上下文变量
        configuration: 配置对象（可选）

    Returns:
        格式化后的消息列表
    """
    # 构建模板文件路径
    template_path = PROMPTS_ROOT / f"{template_name}.md"

    if not template_path.exists():
        raise FileNotFoundError(f"Prompt template not found: {template_path}")

    # 读取模板内容
    template_content = template_path.read_text(encoding="utf-8")

    # 渲染模板
    template = Template(template_content)

    # 合并上下文
    render_context = context.copy()
    if configuration is not None:
        render_context["config"] = configuration

    rendered = template.render(**render_context)

    # 转换为消息格式（假设输出为纯文本消息）
    from langchain_core.messages import SystemMessage
    return [SystemMessage(content=rendered)]


def load_template_file(template_name: str) -> str:
    """
    加载模板文件内容

    Args:
        template_name: 模板名称

    Returns:
        模板内容
    """
    template_path = PROMPTS_ROOT / f"{template_name}.md"

    if not template_path.exists():
        raise FileNotFoundError(f"Prompt template not found: {template_path}")

    return template_path.read_text(encoding="utf-8")