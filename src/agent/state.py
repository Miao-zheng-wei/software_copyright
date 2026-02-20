from typing import Annotated, Dict, List

from langchain_core.documents import Document
from langchain_core.messages import AnyMessage
from langgraph.graph import MessagesState, add_messages

class State(MessagesState):
    coordinator_messages: Annotated[List[AnyMessage], add_messages]

    software_requirement: str
