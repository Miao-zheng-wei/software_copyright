import os
from pathlib import Path
from typing import Literal

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter

from app.backend.agent.config import AgentConfig
from app.backend.agent.archive.state import ArchiveState
from app.backend.agent.prompt.template import apply_prompt_template
from app.backend.agent.schemas.enums import EventType
from app.backend.core.logger import Logger
from app.backend.models.llm_provider import get_llm
from app.backend.utils.id_generator import generate_id

logger = Logger(__name__)


async def archive_node(
    state: ArchiveState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["__end__"]]:
    logger.info("Archiving documents and generating application materials")
    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(
        content="",
        name="archiver",
        id=message_id,
    )

    writer(
        {
            "event": EventType.MSG_CHUNK,
            "data": {
                "msg_id": generate_id(),
                "session_id": generate_id(),
                "content": "正在整理软著申请材料...",
                "end": True,
            },
        }
    )

    archive_state = {
        "prd_content": state.get("prd_content", ""),
        "manual_content": state.get("manual_content", ""),
        "img_description": state.get("img_description", ""),
        "code_content": state.get("code_content", {}),
        "readme_content": state.get("readme_content", ""),
    }

    invoke_messages = apply_prompt_template("archive", archive_state, configurable)

    try:
        llm = get_llm(configurable.archive_model)
        response = await llm.ainvoke(invoke_messages)
        archive_result = response.content
    except Exception as e:
        logger.exception(f"Archive failed: {e}")
        raise e

    logger.info("Archive completed")

    output_dir = Path(configurable.output_base_dir) / "materials"
    output_dir.mkdir(parents=True, exist_ok=True)

    application_form_path = output_dir / "application_form.docx"
    code_manual_path = output_dir / "code_manual.docx"
    use_manual_path = output_dir / "use_manual.docx"

    application_form_path.write_text(archive_result, encoding="utf-8")
    code_manual_path.write_text(archive_result, encoding="utf-8")
    use_manual_path.write_text(archive_result, encoding="utf-8")

    message.content = "软著申请材料已生成"

    return Command(
        update={
            "messages": [message],
            "application_form": str(application_form_path),
            "code_manual": str(code_manual_path),
            "use_manual": str(use_manual_path),
        },
        goto="__end__",
    )
