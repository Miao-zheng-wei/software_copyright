from typing import Annotated, Dict, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages


class ArchiveInputState(TypedDict):
    prd_content: str
    manual_content: str
    img_description: str
    code_content: Dict
    readme_content: str
    messages: Annotated[list[BaseMessage], add_messages]


class ArchiveOutputState(TypedDict):
    application_form: str
    code_manual: str
    use_manual: str


class ArchiveState(ArchiveInputState, ArchiveOutputState):
    pass
