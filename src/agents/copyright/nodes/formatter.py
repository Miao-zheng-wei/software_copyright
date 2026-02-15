"""
格式化节点
Formatter Node
"""

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter
from src.agents.copyright.state import CopyrightState
from src.agents.copyright.utils import load_template_file


async def formatter_node(
    state: CopyrightState,
    config: RunnableConfig,
    writer: StreamWriter
) -> Command:
    """
    格式化节点：应用模板格式化最终文档
    """
    from jinja2 import Template

    configuration = None  # Formatter 可能不需要配置

    # 如果有模板配置，加载模板
    template_name = "standard.md"

    try:
        template_content = load_template_file(f"./templates/{template_name}")
        template = Template(template_content)

        # 渲染完整文档
        formatted_document = template.render(
            software_basic_info=state.collected_info,
            prd=state.prd.model_dump() if state.prd else {},
            document_content=state.final_document,
            language=state.language
        )
    except Exception:
        # 如果模板加载失败，直接使用合并的文档
        formatted_document = state.final_document

    # 发送文档就绪事件
    writer({
        "event": "document_ready",
        "data": {
            "format": "markdown",
            "word_count": len(formatted_document)
        }
    })

    return Command(
        update={"final_document": formatted_document}
    )
