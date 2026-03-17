import json
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter, interrupt

from app.backend.agent.config import AgentConfig
from app.backend.agent.code.state import CodeState
from app.backend.agent.prompt.template import apply_prompt_template
from app.backend.agent.schemas.enums import EventType, ResumeAction
from app.backend.core.logger import Logger
from app.backend.models.llm_provider import get_llm
from app.backend.utils.id_generator import generate_id

logger = Logger(__name__)


async def code_plan_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["code_plan_feedback"]]:
    logger.info("Generating code framework plan from PRD content")
    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(
        content="",
        name="code_planner",
        id=message_id,
    )

    writer(
        {
            "event": EventType.MSG_CHUNK,
            "data": {
                "msg_id": generate_id(),
                "session_id": generate_id(),
                "content": "正在为你生成代码框架计划...",
                "end": True,
            },
        }
    )

    code_state = {
        "prd_content": state.get("prd_content", ""),
        "static_html": state.get("static_html", ""),
        "manual_final": state.get("manual_final", ""),
    }

    invoke_messages = apply_prompt_template("code-plan", code_state, configurable)

    try:
        llm = get_llm(configurable.code_model)
        response = await llm.ainvoke(invoke_messages)
        code_plan = json.loads(response.content) if response.content.startswith("{") else {"plan": response.content}
    except Exception as e:
        logger.exception(f"Code plan generation failed: {e}")
        raise e

    logger.info(f"Code plan generated: {code_plan}")
    message.content = f"代码框架计划已生成：\n\n{json.dumps(code_plan, ensure_ascii=False, indent=2)}"

    writer(
        {
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": code_plan,
                "type": "CODE_PLAN",
            },
        }
    )

    return Command(
        update={
            "messages": [message],
            "code_plan": code_plan,
        },
        goto="code_plan_feedback",
    )


def code_plan_feedback_node(
    state: CodeState,
) -> Command[Literal["code_generate", "code_plan", "__end__"]]:
    logger.info("Waiting for user feedback on code plan")

    feedback_message: HumanMessage = interrupt("Please review and confirm the code framework plan.")
    feedback = json.loads(feedback_message.content)
    action = feedback.get("action")

    if action == ResumeAction.END:
        logger.info("Code plan cancelled by user")
        return Command(goto="__end__")
    elif action == ResumeAction.ACCEPT:
        logger.info("Code plan accepted by user")
        return Command(goto="code_generate")
    elif action == ResumeAction.EDIT:
        logger.info("User requested code plan edit")
        return Command(goto="code_plan")
    else:
        raise TypeError(
            f"Interrupt value of {feedback} is not supported for code plan stage."
        )


async def code_generate_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["code_human_feedback"]]:
    logger.info("Generating complete source code from code plan")
    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(
        content="",
        name="code_generator",
        id=message_id,
    )

    writer(
        {
            "event": EventType.MSG_CHUNK,
            "data": {
                "msg_id": generate_id(),
                "session_id": generate_id(),
                "content": "正在为你生成完整源代码（3000行+）...",
                "end": True,
            },
        }
    )

    code_state = {
        "code_plan": state.get("code_plan", {}),
        "prd_content": state.get("prd_content", ""),
        "static_html": state.get("static_html", ""),
        "manual_final": state.get("manual_final", ""),
    }

    invoke_messages = apply_prompt_template("code-generate", code_state, configurable)

    try:
        llm = get_llm(configurable.code_model)
        response = await llm.ainvoke(invoke_messages)
        code_content = json.loads(response.content) if response.content.startswith("{") else {"code": response.content}
    except Exception as e:
        logger.exception(f"Code generation failed: {e}")
        raise e

    logger.info(f"Code generated, length: {len(str(code_content))}")
    message.content = "完整源代码已生成"

    writer(
        {
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": code_content,
                "type": "CODE",
            },
        }
    )

    return Command(
        update={
            "messages": [message],
            "code_content": code_content,
        },
        goto="code_human_feedback",
    )


def code_human_feedback_node(
    state: CodeState,
) -> Command[Literal["code_generate", "code_manual_generate", "__end__"]]:
    logger.info("Waiting for user feedback on code")

    feedback_message: HumanMessage = interrupt("Please review and confirm the generated code.")
    feedback = json.loads(feedback_message.content)
    action = feedback.get("action")

    if action == ResumeAction.END:
        logger.info("Code cancelled by user")
        return Command(goto="__end__")
    elif action == ResumeAction.ACCEPT:
        logger.info("Code accepted by user")
        return Command(goto="code_manual_generate")
    elif action == ResumeAction.EDIT:
        logger.info("User requested code edit")
        return Command(
            update={"code_edit_feedback": feedback.get("content", "")},
            goto="code_generate"
        )
    else:
        raise TypeError(
            f"Interrupt value of {feedback} is not supported for code stage."
        )


async def code_manual_generate_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["__end__"]]:
    logger.info("Generating code manual from complete source code")
    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(
        content="",
        name="code_manual_generator",
        id=message_id,
    )

    writer(
        {
            "event": EventType.MSG_CHUNK,
            "data": {
                "msg_id": generate_id(),
                "session_id": generate_id(),
                "content": "正在为你生成代码手册...",
                "end": True,
            },
        }
    )

    manual_state = {
        "code_content": state.get("code_content", {}),
    }

    invoke_messages = apply_prompt_template("code", manual_state, configurable)

    try:
        llm = get_llm(configurable.code_model)
        response = await llm.ainvoke(invoke_messages)
        code_manual_content = response.content
    except Exception as e:
        logger.exception(f"Code manual generation failed: {e}")
        raise e

    logger.info(f"Code manual generated, length: {len(code_manual_content)}")

    frontend_code = code_manual_content
    backend_code = code_manual_content
    readme_content = "项目说明文档"

    message.content = "代码手册已生成"

    writer(
        {
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": {
                    "frontend_code": frontend_code,
                    "backend_code": backend_code,
                    "readme_content": readme_content,
                },
                "type": "CODE_MANUAL",
            },
        }
    )

    return Command(
        update={
            "messages": [message],
            "frontend_code": frontend_code,
            "backend_code": backend_code,
            "readme_content": readme_content,
        },
        goto="__end__",
    )
