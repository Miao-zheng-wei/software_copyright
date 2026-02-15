"""
用户手册生成智能体
User Manual Agent
"""

from langchain_core.runnables import RunnableConfig
from langgraph.types import StreamWriter
from src.core.llm.llm_factory import get_retryable_llm
from src.agents.prompts.template import apply_prompt_template


async def user_manual_agent_node(
    state: dict,  # 子任务状态
    config: RunnableConfig,
    writer: StreamWriter
) -> dict:
    """
    用户手册生成智能体

    输入：PRD（作为行动指导）
    输出：用户手册内容
    """
    # 从 PRD 中提取用户手册需要的信息
    prd = state["prd"]
    context = {
        "software_name": prd["software_name"],
        "version": prd["version"],
        "purpose": prd["purpose"],
        "core_features": prd["core_features"],
        "target_users": prd["target_users"],
        "language": state["language"]
    }

    invoke_messages = apply_prompt_template(
        "copyright/agents/user_manual",
        context,
        None  # 不需要 configuration
    )

    llm = get_retryable_llm(model_key="max")
    response = await llm.ainvoke(invoke_messages)

    content = response.content if hasattr(response, 'content') else str(response)

    writer({
        "event": "task_completed",
        "data": {
            "task_id": state["task_id"],
            "agent_type": "user_manual",
            "word_count": len(content)
        }
    })

    return {
        "task_results": {state["task_id"]: content}
    }