"""
合并结果节点
Merge Results Node
"""

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter
from src.agents.copyright.state import CopyrightState


async def merge_results_node(
    state: CopyrightState,
    config: RunnableConfig,
    writer: StreamWriter
) -> Command:
    """
    合并结果节点：合并所有智能体的输出

    按照软著规范组织文档结构：
    1. 软件基本信息
    2. 技术规格文档
    3. 代码手册
    4. 用户手册
    """
    # 获取所有任务结果
    task_results = state.task_results
    tasks = state.tasks

    # 按任务类型组织内容
    sections = {}
    for task in tasks:
        if task.task_id in task_results:
            sections[task.agent_type] = task_results[task.task_id]

    # 构建合并文档
    merged_parts = []

    # 添加基本信息
    basic_info = state.collected_info
    header = f"""# {basic_info.get('software_name', '')}

## 基本信息
- 软件名称：{basic_info.get('software_name', '')}
- 版本号：{basic_info.get('version', '')}
- 开发单位：{basic_info.get('development_unit', '')}
- 开发者：{basic_info.get('developer', '')}
- 完成日期：{basic_info.get('completion_date', '')}

---

"""
    merged_parts.append(header)

    # 按顺序添加各章节
    section_order = ["tech_spec", "code_doc", "user_manual"]
    section_titles = {
        "tech_spec": "## 技术规格文档",
        "code_doc": "## 代码手册",
        "user_manual": "## 用户手册"
    }

    for section_type in section_order:
        if section_type in sections:
            merged_parts.append(f"{section_titles[section_type]}\n\n{sections[section_type]}\n\n---\n\n")

    full_document = "".join(merged_parts)

    writer({
        "event": "document_merged",
        "data": {
            "word_count": len(full_document),
            "sections": len(sections)
        }
    })

    return Command(
        update={"final_document": full_document},
        goto="formatter"
    )
