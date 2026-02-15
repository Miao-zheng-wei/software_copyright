"""
人工反馈节点
Human Feedback Node
"""

from langgraph.types import Command
from src.agents.copyright.state import CopyrightState, UserFeedback


def human_feedback_node(state: CopyrightState) -> Command:
    """
    HITL 节点：等待用户反馈

    支持的操作：
    - CONFIRM: 确认信息完整，进入 planner
    - EDIT: 补充信息
    """
    from langgraph.types import interrupt

    # 暂停等待用户输入
    feedback_message = interrupt("请确认或补充信息")
    feedback = UserFeedback.model_validate_json(feedback_message.text)

    if feedback.action == "CONFIRM":
        # 确认信息完整，进入 planner
        return Command(
            update={"info_complete": True},
            goto="planner"
        )
    elif feedback.action == "EDIT":
        # 补充信息，返回 coordinator
        return Command(
            update={
                "collected_info": {**state.collected_info, **feedback.data},
                "info_complete": False
            },
            goto="coordinator"
        )