from typing import Annotated, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages


class PrdInputState(TypedDict):
    software_requirement: str
    messages: Annotated[list[BaseMessage], add_messages]


class PrdOutputState(TypedDict):
    prd_content: str


class PrdState(TypedDict, total=False):
    software_requirement: str
    messages: Annotated[list[BaseMessage], add_messages]
    prd_content: str
    prd_edit_feedback: str
    prd_candidate: str
    prd_original_backup: str
    prd_confirmed: bool


class PlannerInputState(TypedDict):
    prd_content: str
    software_requirement: str


class PlannerOutputState(TypedDict):
    task_plan: dict


class PlannerState(PlannerInputState, PlannerOutputState):
    pass
