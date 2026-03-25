import asyncio
import os
from typing import Literal

from app.agent.schemas.state import State
from app.core.logger import Logger
from app.agent.config import AgentConfig
from app.utils.id_generator import generate_id
from app.agent.prompts.template import apply_prompt_template
from app.core.llm import get_retryable_llm, get_retryable_llm_with_parser, get_llm
from langchain.tools import tool
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.messages.utils import convert_to_messages
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter, Send
from app.agent.schemas.enums import EventType, Stage

logger = Logger(__name__)


def _sanitize_message_history(messages: list) -> list[BaseMessage]:
    try:
        normalized_messages = convert_to_messages(messages)
    except Exception:
        normalized_messages = [message for message in messages if isinstance(message, BaseMessage)]

    sanitized_messages: list[BaseMessage] = []

    for message in normalized_messages:
        if isinstance(message, ToolMessage):
            # coordinator 不依赖真实工具执行上下文，只保留自然语言历史
            continue

        if isinstance(message, AIMessage):
            content = message.content if isinstance(message.content, str) else str(message.content or "")
            if message.tool_calls:
                content = content.strip() or "我已经整理好需求，并进入下一步处理。"
            sanitized_messages.append(
                AIMessage(
                    content=content,
                    id=getattr(message, "id", None),
                    name=getattr(message, "name", None),
                )
            )
            continue

        if isinstance(message, HumanMessage):
            sanitized_messages.append(
                HumanMessage(
                    content=message.content if isinstance(message.content, str) else str(message.content or ""),
                    id=getattr(message, "id", None),
                    name=getattr(message, "name", None),
                )
            )
            continue

        if isinstance(message, SystemMessage):
            sanitized_messages.append(
                SystemMessage(
                    content=message.content if isinstance(message.content, str) else str(message.content or ""),
                    id=getattr(message, "id", None),
                    name=getattr(message, "name", None),
                )
            )
            continue

        sanitized_messages.append(message)

    return sanitized_messages


def _build_safe_ai_message(response: AIMessage, fallback_content: str) -> AIMessage:
    content = response.content if isinstance(response.content, str) else str(response.content or "")
    content = content.strip() or fallback_content
    return AIMessage(
        content=content,
        id=getattr(response, "id", None),
        name=getattr(response, "name", None),
    )


@tool
def handoff_to_requirement_confirm(software_requirement: str):
    """切换到需求确认阶段，用于生成和确认软件需求文档。
    
    Args:
        software_requirement: 完整的软件需求文档，必须严格按照指定的Markdown格式生成
    """
    pass


async def coordinator_node(
        state: State, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["requirement_confirm", "__end__"]]:
    """
    Intelligent coordinator node:
    1. Analyze user requirement completeness
    2. Simple questions: provide direct answers or ask clarifications
    3. Complete requirements: call handoff_to_requirement_confirm tool
    
    Args:
        state: Current state
        config: Runtime configuration
        writer: Stream writer
        
    Returns:
        Command: Routing instruction to requirement_confirm or END
    """
    logger.info("Starting coordinator_node")

    # Get configuration
    configurable = AgentConfig.from_runnable_config(config)
    message_id = generate_id()
    messages = _sanitize_message_history(state.get("messages", []))

    # Build coordinator state for prompt template
    coordinator_state = {
        "messages": messages,
        "user_input": state.get("user_input", []),
    }

    # Apply coordinator prompt template
    invoke_messages = apply_prompt_template(
        "coordinator",
        coordinator_state,
        configurable
    )

    # Bind tool to LLM
    llm = get_llm(configurable.coordinator_model).bind_tools([handoff_to_requirement_confirm]).with_retry(stop_after_attempt=3)

    # Call LLM for analysis (using ainvoke to ensure tool calls are complete)
    logger.info("Invoking LLM")
    
    # 先发送一个空的消息块，触发前端的 "Thinking..." 提示
    writer({
        "event": EventType.MSG_CHUNK,
        "data": {
            "msg_id": message_id,
            "content": "",
        },
    })
    
    response = await llm.ainvoke(invoke_messages)

    # Check if tool was called
    if response.tool_calls:
        for tool_call in response.tool_calls:
            if tool_call["name"] == "handoff_to_requirement_confirm":
                # Extract processed requirement
                software_requirement = tool_call["args"].get("software_requirement", "")
                logger.info(f"Coordinator decided to route to requirement_confirm with requirement: {software_requirement[:100] if software_requirement else 'EMPTY'}")

                # 直接发送完整文本内容（如果有）
                if response.content:
                    writer({
                        "event": EventType.MSG_CHUNK,
                        "data": {
                            "msg_id": message_id,
                            "content": response.content,
                        },
                    })

                # 发送工具调用事件
                writer({
                    "event": "tool_call",
                    "data": {
                        "tool_name": "handoff_to_requirement_confirm",
                    },
                })

                # Update state and route to requirement_confirm
                return Command(
                    update={
                        "software_requirement": software_requirement,
                        "coordinator_messages": [
                            _build_safe_ai_message(response, "我已经整理好需求，请确认后继续。")
                        ],
                        "messages": [
                            _build_safe_ai_message(response, "我已经整理好需求，请确认后继续。")
                        ],
                    },
                    goto="requirement_confirm"
                )

    # If no tool call, check for direct answer
    if content := response.content:
        logger.info("Coordinator provided direct answer for simple question")

        # 直接发送完整文本内容
        writer({
            "event": EventType.MSG_CHUNK,
            "data": {
                "msg_id": message_id,
                "content": content,
            },
        })

        return Command(
            update={
                "stage": Stage.COORDINATOR,
                "coordinator_messages": [
                    _build_safe_ai_message(response, "我已经处理完你的问题。")
                ],
                "messages": [
                    _build_safe_ai_message(response, "我已经处理完你的问题。")
                ],
            },
            goto="__end__"
        )

    # Fallback: shouldn't happen
    logger.warning("Coordinator unable to determine handling method, ending workflow")
    return Command(goto="__end__")
