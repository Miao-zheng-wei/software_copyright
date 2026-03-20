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
        "code_content": {
            "frontend_code": state.get("code_content", {}).get("frontend_extracted", ""),
            "backend_code": state.get("code_content", {}).get("backend_extracted", ""),
        },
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

    # 使用固定的default路径，与用户手册保持一致
    session_id = "default"
    output_dir = Path("save") / session_id / "materials"
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. 用户说明书 (Use Manual)
    use_manual_content = state.get("manual_content", "")
    use_manual_path = output_dir / "use_manual.md"
    use_manual_path.write_text(use_manual_content, encoding="utf-8")

    # 2. 源代码手册 (Code Manual)
    # 优先展示 Step 4 提取的 3000 行核心代码
    code_content = state.get("code_content", {})
    code_manual_content = "# 计算机软件著作权登记：源代码手册\n\n"
    code_manual_content += "## 1. 前端核心业务逻辑\n\n"
    code_manual_content += "```javascript\n"
    code_manual_content += code_content.get("frontend_extracted", "（暂无数据）")
    code_manual_content += "\n```\n\n---\n\n## 2. 后端核心业务逻辑\n\n"
    code_manual_content += "```python\n"
    code_manual_content += code_content.get("backend_extracted", "（暂无数据）")
    code_manual_content += "\n```"
    
    code_manual_path = output_dir / "code_manual.md"
    code_manual_path.write_text(code_manual_content, encoding="utf-8")

    # 3. 申请表 (Application Form) - 先创建一个占位 MD，后续 form_generate 节点会覆盖它
    application_form_path = output_dir / "application_form.md"
    if not application_form_path.exists():
        application_form_path.write_text("# 申请表正在生成中...", encoding="utf-8")

    message.content = "所有软著材料已整理并归档完成。"

    writer(
        {
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": {
                    "application_form_url": f"/save/{session_id}/materials/application_form.md",
                    "code_manual_url": f"/save/{session_id}/materials/code_manual.md",
                    "use_manual_url": f"/save/{session_id}/materials/use_manual.md",
                    "use_manual_content": use_manual_content, # 用于前端立即展示
                    "code_manual_content": code_manual_content,
                    "summary": "已生成申请表、代码手册和用户手册，所有文件已落盘。"
                },
                "type": "ARCHIVE_DONE",
            },
        }
    )

    return Command(
        update={
            "messages": [message],
            "application_form": str(application_form_path),
            "code_manual": str(code_manual_path),
            "use_manual": str(use_manual_path),
        },
        goto="form_generate",
    )
