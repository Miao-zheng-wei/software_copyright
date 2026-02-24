"""
简单聊天服务器 - 用于测试多轮对话
"""

import asyncio
from typing import Annotated
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from langchain_core.runnables import RunnableConfig
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.checkpoint.memory import MemorySaver

from src.agent.nodes import coordinator_node
from src.agent.state import State
from src.models.llm_provider import get_llm
from src.extensions.logger import get_logger
from src.agent.schemas.enums import EventType

logger = get_logger(__name__)

# FastAPI app
app = FastAPI(title="软件版权智能体聊天")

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


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    model: str = "deepseek-chat"


class ChatResponse(BaseModel):
    role: str
    content: str


# 全局状态存储
session_states = {}


def get_or_create_session(session_id: str):
    """获取或创建会话状态"""
    if session_id not in session_states:
        session_states[session_id] = {
            "messages": [],
            "coordinator_messages": [],
            "software_requirement": ""
        }
    return session_states[session_id]


@app.get("/")
async def get_chat_page():
    """返回聊天页面"""
    with open("chat_frontend.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.post("/api/chat")
async def chat(request: ChatRequest):
    """处理聊天请求"""
    try:
        # 生成会话ID（简化版，实际应使用请求中的session_id）
        session_id = "default"

        # 获取或创建会话状态
        state = get_or_create_session(session_id)

        # 转换消息为 LangChain 格式
        for msg in request.messages:
            if msg.role == "user":
                state["messages"].append(HumanMessage(content=msg.content))
            elif msg.role == "assistant":
                state["messages"].append(AIMessage(content=msg.content))

        # 创建 RunnableConfig
        config = RunnableConfig(
            configurable={
                "coordinator_model": request.model,
            }
        )

        # 创建 mock writer 来捕获输出
        class MockWriter:
            def __init__(self):
                self.outputs = []

            def __call__(self, data: dict):
                self.outputs.append(data)

        writer = MockWriter()

        # 调用 coordinator_node
        result = await coordinator_node(state, config, writer)

        # 更新状态（处理 Command 的 update 字段）
        if hasattr(result, 'update') and result.update:
            for key, value in result.update.items():
                state[key] = value

        # 从 writer 的输出中获取实际内容
        response_content = ""
        for output in writer.outputs:
            if output.get("event") == EventType.MSG_CHUNK:
                response_content = output.get("data", {}).get("content", "")
                break

        logger.info(f"Chat response: {response_content}")

        return {"role": "assistant", "content": response_content or "抱歉，我无法理解您的请求。"}

    except Exception as e:
        logger.error(f"Chat error: {e}")
        import traceback
        traceback.print_exc()
        return {"role": "assistant", "content": f"发生错误: {str(e)}"}


@app.post("/api/reset")
async def reset_chat():
    """重置聊天会话"""
    session_states.clear()
    return {"message": "会话已重置"}


if __name__ == '__main__' == "__main__":
    import uvicorn

    logger.info("启动聊天服务器: http://127.0.0.1:8000")
    uvicorn.run(app, host="127.0.0.1", port=8000)