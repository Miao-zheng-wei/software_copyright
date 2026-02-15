"""
软著生成图构建
Copyright Generation Graph Builder
"""

from langgraph.graph import StateGraph, END
from langgraph.types import Command
from src.agents.copyright.state import CopyrightState

# 导入节点
from src.agents.copyright.nodes.coordinator import coordinator_node
from src.agents.copyright.nodes.planner import planner_node
from src.agents.copyright.nodes.human_feedback import human_feedback_node
from src.agents.copyright.nodes.merge_results import merge_results_node
from src.agents.copyright.nodes.formatter import formatter_node
from src.agents.copyright.nodes.agents.user_manual import user_manual_agent_node
from src.agents.copyright.nodes.agents.code_doc import code_doc_agent_node
from src.agents.copyright.nodes.agents.tech_spec import tech_spec_agent_node


def create_copyright_graph():
    """
    创建软著生成工作流图

    工作流：
    coordinator → planner → [并行智能体] → merge_results → formatter → END
        ↓                                                    ↑
    human_feedback ────────────────────────────────────────────┘
    """
    builder = StateGraph(CopyrightState)

    # 添加主流程节点
    builder.add_node("coordinator", coordinator_node)
    builder.add_node("planner", planner_node)
    builder.add_node("human_feedback", human_feedback_node)
    builder.add_node("merge_results", merge_results_node)
    builder.add_node("formatter", formatter_node)

    # 添加智能体节点
    builder.add_node("user_manual_agent", user_manual_agent_node)
    builder.add_node("code_doc_agent", code_doc_agent_node)
    builder.add_node("tech_spec_agent", tech_spec_agent_node)

    # 设置入口
    builder.set_entry_point("coordinator")

    # 配置边

    # Coordinator 的路由
    builder.add_conditional_edges(
        "coordinator",
        lambda state: "planner" if state.get("info_complete", False) else "human_feedback",
        {
            "planner": "planner",
            "human_feedback": "human_feedback"
        }
    )

    # Planner 的路由（使用 Send API 并行分发）
    # 注意：Send 调用在 planner_node 内部完成
    # 这里的边是默认路由，当 planner 不使用 Send 时使用
    builder.add_edge("planner", "merge_results")

    # Human Feedback 的路由
    builder.add_conditional_edges(
        "human_feedback",
        lambda state: state.get("goto", "coordinator"),
        {
            "coordinator": "coordinator",
            "planner": "planner"
        }
    )

    # 智能体完成后返回到 merge_results
    builder.add_edge("user_manual_agent", "merge_results")
    builder.add_edge("code_doc_agent", "merge_results")
    builder.add_edge("tech_spec_agent", "merge_results")

    # Merge Results → Formatter → END
    builder.add_edge("merge_results", "formatter")
    builder.add_edge("formatter", END)

    return builder


# 编译图
graph_builder = create_copyright_graph()
compiled_graph = graph_builder.compile()
