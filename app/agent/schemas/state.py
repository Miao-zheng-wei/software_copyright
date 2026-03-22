from typing import Annotated, Dict, List, Optional

from langchain_core.documents import Document
from langchain_core.messages import AnyMessage
from langgraph.graph import MessagesState, add_messages


class State(MessagesState):
    coordinator_messages: Annotated[List[AnyMessage], add_messages]

    software_requirement: str
    prd_content: Optional[str] = None
    rewrite_prd: Optional[str] = None
    prd_confirmed: Optional[bool] = None
    prd_edit_feedback: Optional[str] = None
    prd_candidate: Optional[str] = None
    prd_original_backup: Optional[str] = None
    task_plan: Optional[Dict] = None

    manual_content: Optional[str] = None
    img_description: Optional[str] = None
    static_html: Optional[str] = None
    manual_final: Optional[str] = None
    uploaded_images: Optional[Dict[str, str]] = None

    code_plan: Optional[Dict] = None
    code_content: Optional[Dict] = None
    readme_content: Optional[str] = None
    frontend_code: Optional[str] = None
    backend_code: Optional[str] = None

    application_form: Optional[str] = None
    code_manual: Optional[str] = None
    use_manual: Optional[str] = None
    application_form_data: Optional[Dict] = None
