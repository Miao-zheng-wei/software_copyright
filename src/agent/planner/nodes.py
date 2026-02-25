"""Planner nodes for PRD generation and task planning."""

import json
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter, interrupt
from openai import BadRequestError

from src.agent.config import Configuration
from src.agent.planner.state import PrdState, PlannerState
from src.agent.prompt.template import apply_prompt_template
from src.agent.schemas.enums import ResumeAction, EventType
from src.extensions.logger import Logger
from src.models.llm_provider import get_retryable_llm_with_parser
from src.utils.id_generator import generate_id

logger = Logger(__name__)


def prd_human_feedback_node(
    state: PrdState,
) -> Command[Literal["prd_generate", "planner", "__end__"]]:
    """
    Handle user feedback for PRD.

    User actions:
    - ACCEPT → Proceed to planner
    - EDIT → Return to prd_generate for regeneration
    - END → End the workflow (cancelled)
    """
    logger.info("Waiting for user feedback on PRD")

    feedback_message: HumanMessage = interrupt("Please review and confirm the PRD.")
    feedback = json.loads(feedback_message.content)
    action = feedback.get("action")

    if action == ResumeAction.END:
        logger.info("PRD cancelled by user")
        return Command(
            goto="__end__",
        )
    elif action == ResumeAction.ACCEPT:
        logger.info("PRD accepted by user")
        return Command(
            goto="planner",
        )
    elif action == ResumeAction.EDIT:
        logger.info("User requested PRD edit")
        # Add user's edit feedback to state for prd_generate to consider
        edit_content = feedback.get("content", "")
        return Command(
            update={"prd_edit_feedback": edit_content},
            goto="prd_generate",
        )
    else:
        raise TypeError(
            f"Interrupt value of {feedback} is not supported for PRD stage."
        )


async def prd_generate_node(
    state: PrdState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["prd_human_feedback"]]:
    """
    Generate PRD based on software requirement.

    Always requires user confirmation, so always goes to prd_human_feedback.
    """
    logger.info("Generating PRD from software requirement")
    configurable = Configuration.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(
        content="",
        name="prd_generator",
        id=message_id,
    )

    writer(
        {
            "event": EventType.MSG_CHUNK,
            "data": {
                "msg_id": generate_id(),
                "session_id": generate_id(),
                "content": "正在为你生成产品需求文档（PRD）...",
                "end": True,
            },
        }
    )

    # Build state for prompt template
    prd_state = {
        "software_requirement": state.get("software_requirement", ""),
        "prd_edit_feedback": state.get("prd_edit_feedback", ""),
    }

    invoke_messages = apply_prompt_template("prd", prd_state, configurable)

    try:
        # Use LLM without structured output for Markdown generation
        from src.models.llm_provider import get_llm
        llm = get_llm(configurable.prd_model)
        response = await llm.ainvoke(invoke_messages)
        prd_content = response.content
    except Exception as e:
        logger.exception(f"PRD generation failed: {e}")
        raise e

    logger.info(f"PRD generated, length: {len(prd_content)}")
    message.content = prd_content

    # Send PRD content for review
    writer(
        {
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": prd_content,
                "type": "PRD",
            },
        }
    )

    return Command(
        update={
            "messages": [message],
            "prd_content": prd_content,
        },
        goto="prd_human_feedback",
    )


async def planner_node(
    state: PlannerState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["__end__"]]:
    """
    Generate task plan based on confirmed PRD.

    Creates three sub-plans:
    1. Application form filling plan
    2. User manual generation plan
    3. Code manual generation plan

    Returns the plan and ends the workflow.
    """
    logger.info("Planning tasks based on PRD")
    configurable = Configuration.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(
        content="",
        name="planner",
        id=message_id,
    )

    writer(
        {
            "event": EventType.MSG_CHUNK,
            "data": {
                "msg_id": generate_id(),
                "session_id": generate_id(),
                "content": "正在为你制定任务计划...",
                "end": True,
            },
        }
    )

    # Build planner state
    planner_state = {
        "software_requirement": state.get("software_requirement", ""),
        "prd_content": state.get("prd_content", ""),
    }

    invoke_messages = apply_prompt_template("planner", planner_state, configurable)

    try:
        llm = get_retryable_llm_with_parser(
            configurable.planner_model,
            dict,  # Use dict for flexible output
            parser_type="json_parser",
            name='planner'
        )
        plan_dict = await llm.ainvoke(invoke_messages)
    except BadRequestError:
        # Fallback to plain LLM if structured output fails
        from src.models.llm_provider import get_llm
        llm = get_llm(configurable.planner_model)
        response = await llm.ainvoke(invoke_messages)
        # Try to parse as JSON
        plan_dict = json.loads(response.content) if response.content.startswith("{") else {"plans": response.content}
    except Exception as e:
        logger.exception(f"Planner failed: {e}")
        raise e

    logger.debug(f"Planner response: {plan_dict}")

    # Generate plan from PRD
    plan_str = json.dumps(plan_dict, ensure_ascii=False)
    message.content = f"任务计划已生成：\n\n{plan_str}"

    # Send plan to user
    writer(
        {
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": plan_dict,
                "type": "Plan",
            },
        }
    )

    logger.info("Task planning completed")
    return Command(
        update={
            "messages": [message],
            "task_plan": plan_dict,
        },
        goto="__end__",
    )