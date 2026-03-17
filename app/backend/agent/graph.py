from langgraph.graph import StateGraph, START, END

from app.backend.agent.nodes import coordinator_node
from app.backend.agent.requirement_confirm import requirement_confirm_node
from app.backend.agent.planner import prd_generate_node, prd_human_feedback_node, prd_redisplay_node, prd_compare_node
from app.backend.agent.state import State
from app.backend.agent.manual import (
    ManualState,
    manual_generate_node,
    manual_human_feedback_node,
    manual_html_generate_node,
    manual_img_upload_node,
    manual_final_node,
)
from app.backend.agent.code import (
    CodeState,
    code_plan_node,
    code_plan_feedback_node,
    code_generate_node,
    code_human_feedback_node,
    code_manual_generate_node,
)
from app.backend.agent.archive import (
    ArchiveState,
    archive_node,
)


def build_main_graph() -> StateGraph:
    graph = StateGraph(State)

    graph.add_node("coordinator", coordinator_node)
    graph.add_node("requirement_confirm", requirement_confirm_node)
    graph.add_node("prd_generate", prd_generate_node)
    graph.add_node("prd_human_feedback", prd_human_feedback_node)
    graph.add_node("prd_redisplay", prd_redisplay_node)
    graph.add_node("prd_compare", prd_compare_node)
    
    # 直接添加 Manual 节点到主图，不使用子图
    graph.add_node("manual_generate", manual_generate_node)
    graph.add_node("manual_human_feedback", manual_human_feedback_node)
    graph.add_node("manual_html_generate", manual_html_generate_node)
    graph.add_node("manual_img_upload", manual_img_upload_node)
    graph.add_node("manual_final", manual_final_node)

    code_builder = StateGraph(CodeState)
    code_builder.add_node("code_plan", code_plan_node)
    code_builder.add_node("code_plan_feedback", code_plan_feedback_node)
    code_builder.add_node("code_generate", code_generate_node)
    code_builder.add_node("code_human_feedback", code_human_feedback_node)
    code_builder.add_node("code_manual_generate", code_manual_generate_node)

    code_builder.add_edge(START, "code_plan")
    code_builder.add_edge("code_plan", "code_plan_feedback")
    code_builder.add_edge("code_plan_feedback", "code_generate")
    code_builder.add_edge("code_generate", "code_human_feedback")
    code_builder.add_edge("code_human_feedback", "code_manual_generate")
    code_builder.add_edge("code_manual_generate", END)

    code_graph = code_builder.compile()
    graph.add_node("code_subgraph", code_graph)

    archive_builder = StateGraph(ArchiveState)
    archive_builder.add_node("archive", archive_node)
    archive_builder.add_edge(START, "archive")
    archive_builder.add_edge("archive", END)

    archive_graph = archive_builder.compile()
    graph.add_node("archive_subgraph", archive_graph)

    graph.add_edge(START, "coordinator")

    def coordinator_router(state: State) -> str:
        if state.get("software_requirement"):
            return "requirement_confirm"
        return END

    graph.add_conditional_edges(
        "coordinator",
        coordinator_router,
        {
            "requirement_confirm": "requirement_confirm",
            END: END,
        },
    )

    def requirement_confirm_router(state: State) -> str:
        if state.get("software_requirement"):
            return "prd_generate"
        return END

    graph.add_conditional_edges(
        "requirement_confirm",
        requirement_confirm_router,
        {
            "prd_generate": "prd_generate",
            END: END,
        },
    )

    # 不需要为 prd_generate 添加固定边，因为这个节点自己返回 goto
    # 不需要为 prd_human_feedback 添加条件路由，因为这个节点直接返回 goto
    # 不需要为 prd_redisplay 添加条件路由，因为这个节点也直接返回 goto
    
    # Manual 节点也直接在主图中，通过 Command 返回 goto
    graph.add_edge("manual_img_upload", "manual_final")
    graph.add_edge("manual_final", "code_subgraph")
    graph.add_edge("code_subgraph", "archive_subgraph")
    graph.add_edge("archive_subgraph", END)

    return graph


graph_builder = build_main_graph()
app = graph_builder.compile()
