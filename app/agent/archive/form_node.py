import json
import os
import re
from pathlib import Path
from typing import Literal

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter
from langgraph.graph import END

from app.agent.config import AgentConfig
from app.agent.code.state import CodeState
from app.agent.prompts.template import apply_prompt_template
from app.agent.schemas.enums import EventType
from app.core.logger import Logger
from app.core.llm import get_llm
from app.utils.id_generator import generate_id

logger = Logger(__name__)

async def form_generate_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["__end__"]]:
    logger.info("Synthesizing Software Copyright Application Form data")
    logger.info(f"Current state keys: {list(state.keys())}")
    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(content="", name="form_synthesizer", id=message_id)

    extract_plan = {
        "title": "软著登记申请表智能合成计划",
        "steps": [
            {"step": "合成申请信息", "status": "in-progress", "description": "正在根据源码与文档提取申报字段..."},
            {"step": "转换申报格式", "description": "正在根据提取信息合成标准化 MD 申报文件..."}
        ],
        "current_index": 0,
        "completed_count": 0
    }
    
    writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": extract_plan, "type": "CODE_GEN_PLAN"}})

    writer({
        "event": "html_stream_chunk",
        "data": {
            "phase": "form_generation_started",
            "phase_label": "正在根据项目源码与文档合成申请表单...",
            "step": "生成申请表",
            "progress": 0,
            "selectedStep": 3
        }
    })

    # 准备上下文信息
    # 提取代码元数据 (使用 Step 2 生成的全量代码进行统计，而非 Step 4 提取后的 3000 行)
    code_content = state.get("code_content", {})
    
    # 获取全量生成代码 (frontend_md/backend_md 包含所有生成文件的全内容)
    full_fe_code = code_content.get("frontend_md", "")
    full_be_code = code_content.get("backend_md", "")
    
    # 统计总行数 (空行通常在全量代码中也该计入，或者根据需求过滤)
    total_lines = len(full_fe_code.splitlines()) + len(full_be_code.splitlines())
    
    # 提取语言信息
    languages = set()
    if full_fe_code: languages.add("JavaScript/Vue/HTML/CSS")
    if full_be_code: languages.add("Python/Go/SQL")
    
    form_context = {
        "prd_content": state.get("prd_content", ""),
        "manual_final": state.get("manual_final", ""),
        "programming_language": ", ".join(languages) or "JavaScript, Python",
        "total_lines": f"{total_lines} 行",
        "code_summary": "包含核心业务逻辑、接口实现、数据模型定义及前端交互控制逻辑。"
    }

    invoke_messages = apply_prompt_template("form-synthesis", form_context, configurable)

    try:
        llm = get_llm(configurable.coordinator_model)
        full_response = ""
        async for chunk in llm.astream(invoke_messages):
            if chunk.content:
                full_response += chunk.content
                # 实时发送流式内容到前端预览区
                writer({
                    "event": "form_chunk",
                    "data": {
                        "content": chunk.content
                    }
                })
        
        # 解析 JSON
        clean_content = full_response.strip()
        json_content = ""
        if "```json" in clean_content:
            json_content = clean_content.split("```json")[1].split("```")[0].strip()
        elif "```" in clean_content:
            json_content = clean_content.split("```")[1].split("```")[0].strip()
        else:
            # 如果没找到代码块，尝试寻找最后一个 { ... }
            last_brace = clean_content.rfind("{")
            if last_brace != -1:
                json_content = clean_content[last_brace:].strip()
            else:
                json_content = clean_content
        
        try:
            form_data = json.loads(json_content)
            # 强制著作权人为空
            form_data["著作权人"] = ""
        except json.JSONDecodeError:
            logger.error(f"Failed to parse form JSON: {json_content}")
            # 回退逻辑：尝试从 Markdown 提取或设置错误状态
            form_data = {"error": "解析失败", "raw": json_content}

        extract_plan["completed_count"] = 1
        extract_plan["current_index"] = 1
        writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": extract_plan, "type": "CODE_GEN_PLAN"}})

        writer({
            "event": "html_stream_chunk",
            "data": {
                "phase": "form_generation_done",
                "phase_label": "申报申请表信息已合成完成。",
                "progress": 70,
                "selectedStep": 5
            }
        })

        # 保存为 MD 文本
        # 处理 session_id 路径
        # thread_id might be in top-level config or in configurable
        session_id = str(config.get("thread_id") or config.get("configurable", {}).get("thread_id", "default"))
        logger.info(f"Form Generation: Using session_id={session_id}")
        materials_dir = Path("save") / session_id / "materials"
        materials_dir.mkdir(parents=True, exist_ok=True)
        form_md_path = materials_dir / "application_form.md"
        
        form_text = "# 计算机软件著作权登记申请表\n\n"
        form_text += "> [!IMPORTANT]\n"
        form_text += "> 以下信息由 AI 根据项目源码自动合成，著作权人已按照规定留空，请在收稿后自行通过 Word 或纸质件补全。\n\n"
        
        form_text += "| 项目名称 | 内容详情 |\n"
        form_text += "| :--- | :--- |\n"
        for k, v in form_data.items():
            if k == "著作权人":
                form_text += f"| **{k}** | *[请通过离线文档补全]* |\n"
            else:
                form_text += f"| **{k}** | {v} |\n"
        
        form_text += "\n\n--- \n*生成的材料仅供参考，请以中国版权保护中心官方要求为准。*"
        form_md_path.write_text(form_text, encoding="utf-8")

        extract_plan["completed_count"] = 2
        extract_plan["steps"][1]["status"] = "completed"
        writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": extract_plan, "type": "CODE_GEN_PLAN"}})

        writer({
            "event": "html_stream_chunk",
            "data": {
                "msg_id": message_id,
                "phase": "form_generation_final",
                "phase_label": "申报申请表已成功导出为 MD 格式。",
                "progress": 100,
                "selectedStep": 5
            }
        })

        writer({
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": form_data,
                "type": "FORM_DATA",
                "file_url": f"/save/{session_id}/materials/application_form.md"
            }
        })

        message.content = "申报申请表信息已成功合成，请查阅下方表单明细。"
        
        return Command(
            update={
                "messages": [message],
                "application_form_data": form_data,
                "application_form_md": form_text
            },
            goto=END
        )

    except Exception as e:
        logger.exception(f"Form synthesis failed: {e}")
        raise e
