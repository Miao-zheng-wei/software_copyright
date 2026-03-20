#!/usr/bin/env python3
"""
聊天服务器 - 提供软著工作流的Web接口
"""

import asyncio
import json
import os
import urllib
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, AsyncIterator

from fastapi import FastAPI, HTTPException, Request, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command
from langgraph.checkpoint.memory import MemorySaver

from app.backend.agent.graph import build_main_graph
from app.backend.agent.state import State
from app.backend.core.logger import Logger
from app.backend.utils.id_generator import generate_id

logger = Logger(__name__)

sessions: Dict[str, Dict[str, Any]] = {}
checkpointer = MemorySaver()


def get_or_create_session(session_id: str = "default") -> Dict[str, Any]:
    if session_id not in sessions:
        sessions[session_id] = {
            "messages": [],
            "software_requirement": "",
            "prd_content": "",
            "task_plan": None,
            "waiting_for_feedback": False,
            "state": {},
        }
    return sessions[session_id]


app = FastAPI(title="软著聊天服务器")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载静态文件服务
static_path = Path(__file__).parent.parent.parent / "static"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

# 挂载保存的根目录
# 注意：必须将 /save 挂载在 /static 之前，或使用不带 /static 前缀的路径
# 因为 FastAPI 的 /static 挂载会拦截所有 /static/xxx 请求（包括 /static/save/）
# 导致图片 404。所以将 save/ 挂载到 /save（不与 /static 冲突）
save_path = Path("save")
save_path.mkdir(parents=True, exist_ok=True)
app.mount("/save", StaticFiles(directory=str(save_path)), name="save")

# 兼容旧路径：截图目录
screenshots_path = save_path / "screenshots"
screenshots_path.mkdir(parents=True, exist_ok=True)


class ChatRequest(BaseModel):
    messages: List[Dict[str, str]]
    model: str = "deepseek"


class RequirementConfirmRequest(BaseModel):
    requirement: str
    action: str = "ACCEPT"


@app.get("/", response_class=HTMLResponse)
async def root():
    frontend_path = Path(__file__).parent.parent.parent / "static" / "index.html"
    if frontend_path.exists():
        content = frontend_path.read_text(encoding="utf-8")
        return HTMLResponse(content=content, media_type="text/html")
    # 降级到旧文件
    old_frontend_path = Path(__file__).parent.parent.parent / "chat_frontend.html"
    if old_frontend_path.exists():
        content = old_frontend_path.read_text(encoding="utf-8")
        return HTMLResponse(content=content, media_type="text/html")
    return HTMLResponse(content="&lt;h1&gt;SoftCopyright Chat Server&lt;/h1&gt;&lt;p&gt;前端文件不存在&lt;/p&gt;", media_type="text/html")


@app.post("/api/chat")
async def chat(request: ChatRequest, session_id: str = "default"):
    try:
        state = get_or_create_session(session_id)

        state["messages"] = [
            {"role": msg["role"], "content": msg["content"]}
            for msg in request.messages
        ]

        workflow_graph = build_main_graph().compile(checkpointer=checkpointer)

        config = RunnableConfig(
            configurable={
                "coordinator_model": request.model,
                "prd_model": request.model,
                "planner_model": request.model,
            },
            thread_id=session_id,
        )

        initial_state = State(messages=state["messages"])

        async def event_generator():
            try:
                async for msg in workflow_graph.astream(
                    initial_state,
                    config,
                    stream_mode="custom"
                ):
                    logger.info(f"Received message: {msg}")

                    if isinstance(msg, dict) and "event" in msg:
                        event_type = msg["event"]
                        if hasattr(event_type, 'value'):
                            msg["event"] = event_type.value

                    yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"

                final_msg = {
                    "event_type": "MSG_FINAL",
                    "content": "",
                    "interrupted": False
                }
                yield f"data: {json.dumps(final_msg, ensure_ascii=False)}\n\n"

            except Exception as e:
                import traceback
                logger.error(f"Stream error: {e}")
                logger.error(f"Stack trace:\n{traceback.format_exc()}")
                error_msg = {"event": "error", "data": {"message": str(e)}}
                yield f"data: {json.dumps(error_msg, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            }
        )

    except Exception as e:
        logger.error(f"Chat error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"发生错误: {str(e)}")


@app.post("/api/requirement/confirm")
async def confirm_requirement(request: dict, session_id: str = "default"):
    try:
        state = get_or_create_session(session_id)

        modified_requirement = request.get("requirement", "")
        action = request.get("action", "ACCEPT")

        if not modified_requirement and action != "END":
            raise HTTPException(status_code=400, detail="需求内容不能为空")

        logger.info(f"用户确认需求: action={action}, requirement={modified_requirement[:100] if modified_requirement else 'N/A'}...")

        workflow_graph = build_main_graph().compile(checkpointer=checkpointer)

        config = {
            "configurable": {
                "coordinator_model": "fast",
                "prd_model": "fast",
                "planner_model": "fast",
            },
            "thread_id": session_id,
        }

        feedback_message = HumanMessage(content=json.dumps({
            "action": action,
            "content": modified_requirement
        }))

        logger.info(f"Resuming workflow with feedback: action={action}")

        async def event_generator():
            try:
                event_count = 0
                async for event in workflow_graph.astream(
                    Command(resume=feedback_message),
                    config,
                    stream_mode="custom"
                ):
                    event_count += 1
                    logger.info(f"Received event {event_count}: {type(event).__name__}")
                    logger.info(f"Event content: {event}")

                    if isinstance(event, dict) and "event" in event:
                        event_type = event["event"]
                        if hasattr(event_type, 'value'):
                            event["event"] = event_type.value

                    logger.info(f"Sending event {event_count}: {event.get('event', 'unknown')}")
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

                final_msg = {
                    "event_type": "MSG_FINAL",
                    "content": "",
                    "interrupted": False
                }
                logger.info(f"Sending MSG_FINAL event")
                yield f"data: {json.dumps(final_msg, ensure_ascii=False)}\n\n"
                logger.info("Event generator completed")

            except Exception as e:
                import traceback
                logger.error(f"Stream error: {e}")
                logger.error(f"Stack trace:\n{traceback.format_exc()}")
                error_msg = {"event": "error", "data": {"message": str(e)}}
                yield f"data: {json.dumps(error_msg, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            }
        )

    except Exception as e:
        logger.error(f"Confirm requirement error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"发生错误: {str(e)}")


@app.post("/api/prd/feedback")
async def prd_feedback(request: dict, session_id: str = "default"):
    try:
        state = get_or_create_session(session_id)

        action = request.get("action", "")
        content = request.get("content", "")

        logger.info(f"PRD feedback received: action={action}, content={content[:100] if content else 'N/A'}...")

        workflow_graph = build_main_graph().compile(checkpointer=checkpointer)

        config = {
            "configurable": {
                "coordinator_model": "fast",
                "prd_model": "fast",
                "planner_model": "fast",
            },
            "thread_id": session_id,
        }

        feedback_message = HumanMessage(content=json.dumps({
            "action": action,
            "content": content
        }))

        logger.info(f"Resuming workflow with PRD feedback: action={action}")

        async def event_generator():
            try:
                event_count = 0
                async for event in workflow_graph.astream(
                    Command(resume=feedback_message),
                    config,
                    stream_mode="custom"
                ):
                    event_count += 1
                    logger.info(f"Received event {event_count}: {type(event).__name__}")
                    logger.info(f"Event content: {event}")

                    if isinstance(event, dict) and "event" in event:
                        event_type = event["event"]
                        if hasattr(event_type, 'value'):
                            event["event"] = event_type.value

                    logger.info(f"Sending event {event_count}: {event.get('event', 'unknown')}")
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

                final_msg = {
                    "event_type": "MSG_FINAL",
                    "content": "",
                    "interrupted": False
                }
                yield f"data: {json.dumps(final_msg, ensure_ascii=False)}\n\n"

            except Exception as e:
                import traceback
                logger.error(f"Stream error: {e}")
                logger.error(f"Stack trace:\n{traceback.format_exc()}")
                error_msg = {"event": "error", "data": {"message": str(e)}}
                yield f"data: {json.dumps(error_msg, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            }
        )

    except Exception as e:
        logger.error(f"PRD feedback error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"发生错误: {str(e)}")


@app.post("/api/manual/images/upload")
async def manual_images_upload(request: Request, session_id: str = "default"):
    try:
        # 强制确保使用根目录下的 save 文件夹
        base_save_dir = Path(__file__).parent.parent.parent / "save"
        task_dir = base_save_dir / session_id
        task_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"UPLOAD: Starting upload for session {session_id}. Target dir: {task_dir.absolute()}")
        
        # FastAPI's Request.form() handles multiple files
        form = await request.form()
        image_urls = []
        
        logger.info(f"UPLOAD: Received form keys: {list(form.keys())}")
        
        # 提取并排序文件名 (image_1, image_2...)
        # 兼容两种模式：image_1 或者直接是文件列表
        form_keys = [k for k in form.keys() if k.startswith("image_")]
        if not form_keys:
             # 如果没有 image_ 前缀的 key，尝试抓取所有 UploadFile
             form_keys = [k for k in form.keys() if isinstance(form[k], UploadFile)]
             
        form_keys = sorted(form_keys, 
                          key=lambda x: int(x.split("_")[1]) if "_" in x and x.split("_")[1].isdigit() else 0)
        
        for key in form_keys:
            value = form[key]
            # 改进：使用鸭子类型检测，只要有 filename 和 read 属性就认为是上传文件
            # 这样可以避免某些环境下 isinstance(value, UploadFile) 失败的问题
            is_file = hasattr(value, "filename") and hasattr(value, "read")
            
            logger.info(f"UPLOAD: Checking key {key}. Has filename: {hasattr(value, 'filename')}, Type: {type(value)}")
            
            if is_file:
                content = await value.read()
                if not content:
                    logger.warning(f"UPLOAD: File {value.filename} from key {key} is empty, skipping.")
                    continue
                    
                # 尽量保留原始文件名，但确保安全
                original_filename = value.filename or f"{key}.jpg"
                safe_filename = "".join([c for c in original_filename if c.isalnum() or c in "._- "]).strip()
                if not safe_filename:
                    import uuid
                    safe_filename = f"upload_{uuid.uuid4().hex[:8]}.jpg"
                
                # 如果文件名重复，加上 uuid 防止覆盖
                file_path = task_dir / safe_filename
                if file_path.exists():
                    import uuid
                    name_stem = Path(safe_filename).stem
                    suffix = Path(safe_filename).suffix
                    safe_filename = f"{name_stem}_{uuid.uuid4().hex[:4]}{suffix}"
                    file_path = task_dir / safe_filename
                
                # 保存文件
                file_path.write_bytes(content)
                logger.info(f"UPLOAD: Successfully saved {safe_filename} to {file_path.absolute()} ({len(content)} bytes)")
                
                # 生成图片URL：使用 /save/ 前缀，避免被 /static 路由拦截
                image_url = f"/save/{session_id}/{safe_filename}"
                image_urls.append(image_url)
            else:
                logger.warning(f"UPLOAD: Key {key} exists but is not recognized as a file (Value: {str(value)[:50]})")

        logger.info(f"UPLOAD: Completed. Saved {len(image_urls)} images.")
        return JSONResponse(content={"image_urls": image_urls})

    except Exception as e:
        logger.error(f"UPLOAD ERROR: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/manual/screenshot")
async def save_screenshot(request: Request):
    try:
        data = await request.json()
        image_data = data.get("image") # Base64
        filename = data.get("filename", f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
        
        if not image_data:
            raise HTTPException(status_code=400, detail="No image data")
            
        import base64
        if "base64," in image_data:
            image_data = image_data.split("base64,")[1]
            
        img_bytes = base64.b64decode(image_data)
        save_dir = Path("save") / "screenshots"
        save_dir.mkdir(parents=True, exist_ok=True)
        
        # 确保文件名安全
        safe_filename = "".join([c for c in filename if c.isalnum() or c in "._- "]).strip()
        if not safe_filename.endswith(".png"):
            safe_filename += ".png"
            
        file_path = save_dir / safe_filename
        file_path.write_bytes(img_bytes)
        
        logger.info(f"Screenshot saved to: {file_path}")
        return {"status": "success", "file_path": str(file_path), "url": f"/static/screenshots/{safe_filename}"}
    except Exception as e:
        logger.error(f"Save screenshot error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/html/{file_id}")
async def get_html_file(file_id: str):
    try:
        if ".." in file_id or "/" in file_id or "\\" in file_id:
            raise HTTPException(status_code=400, detail="Invalid filename")

        save_dir = Path("save") / "html"
        if not file_id.endswith(".html"):
            file_id += ".html"
        file_path = save_dir / file_id
        
        if not file_path.exists():
            raise HTTPException(status_code=404, detail="File not found")
            
        content = file_path.read_text(encoding="utf-8")
        return HTMLResponse(content=content)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to read HTML file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/manual/download/{filename}")
async def download_manual(filename: str):
    try:
        if ".." in filename or "/" in filename or "\\" in filename:
            raise HTTPException(status_code=400, detail="Invalid filename")

        save_dir = Path("save") / "manuals"
        file_path = save_dir / filename
        
        if not file_path.exists():
            raise HTTPException(status_code=404, detail="Manual file not found")
            
        markdown_content = file_path.read_text(encoding="utf-8")
        # 兼容旧格式文件：将 /static/save/ 路径替换为 /save/（避免与 /static 路由冲突）
        markdown_content = markdown_content.replace("/static/save/", "/save/")
        
        # Enhanced aesthetic HTML template to render the markdown
        html_template = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>软件著作权使用说明书</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/github-markdown-css/5.2.0/github-markdown-light.min.css">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
    <base href="http://127.0.0.1:8000/">
    <style>
        :root {{
            --primary-color: #2563eb;
            --bg-color: #f3f4f6;
            --card-bg: #ffffff;
            --text-color: #1f2937;
        }}
        body {{
            box-sizing: border-box;
            min-width: 200px;
            max-width: 900px;
            margin: 0 auto;
            padding: 40px 20px;
            background-color: var(--bg-color);
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
            color: var(--text-color);
        }}
        .header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 30px;
            padding: 0 10px;
        }}
        .header h1 {{
            font-size: 24px;
            font-weight: 700;
            color: #111827;
            margin: 0;
        }}
        .actions {{
            display: flex;
            gap: 12px;
        }}
        .btn {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 10px 20px;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            text-decoration: none;
            transition: all 0.2s;
            cursor: pointer;
            border: none;
        }}
        .btn-primary {{
            background-color: var(--primary-color);
            color: white;
        }}
        .btn-primary:hover {{
            background-color: #1d4ed8;
            transform: translateY(-1px);
        }}
        .btn-secondary {{
            background-color: white;
            color: #374151;
            border: 1px solid #d1d5db;
        }}
        .btn-secondary:hover {{
            background-color: #f9fafb;
            border-color: #9ca3af;
        }}
        .markdown-body {{
            background-color: var(--card-bg);
            padding: 60px 80px;
            border-radius: 12px;
            box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05);
            border: 1px solid rgba(0, 0, 0, 0.05);
        }}
        .markdown-body img {{
            max-width: 100%;
            height: auto;
            display: block;
            margin: 1.5em auto;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.12);
        }}
        .footer {{
            margin-top: 40px;
            text-align: center;
            color: #6b7280;
            font-size: 13px;
        }}
        @media (max-width: 767px) {{
            .markdown-body {{
                padding: 30px 20px;
            }}
            .header {{
                flex-direction: column;
                gap: 20px;
                text-align: center;
            }}
        }}
        /* Page break for printing */
        @media print {{
            body {{ background: white; padding: 0; }}
            .markdown-body {{ box-shadow: none; border: none; padding: 0; }}
            .actions, .footer {{ display: none; }}
        }}
    </style>
</head>
<body>
    <header class="header">
        <h1><i class="fas fa-file-alt" style="color: var(--primary-color); margin-right: 10px;"></i>使用说明书预览</h1>
        <div class="actions">
            <a href="/api/manual/pdf/{filename}" class="btn btn-primary">
                <i class="fas fa-file-pdf"></i> 下载 PDF
            </a>
            <button onclick="window.print()" class="btn btn-secondary">
                <i class="fas fa-print"></i> 打印
            </button>
        </div>
    </header>

    <article class="markdown-body" id="content-area"></article>

    <footer class="footer">
        <p>© {datetime.now().year} 软件著作权申请辅助系统 - 自动生成文档</p>
    </footer>

    <script>
        const rawMarkdown = {json.dumps(markdown_content)};
        marked.setOptions({{
            gfm: true,
            breaks: true,
            headerIds: true
        }});
        document.getElementById('content-area').innerHTML = marked.parse(rawMarkdown);
    </script>
</body>
</html>
        """
        return HTMLResponse(content=html_template)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to read manual file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/md/preview")
async def preview_markdown_file(file_path: str):
    """通用 Markdown 预览接口，返回渲染后的 HTML 页面"""
    try:
        # 安全性检查
        if ".." in file_path:
            raise HTTPException(status_code=400, detail="Invalid file path")
        
        # 处理路径
        if file_path.startswith("/save/"):
            file_path = file_path[1:]
            
        input_path = Path(file_path)
        if not input_path.exists():
             raise HTTPException(status_code=404, detail=f"File not found: {file_path}")

        markdown_content = input_path.read_text(encoding="utf-8")
        
        # 判断是否为代码手册文件
        is_code_manual = "code_manual" in file_path.lower()
        
        # 使用与说明书一致的 HTML 模板进行渲染
        from datetime import datetime
        
        if is_code_manual:
            # 代码手册：使用纯文本格式显示，保持原始缩进和换行
            # 按文件分割并格式化显示
            file_blocks = markdown_content.split("// File: ")
            formatted_content = []
            
            for block in file_blocks:
                if not block.strip():
                    continue
                lines = block.split("\n")
                file_name = lines[0].strip() if lines else "Unknown"
                file_content = "\n".join(lines[1:])
                
                # HTML 转义
                file_content_escaped = (file_content
                    .replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
                    .replace('"', "&quot;")
                    .replace("'", "&#039;"))
                
                formatted_content.append(f"""
                <div style="margin-bottom: 30px; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden;">
                    <div style="background: #1e293b; color: #e2e8f0; padding: 12px 20px; font-family: 'Courier New', monospace; font-size: 14px; font-weight: 600; display: flex; align-items: center; gap: 10px;">
                        <i class="fas fa-file-code" style="color: #38bdf8;"></i>
                        {file_name}
                    </div>
                    <pre style="background: #f8fafc; padding: 20px; margin: 0; overflow-x: auto; font-family: 'Courier New', 'Monaco', 'Menlo', monospace; font-size: 13px; line-height: 1.6; white-space: pre; word-wrap: normal;"><code>{file_content_escaped}</code></pre>
                </div>
                """)
            
            content_html = "".join(formatted_content)
            
            html_template = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>代码文档预览</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        body {{ box-sizing: border-box; min-width: 200px; max-width: 1000px; margin: 0 auto; padding: 40px 20px; background-color: #f3f4f6; font-family: 'Inter', sans-serif; }}
        .header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 25px; }}
        .btn {{ display: inline-flex; align-items: center; gap: 8px; padding: 8px 16px; border-radius: 6px; font-size: 14px; font-weight: 600; text-decoration: none; background: #2563eb; color: white; }}
        .content-area {{ background-color: white; padding: 40px; border-radius: 12px; box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1); border: 1px solid rgba(0,0,0,0.05); }}
        pre {{ white-space: pre; word-wrap: normal; tab-size: 4; }}
        code {{ font-family: 'Courier New', 'Monaco', 'Menlo', 'Ubuntu Mono', monospace; }}
    </style>
</head>
<body>
    <header class="header">
        <h2 style="margin:0"><i class="fas fa-file-code" style="color: #2563eb; margin-right: 10px;"></i>代码文档预览</h2>
        <div class="actions">
            <a href="/api/pdf/generate?file_path={file_path}" class="btn"><i class="fas fa-file-pdf"></i> 下载 PDF</a>
            <button onclick="window.print()" class="btn" style="background:white; color:#374151; border:1px solid #d1d5db"><i class="fas fa-print"></i> 打印</button>
        </div>
    </header>
    <div class="content-area">
        {content_html}
    </div>
</body>
</html>
"""
        else:
            # 其他文档（申请表、用户手册等）：使用 Markdown 渲染
            html_template = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>申报文档预览</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/github-markdown-css/5.2.0/github-markdown-light.min.css">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
    <style>
        body {{ box-sizing: border-box; min-width: 200px; max-width: 900px; margin: 0 auto; padding: 40px 20px; background-color: #f3f4f6; font-family: 'Inter', sans-serif; }}
        .markdown-body {{ background-color: white; padding: 60px 80px; border-radius: 12px; box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1); border: 1px solid rgba(0,0,0,0.05); }}
        .header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 25px; }}
        .btn {{ display: inline-flex; align-items: center; gap: 8px; padding: 8px 16px; border-radius: 6px; font-size: 14px; font-weight: 600; text-decoration: none; background: #2563eb; color: white; }}
        pre {{ white-space: pre-wrap; word-wrap: break-word; }}
        code {{ font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace; }}
        .markdown-body p {{ white-space: pre-wrap; }}
    </style>
</head>
<body>
    <header class="header">
        <h2 style="margin:0">文档预览</h2>
        <div class="actions">
            <a href="/api/pdf/generate?file_path={file_path}" class="btn"><i class="fas fa-file-pdf"></i> 下载 PDF</a>
            <button onclick="window.print()" class="btn" style="background:white; color:#374151; border:1px solid #d1d5db"><i class="fas fa-print"></i> 打印</button>
        </div>
    </header>
    <article class="markdown-body" id="content-area"></article>
    <script>
        // 配置marked.js以正确处理换行
        marked.setOptions({{
            breaks: true,
            gfm: true
        }});
        const rawContent = decodeURIComponent('{urllib.parse.quote(markdown_content)}');
        document.getElementById('content-area').innerHTML = marked.parse(rawContent);
    </script>
</body>
</html>
"""
        return HTMLResponse(content=html_template)
    except Exception as e:
        logger.error(f"Markdown preview failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/pdf/generate")
async def generate_pdf_from_file(file_path: str):
    """通用 PDF 生成接口，接受相对于项目根目录的路径或 /save/ 开头的路径"""
    try:
        # 安全性检查：防止路径穿越
        if ".." in file_path:
            raise HTTPException(status_code=400, detail="Invalid file path")
        
        # 处理可能的 /save/ 前缀
        if file_path.startswith("/save/"):
            file_path = file_path[1:] # 移除领先的 /
            
        input_path = Path(file_path)
        if not input_path.exists():
             raise HTTPException(status_code=404, detail=f"File not found: {file_path}")

        from app.backend.utils.converters.md2pdf import convert_md_file_to_pdf_async, init_assets
        init_assets()
        
        output_filename = input_path.stem + ".pdf"
        output_dir = Path("save") / "pdf_gen"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{uuid.uuid4().hex[:8]}_{output_filename}"
        
        await convert_md_file_to_pdf_async(input_path, str(output_path))
        
        from fastapi.responses import FileResponse
        # 根据原始文件名决定下载名称
        download_name = "申报材料.pdf"
        if "code_manual" in file_path:
            download_name = f"源代码手册_{datetime.now().strftime('%Y%md')}.pdf"
        elif "application_form" in file_path:
            download_name = f"软件著作权申请表_{datetime.now().strftime('%Y%md')}.pdf"
        elif "use_manual" in file_path:
            download_name = f"系统使用说明书_{datetime.now().strftime('%Y%md')}.pdf"

        return FileResponse(
            path=output_path,
            filename=download_name,
            media_type="application/pdf"
        )
    except Exception as e:
        logger.error(f"Generic PDF generation failed: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/manual/pdf/{filename}")
async def download_manual_pdf(filename: str):
    try:
        if ".." in filename or "/" in filename or "\\" in filename:
            raise HTTPException(status_code=400, detail="Invalid filename")

        save_dir = Path("save") / "manuals"
        input_path = save_dir / filename
        
        if not input_path.exists():
            # Try appending .md if not present
            if not filename.endswith(".md"):
                input_path = save_dir / f"{filename}.md"
            
            if not input_path.exists():
                raise HTTPException(status_code=404, detail="Manual file not found")

        from app.backend.utils.converters.md2pdf import convert_md_file_to_pdf_async, init_assets
        # Ensure assets (KaTeX, Mermaid) are initialized
        init_assets()
        
        output_filename = filename.replace(".md", ".pdf")
        if not output_filename.endswith(".pdf"):
            output_filename += ".pdf"
            
        output_dir = Path("save") / "pdf"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / output_filename
        
        await convert_md_file_to_pdf_async(input_path, str(output_path))
        
        from fastapi.responses import FileResponse
        return FileResponse(
            path=output_path,
            filename=f"软件著作权使用说明书_{datetime.now().strftime('%Y%m%d')}.pdf",
            media_type="application/pdf"
        )
    except Exception as e:
        logger.error(f"Failed to generate PDF: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))



@app.post("/api/reset")
async def reset_chat(session_id: str = "default"):
    if session_id in sessions:
        sessions[session_id] = {
            "messages": [],
            "software_requirement": "",
            "prd_content": "",
            "task_plan": None,
            "waiting_for_feedback": False,
            "state": {},
        }
    return {"status": "success", "message": "会话已重置"}


@app.get("/api/models")
async def get_models():
    return {
        "models": [
            {"id": "deepseek", "name": "DeepSeek"},
        ],
        "default_model": "deepseek"
    }


@app.get("/api/html/{file_id}")
async def get_html_file(file_id: str):
    from pathlib import Path
    html_path = Path("save") / "html" / f"{file_id}.html"
    logger.info(f"Trying to access HTML file: {html_path.absolute()}")
    logger.info(f"File exists: {html_path.exists()}")
    if not html_path.exists():
        logger.warning(f"HTML file not found: {html_path.absolute()}")
        raise HTTPException(status_code=404, detail="HTML file not found")
    
    logger.info(f"Returning HTML file: {html_path.absolute()}")
    return HTMLResponse(content=html_path.read_text(encoding='utf-8'))


if __name__ == "__main__":
    from app.backend.utils.converters.md2pdf import init_assets
    try:
        init_assets()
    except Exception as e:
        logger.warning(f"Failed to initialize PDF assets: {e}")
    import uvicorn
    uvicorn.run("app.backend.main:app", host="127.0.0.1", port=8000, reload=False)
