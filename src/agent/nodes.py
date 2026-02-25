import asyncio
import os
from typing import Literal
from src.agent.state import State
from src.extensions.logger import Logger
from src.agent.config import Configuration
from src.utils.id_generator import generate_id
from src.agent.prompt.template import apply_prompt_template
from src.models.llm_provider import get_retryable_llm, get_retryable_llm_with_parser, get_llm
from langchain.tools import tool
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter, Send
from src.agent.schemas.enums import EventType, Stage

logger = Logger(__name__)

@tool
def handoff_to_planner(software_requirement: str):
    """
    Hand off the collected research requirement to the planner.

    Args:
        user_requirement: Structured software copyright requirement summary that should include:
            - software name
            - version(V1.0)
            - Primary languages for software design(Python/Java/JavaScript/Go et.al)
            - Software Type(web/app/exe)
            - Core Software Functions
            - Software Description
    """
    pass

async def coordinator_node(
        state: State, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["prd_generate", "__end__"]]:
    logger.info("Starting coordinator node")
    configurable = Configuration.from_runnable_config(config)
    message_id = generate_id()
    messages = state.get("messages", [])

    coordinator_state = {
        "messages": messages,
        "user_input": state.get("user_input", []),
    }

    invoke_messages = apply_prompt_template(
        "coordinator",
        coordinator_state,
        configurable
    )

    # Bind tool to LLM
    llm = get_llm(configurable.coordinator_model).bind_tools([handoff_to_planner]).with_retry(stop_after_attempt=3)

    response = await llm.ainvoke(invoke_messages)

    # Check if tool was called
    if response.tool_calls:
        for tool_call in response.tool_calls:
            if tool_call["name"] == "handoff_to_planner":
                # Extract processed requirement
                software_requirement = tool_call["args"].get("software_requirement", "")
                logger.info(f"Coordinator decided to route to PRD generation with requirement: {software_requirement}")

                # 同时写入 messages，确保返回到最终状态
                ai_message = AIMessage(
                    content="总结后任务要求如下：\n\n" + software_requirement,
                    name="coordinator"
                )

                writer({
                    "event": EventType.MSG_CHUNK,
                    "data": {
                        "msg_id": message_id,
                        "content": ai_message.content,
                    },
                })

                # Update state and route to prd_generate
                return Command(
                    update={
                        "software_requirement": software_requirement,
                        "coordinator_messages": [response],
                        "messages": [ai_message],  # 添加消息到 messages
                    },
                    goto="prd_generate"
                )

    # If no tool call, check for direct answer
    if content := response.content:
        logger.info("Coordinator provided direct answer for simple question")

        # Send answer
        ai_message = AIMessage(content=content, name="coordinator")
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
                "coordinator_messages": [response],
                "messages": [ai_message],  # 添加消息到 messages
            },
            goto="__end__"
        )

    # Fallback: default to prd_generate
    logger.warning("Coordinator unable to determine handling method, defaulting to PRD generation")
    return Command(goto="prd_generate")


if __name__ == "__main__":
    coordinator_node()