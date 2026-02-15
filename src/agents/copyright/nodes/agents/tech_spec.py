"""
技术规格文档生成智能体
Technical Specification Agent
"""

from langchain_core.runnables import RunnableConfig
from langgraph.types import StreamWriter
from src.core.llm.llm_factory import get_retryable_llm
from src.agents.prompts.template import apply_prompt_template


async def tech_spec_agent_node(
    state: dict,
    config: RunnableConfig,
    writer: StreamWriter
) -> dict:
    """
    技术规格文档生成智能体

    输入：PRD（作为行动指导）
    输出：技术规格文档内容
    """
    # 从 PRD 中提取技术规格需要的信息
    prd = state["prd"]
    context = {
        "software_name": prd["software_name"],
        "version": prd["version"],
        "technical_stack": prd["technical_stack"],
        "architecture": prd["architecture"],
        "constraints": prd["constraints"],
        "language": state["language"]
    }

    invoke_messages = apply_prompt_template(
        "copyright/agents/tech_spec",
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
            "agent_type": "tech_spec",
            "word_count": len(content)
        }
    })

    return {
        "task_results": {state["task_id"]: content}
    }
