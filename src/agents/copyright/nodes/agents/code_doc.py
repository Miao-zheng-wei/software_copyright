"""
代码手册生成智能体
Code Documentation Agent
"""

from langchain_core.runnables import RunnableConfig
from langgraph.types import StreamWriter
from src.core.llm.llm_factory import get_retryable_llm
from src.agents.prompts.template import apply_prompt_template


async def code_doc_agent_node(
    state: dict,
    config: RunnableConfig,
    writer: StreamWriter
) -> dict:
    """
    代码手册生成智能体

    输入：PRD（作为行动指导）
    输出：代码手册内容
    """
    # 从 PRD 中提取代码手册需要的信息
    prd = state["prd"]
    context = {
        "software_name": prd["software_name"],
        "version": prd["version"],
        "technical_stack": prd["technical_stack"],
        "architecture": prd["architecture"],
        "feature_details": prd["feature_details"],
        "language": state["language"]
    }

    invoke_messages = apply_prompt_template(
        "copyright/agents/code_doc",
        context,
        None
    )

    llm = get_retryable_llm(model_key="max")
    response = await llm.ainvoke(invoke_messages)

    content = response.content if hasattr(response, 'content') else str(response)

    writer({
        "event": "task_completed",
        "data": {
            "task_id": state["task_id"],
            "agent_type": "code_doc",
            "word_count": len(content)
        }
    })

    return {
        "task_results": {state["task_id"]: content}
    }
