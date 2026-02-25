"""Planner 相关子流程的 State - 用于临时存储，不保存到主 agent"""

from typing import Annotated, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages


# ==================== PRD 子流程 ====================

class PrdInputState(TypedDict):
    """输入到 PRD 子图的状态（来自主 agent）"""
    software_requirement: str  # 软件需求
    messages: Annotated[list[BaseMessage], add_messages]  # 消息列表（保持上下文）


class PrdOutputState(TypedDict):
    """从 PRD 子图输出的状态（返回给主 agent）"""
    prd_content: str  # 生成的 PRD 内容


class PrdState(PrdInputState, PrdOutputState):
    """PRD 子图内部使用的完整状态（包含临时状态）"""
    # 临时状态：PRD 编辑反馈，只在 prd_generate 和 prd_human_feedback 之间传递
    prd_edit_feedback: str = ""


# ==================== Planner 子流程 ====================

class PlannerInputState(TypedDict):
    """输入到 planner 子图的状态（来自主 agent）"""
    prd_content: str  # 已确认的 PRD 内容
    software_requirement: str  # 软件需求


class PlannerOutputState(TypedDict):
    """从 planner 子图输出的状态（返回给主 agent）"""
    task_plan: dict  # 任务计划（包含3个文档的计划）


class PlannerState(PlannerInputState, PlannerOutputState):
    """Planner 子图内部使用的完整状态"""
    pass  # 无需额外临时状态