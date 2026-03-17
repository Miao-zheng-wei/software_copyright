import json
import re
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command, interrupt, StreamWriter

from app.backend.agent.state import State
from app.backend.agent.schemas.enums import ResumeAction, EventType
from app.backend.core.logger import Logger
from app.backend.utils.id_generator import generate_id

logger = Logger(__name__)


def requirement_confirm_node(state: State, writer: StreamWriter) -> Command[Literal["prd_generate", "__end__"]]:
    software_requirement = state.get("software_requirement", "")
    logger.info(f"Requirement confirm node - waiting for user confirmation")
    logger.info(f"Current requirement: {software_requirement[:100] if software_requirement else 'N/A'}...")

    message_id = generate_id()
    writer({
        "event": EventType.MSG_CHUNK,
        "data": {
            "msg_id": message_id,
            "content": "",
            "interrupt": True,
            "type": "requirement",
            "requirement": software_requirement,
        },
    })

    feedback_message: HumanMessage = interrupt("Please confirm the software requirement.")

    feedback = json.loads(feedback_message.content)
    action = feedback.get("action")

    if action == ResumeAction.ACCEPT:
        feedback_content = feedback.get("content", "")
        # 后端数据保卫逻辑：如果确认操作回传的内容失去了关键的 MD 标记，且原内容有标记
        # 我们强制回退到原内容以确保全链路的可编译性
        confirmed_requirement = software_requirement
        
        if feedback_content:
            # 去除 Markdown 标记后的对比内容
            clean_feedback = re.sub(r'[#\*_\-\s]', '', feedback_content).strip()
            clean_original = re.sub(r'[#\*_\-\s]', '', software_requirement).strip()
            
            # 如果内容本质没变（只是丢了标记），或者回传内容异常变短，我们拒绝更新到 state
            if clean_feedback == clean_original:
                logger.info("Feedback content only differs by markers/whitespace. Preserving original software_requirement formatting.")
                confirmed_requirement = software_requirement
            elif len(feedback_content) < len(software_requirement) * 0.3:
                logger.warning("Feedback content is suspiciously short, preserving original.")
                confirmed_requirement = software_requirement
            else:
                logger.info("Feedback content has real changes, applying update while keeping original formatting as much as possible if needed.")
                confirmed_requirement = feedback_content
                
        logger.info(f"Requirement confirmed. Final length: {len(confirmed_requirement)}")

        return Command(
            update={
                "software_requirement": confirmed_requirement,
            },
            goto="prd_generate"
        )
    elif action == ResumeAction.EDIT:
        edited_requirement = feedback.get("content", software_requirement)
        logger.info(f"Requirement edited by user: {edited_requirement[:100]}...")

        return Command(
            update={
                "software_requirement": edited_requirement,
            },
            goto="prd_generate"
        )
    else:
        logger.info("Requirement cancelled by user")
        return Command(goto="__end__")
