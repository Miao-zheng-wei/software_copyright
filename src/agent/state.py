from typing import Annotated, Dict, List, Optional

from langchain_core.documents import Document
from langchain_core.messages import AnyMessage
from langgraph.graph import MessagesState, add_messages


class State(MessagesState):
    """主 Agent 工作流程的 State - 只保存需要持久化的状态"""

    coordinator_messages: Annotated[List[AnyMessage], add_messages]

    software_requirement: str
    prd_content: Optional[str] = None
    task_plan: Optional[Dict] = None

