"""Test coordinator_node function."""

import asyncio
from langchain_core.runnables import RunnableConfig
from langchain_core.messages import HumanMessage

from ..agent.nodes import coordinator_node
from ..agent.state import State


class MockStreamWriter:
    """Mock StreamWriter for testing."""

    def __init__(self):
        self.written_data = []

    def __call__(self, data: dict):
        self.written_data.append(data)
        print(f"Writer: {data}")


async def test_coordinator():
    """Test coordinator_node with sample data."""

    # Create sample state
    state = State(
        messages=[
            HumanMessage(content="我需要开发一个电商网站，使用Python和Django框架")
        ],
        coordinator_messages=[],
        software_requirement="开发电商网站"
    )

    # Create config with coordinator model
    config = RunnableConfig(
        configurable={
            "coordinator_model": "deepseek-chat",
        }
    )

    # Create mock writer
    writer = MockStreamWriter()

    # Run coordinator node
    try:
        result = await coordinator_node(state, config, writer)
        print(f"\n=== Result ===")
        print(f"Result: {result}")
        print(f"\n=== Writer Data ===")
        for data in writer.written_data:
            print(data)
    except Exception as e:
        print(f"\n=== Error ===")
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_coordinator())