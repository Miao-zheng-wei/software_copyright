import asyncio
import os
from typing import Literal

from langchain.tools import tool
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter, Send

@tool
def handoff_to_planner(software_requirement: str):
    """
    Hand off the collected research requirement to the planner.

    Args:
        user_requirement: Structured software copyright requirement summary that should include:
            - software name
            - version(V1.0)
            - Primary languages for software design(Python/Java/JavaScript/Go et.al)
            - Software Type(web/app/exe)
            - Core Software Functions
            - Software Description
    """
    pass

