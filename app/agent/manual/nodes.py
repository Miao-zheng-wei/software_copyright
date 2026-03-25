import json
import re
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter, interrupt

from app.agent.config import AgentConfig
from app.agent.manual.state import ManualState, ManualStructuredOutput
from app.agent.prompts.template import apply_prompt_template
from app.agent.schemas.enums import EventType, ResumeAction
from app.core.logger import Logger
from app.core.llm import get_llm
from app.utils.id_generator import generate_id
from app.utils.prototype_html import repair_prototype_html

logger = Logger(__name__)


async def manual_generate_node(
    state: ManualState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["manual_human_feedback"]]:
    logger.info("Generating user manual from PRD content")
    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    
    manual_state = {
        "prd_content": state.get("prd_content", ""),
        "manual_edit_feedback": state.get("manual_edit_feedback", ""),
        "manual_content": state.get("manual_content", ""),
    }

    logger.info("Manual生成 - 准备渲染提示词模板")
    invoke_messages = apply_prompt_template("manual", manual_state, configurable)
    
    llm = get_llm(configurable.manual_model, timeout=300)
    
    full_content = ""
    logger.info(f"Manual生成 - 开始流式接收响应")

    in_manual_tag = False
    in_images_tag = False
    images_buffer = ""          # 实时缓冲 <images> 内容
    imgs_already_pushed = False  # 是否已经向前端推送过 imgs_parsed 事件

    try:
        async for chunk in llm.astream(invoke_messages):
            chunk_content = chunk.content if hasattr(chunk, 'content') else str(chunk)
            if chunk_content:
                full_content += chunk_content

                # ── 实时监听 <images> 标签，一旦闭合立即推送图像描述 ──
                if not in_images_tag and not imgs_already_pushed:
                    if "<images>" in full_content:
                        in_images_tag = True
                        tag_idx = full_content.find("<images>")
                        # 把 <images> 之后到当前 chunk 结尾的内容写入 buffer
                        images_buffer = full_content[tag_idx + 8:]
                elif in_images_tag and not imgs_already_pushed:
                    if "</images>" in chunk_content:
                        # 把 </images> 之前的部分追加到 buffer
                        images_buffer += chunk_content.split("</images>", 1)[0]
                        in_images_tag = False
                        # 尝试实时解析并向前端推送
                        try:
                            images_data = json.loads(images_buffer.strip())
                            parsed_descs = [
                                item.get("description", "")
                                for item in images_data
                                if item.get("description")
                            ]
                            if parsed_descs:
                                writer({
                                    "event": "imgs_parsed",
                                    "data": {
                                        "msg_id": message_id,
                                        "img_descriptions": parsed_descs,
                                    }
                                })
                                imgs_already_pushed = True
                                logger.info(f"imgs_parsed 实时推送成功: {len(parsed_descs)} 条")
                        except Exception as parse_err:
                            logger.warning(f"imgs_parsed 实时解析失败: {parse_err}")
                    else:
                        images_buffer += chunk_content

                # ── 精确处理 <manual> 标签，过滤正文之外的内容 ──
                if not in_manual_tag:
                    if "<manual>" in full_content:
                        tag_start_idx = full_content.find("<manual>")
                        in_manual_tag = True
                        visible_content = full_content[tag_start_idx + 8:]
                        if visible_content:
                            writer({
                                "event": EventType.MSG_CHUNK,
                                "data": {"msg_id": message_id, "content": visible_content},
                            })
                else:
                    if "</manual>" in chunk_content:
                        clean_chunk = chunk_content.split("</manual>", 1)[0]
                        if clean_chunk:
                            writer({
                                "event": EventType.MSG_CHUNK,
                                "data": {"msg_id": message_id, "content": clean_chunk},
                            })
                        in_manual_tag = False
                    else:
                        writer({
                            "event": EventType.MSG_CHUNK,
                            "data": {"msg_id": message_id, "content": chunk_content},
                        })
    except Exception as e:
        logger.error(f"Streaming manual generation failed: {str(e)}")
        if not full_content:
            raise e

    # 分解内容：提取 <manual> 和 <images> 标签
    manual_content = ""
    img_descriptions = []
    
    images_json_match = re.search(r'<images>(.*?)</images>', full_content, re.DOTALL)
    if not images_json_match:
         images_json_match = re.search(r'\[\s*\{.*\}\s*\]', full_content, re.DOTALL)

    manual_match = re.search(r'<manual>(.*?)</manual>', full_content, re.DOTALL)

    if manual_match:
        manual_content = manual_match.group(1).strip()
    else:
        # Fallback 兼容逻辑
        images_match = re.search(r'### IMAGE_DEFINITIONS\s*(.*)', full_content, re.DOTALL)
        if images_match:
            manual_content = full_content[:images_match.start()].strip()
        else:
            manual_content = full_content
            
    # 无条件强力清除混入正文的 JSON block，防止大模型抽风把 JSON 塞到 manual 标签里
    if images_json_match:
        manual_content = manual_content.replace(images_json_match.group(0), "").strip()
        
    # 终极后备保底手段：如果大模型死也不听指令，直接在正文里面夹杂了 [ {"id"...} ] 的 JSON 数组
    manual_content = re.sub(r'\[\s*\{\s*"id(?:.*?)\s*\]\s*$', '', manual_content, flags=re.DOTALL).strip()
    manual_content = re.sub(r'\[\s*\{\s*"id(?:.*?)\s*\](?=\s*$|\s*</manual>)', '', manual_content, flags=re.DOTALL).strip()
    
    if images_json_match:
        try:
            raw_json = images_json_match.group(1) if images_json_match.lastindex else images_json_match.group(0)
            images_data = json.loads(raw_json)
            img_descriptions = [item.get("description", "") for item in images_data if item.get("description")]
        except:
            logger.warning("Failed to parse image definitions JSON")

    if not img_descriptions:
        # 更加宽松的正则，捕获各种括号包裹的 IMG_n 或 图n / 图片n
        img_masks = re.findall(r'[\{\[<\(]?(?:IMG|图|图片)_?\s?\d+[\}\]>\)]?', manual_content, re.IGNORECASE)
        img_descriptions = [f"图片 {i+1}" for i, _ in enumerate(img_masks)]

    logger.info(f"Manual processed. Content Length: {len(manual_content)}, Images: {len(img_descriptions)}")

    return Command(
        update={
            "manual_content": manual_content,
            "img_descriptions": img_descriptions,
        },
        goto="manual_human_feedback",
    )


def manual_human_feedback_node(
    state: ManualState,
    writer: StreamWriter,
) -> Command[Literal["manual_generate", "manual_html_generate", "__end__"]]:
    logger.info("Waiting for user feedback on Manual")

    manual_content = state.get("manual_content", "")
    img_descriptions = state.get("img_descriptions", [])
    message_id = generate_id()
    
    writer({
        "event": EventType.MSG_FORM,
        "data": {
            "msg_id": message_id,
            "content": manual_content,
            "type": "MANUAL",
            "image_mask_count": len(img_descriptions),
            "img_descriptions": img_descriptions,
            "interrupt": True,
        },
    })

    while True:
        feedback_message: HumanMessage = interrupt("Please review and confirm the Manual.")
        feedback = json.loads(feedback_message.content)
        action = feedback.get("action")
        
        logger.info(f"manual_human_feedback_node received action: {action}")

        if action == ResumeAction.END:
            logger.info("Manual cancelled by user")
            return Command(goto="__end__")
        elif action == ResumeAction.ACCEPT or action == ResumeAction.APPROVE:
            logger.info("Manual accepted by user, proceeding to HTML generation")
            return Command(
                goto="manual_html_generate"
            )
        elif action == ResumeAction.EDIT or action == ResumeAction.REJECT:
            logger.info("User requested Manual edit - will generate new version")
            edit_content = feedback.get("content", "")
            return Command(
                update={
                    "manual_edit_feedback": edit_content,
                },
                goto="manual_generate"
            )
        else:
            raise TypeError(
                f"Interrupt value of {feedback} is not supported for Manual stage."
            )


async def manual_html_generate_node(
    state: ManualState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["manual_img_upload"]]:
    """根据使用说明书和图片描述生成待截图的软件原型，采用 Plan-and-Solve 策略。"""
    from pathlib import Path
    from app.core.llm import get_retryable_llm

    logger.info("Generating high-fidelity software prototype (plan-and-solve)")
    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(
        content="软件原型项目已生成，请在右侧查看并进行模拟操作截图。",
        name="html_generator",
        id=message_id,
    )

    img_descs = state.get("img_descriptions", [])
    img_description_str = "\n".join([f"- {{IMG_{i+1}}}: {desc}" for i, desc in enumerate(img_descs)])
    manual_content = state.get("manual_content", "")
    static_html = ""

    # ─────────────────────────────────────────────
    # Phase 1: PLAN
    # ─────────────────────────────────────────────
    logger.info("Phase 1/2: Planner generating skeleton...")
    writer({"event": "html_stream_chunk", "data": {
        "content": "", "msg_id": message_id,
        "phase_label": "正在规划原型结构 (Plan)..."
    }})

    plan_state = {"manual_content": manual_content, "img_description": img_description_str, "messages": []}
    plan_messages = apply_prompt_template("manual-html-planner", plan_state, configurable)

    steps = []
    global_skeleton = ""
    design_system = ""

    try:
        planner_llm = get_retryable_llm(configurable.manual_model, timeout=360, max_tokens=8192)
        plan_raw = ""
        async for chunk in planner_llm.astream(plan_messages):
            plan_raw += chunk.content if hasattr(chunk, "content") else str(chunk)

        # 提取 JSON（兼容被 ```json 包裹的情况）
        json_block = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', plan_raw)
        plan_json_str = json_block.group(1) if json_block else plan_raw.strip()
        
        # 记录原始 JSON 长度用于调试
        logger.info(f"Planner raw output length: {len(plan_raw)}, extracted JSON length: {len(plan_json_str)}")
        
        # 尝试修复常见的 JSON 格式问题
        try:
            plan_data = json.loads(plan_json_str)
            logger.info("JSON parsed successfully on first attempt")
        except json.JSONDecodeError as e:
            logger.warning(f"JSON parse error: {e}, attempting to fix...")
            logger.debug(f"Problematic JSON (first 500 chars): {plan_json_str[:500]}...")
            
            # 尝试去除首尾可能的无关字符
            plan_json_str = plan_json_str.strip()
            
            # 尝试修复未终止的字符串
            if 'Unterminated string' in str(e) or 'Invalid control character' in str(e):
                logger.info("Attempting to fix unterminated string...")
                # 查找最后一个未闭合的引号
                quote_positions = []
                in_string = False
                escape = False
                for i, char in enumerate(plan_json_str):
                    if escape:
                        escape = False
                    elif char == '\\':
                        escape = True
                    elif char == '"':
                        in_string = not in_string
                        quote_positions.append(i)
                
                logger.debug(f"Quote positions count: {len(quote_positions)}, in_string at end: {in_string}")
                
                if in_string and quote_positions:
                    # 尝试在最后一个引号后添加闭合引号
                    last_quote = quote_positions[-1]
                    if last_quote < len(plan_json_str) - 1:
                        # 检查最后一个引号后是否有其他字符
                        trailing_chars = plan_json_str[last_quote+1:].strip()
                        if trailing_chars and not trailing_chars.startswith('}') and not trailing_chars.startswith(']'):
                            # 如果有其他字符，尝试在末尾添加闭合引号
                            plan_json_str = plan_json_str + '"'
                            logger.info("Added closing quote to fix unterminated string")
                elif in_string:
                    # 如果没有找到引号位置但仍在字符串中，直接在末尾添加引号
                    plan_json_str = plan_json_str + '"'
                    logger.info("Added closing quote at end of JSON")
            
            # 尝试修复其他常见问题：去除末尾的逗号
            plan_json_str = re.sub(r',(\s*[}\]])', r'\1', plan_json_str)
            
            # 尝试修复控制字符
            plan_json_str = re.sub(r'[\x00-\x1F\x7F]', '', plan_json_str)
            
            # 再次尝试解析
            try:
                plan_data = json.loads(plan_json_str)
                logger.info("JSON parsed successfully after fix attempts")
            except json.JSONDecodeError as e2:
                logger.error(f"JSON decode failed even after fix: {e2}")
                logger.error(f"Failed JSON content (first 1000 chars): {plan_json_str[:1000]}")
                # 保存失败的 JSON 到文件以便调试
                try:
                    from pathlib import Path
                    debug_dir = Path("logs") / "debug"
                    debug_dir.mkdir(parents=True, exist_ok=True)
                    debug_file = debug_dir / f"failed_plan_json_{generate_id()}.txt"
                    debug_file.write_text(plan_json_str, encoding="utf-8")
                    logger.info(f"Saved failed JSON to {debug_file}")
                except Exception as save_err:
                    logger.error(f"Failed to save debug file: {save_err}")
                raise

        steps = plan_data.get("steps", [])
        global_skeleton = plan_data.get("global_skeleton", "")
        design_system = plan_data.get("design_system", "")
        title = plan_data.get("title", "软件原型")

        logger.info(f"Plan OK: '{title}', {len(steps)} steps")
        # 发送完整的 plan 数据给前端（专负事件而不是内嵌在 html_stream_chunk 中）
        writer({"event": "html_plan_ready", "data": plan_data})
        writer({"event": "html_stream_chunk", "data": {
            "content": "",
            "msg_id": message_id,
            "phase": "planning_done",
            "phase_label": f"规划完成：{len(steps)} 个功能区块，开始逐步填充..."
        }})

    except Exception as e:
        logger.exception(f"Planner failed ({e}), falling back to single-shot mode")
        steps = []
        global_skeleton = ""

    # ─────────────────────────────────────────────
    # Phase 2: SOLVE (iterate over steps)
    # ─────────────────────────────────────────────
    if steps and global_skeleton:
        static_html = global_skeleton
        reference_code = ""

        for i, step in enumerate(steps):
            step_num = i + 1
            step_name = step.get("step", f"区块{step_num}")
            step_desc = step.get("description", "")
            step_skeleton = step.get("skeleton", "")

            logger.info(f"Solving step {step_num}/{len(steps)}: {step_name}")
            writer({"event": "html_stream_chunk", "data": {
                "content": f"\n<!-- ▶ 正在填充: [{step_num}/{len(steps)}] {step_name} -->\n",
                "msg_id": message_id,
                "phase": "solving",
                "phase_label": f"正在生成区块 [{step_num}/{len(steps)}]: {step_name}"
            }})


            solver_state = {
                "design_system": design_system,
                "reference_code": reference_code or "（首个区块，请自行建立设计规范，后续区块将严格对齐此风格）",
                "step_name": step_name,
                "step_description": step_desc,
                "step_skeleton": step_skeleton,
                "img_description": img_description_str,
                "messages": [],
            }
            solver_messages = apply_prompt_template("manual-html-solver", solver_state, configurable)

            try:
                solver_llm = get_retryable_llm(configurable.manual_model, timeout=300, max_tokens=32768)
                step_raw = ""
                async for chunk in solver_llm.astream(solver_messages):
                    c = chunk.content if hasattr(chunk, "content") else str(chunk)
                    step_raw += c
                    writer({"event": "html_stream_chunk", "data": {
                        "content": c.replace("```html", "").replace("```", ""),
                        "msg_id": message_id
                    }})

                # 提取代码块内容
                html_blk = re.search(r'```(?:html)?\s*([\s\S]*?)(?:```|$)', step_raw, re.IGNORECASE)
                step_html = html_blk.group(1).strip() if html_blk else step_raw.strip()

                placeholder = f"<!-- STEP_{step_num}_CONTENT -->"
                if placeholder in static_html:
                    static_html = static_html.replace(placeholder, step_html)
                else:
                    static_html = static_html.replace("</body>", f"\n{step_html}\n</body>")

                if i == 0:
                    reference_code = step_html[:3000]  # 以第一步为设计风格参考

                logger.info(f"Step {step_num} OK, len={len(step_html)}")
                # 通知前端这个区块已完成
                writer({"event": "html_stream_chunk", "data": {
                    "content": "",
                    "msg_id": message_id,
                    "phase": "step_done",
                    "phase_label": f"区块 [{step_num}/{len(steps)}] {step_name} 已完成",
                    "step_index": i,
                    "steps_completed": step_num,
                }})

            except Exception as e:
                logger.exception(f"Solver error @ step {step_num}: {e}")
                placeholder = f"<!-- STEP_{step_num}_CONTENT -->"
                static_html = static_html.replace(
                    placeholder,
                    f'<div style="padding:16px;color:#dc2626;background:#fef2f2;border-radius:8px">区块 [{step_name}] 生成失败: {e}</div>'
                )

        # 清理所有残留占位符
        static_html = re.sub(r'<!-- STEP_\d+_CONTENT -->', '', static_html)

    else:
        # ── Fallback: 单次全量生成 ──
        logger.info("Fallback: single-shot HTML generation")
        writer({"event": "html_stream_chunk", "data": {
            "content": "", "msg_id": message_id, "phase_label": "规划失败，使用单次全量生成..."
        }})

        html_state = {"manual_content": manual_content, "img_description": img_description_str}
        invoke_messages = apply_prompt_template("manual-html", html_state, configurable)
        llm = get_retryable_llm(configurable.manual_model, timeout=600, max_tokens=164000)

        raw = ""
        async for chunk in llm.astream(invoke_messages):
            c = chunk.content if hasattr(chunk, "content") else str(chunk)
            raw += c
            writer({"event": "html_stream_chunk", "data": {
                "content": c.replace("```html", "").replace("```", ""),
                "msg_id": message_id
            }})

        html_blk = re.search(r'```(?:html)?\s*([\s\S]*?)(?:```|$)', raw, re.IGNORECASE)
        static_html = html_blk.group(1).strip() if html_blk else re.sub(r'^```html?\s*\n', '', raw, flags=re.IGNORECASE).strip()
        static_html = re.sub(r'\s*```$', '', static_html).strip()

    static_html = repair_prototype_html(static_html)
    logger.info(f"HTML generation complete, total length: {len(static_html)}")
    message.content = "静态预览页面已生成"

    save_dir = Path("save") / "html"
    save_dir.mkdir(parents=True, exist_ok=True)
    html_file_path = save_dir / f"{message_id}.html"
    html_file_path.write_text(static_html, encoding="utf-8")
    logger.info(f"HTML saved: {html_file_path.absolute()}")

    writer({"event": EventType.MSG_FORM, "data": {
        "msg_id": message_id,
        "content": static_html,
        "file_id": message_id,
        "type": "HTML_PREVIEW",
    }})

    return Command(
        update={"messages": [message], "static_html": static_html, "html_file_id": message_id},
        goto="manual_img_upload",
    )




async def manual_img_upload_node(
    state: ManualState,
    config: RunnableConfig,
    writer: StreamWriter,
) -> Command[Literal["code_plan", "__end__"]]:
    from pathlib import Path
    import os
    
    # 获取当前 session_id
    session_id = config.get("configurable", {}).get("thread_id", "default")
    logger.info(f"Manual image upload stage for session: {session_id}")

    message_id = generate_id()
    writer({
        "event": EventType.MSG_FORM,
        "data": {
            "msg_id": message_id,
            "content": "请上传使用说明书所需的截图（每处 [IMAGE_MASK] 将被替换为一张上传的图片）：",
            "type": "IMAGE_UPLOAD",
            "interrupt": True,
        },
    })

    upload_result: HumanMessage = interrupt("Please upload images for the manual. Each [IMAGE_MASK] should be replaced with an uploaded image.")

    try:
        data = json.loads(upload_result.content)
        # 如果是从 /api/prd/feedback 或类似的接口来的，内容可能在 data['content'] 中
        content_container = data
        if isinstance(data, dict) and "content" in data:
            content_container = data["content"]
            if isinstance(content_container, str) and content_container.startswith(("{", "[")):
                try:
                    content_container = json.loads(content_container)
                except:
                    pass
        
        # 统一尝试从字典中获取 images, image_urls 或 urls
        if isinstance(content_container, dict):
            uploaded_images = content_container.get("images") or \
                              content_container.get("image_urls") or \
                              content_container.get("urls") or []
        elif isinstance(content_container, list):
            uploaded_images = content_container
        else:
            uploaded_images = []
            
        # 如果是列表，转换为字典格式以便后续排序处理
        if isinstance(uploaded_images, list):
            uploaded_images = {f"IMG{i+1}": url for i, url in enumerate(uploaded_images)}
            
    except Exception as e:
        logger.warning(f"Failed to parse upload result JSON: {e}")
        content = upload_result.content
        uploaded_images = {}
        # 尝试正则捕获 Markdown 格式的链接：![IMG1](path) 或 [IMG1](path)
        image_pattern = r'!?\[(?:IMG|图|图片)_?(\d+)\]\(([^)]+)\)'
        matches = re.findall(image_pattern, content, re.IGNORECASE)
        for idx, path in matches:
            uploaded_images[f"IMG{idx}"] = path
        
        if not uploaded_images:
            # 暴力尝试提取任何看起来像 URL 或路径的内容 (仅作为最后的 fallback)
            all_urls = re.findall(r'https?://[^\s\)]+|/static/save/[^\s\)]+', content)
            if all_urls:
                uploaded_images = {f"IMG{i+1}": url for i, url in enumerate(all_urls)}


    # --- 自动寻回逻辑（防止前端数据丢失） ---
    if not uploaded_images:
        task_dir = Path("save") / session_id
        if task_dir.exists() and task_dir.is_dir():
            extensions = ['*.jpg', '*.jpeg', '*.png', '*.webp']
            found_files = []
            for ext in extensions:
                found_files.extend(list(task_dir.glob(ext, case_sensitive=False)))
            
            found_files.sort(key=lambda x: os.path.getmtime(x))
            if found_files:
                logger.info(f"AUTO-RECOVERY: Found {len(found_files)} images in {task_dir}")
                uploaded_images = {f"IMG{i+1}": f"/static/save/{session_id}/{f.name}" for i, f in enumerate(found_files)}

    # 获取原始说明书内容 - 优先从 state 获取，因为它代表了进入该节点时的“真相”
    manual_final = state.get("manual_content", "")
    
    # 尝试从上传反馈中提取用户可能修改过的最新内容
    try:
        data = json.loads(upload_result.content)
        # 核心逻辑：只有当反馈中包含明确的 content 字段，且该内容不是 pure images JSON 时，才更新 manual_final
        if isinstance(data, dict) and "content" in data and isinstance(data["content"], str):
            feedback_content = data["content"]
            
            # 增加一层预防：如果反馈内容看起来像是一个纯图片列表 JSON，则绝对不能作为说明书内容
            is_pure_images_json = False
            if feedback_content.strip().startswith(("{", "[")):
                try:
                    inner_data = json.loads(feedback_content)
                    if isinstance(inner_data, dict) and ("images" in inner_data or "image_urls" in inner_data):
                        is_pure_images_json = True
                except:
                    pass
            
            if not is_pure_images_json:
                # 数据保卫逻辑：对比去标记后的纯文本内容
                clean_feedback = re.sub(r'[#\*_\-\s\[\]\(\)]', '', feedback_content).strip()
                clean_original = re.sub(r'[#\*_\-\s\[\]\(\)]', '', manual_final).strip()
                
                # 只有当内容发生实质性变化（不仅仅是格式丢失）时，才更新 state
                if clean_feedback != clean_original and len(feedback_content) > 10:
                    manual_final = feedback_content
                    logger.info("Manual content updated with substantial changes from user feedback.")
                else:
                    logger.info("Feedback content is identical or only formatting differs. Preserving original manual_content.")
            else:
                logger.info("Feedback content is identified as raw image data. Preserving original manual_content.")
    except Exception as e:
        logger.warning(f"Failed to process feedback content during check: {e}")
    
    # --- 统一占位符替换逻辑 ---
    # 按照用户要求，现在统一使用 [IMAGE_MASK] 进行占位。
    # 我们采用非正则的 string.replace(..., 1) 方法，每次替换第一个出现的占位符，绝对不会发生冲突。
    
    image_urls_list = []
    if isinstance(uploaded_images, dict):
        # 按照 key 排序 (image_1, image_2...)
        sorted_keys = sorted(uploaded_images.keys(), key=lambda x: int(re.search(r'\d+', x).group()) if re.search(r'\d+', x) else 0)
        image_urls_list = [uploaded_images[k] for k in sorted_keys]
    else:
        image_urls_list = list(uploaded_images)

    logger.info(f"Processing {len(image_urls_list)} images for sequential [IMAGE_MASK] replacement")

    for idx, image_path in enumerate(image_urls_list, 1):
        image_ref = f"\n\n![手册截图_{idx}]({image_path})\n\n"
        
        # 优先替换 [IMAGE_MASK]
        if "[IMAGE_MASK]" in manual_final:
            manual_final = manual_final.replace("[IMAGE_MASK]", image_ref, 1)
            logger.info(f"SUCCESS: Replaced [IMAGE_MASK] item {idx} with {image_path}")
        else:
            # 兼容性兜底：如果模型依然输出了旧格式如 {IMG_1} 或 [IMG_1]
            # 这里使用更严格的正则匹配，避免匹配到已经生成的 "![手册截图"
            legacy_pattern = r'[\{\[<]\s?(?:IMG|图|图片|IMAGE)_?\s?\d+\s?[\}\]>](?!\()'
            new_content, count = re.subn(legacy_pattern, image_ref, manual_final, count=1, flags=re.IGNORECASE)
            if count > 0:
                manual_final = new_content
                logger.info(f"SUCCESS: Replaced legacy mask with {image_path}")
            else:
                logger.warning(f"FAILURE: No placeholder found for image {idx}")


    # 清理多余的连续换行
    manual_final = re.sub(r'\n{3,}', '\n\n', manual_final)
    
    # 清除未被替换的多余 [IMAGE_MASK] 占位符（上传图片数小于占位符数时）
    remaining_masks = manual_final.count('[IMAGE_MASK]')
    if remaining_masks > 0:
        logger.warning(f"Removing {remaining_masks} unreplaced [IMAGE_MASK] placeholders (no image uploaded for them)")
        manual_final = manual_final.replace('[IMAGE_MASK]', '')
        manual_final = re.sub(r'\n{3,}', '\n\n', manual_final)
    
    logger.info(f"Final manual content prepared. Length: {len(manual_final)}")

    # 顺便生成一个网页可看的Markdown文件，且同步到 materials 目录
    session_id = str(config.get("configurable", {}).get("thread_id", "default"))
    save_dir = Path("save") / session_id / "materials"
    save_dir.mkdir(parents=True, exist_ok=True)
    
    file_path = save_dir / "use_manual.md"
    file_path.write_text(manual_final, encoding="utf-8")
    
    # 发送一个事件给前端，提供生成的在线用户手册链接
    writer({
        "event": EventType.MSG_FORM,
        "data": {
            "msg_id": generate_id(),
            "content": manual_final,
            "type": "MANUAL_FINAL",
            "file_url": f"/save/{session_id}/materials/use_manual.md"
        }
    })

    return Command(
        update={
            "manual_final": manual_final,
            "uploaded_images": uploaded_images,
        },
        goto="manual_final",
    )


def manual_final_node(
    state: ManualState,
    writer: StreamWriter,
) -> Command[Literal["code_plan", "__end__"]]:
    """完整文档展示节点，确认后进入代码生成子图。"""
    logger.info("Entering manual_final_node - Complete document display")

    manual_final = state.get("manual_final", "")
    message_id = generate_id()
    
    writer({
        "event": EventType.MSG_FORM,
        "data": {
            "msg_id": message_id,
            "content": manual_final,
            "type": "MANUAL_FINAL",
            "interrupt": True,
        },
    })

    while True:
        feedback_message: HumanMessage = interrupt("Please review the final document and confirm to proceed to code generation.")
        feedback = json.loads(feedback_message.content)
        action = feedback.get("action")
        
        logger.info(f"manual_final_node received action: {action}")

        if action == ResumeAction.END:
            return Command(goto="__end__")
        elif action == ResumeAction.ACCEPT or action == ResumeAction.APPROVE:
            # 如果用户在最终界面进行了“直接修改”并保存，这里会收到最新的 content
            new_content = feedback.get("content")
            update_dict = {}
            if new_content and len(new_content) > 50: # 简单的长度验证，防止异常空值覆盖
                logger.info(f"User provided final content during confirmation. Length: {len(new_content)}")
                update_dict["manual_final"] = new_content

            logger.info("Final document confirmed, jumping to code generation plan")
            return Command(
                update=update_dict,
                goto="code_plan"
            )
        else:
            # 允许用户在这里继续修改，或者根据需求返回之前的节点
            # 为了简单起见，这里目前支持确认跳转
            logger.warning(f"Action {action} not fully handled in manual_final_node, waiting for accept")
            continue
