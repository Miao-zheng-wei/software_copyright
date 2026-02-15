"""
规划器节点
Planner Node
"""

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter, Send
from src.agents.copyright.state import CopyrightState, PRD, TasksList
from src.core.config.copyright_config import CopyrightConfiguration
from src.core.llm.llm_factory import get_retryable_llm_with_parser, validate_and_retry_llm_output
from src.agents.prompts.template import apply_prompt_template
from src.core.llm.llm_factory import create_pydantic_validator


async def planner_node(
    state: CopyrightState,
    config: RunnableConfig,
    writer: StreamWriter
) -> Command:
    """
    规划器节点

    职责：
    1. 生成 PRD（作为后续生成的行动指导）
    2. 分发任务给对应智能体
    """
    configuration = CopyrightConfiguration.from_runnable_config(config)

    # 第一步：生成 PRD
    prd_invoke_messages = apply_prompt_template(
        "copyright/planner/generate_prd",
        {
            "collected_info": state.collected_info,
            "language": state.language
        },
        configuration
    )

    llm = get_retryable_llm_with_parser(
        model_key="reasoning",
        output_schema=PRD,
        parser_type="structured_output"
    )

    prd = await validate_and_retry_llm_output(
        llm_callable=llm.ainvoke,
        invoke_messages=prd_invoke_messages,
        validators=[create_pydantic_validator(PRD)],
        max_retries=3
    )

    writer({
        "event": "prd_generated",
        "data": {
            "prd": prd.model_dump(),
            "summary": {
                "software_name": prd.software_name,
                "core_features": prd.core_features,
                "tech_stack": prd.technical_stack
            }
        }
    })

    # 第二步：基于 PRD 生成任务并分发
    task_invoke_messages = apply_prompt_template(
        "copyright/planner/create_tasks",
        {
            "prd": prd.model_dump(),
            "language": state.language
        },
        configuration
    )

    tasks_llm = get_retryable_llm_with_parser(
        model_key="medium",
        output_schema=TasksList,
        parser_type="structured_output"
    )

    tasks = await tasks_llm.ainvoke(task_invoke_messages)

    # 创建 Send 对象并行分发
    sends = []
    for task in tasks.tasks:
        # 为每个任务创建子状态
        task_state = {
            "task_id": task.task_id,
            "agent_type": task.agent_type,
            "prd": prd.model_dump(),  # 传递 PRD 作为行动指导
            "task": task.model_dump(),
            "language": state.language
        }

        # 路由到对应的智能体
        target_node = f"{task.agent_type}_agent"
        sends.append(Send(target_node, task_state))

        # 发送任务开始事件
        writer({
            "event": "task_started",
            "data": {
                "task_id": task.task_id,
                "agent_type": task.agent_type,
                "title": task.title
            }
        })

    return Command(
        update={
            "prd": prd,
            "tasks": tasks.tasks
        },
        goto=sends  # 使用 Send API 并行分发
    )