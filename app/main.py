#!/usr/bin/env python3
"""
聊天服务器 - 提供软著工作流的Web接口
"""

import asyncio
import json
import os
import re
import shutil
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

from app.agent.graph import build_main_graph
from app.agent.schemas.state import State
from app.core.config import app_config
from app.core.logger import Logger
from app.utils.id_generator import generate_id
from app.utils.persistent_memory_saver import PersistentMemorySaver
from app.utils.prototype_html import repair_prototype_html

logger = Logger(__name__)

sessions: Dict[str, Dict[str, Any]] = {}

GENERIC_SESSION_TITLES = {
    "",
    "未命名会话",
    "你好",
    "您好",
    "hello",
    "hi",
}

GENERIC_SOFTWARE_NAMES = {
    "本软件",
    "该软件",
    "软件",
    "本系统",
    "该系统",
    "系统",
    "平台",
    "app",
    "小程序",
    "客户端",
    "web应用",
}

SOFTWARE_TITLE_LABELS = (
    "软件全称",
    "软件名称",
    "软著名称",
    "系统名称",
    "项目名称",
    "产品名称",
)

DOC_TITLE_SUFFIXES = (
    "软件需求规格说明书",
    "需求规格说明书",
    "使用说明书",
    "用户手册",
    "软件著作权登记申请表",
    "著作权登记申请表",
    "代码手册",
    "PRD",
)


def create_empty_session_state() -> Dict[str, Any]:
    return {
        "messages": [],
        "software_requirement": "",
        "prd_content": "",
        "task_plan": None,
        "waiting_for_feedback": False,
        "state": {},
    }


app = FastAPI(title="软著聊天服务器")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载静态文件服务
static_path = Path(__file__).parent.parent / "static"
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

# 会话快照持久化目录
session_save_path = save_path / "sessions"
session_save_path.mkdir(parents=True, exist_ok=True)

# LangGraph checkpoint 持久化目录
checkpoint_path = save_path / "checkpoints" / "langgraph_memory.pkl"
checkpointer = PersistentMemorySaver(checkpoint_path)
workflow_graph = build_main_graph().compile(checkpointer=checkpointer)


def _sanitize_session_id(session_id: str) -> str:
    safe_session_id = "".join(c for c in str(session_id or "default") if c.isalnum() or c in ("-", "_"))
    return safe_session_id or "default"


def _session_file_path(session_id: str) -> Path:
    return session_save_path / f"{_sanitize_session_id(session_id)}.json"


def _normalize_backend_state(state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    normalized = create_empty_session_state()
    if not isinstance(state, dict):
        return normalized

    messages = state.get("messages", [])
    if isinstance(messages, list):
        normalized["messages"] = [
            {
                "role": str(msg.get("role", "assistant")),
                "content": str(msg.get("content", "")),
            }
            for msg in messages
            if isinstance(msg, dict)
        ]

    normalized["software_requirement"] = str(state.get("software_requirement", "") or "")
    normalized["prd_content"] = str(state.get("prd_content", "") or "")
    normalized["task_plan"] = state.get("task_plan")
    normalized["waiting_for_feedback"] = bool(state.get("waiting_for_feedback", False))
    normalized["state"] = state.get("state") if isinstance(state.get("state"), dict) else {}
    return normalized


def _extract_backend_state_from_snapshot(snapshot: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(snapshot, dict):
        return create_empty_session_state()

    messages = snapshot.get("messages", [])
    serializable_messages = []
    if isinstance(messages, list):
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            serializable_messages.append(
                {
                    "role": str(msg.get("role", "assistant")),
                    "content": str(msg.get("content", "")),
                }
            )

    waiting_for_feedback = any(
        bool(snapshot.get(key))
        for key in ("showRequirementConfirm", "showPrdFeedback", "showManualConfirm")
    )

    return _normalize_backend_state(
        {
            "messages": serializable_messages,
            "software_requirement": snapshot.get("editRequirement")
            or snapshot.get("originalRequirement")
            or "",
            "prd_content": snapshot.get("prdContent") or "",
            "task_plan": snapshot.get("codePlanData") or snapshot.get("htmlPlanData"),
            "waiting_for_feedback": waiting_for_feedback,
            "state": {
                "current_step": snapshot.get("currentStep", 1),
            },
        }
    )


def _normalize_title_text(value: Any, limit: int = 80) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    text = text.strip("《》“”\"'`[]【】()（）<> ")
    text = text.strip("-—_:：|/\\.,，。；;")
    return text[:limit]


def _clean_software_name(value: Any) -> str:
    text = _normalize_title_text(value)
    if not text:
        return ""

    text = re.sub(r"\s+(?:V|v)?\d+(?:\.\d+){0,3}$", "", text).strip()
    for suffix in DOC_TITLE_SUFFIXES:
        if text.endswith(suffix):
            text = text[: -len(suffix)].rstrip(" -—_:：|/\\")
            break
    return _normalize_title_text(text)


def _is_generic_session_title(value: Any) -> bool:
    normalized = _normalize_title_text(value)
    compact = normalized.replace(" ", "").lower()
    return not normalized or compact in GENERIC_SESSION_TITLES


def _is_generic_software_name(value: Any) -> bool:
    normalized = _clean_software_name(value)
    compact = normalized.replace(" ", "").lower()
    return not normalized or len(compact) < 2 or compact in GENERIC_SOFTWARE_NAMES


def _extract_software_name_from_text(text: Any) -> Optional[str]:
    if not text:
        return None

    content = str(text)
    label_pattern = r"(?:%s)" % "|".join(map(re.escape, SOFTWARE_TITLE_LABELS))
    labeled_patterns = [
        re.compile(
            rf"(?:^|\n)\s*(?:#+\s*)?(?:{label_pattern})\s*(?:[:：]\s*([^\n#/]{{2,80}})|\n+\s*([^\n#/]{{2,80}})|\s*/\s*([^\n#/]+))",
            re.IGNORECASE,
        ),
        re.compile(
            rf"(?:{label_pattern})\s*[：:]\s*([^\n]{{2,80}})",
            re.IGNORECASE,
        ),
    ]

    for pattern in labeled_patterns:
        for match in pattern.finditer(content):
            candidate = next((group for group in match.groups() if group), "")
            cleaned = _clean_software_name(candidate)
            if cleaned and not _is_generic_software_name(cleaned):
                return cleaned

    title_patterns = [
        re.compile(r"[《\"]([^《》\"\n]{2,60}?(?:管理系统|系统|平台|软件|APP|小程序|客户端))[》\"]"),
        re.compile(r"([A-Za-z0-9\u4e00-\u9fa5][A-Za-z0-9\u4e00-\u9fa5·._\-（）() ]{1,60}?(?:管理系统|系统|平台|软件|APP|小程序|客户端))"),
    ]

    for pattern in title_patterns:
        for match in pattern.finditer(content):
            cleaned = _clean_software_name(match.group(1))
            if cleaned and not _is_generic_software_name(cleaned):
                return cleaned

    return None


def _extract_software_name_from_snapshot(snapshot: Optional[Dict[str, Any]]) -> Optional[str]:
    if not isinstance(snapshot, dict):
        return None

    direct_fields = (
        snapshot.get("sessionTitle"),
        snapshot.get("softwareName"),
        snapshot.get("editRequirement"),
        snapshot.get("originalRequirement"),
        snapshot.get("prdContent"),
    )
    for value in direct_fields:
        candidate = _extract_software_name_from_text(value)
        if candidate:
            return candidate

    application_form_data = snapshot.get("applicationFormData")
    if isinstance(application_form_data, dict):
        for key in ("software_name", "softwareName", "name", "title"):
            candidate = _clean_software_name(application_form_data.get(key))
            if candidate and not _is_generic_software_name(candidate):
                return candidate
    else:
        candidate = _extract_software_name_from_text(application_form_data)
        if candidate:
            return candidate

    messages = snapshot.get("messages", [])
    if isinstance(messages, list):
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            candidate = _extract_software_name_from_text(msg.get("content"))
            if candidate:
                return candidate

    return None


def _derive_session_title(snapshot: Optional[Dict[str, Any]]) -> str:
    software_name = _extract_software_name_from_snapshot(snapshot)
    if software_name:
        return software_name

    if isinstance(snapshot, dict):
        messages = snapshot.get("messages", [])
        if isinstance(messages, list):
            for msg in messages:
                if not isinstance(msg, dict):
                    continue
                if msg.get("role") != "user":
                    continue
                content = str(msg.get("content", "")).strip()
                if content:
                    return content.replace("\n", " ")[:40]
    return "未命名会话"


def _resolve_session_title(
    snapshot: Optional[Dict[str, Any]],
    requested_title: Optional[str] = None,
    existing_record: Optional[Dict[str, Any]] = None,
) -> str:
    existing_record = existing_record or {}
    existing_title = _normalize_title_text(existing_record.get("title"))
    requested_title = _normalize_title_text(requested_title)
    derived_title = _normalize_title_text(_derive_session_title(snapshot))

    if existing_record.get("title_locked") and existing_title:
        return existing_title
    if requested_title and not _is_generic_session_title(requested_title):
        return requested_title
    if derived_title and not _is_generic_session_title(derived_title):
        return derived_title
    if existing_title:
        return existing_title
    if requested_title:
        return requested_title
    return derived_title or "未命名会话"


def _load_session_record(session_id: str) -> Optional[Dict[str, Any]]:
    file_path = _session_file_path(session_id)
    if not file_path.exists():
        return None

    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning(f"Failed to load session snapshot {file_path}: {exc}")
        return None

    if not isinstance(payload, dict):
        return None

    payload["session_id"] = _sanitize_session_id(payload.get("session_id") or session_id)
    payload["snapshot"] = payload.get("snapshot") if isinstance(payload.get("snapshot"), dict) else {}
    payload["backend_state"] = _normalize_backend_state(payload.get("backend_state"))
    payload["title_locked"] = bool(payload.get("title_locked", False))
    payload["title"] = _resolve_session_title(payload["snapshot"], payload.get("title"), payload)
    return payload


def _save_session_record(
    session_id: str,
    snapshot: Optional[Dict[str, Any]] = None,
    backend_state: Optional[Dict[str, Any]] = None,
    title: Optional[str] = None,
    title_locked: Optional[bool] = None,
) -> Dict[str, Any]:
    safe_session_id = _sanitize_session_id(session_id)
    existing = _load_session_record(safe_session_id) or {}
    now = datetime.now().isoformat()

    snapshot_payload = snapshot if isinstance(snapshot, dict) else existing.get("snapshot", {})
    backend_state_payload = _normalize_backend_state(
        backend_state if backend_state is not None else existing.get("backend_state")
    )
    locked = existing.get("title_locked", False) if title_locked is None else bool(title_locked)
    title_text = _resolve_session_title(snapshot_payload, title, {**existing, "title_locked": locked})

    record = {
        "session_id": safe_session_id,
        "title": title_text or "未命名会话",
        "title_locked": locked,
        "created_at": existing.get("created_at") or now,
        "updated_at": now,
        "snapshot": snapshot_payload,
        "backend_state": backend_state_payload,
    }

    _session_file_path(safe_session_id).write_text(
        json.dumps(record, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    sessions[safe_session_id] = backend_state_payload
    return record


def _update_session_title(session_id: str, title: str) -> Dict[str, Any]:
    record = _load_session_record(session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Session not found")

    normalized_title = _normalize_title_text(title)
    if not normalized_title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")

    return _save_session_record(
        session_id=session_id,
        snapshot=record.get("snapshot"),
        backend_state=record.get("backend_state"),
        title=normalized_title,
        title_locked=True,
    )


def _delete_session_record(session_id: str) -> Dict[str, Any]:
    safe_session_id = _sanitize_session_id(session_id)
    record = _load_session_record(safe_session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Session not found")

    file_path = _session_file_path(safe_session_id)
    if file_path.exists():
        file_path.unlink()

    sessions.pop(safe_session_id, None)

    try:
        checkpointer.delete_thread(safe_session_id)
    except Exception as exc:
        logger.warning(f"Failed to delete checkpoint for session {safe_session_id}: {exc}")

    session_dir = save_path / safe_session_id
    if session_dir.exists():
        shutil.rmtree(session_dir, ignore_errors=True)

    return {
        "session_id": safe_session_id,
        "title": record.get("title") or "未命名会话",
    }


def _list_session_records() -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for file_path in session_save_path.glob("*.json"):
        try:
            payload = json.loads(file_path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning(f"Failed to read session history file {file_path}: {exc}")
            continue

        if not isinstance(payload, dict):
            continue

        snapshot = payload.get("snapshot") if isinstance(payload.get("snapshot"), dict) else {}
        updated_at = payload.get("updated_at") or payload.get("created_at") or ""
        resolved_title = _resolve_session_title(snapshot, payload.get("title"), payload)
        records.append(
            {
                "session_id": _sanitize_session_id(payload.get("session_id") or file_path.stem),
                "title": resolved_title,
                "updated_at": updated_at,
                "created_at": payload.get("created_at") or updated_at,
                "current_step": snapshot.get("currentStep", 1),
                "title_locked": bool(payload.get("title_locked", False)),
            }
        )

    records.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
    return records


def get_or_create_session(session_id: str = "default") -> Dict[str, Any]:
    safe_session_id = _sanitize_session_id(session_id)
    if safe_session_id not in sessions:
        record = _load_session_record(safe_session_id)
        sessions[safe_session_id] = (
            _normalize_backend_state(record.get("backend_state"))
            if record
            else create_empty_session_state()
        )
    return sessions[safe_session_id]


NODE_LABELS = {
    "coordinator": "需求分析",
    "requirement_confirm": "需求确认",
    "prd_generate": "PRD 生成",
    "prd_human_feedback": "PRD 确认",
    "prd_redisplay": "PRD 复核",
    "prd_compare": "PRD 版本选择",
    "manual_generate": "手册生成",
    "manual_human_feedback": "手册确认",
    "manual_html_generate": "原型生成",
    "manual_img_upload": "截图上传",
    "manual_final": "手册定稿",
    "code_plan": "代码规划",
    "code_generate": "代码生成",
    "code_human_feedback": "代码确认",
    "code_manual_generate": "代码手册整理",
    "form_generate": "申请表生成",
}


def _build_graph_config(session_id: str, model: str = "gpt-5.4") -> RunnableConfig:
    safe_session_id = _sanitize_session_id(session_id)
    return RunnableConfig(
        configurable={
            "coordinator_model": model,
            "prd_model": model,
            "planner_model": model,
            "thread_id": safe_session_id,
        },
        thread_id=safe_session_id,
    )


def _normalize_stream_payload(payload: dict) -> dict:
    if isinstance(payload, dict) and "event" in payload:
        event_type = payload["event"]
        if hasattr(event_type, "value"):
            payload["event"] = event_type.value
    return payload


async def _get_resume_status(session_id: str) -> Dict[str, Any]:
    safe_session_id = _sanitize_session_id(session_id)
    snapshot = await workflow_graph.aget_state(_build_graph_config(safe_session_id))
    next_nodes = list(snapshot.next or [])
    interrupts = list(snapshot.interrupts or ())
    has_checkpoint = bool(snapshot.created_at or next_nodes or snapshot.values or snapshot.tasks)
    current_node = next_nodes[0] if next_nodes else None

    return {
        "session_id": safe_session_id,
        "has_checkpoint": has_checkpoint,
        "can_continue": bool(has_checkpoint and next_nodes and not interrupts),
        "waiting_for_input": bool(interrupts),
        "next_nodes": next_nodes,
        "current_node": current_node,
        "current_label": NODE_LABELS.get(current_node, current_node),
        "interrupt_count": len(interrupts),
        "checkpoint_created_at": snapshot.created_at,
    }


class ChatRequest(BaseModel):
    messages: List[Dict[str, str]]
    model: str = "gpt-5.4"


class RequirementConfirmRequest(BaseModel):
    requirement: str
    action: str = "ACCEPT"


class SessionTitleRequest(BaseModel):
    title: str


@app.get("/", response_class=HTMLResponse)
async def root():
    frontend_path = Path(__file__).parent.parent / "static" / "index.html"
    if frontend_path.exists():
        content = frontend_path.read_text(encoding="utf-8")
        return HTMLResponse(content=content, media_type="text/html")
    # 降级到旧文件
    old_frontend_path = Path(__file__).parent.parent / "chat_frontend.html"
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
        _save_session_record(session_id, backend_state=state)

        config = _build_graph_config(session_id, request.model)

        initial_state = State(messages=state["messages"])

        async def event_generator():
            try:
                async for msg in workflow_graph.astream(
                    initial_state,
                    config,
                    stream_mode="custom"
                ):
                    logger.info(f"Received message: {msg}")

                    msg = _normalize_stream_payload(msg)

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
        state["software_requirement"] = modified_requirement
        _save_session_record(session_id, backend_state=state)

        config = _build_graph_config(session_id)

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

                    event = _normalize_stream_payload(event)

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
        if action in {"APPROVE", "ACCEPT"} and content:
            state["prd_content"] = content
        _save_session_record(session_id, backend_state=state)

        config = _build_graph_config(session_id)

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

                    event = _normalize_stream_payload(event)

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
        base_save_dir = Path(__file__).parent.parent / "save"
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
        return {"status": "success", "file_path": str(file_path), "url": f"/save/screenshots/{safe_filename}"}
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
            
        content = repair_prototype_html(file_path.read_text(encoding="utf-8"))
        file_path.write_text(content, encoding="utf-8")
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
    <base href="http://{app_config.SERVER_HOST}:{app_config.SERVER_PORT}/">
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

        from app.utils.converters.md2pdf import convert_md_file_to_pdf_async, init_assets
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

        from app.utils.converters.md2pdf import convert_md_file_to_pdf_async, init_assets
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


@app.post("/api/session/save")
async def save_session_snapshot(request: dict):
    try:
        session_id = request.get("session_id") or "default"
        snapshot = request.get("snapshot")
        title = request.get("title")
        backend_state = request.get("backend_state")
        if backend_state is None:
            backend_state = _extract_backend_state_from_snapshot(snapshot)

        record = _save_session_record(
            session_id=session_id,
            snapshot=snapshot,
            backend_state=backend_state,
            title=title,
        )
        return {
            "status": "success",
            "session_id": record["session_id"],
            "updated_at": record["updated_at"],
            "title": record["title"],
        }
    except Exception as e:
        logger.error(f"Save session snapshot error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/session/{session_id}/resume-status")
async def get_session_resume_status(session_id: str):
    return await _get_resume_status(session_id)


@app.patch("/api/session/{session_id}/title")
async def rename_session(session_id: str, request: SessionTitleRequest):
    record = _update_session_title(session_id, request.title)
    return {
        "status": "success",
        "session_id": record["session_id"],
        "title": record["title"],
        "updated_at": record["updated_at"],
    }


@app.post("/api/session/continue")
async def continue_session(session_id: str = "default"):
    status = await _get_resume_status(session_id)
    if not status["has_checkpoint"]:
        raise HTTPException(status_code=404, detail="No resumable session state found")
    if status["waiting_for_input"]:
        raise HTTPException(status_code=409, detail="Session is waiting for user input")
    if not status["can_continue"]:
        raise HTTPException(status_code=409, detail="No pending task to continue")

    config = _build_graph_config(session_id)

    async def event_generator():
        try:
            async for event in workflow_graph.astream(
                None,
                config,
                stream_mode="custom",
            ):
                event = _normalize_stream_payload(event)
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

            final_msg = {
                "event_type": "MSG_FINAL",
                "content": "",
                "interrupted": False,
            }
            yield f"data: {json.dumps(final_msg, ensure_ascii=False)}\n\n"
        except Exception as e:
            import traceback

            logger.error(f"Continue session error: {e}")
            logger.error(f"Stack trace:\n{traceback.format_exc()}")
            error_msg = {"event": "error", "data": {"message": str(e)}}
            yield f"data: {json.dumps(error_msg, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@app.get("/api/session/{session_id}")
async def get_session_snapshot(session_id: str):
    record = _load_session_record(session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Session not found")
    record["run_status"] = await _get_resume_status(session_id)
    return record


@app.delete("/api/session/{session_id}")
async def delete_session(session_id: str):
    deleted = _delete_session_record(session_id)
    return {
        "status": "success",
        **deleted,
    }


@app.get("/api/history")
async def get_history():
    return {"records": _list_session_records()}


@app.post("/api/reset")
async def reset_chat(session_id: str = "default"):
    safe_session_id = _sanitize_session_id(session_id)
    if safe_session_id in sessions:
        sessions[safe_session_id] = create_empty_session_state()
    return {"status": "success", "message": "会话已重置"}


@app.get("/api/models")
async def get_models():
    return {
        "models": [
            {"id": "gpt-5.4", "name": "GPT-5.4"},
        ],
        "default_model": "gpt-5.4"
    }


if __name__ == "__main__":
    from app.utils.converters.md2pdf import init_assets
    try:
        init_assets()
    except Exception as e:
        logger.warning(f"Failed to initialize PDF assets: {e}")
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=app_config.SERVER_HOST,
        port=app_config.SERVER_PORT,
        reload=False,
    )
