"""
软件版权智能体聊天服务器 - 支持完整的 PRD 生成流程
"""

import asyncio
import json
from typing import Annotated, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from langchain_core.runnables import RunnableConfig
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph import StateGraph, START, END, add_messages
from langgraph.checkpoint.memory import MemorySaver

from src.agent.nodes import coordinator_node
from src.agent.planner.nodes import prd_generate_node, prd_human_feedback_node, planner_node
from src.agent.state import State
from src.models.llm_provider import get_llm
from src.extensions.logger import get_logger
from src.agent.schemas.enums import EventType, ResumeAction
from src.agent.config import Configuration

logger = get_logger(__name__)

# FastAPI app
app = FastAPI(title="软件版权智能体")

# Static files
app.mount("/static", StaticFiles(directory="."), name="static")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==================== Request/Response Models ====================

class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    session_id: Optional[str] = "default"
    model: str = "deepseek-chat"
    prd_model: str = "deepseek-chat"
    planner_model: str = "deepseek-chat"


class ChatResponse(BaseModel):
    role: str
    content: str
    event_type: Optional[str] = None  # MSG_CHUNK, MSG_FORM, etc.
    form_data: Optional[dict] = None  # For MSG_FORM type


class PrdFeedbackRequest(BaseModel):
    """PRD 用户反馈请求"""
    action: ResumeAction
    content: str = ""


# ==================== 全局状态存储 ====================

session_states = {}
graph = None
memory_saver = MemorySaver()


def get_or_create_session(session_id: str) -> dict:
    """获取或创建会话状态"""
    if session_id not in session_states:
        session_states[session_id] = {
            "messages": [],
            "coordinator_messages": [],
            "software_requirement": "",
            "prd_content": "",
            "task_plan": None,
            "waiting_for_feedback": False,  # 是否等待用户反馈
        }
    return session_states[session_id]


def build_graph():
    """构建完整的 workflow graph"""
    global graph
    if graph is not None:
        return graph

    from langgraph.types import Command

    graph = StateGraph(State)

    # 添加节点
    graph.add_node("coordinator", coordinator_node)
    graph.add_node("prd_generate", prd_generate_node)
    graph.add_node("prd_human_feedback", prd_human_feedback_node)
    graph.add_node("planner", planner_node)

    # 保存节点返回的下一个节点信息
    def route_coordinator(state: State):
        """从 coordinator 的状态中提取路由信息"""
        # 检查是否有新的软件需求
        new_software_requirement = state.get("software_requirement", "")
        old_requirement = state.get("old_software_requirement", "")

        # 如果有新的软件需求（且不同于旧需求），则生成 PRD
        if new_software_requirement and new_software_requirement != old_requirement:
            return "prd_generate"
        # 如果有 PRD，则生成任务计划
        elif state.get("prd_content"):
            return "planner"
        return "__end__"

    logger.info("Using route_coordinator for routing")

    def should_generate_planner(state: State) -> str:
        """判断是否需要生成任务计划"""
        if state.get("prd_content"):
            return "planner"
        return "__end__"

    # 添加边
    graph.add_edge(START, "coordinator")
    graph.add_conditional_edges(
        "coordinator",
        route_coordinator,
        {
            "prd_generate": "prd_generate",
            "__end__": END,
        },
    )
    graph.add_edge("prd_generate", "prd_human_feedback")
    graph.add_conditional_edges(
        "prd_human_feedback",
        should_generate_planner,
        {
            "planner": "planner",
            "__end__": END,
        },
    )
    graph.add_edge("planner", END)

    # 编译 graph
    graph = graph.compile(checkpointer=memory_saver)
    logger.info("Workflow graph built successfully")
    return graph


# ==================== Writer ====================

class ChatWriter:
    """Writer for capturing node outputs"""

    def __init__(self, session_id: str):
        self.session_id = session_id
        self.outputs = []

    def __call__(self, data: dict):
        self.outputs.append(data)
        logger.info(f"Writer [{self.session_id}]: {data.get('event')}")

    def get_message_content(self) -> str:
        """获取消息内容"""
        content = ""
        for output in self.outputs:
            if output.get("event") == EventType.MSG_CHUNK:
                content += output.get("data", {}).get("content", "")
        return content

    def get_form_data(self) -> Optional[dict]:
        """获取表单数据（PRD/Plan）"""
        for output in self.outputs:
            if output.get("event") == EventType.MSG_FORM:
                return output.get("data", {})
        return None

    def clear(self):
        """清空输出"""
        self.outputs = []


# ==================== API 接口 ====================

@app.get("/")
async def get_chat_page():
    """返回聊天页面"""
    with open("chat_frontend.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.post("/api/chat")
async def chat(request: ChatRequest):
    """处理聊天请求 - 启动 workflow"""
    try:
        session_id = request.session_id
        state = get_or_create_session(session_id)

        # 转换消息为 LangChain 格式
        for msg in request.messages:
            if msg.role == "user":
                state["messages"].append(HumanMessage(content=msg.content))
            elif msg.role == "assistant":
                state["messages"].append(AIMessage(content=msg.content))

        # 构建 graph（如果还没构建）
        workflow_graph = build_graph()

        # 创建配置
        config = RunnableConfig(
            configurable={
                "coordinator_model": request.model,
                "prd_model": request.prd_model,
                "planner_model": request.planner_model,
            },
            thread_id=session_id,
        )

        # 构建初始 state（只设置 messages，让 coordinator_node 来决定）
        initial_state = State(messages=state["messages"])

        # 运行 workflow（使用 ainvoke 获取最终结果）
        logger.info(f"Starting workflow for session {session_id}")
        result = await workflow_graph.ainvoke(
            initial_state,
            config,
        )
        logger.info(f"Workflow completed: keys={list(result.keys()) if result else []}")

        # 从最终状态获取内容
        message_content = ""
        form_data = None
        waiting_for_feedback = False

        if result:
            # 检查最新的消息
            messages = result.get("messages", [])
            if messages:
                last_msg = messages[-1]
                if isinstance(last_msg, AIMessage) and last_msg.content:
                    message_content = last_msg.content

            # 检查是否生成了 PRD
            prd_content = result.get("prd_content")
            if prd_content and (not message_content or "处理中..." in message_content):
                # PRD 生成了，替换内容
                form_data = {"type": "PRD", "content": prd_content}
                waiting_for_feedback = True
                state["waiting_for_feedback"] = True

            # 检查是否生成了任务计划
            task_plan = result.get("task_plan")
            if task_plan and (not message_content or "处理中..." in message_content):
                form_data = {"type": "Plan", "content": task_plan}
                waiting_for_feedback = False
                state["waiting_for_feedback"] = False

        logger.info(f"Result: message_content={len(message_content)} chars, form_data={bool(form_data)}, waiting_for_feedback={waiting_for_feedback}")

        return {
            "role": "assistant",
            "content": message_content or "处理中...",
            "event_type": "MSG_CHUNK",
            "form_data": form_data,
            "waiting_for_feedback": state.get("waiting_for_feedback", False),
        }

    except Exception as e:
        logger.error(f"Chat error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"发生错误: {str(e)}")


@app.post("/api/prd/feedback")
async def prd_feedback(request: PrdFeedbackRequest, session_id: str = "default"):
    """处理 PRD 用户反馈 - resume workflow"""
    try:
        state = get_or_create_session(session_id)

        if not state.get("waiting_for_feedback", False):
            raise HTTPException(status_code=400, detail="当前不等待反馈")

        # 构建 graph
        workflow_graph = build_graph()

        # 创建配置
        config = RunnableConfig(
            configurable={
                "coordinator_model": "deepseek-chat",
                "prd_model": "deepseek-chat",
                "planner_model": "deepseek-chat",
            },
            thread_id=session_id,
        )

        # 构建反馈消息
        feedback_data = {
            "action": request.action.value,
            "content": request.content,
        }
        feedback_message = HumanMessage(content=json.dumps(feedback_data))

        # 运行 workflow（从 checkpoint 继续）
        logger.info(f"Resuming workflow with feedback: {request.action}")

        current_state = State(
            messages=state["messages"] + [feedback_message],
            software_requirement=state["software_requirement"],
            prd_content=state["prd_content"],
        )

        # 运行 workflow（使用 ainvoke 获取最终结果）
        result = await workflow_graph.ainvoke(
            current_state,
            config,
        )
        logger.info(f"Workflow completed: keys={list(result.keys()) if result else []}")

        # 获取输出
        message_content = ""
        form_data = None

        if result:
            # 检查最新的消息
            messages = result.get("messages", [])
            if messages:
                last_msg = messages[-1]
                if isinstance(last_msg, AIMessage) and last_msg.content:
                    message_content = last_msg.content

            # 检查是否生成了 PRD
            prd_content = result.get("prd_content")
            if prd_content and (not message_content or "处理中..." in message_content):
                form_data = {"type": "PRD", "content": prd_content}
                waiting_for_feedback = True
                state["waiting_for_feedback"] = True

            # 检查是否生成了任务计划
            task_plan = result.get("task_plan")
            if task_plan and (not message_content or "处理中..." in message_content):
                form_data = {"type": "Plan", "content": task_plan}
                waiting_for_feedback = False
                state["waiting_for_feedback"] = False

        return {
            "role": "assistant",
            "content": message_content or "处理中...",
            "event_type": "MSG_CHUNK",
            "form_data": form_data,
            "waiting_for_feedback": state.get("waiting_for_feedback", False),
        }

    except Exception as e:
        logger.error(f"PRD feedback error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"发生错误: {str(e)}")


@app.post("/api/reset")
async def reset_chat():
    """重置聊天会话"""
    session_states.clear()
    # 重新构建 graph
    global graph
    graph = None
    return {"message": "会话已重置"}


@app.get("/api/session/{session_id}")
async def get_session_state(session_id: str):
    """获取会话状态"""
    state = session_states.get(session_id, {})
    return {
        "software_requirement": state.get("software_requirement", ""),
        "prd_content": state.get("prd_content", ""),
        "task_plan": state.get("task_plan"),
        "waiting_for_feedback": state.get("waiting_for_feedback", False),
    }


if __name__ == "__main__":
    import uvicorn

    logger.info("启动聊天服务器: http://127.0.0.1:8000")
    uvicorn.run(app, host="127.0.0.1", port=8000)
