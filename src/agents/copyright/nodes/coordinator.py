"""
协调器节点
Coordinator Node
"""

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter
from src.agents.copyright.state import CopyrightState, SoftwareBasicInfo
from src.core.config.copyright_config import CopyrightConfiguration
from src.core.llm.llm_factory import get_retryable_llm_with_parser, validate_and_retry_llm_output
from src.agents.prompts.template import apply_prompt_template
from src.core.llm.llm_factory import create_pydantic_validator
from src.agents.copyright.utils import check_completeness


async def coordinator_node(
    state: CopyrightState,
    config: RunnableConfig,
    writer: StreamWriter
) -> Command:
    """
    协调器节点

    职责：
    1. 收集所有必要信息
    2. 判断信息是否完整
    3. 完整后路由到 planner
    """
    configuration = CopyrightConfiguration.from_runnable_config(config)

    # 应用提示词模板
    invoke_messages = apply_prompt_template(
        "copyright/coordinator",
        {
            "collected_info": state.collected_info,
            "messages": state.messages
        },
        configuration
    )

    # 收集信息（使用结构化输出）
    llm = get_retryable_llm_with_parser(
        model_key="medium",
        output_schema=SoftwareBasicInfo,
        parser_type="structured_output"
    )

    info = await validate_and_retry_llm_output(
        llm_callable=llm.ainvoke,
        invoke_messages=invoke_messages,
        validators=[create_pydantic_validator(SoftwareBasicInfo)],
        max_retries=3
    )

    # 判断信息完整性
    missing_fields = check_completeness(info, configuration.required_fields)

    if missing_fields:
        # 信息不完整，需要用户补充
        writer({
            "event": "msg_form",
            "data": {
                "type": "InfoCollectionForm",
                "missing_fields": missing_fields,
                "current_info": info.model_dump()
            }
        })
        return Command(
            update={"collected_info": info.model_dump()},
            goto="human_feedback"
        )
    else:
        # 信息完整，路由到 planner
        writer({
            "event": "info_complete",
            "data": {
                "collected_info": info.model_dump(),
                "software_name": info.software_name
            }
        })
        return Command(
            update={
                "collected_info": info.model_dump(),
                "info_complete": True
            },
            goto="planner"
        )