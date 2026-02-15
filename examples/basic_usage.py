"""
软著生成智能体 - 基本使用示例
Software Copyright Generation Agent - Basic Usage Example
"""

import asyncio
from langchain_core.messages import HumanMessage
from src.agents.copyright.graph import compiled_graph


async def main():
    """
    主函数：演示软著生成工作流的基本用法
    """
    # 配置
    config = {
        "configurable": {
            "thread_id": "example_thread_001",
        }
    }

    # 初始用户消息
    initial_message = """我想申请一个软件著作权，软件信息如下：

软件名称：智能客服系统
版本号：1.0
开发单位：某某科技有限公司
开发者：张三
完成日期：2025-01-15

软件主要功能包括：
1. 智能问答 - 支持自然语言对话
2. 知识库管理 - 支持文档上传和管理
3. 用户管理 - 支持用户注册和权限管理
4. 数据统计 - 支持对话数据分析和统计
"""

    # 创建初始状态
    initial_state = {
        "coordinator_messages": [HumanMessage(content=initial_message)],
        "collected_info": {},
        "info_complete": False,
        "prd": None,
        "tasks": [],
        "task_results": {},
        "final_document": None,
        "language": "zh_CN"
    }

    print("=" * 60)
    print("软著生成智能体 - 开始运行")
    print("=" * 60)
    print()

    # 执行工作流
    try:
        async for event in compiled_graph.astream_events(
            initial_state,
            config=config,
            version="v2"
        ):
            # 处理不同类型的事件
            event_type = event["event"]
            event_name = event["name"]

            if event_type == "on_chain_start":
                print(f"[开始] {event_name}")
            elif event_type == "on_chain_end":
                print(f"[完成] {event_name}")
            elif event_type == "on_chain_stream":
                # 处理流式输出
                if "chunk" in event["data"]:
                    chunk = event["data"]["chunk"]
                    if hasattr(chunk, 'content') and chunk.content:
                        print(chunk.content, end="", flush=True)

            # 处理自定义事件
            if "data" in event and isinstance(event["data"], dict):
                if "event" in event["data"]:
                    custom_event = event["data"]
                    print()
                    print(f"[事件] {custom_event['event']}: {custom_event.get('data', {})}")

        print()
        print("=" * 60)
        print("软著生成智能体 - 运行完成")
        print("=" * 60)

    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
