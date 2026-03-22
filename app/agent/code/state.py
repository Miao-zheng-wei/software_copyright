from typing import Annotated, Dict, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages


class CodeInputState(TypedDict):
    prd_content: str
    static_html: str
    manual_final: str
    messages: Annotated[list[BaseMessage], add_messages]


class CodeOutputState(TypedDict):
    code_plan: Dict
    code_content: Dict
    readme_content: str
    frontend_code: str
    backend_code: str


class CodeState(CodeInputState, CodeOutputState):
    code_edit_feedback: str = ""
