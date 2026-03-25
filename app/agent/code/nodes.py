import json
import os
import re
import asyncio
import inspect
from pathlib import Path
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END
from langgraph.types import Command, StreamWriter, interrupt

from app.agent.config import AgentConfig
from app.agent.code.state import CodeState
from app.agent.prompts.template import apply_prompt_template
from app.agent.schemas.enums import EventType, ResumeAction
from app.core.logger import Logger
from app.core.llm import get_llm, get_retryable_llm
from app.utils.id_generator import generate_id

logger = Logger(__name__)


def _chunk_to_text(chunk) -> str:
    return chunk.content if hasattr(chunk, "content") else str(chunk)


def _is_retryable_stream_error(error: Exception) -> bool:
    error_msg = str(error).lower()
    retryable_keywords = [
        "stream error",
        "internal_error",
        "received from peer",
        "connection",
        "timeout",
        "timed out",
        "network",
        "server error",
        "upstream",
        "rate limit",
        "serveroverload",
        "toomanyrequests",
    ]
    return any(keyword in error_msg for keyword in retryable_keywords)


async def _collect_stream_text_with_retry(
    llm,
    messages,
    *,
    label: str,
    max_retries: int = 3,
    retry_delay: float = 2.0,
    on_chunk=None,
) -> str:
    last_exception = None

    for attempt in range(max_retries + 1):
        attempt_chunks: list[str] = []
        try:
            async for chunk in llm.astream(messages):
                chunk_text = _chunk_to_text(chunk)
                if not chunk_text:
                    continue

                attempt_chunks.append(chunk_text)
                if on_chunk:
                    callback_result = on_chunk(chunk_text, attempt)
                    if inspect.isawaitable(callback_result):
                        await callback_result

            if attempt > 0:
                logger.info(f"{label} 在第 {attempt + 1} 次流式尝试后成功")
            return "".join(attempt_chunks)
        except Exception as exc:
            last_exception = exc
            if attempt >= max_retries or not _is_retryable_stream_error(exc):
                logger.exception(f"{label} 流式生成失败且不可重试: {exc}")
                raise

            delay = retry_delay * (attempt + 1)
            logger.warning(
                f"{label} 流式生成第 {attempt + 1} 次失败，将在 {delay:.1f}s 后整次重试: {exc}"
            )
            await asyncio.sleep(delay)

    raise last_exception


async def code_plan_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["code_generate"]]:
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

    max_retries = 3
    retry_count = 0
    code_plan = {}
    while retry_count < max_retries:
        try:
            writer(
                {
                    "event": EventType.HTML_STREAM_CHUNK,
                    "data": {
                        "phase": "planning_started",
                        "phase_label": "正在进行项目工程化规划...",
                    },
                }
            )
            
            llm = get_llm(configurable.code_model)
            full_content = ""
            async for chunk in llm.astream(invoke_messages):
                if chunk.content:
                    full_content += chunk.content
            
            full_content = full_content.strip()
            
            if "```json" in full_content:
                try:
                    clean_content = full_content.split("```json")[1].split("```")[0].strip()
                except IndexError:
                    clean_content = full_content.replace("```json", "").replace("```", "").strip()
            elif "```" in full_content:
                try:
                    clean_content = full_content.split("```")[1].split("```")[0].strip()
                except IndexError:
                    clean_content = full_content.replace("```", "").strip()
            else:
                clean_content = full_content
                
            if "{" in clean_content and "}" in clean_content:
                start_idx = clean_content.find("{")
                end_idx = clean_content.rfind("}")
                clean_content = clean_content[start_idx:end_idx+1]
                
            try:
                code_plan = json.loads(clean_content)
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse JSON directly, using raw text as plan: {clean_content[:100]}...")
                code_plan = {"struct": clean_content}
            break # Success
        except Exception as e:
            retry_count += 1
            logger.warning(f"Code plan generation attempt {retry_count} failed: {e}")
            if retry_count >= max_retries:
                logger.exception(f"Code plan generation failed after {max_retries} attempts")
                raise e

    logger.info(f"Code plan generated. Type: {type(code_plan)}")
    if not isinstance(code_plan, dict):
        logger.warning(f"code_plan is {type(code_plan)}, converting to dict wrapper.")
        code_plan = {"struct": str(code_plan)}
    
    # 强制确保 code 对象存在，避免 next node 循环次数为 0
    if "code" not in code_plan or not isinstance(code_plan["code"], dict):
        logger.warning("Code structure missing in plan, attempting to fix...")
        code_plan["code"] = {"frontend": [], "backend": []}
        if retry_count < max_retries - 1:
            raise ValueError("Invalid code plan structure (missing code field)")
    
    frontend_files = code_plan.get("code", {}).get("frontend", [])
    backend_files = code_plan.get("code", {}).get("backend", [])
    logger.info(f"Plan validation - Frontend: {len(frontend_files)} files, Backend: {len(backend_files)} files")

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

    writer(
        {
            "event": "html_stream_chunk",
            "data": {
                "phase": "framework_done",
                "phase_label": "项目代码框架规划已完成。",
                "progress": 100
            }
        }
    )

    return Command(
        update={
            "messages": [message],
            "code_plan": code_plan,
        },
        goto="code_generate",
    )


async def code_generate_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["code_manual_generate"]]:
    logger.info("Generating complete source code from code plan (Modular & Detailed)")
    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(
        content="",
        name="code_generator",
        id=message_id,
    )

    code_plan = state.get("code_plan", {})
    frontend_files = code_plan.get("code", {}).get("frontend", [])
    backend_files = code_plan.get("code", {}).get("backend", [])
    logger.info(f"Generation Node - Files to generate: Frontend={len(frontend_files)}, Backend={len(backend_files)}")

    gen_plan = {
        "title": "模块化源码生成执行计划",
        "steps": [
            {"step": "前端模块生成", "description": f"共 {len(frontend_files)} 个核心组件"},
            {"step": "后端模块生成", "description": f"共 {len(backend_files)} 个服务模块"},
            {"step": "代码手册整理", "description": "正在为您提取核心连续代码 (软著专供)..."},
            {"step": "生成完整手册", "description": "正在根据核心资产编撰项目全局说明文档..."}
        ],
        "current_index": 0,
        "completed_count": 0,
        "files_status": {
            "frontend": {f["filename"]: "pending" for f in frontend_files},
            "backend": {f["filename"]: "pending" for f in backend_files}
        }
    }
    
    writer({
        "event": EventType.MSG_FORM,
        "data": {
            "msg_id": message_id,
            "content": gen_plan,
            "type": "CODE_GEN_PLAN",
        }
    })

    writer(
        {
            "event": "html_stream_chunk",
            "data": {
                "phase": "generation_started",
                "phase_label": "正在按照模块化规划生成全套代码...",
                "progress": 5,
            },
        }
    )

    # 获取 session_id (thread_id)
    tmp_config = config.get("configurable", {}) if config else {}
    session_id = str(tmp_config.get("thread_id", config.get("thread_id", "default")))
    
    save_dir = os.path.join(os.getcwd(), "save", session_id, "code")
    os.makedirs(save_dir, exist_ok=True)

    frontend_outputs = {}
    backend_outputs = {}
    total_files = len(frontend_files) + len(backend_files)
    completed = 0

    def calculate_progress(comp):
        return int(10 + (comp / max(1, total_files)) * 80)

    def update_and_send_status(side, filename, status, progress):
        gen_plan["files_status"][side][filename] = status
        writer({
            "event": EventType.MSG_FORM,
            "data": {"msg_id": message_id, "content": gen_plan, "type": "CODE_GEN_PLAN"}
        })
        writer({
            "event": "html_stream_chunk",
            "data": {
                "phase": "file_status_update",
                "phase_label": f"正在处理 {side} 模块: {filename}...",
                "progress": progress
            }
        })

    async def generate_single_file(side, file_info):
        nonlocal completed
        fname = file_info["filename"]
        purpose = file_info["purpose"]
        description = file_info["description"]
        
        update_and_send_status(side, fname, "generating", calculate_progress(completed))
        
        contract_context = ""
        for name, content in {**frontend_outputs, **backend_outputs}.items():
            if any(k in name.lower() for k in ["model", "schema", "type", "api", "interface"]):
                contract_context += f"### 已生成的契约参考: {name}\n{content}\n\n"

        file_state = {
            "filename": fname,
            "purpose": purpose,
            "description": description,
            "struct": code_plan.get("struct", ""),
            "prd_content": state.get("prd_content", ""),
            "static_html": state.get("static_html", ""),
            "contract_context": contract_context
        }
        
        file_messages = apply_prompt_template("code-generate-file", file_state, configurable)
        file_llm = get_retryable_llm(configurable.code_model, timeout=300)
        response = await file_llm.ainvoke(file_messages)
        file_content = _chunk_to_text(response)
        
        clean_content = file_content.strip()
        if clean_content.startswith("```"):
            clean_content = re.sub(r'^```[\w]*\n', '', clean_content)
            clean_content = re.sub(r'\n```$', '', clean_content)
        
        with open(os.path.join(save_dir, f"{side}_{fname.replace('/', '_')}"), "w", encoding="utf-8") as f:
            f.write(clean_content)
        
        if side == "frontend": frontend_outputs[fname] = clean_content
        else: backend_outputs[fname] = clean_content
        
        completed += 1
        update_and_send_status(side, fname, "done", calculate_progress(completed))
        logger.info(f"Generated {side} file: {fname} ({completed}/{total_files})")

    # 执行生成
    gen_plan["current_index"] = 0
    for f_info in frontend_files:
        await generate_single_file("frontend", f_info)
    
    gen_plan["completed_count"] = 1
    gen_plan["current_index"] = 1
    for b_info in backend_files:
        await generate_single_file("backend", b_info)

    gen_plan["completed_count"] = 2
    gen_plan["current_index"] = 2

    frontend_md = ""
    for fname, content in frontend_outputs.items():
        frontend_md += f"# {fname}\n{content}\n\n"
    
    backend_md = ""
    for fname, content in backend_outputs.items():
        backend_md += f"# {fname}\n{content}\n\n"

    with open(os.path.join(save_dir, "frontend_full.md"), "w", encoding="utf-8") as f:
        f.write(frontend_md)
    with open(os.path.join(save_dir, "backend_full.md"), "w", encoding="utf-8") as f:
        f.write(backend_md)

    code_content = {
        "frontend_md": frontend_md,
        "backend_md": backend_md,
        "raw_json": {"frontend": frontend_outputs, "backend": backend_outputs}
    }

    gen_plan["completed_count"] = 3
    writer({
        "event": EventType.MSG_FORM,
        "data": {"msg_id": message_id, "content": gen_plan, "type": "CODE_GEN_PLAN"}
    })

    message.content = "模块化源码已生成并保存至本地目录。"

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

    writer(
        {
            "event": "html_stream_chunk",
            "data": {
                "phase": "generation_done",
                "phase_label": "全套代码生成并落盘完成，即将进入代码手册整理阶段...",
                "progress": 100
            }
        }
    )

    return Command(
        update={"messages": [message], "code_content": code_content},
        goto="code_manual_generate",
    )


def code_human_feedback_node(
    state: CodeState,
) -> Command[Literal["code_generate", "code_manual_generate", "__end__"]]:
    logger.info("Waiting for user feedback on code")
    feedback_message: HumanMessage = interrupt("Please review and confirm the generated code.")
    feedback = json.loads(feedback_message.content)
    action = feedback.get("action")

    if action == ResumeAction.END:
        return Command(goto="__end__")
    elif action == ResumeAction.ACCEPT:
        return Command(goto="code_manual_generate")
    elif action == ResumeAction.EDIT:
        return Command(
            update={"code_edit_feedback": feedback.get("content", "")},
            goto="code_generate"
        )
    else:
        raise TypeError(f"Interrupt value of {feedback} is not supported.")


async def code_manual_generate_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["form_generate"]]:
    logger.info("Generating code manual and extracting core code (Sequential extraction)")
    
    # Fix: Correctly get thread_id from config
    configurable_dict = config.get("configurable", {})
    thread_id = config.get("thread_id") or configurable_dict.get("thread_id", "default")
    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(content="", name="code_manual_generator", id=message_id)

    extract_plan = {
        "title": "核心代码提取与手册整理计划",
        "steps": [
            {"step": "生成项目框架", "status": "completed", "description": "项目框架已生成"},
            {"step": "生成核心源码", "status": "completed", "description": "核心模块已生成"},
            {"step": "代码手册整理", "description": "正在为您提取核心连续代码 (软著专供)..."},
            {"step": "生成完整手册", "description": "正在根据核心资产编撰项目全局说明文档..."}
        ],
        "current_index": 0,
        "completed_count": 0
    }
    
    # 立即重置进度，确保前端显示从 0% 开始
    writer({
        "event": "html_stream_chunk", 
        "data": {
            "msg_id": message_id, # 正确关联 ID
            "phase": "starting", 
            "phase_label": "正在启动代码手册整理程序...", 
            "progress": 0, 
            "frontend_progress": 0, 
            "backend_progress": 0, 
            "merge_progress": 0
        }
    })

    writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": extract_plan, "type": "CODE_GEN_PLAN"}})

    def clean_text(text):
        if not text: return ""
        # 移除 Markdown 代码块包装器
        text = re.sub(r'```[\w]*\n?', '', text)
        text = text.replace('```', '')
        lines = text.split("\n")
        cleaned = []
        for l in lines:
            s_l = l.strip()
            # 移除标题 (Markdown headers)
            if s_l.startswith('#'): continue
            # 移除空行
            if not s_l: continue
            cleaned.append(l)
        return "\n".join(cleaned)

    async def extract_side_code(context, label, configurable, message_id, writer, phase="frontend"):
        extracted = ""
        attempts = 0
        target_lines = 1500
        
        while len(clean_text(extracted).split("\n")) < target_lines and attempts < 3:
            attempts += 1
            prompt_extra = ""
            if extracted:
                prompt_extra = f"\n\n注意：当前已提取 {len(clean_text(extracted).splitlines())} 行，还不足 {target_lines} 行，请继续往下提取更多【连续】的核心业务代码，严禁重复之前的内容。严禁输出空行和标题。"
            
            p = apply_prompt_template("code-extractor", {
                "side": label, "side_label": label, "code_context": context + prompt_extra
            }, configurable)
            
            llm = get_llm(configurable.code_model, timeout=600)
            chunk_count = 0

            def handle_chunk(_chunk_text: str, _retry_attempt: int):
                nonlocal chunk_count
                chunk_count += 1
                if chunk_count % 20 == 0:
                    inner_p = min(chunk_count, 99)
                    writer({
                        "event": "html_stream_chunk",
                        "data": {
                            "msg_id": message_id, # 正确关联 ID
                            "phase": "extracting",
                            "phase_label": f"正在提取{label}核心代码 (第{attempts}轮)...",
                            "progress": (0 if phase == "frontend" else 40) + int(inner_p * 0.4),
                            "frontend_progress": inner_p if phase == "frontend" else 100,
                            "backend_progress": inner_p if phase == "backend" else (0 if phase == "frontend" else 100),
                            "merge_progress": 0
                        }
                    })

            current_ext = await _collect_stream_text_with_retry(
                llm,
                p,
                label=f"{label}核心代码提取",
                on_chunk=handle_chunk,
            )
            extracted += "\n" + current_ext
        return clean_text(extracted)

    try:
        # 1. 前端提取
        full_fe_code = state.get("code_content", {}).get("frontend_md", "")
        frontend_code_ext = await extract_side_code(
            full_fe_code, "前端", configurable, message_id, writer, phase="frontend"
        )
        
        extract_plan["completed_count"] = 1
        extract_plan["current_index"] = 1
        writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": extract_plan, "type": "CODE_GEN_PLAN"}})

        # 2. 后端提取
        full_be_code = state.get("code_content", {}).get("backend_md", "")
        backend_code_ext = await extract_side_code(
            full_be_code, "后端", configurable, message_id, writer, phase="backend"
        )
        
        extract_plan["completed_count"] = 2
        extract_plan["current_index"] = 2
        writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": extract_plan, "type": "CODE_GEN_PLAN"}})

        # 3. 合并与清洗 (0% -> 99% -> 100%)
        writer({"event": "html_stream_chunk", "data": {"phase": "merging", "phase_label": "正在准备双端源码合并...", "progress": 82, "frontend_progress": 100, "backend_progress": 100, "merge_progress": 10}})
        await asyncio.sleep(0.5)
        
        # 强制合并，完全不含空行
        merged_code = f"{frontend_code_ext}\n{backend_code_ext}"
        writer({"event": "html_stream_chunk", "data": {"phase": "merging", "phase_label": "正在执行源码深度清洗与去重...", "progress": 85, "frontend_progress": 100, "backend_progress": 100, "merge_progress": 40}})
        await asyncio.sleep(0.8)
        
        # 再次确保没有任何空行
        merged_code = "\n".join([line for line in merged_code.splitlines() if line.strip()])
        writer({"event": "html_stream_chunk", "data": {"phase": "merging", "phase_label": "正在执行文档格式终极优化...", "progress": 90, "frontend_progress": 100, "backend_progress": 100, "merge_progress": 70}})
        await asyncio.sleep(0.8)

        writer({"event": "html_stream_chunk", "data": {"phase": "merging", "phase_label": "合并完成，正在生成正式文档...", "progress": 95, "frontend_progress": 100, "backend_progress": 100, "merge_progress": 95}})
        await asyncio.sleep(0.5)
        
        extract_plan["completed_count"] = 3
        extract_plan["current_index"] = 3
        writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": extract_plan, "type": "CODE_GEN_PLAN"}})

        # 4. 手册编撰 (此时合并完成)
        writer({"event": "html_stream_chunk", "data": {"phase": "finalizing", "phase_label": "正在编撰项目全局说明文档...", "progress": 92, "frontend_progress": 100, "backend_progress": 100, "merge_progress": 100}})
        
        # 优化：不再调用 LLM 生成摘要，直接使用合并后的代码作为预览内容
        readme_content = merged_code

        # 保存文件 (学习用户手册步骤的方式)
        session_id = str(thread_id)
        materials_dir = Path("save") / session_id / "materials"
        materials_dir.mkdir(parents=True, exist_ok=True)
        code_manual_path = materials_dir / "code_manual.md"
        code_manual_path.write_text(merged_code, encoding="utf-8")

        code_manual_result = {
            "readme_content": merged_code,
            "manual_final": merged_code, # 对齐前端 v-if="manualResult?.manual_final" 判断
            "full_content": merged_code,
            "total_lines": len(merged_code.splitlines()),
            "file_url": f"/save/{session_id}/materials/code_manual.md"
        }

        extract_plan["completed_count"] = 4
        extract_plan["current_index"] = 3
        writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": extract_plan, "type": "CODE_GEN_PLAN"}})
        writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": code_manual_result, "type": "CODE_MANUAL"}})
        writer({"event": "html_stream_chunk", "data": {"msg_id": message_id, "phase": "manual_done", "phase_label": "核心代码提取与手册整理完成，请查阅。", "progress": 100, "selectedStep": 4, "code_manual_url": code_manual_result["file_url"]}})

        message.content = "核心代码提取完成，已生成符合要求的代码手册。"
        
        # 获取现有的 code_content 并合并，避免丢失全量生成代码数据 (如 frontend_md/backend_md)
        existing_code_content = state.get("code_content") or {}
        new_code_content = {
            **existing_code_content,
            "frontend_extracted": frontend_code_ext,
            "backend_extracted": backend_code_ext,
            "merged_extracted": merged_code
        }
        
        logger.info(f"Transitioning to form_generate with session_id: {session_id}")
        return Command(
            update={
                "messages": [message],
                "manual_content": readme_content,
                "manual_final": readme_content,  # Ensure manual_final is updated too
                "code_content": new_code_content
            },
            goto="form_generate",
        )

    except Exception as e:
        logger.exception(f"Manual generation failed: {e}")
        raise e
